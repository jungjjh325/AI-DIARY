"""F-002 AC-013~AC-017: 임시 인격과의 대화·10턴 제한·응답 파싱·에러·기록 삭제.

프롬프트 문구(chat_output_instruction.txt 등)는 AI 담당이 바꿀 수 있으므로 문구에 의존하지 않고
파일 내용이 그대로 들어갔는지, 자리표시자가 모두 채워졌는지만 본다.
"""

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

PREFIX = "/api/v1"
JWT_SECRET = "f002-test-jwt-secret-0123456789abcdef"  # 테스트 전용 값
T0 = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
PASSWORD = "password123"


# ---------------------------------------------------------------------------
# 공용 도우미 (잠긴 명세 안에 두려고 파일마다 둔다)
# ---------------------------------------------------------------------------

class Clock:
    """주입용 가변 시계. advance()로 시간을 앞으로 돌린다."""

    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now = self.now + timedelta(**kwargs)


@pytest.fixture
def make_env(make_settings):
    """가짜 LLM·고정 시계를 주입한 앱과 TestClient 팩토리 (호출은 테스트 안에서)."""
    opened = []

    def _make(responses=None, now=T0):
        from fastapi.testclient import TestClient

        from app.adapters.llm.fake import FakeLLM
        from app.main import create_app
        from app.models import Base

        llm = FakeLLM(responses)
        clock = Clock(now)
        settings = make_settings(JWT_SECRET=JWT_SECRET, LLM_PROVIDER="fake")
        app = create_app(settings, llm=llm, clock=clock)
        Base.metadata.drop_all(app.state.engine)
        Base.metadata.create_all(app.state.engine)
        client = TestClient(app)
        client.__enter__()
        opened.append((client, app))
        return SimpleNamespace(client=client, app=app, llm=llm, clock=clock)

    yield _make

    for client, app in opened:
        try:
            client.__exit__(None, None, None)
            app.state.engine.dispose()
        except Exception:  # 정리 단계 예외는 결과에 번지지 않게 무시
            pass


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def signup(client, email="me@example.com", password=PASSWORD, nickname="하루"):
    res = client.post(f"{PREFIX}/auth/signup", json={"email": email, "password": password, "nickname": nickname})
    assert res.status_code == 201, res.text
    return res.json()


def login(client, email="me@example.com", password=PASSWORD):
    return client.post(f"{PREFIX}/auth/login", json={"email": email, "password": password})


def refresh(client, token):
    return client.post(f"{PREFIX}/auth/refresh", json={"refresh_token": token})


def make_answers(client, tag="A"):
    """/meta의 모든 문항에 답한다. 선택형은 선택지 안의 값."""
    res = client.get(f"{PREFIX}/meta")
    assert res.status_code == 200, res.text
    answers = {}
    for i, q in enumerate(res.json()["survey_questions"]):
        if q["kind"] == "choice":
            answers[q["id"]] = q["choices"][0]
        else:
            answers[q["id"]] = f"{tag}-답변{i}: 요즘은 산책하고 빵 사 먹는 게 낙이야"
    return answers


def submit_survey(client, headers, answers):
    res = client.put(f"{PREFIX}/survey", json={"answers": answers}, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["room_id"]


def db_count(app, model, **filters):
    from sqlalchemy import func, select

    stmt = select(func.count()).select_from(model)
    for name, value in filters.items():
        column = getattr(model, name)
        stmt = stmt.where(column.in_(value) if isinstance(value, (list, set, tuple)) else column == value)
    with app.state.session_factory() as db:
        return db.scalar(stmt)


def make_profile(tag="A"):
    """가짜 LLM이 돌려줄 올바른 Profile JSON. 근거·사건이 채워져 있어 설문 방 중립화를 확인할 수 있다."""
    return {
        "기본_성향": {
            "말투": {"설명": f"{tag}말투: 반말로 짧게 말하고 ㅋㅋ를 자주 쓴다", "자주_쓰는_표현": ["ㅋㅋ", "진짜"],
                     "근거_문장": ["오늘 진짜 좋았다 ㅋㅋ"]},
            "관심사": {"설명": f"{tag}관심사: 산책과 동네 빵집", "근거_문장": ["빵집에 들러 소금빵을 샀다"]},
            "생각하는_방식": {"설명": f"{tag}생각: 걱정이 많지만 금방 털어낸다",
                         "근거_문장": ["뭐 어떻게든 되겠지"], "추정": False},
        },
        "감정_패턴": [
            {"감정": "기쁨", "빈도": "자주", "주요_원인": ["날씨"], "이_감정일_때_말투": "느낌표가 많아진다",
             "근거_문장": ["하늘이 맑아서 기분이 좋았다"]},
        ],
        "사건_기록": [
            {"날짜": "2026-01-15", "사건": "산책", "행동": "소금빵을 샀다", "감정": "기쁨", "함께한_사람": "친구"},
        ],
        "반복되는_고민_바람": ["과제를 미루지 않기"],
        "이_시기에_모르는_것": ["회사 생활"],
    }


def profile_json(tag="A"):
    return json.dumps(make_profile(tag), ensure_ascii=False)


def reply_json(reply, dates=()):
    return json.dumps({"reply": reply, "evidence_dates": list(dates)}, ensure_ascii=False)


def is_chat_call(call):
    return any(m.get("role") == "system" for m in call["messages"])


def chat_calls(llm):
    """대화 호출 (system 메시지가 있는 요청)."""
    return [c for c in llm.calls if is_chat_call(c)]


def build_calls(llm):
    """인격 생성 호출 (json_mode이고 system 메시지가 없는 요청)."""
    return [c for c in llm.calls if c["json_mode"] and not is_chat_call(c)]


def set_room_status(app, room_id, status):
    from app.models import Room

    with app.state.session_factory() as db:
        db.get(Room, room_id).status = status
        db.commit()


def get_persona_profile(app, room_id):
    from app.models import Persona

    with app.state.session_factory() as db:
        persona = db.get(Persona, room_id)
        return None if persona is None else (persona.profile, persona.unmatched_evidence)


def user_with_room(env, email="me@example.com", tag="A"):
    """가입하고 설문을 내서 설문 방을 만든다. (헤더, room_id, 답)"""
    tokens = signup(env.client, email=email)
    headers = bearer(tokens["access_token"])
    answers = make_answers(env.client, tag)
    room_id = submit_survey(env.client, headers, answers)
    return headers, room_id, answers


def chat(env, headers, room_id, message, mood="평온"):
    return env.client.post(f"{PREFIX}/rooms/{room_id}/chat", json={"message": message, "mood": mood},
                           headers=headers)



REPO_ROOT = Path(__file__).resolve().parents[2]
CHAT_PROMPT_PATH = REPO_ROOT / "prompts" / "chat_prompt.txt"  # 원문 (core/prompts 사본과 같아야 함, AC-008)
OUTPUT_INSTRUCTION_PATH = REPO_ROOT / "backend" / "app" / "core" / "prompts" / "chat_output_instruction.txt"


def rendered_prompt_pattern(template):
    """chat_prompt.txt의 고정 문구는 그대로, 자리표시자는 아무 값이나 받는 정규식.

    값의 직렬화 방식(들여쓰기 등)에 의존하지 않고 '채운 chat_prompt.txt로 시작'하는지 본다.
    같은 자리표시자가 두 번 나오면 같은 값이어야 한다.
    """
    parts = re.split(r"\{\{([^{}]+)\}\}", template)
    pattern = "^"
    seen = set()
    for i, part in enumerate(parts):
        if i % 2 == 0:
            pattern += re.escape(part)
        elif part in seen:
            pattern += f"(?P={part})"
        else:
            seen.add(part)
            pattern += f"(?P<{part}>.*?)"
    return re.compile(pattern, re.DOTALL)


def history_of(env, headers, room_id):
    res = env.client.get(f"{PREFIX}/rooms/{room_id}/chat", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


# ---------------------------------------------------------------------------
# AC-013
# ---------------------------------------------------------------------------

# AC-013: built 설문 방에 메시지를 보내면 200과 {reply, evidence: []}, 기록에 사용자 메시지와 답이 순서대로 남는다
def test_ac_013_chat_reply_and_history(make_env):
    env = make_env([profile_json("A"), reply_json("응 그날 진짜 좋았어 ㅋㅋ")])
    headers, room_id, _ = user_with_room(env)

    res = chat(env, headers, room_id, "그때 뭐 했어?", mood="기쁨")
    assert res.status_code == 200, res.text
    assert res.json() == {"reply": "응 그날 진짜 좋았어 ㅋㅋ", "evidence": []}

    history = history_of(env, headers, room_id)
    assert [(m["role"], m["content"]) for m in history] == [
        ("user", "그때 뭐 했어?"),
        ("assistant", "응 그날 진짜 좋았어 ㅋㅋ"),
    ]
    assert history[0]["mood"] == "기쁨"
    assert all(m["evidence"] == [] for m in history)
    assert history[0]["id"] < history[1]["id"]


# AC-013: system 메시지는 채운 chat_prompt.txt로 시작, {{ 없음, chat_output_instruction.txt 내용 그대로 포함
def test_ac_013_system_prompt_composition(make_env):
    env = make_env([profile_json("A"), reply_json("응")])
    tokens = signup(env.client)
    headers = bearer(tokens["access_token"])
    room_id = submit_survey(env.client, headers, make_answers(env.client))

    # 설문 다음 날 대화한다 (현재날짜가 설문일과 다르게). access 토큰이 만료되므로 다시 로그인한다.
    env.clock.advance(days=1)
    res = env.client.post(f"{PREFIX}/auth/login", json={"email": "me@example.com", "password": PASSWORD})
    assert res.status_code == 200, res.text
    headers = bearer(res.json()["access_token"])
    assert chat(env, headers, room_id, "오늘 기분 어때?", mood="불안").status_code == 200

    calls = chat_calls(env.llm)
    assert len(calls) == 1
    messages = calls[0]["messages"]
    assert messages[0]["role"] == "system"
    assert sum(1 for m in messages if m["role"] == "system") == 1
    assert messages[-1] == {"role": "user", "content": "오늘 기분 어때?"}
    system = messages[0]["content"]
    assert "{{" not in system

    match = rendered_prompt_pattern(CHAT_PROMPT_PATH.read_text(encoding="utf-8")).match(system)
    assert match, "system 메시지가 채운 chat_prompt.txt로 시작하지 않음"
    survey_day = T0.date().isoformat()
    assert match.group("시작날짜") == survey_day
    assert match.group("끝날짜") == survey_day
    assert (T0.date() + timedelta(days=1)).isoformat() in match.group("현재날짜")
    assert match.group("선택한_감정") == "불안"
    assert make_profile("A")["기본_성향"]["말투"]["설명"] in match.group("프로필_기본_성향")

    instruction = OUTPUT_INSTRUCTION_PATH.read_text(encoding="utf-8").strip()
    assert instruction, "chat_output_instruction.txt가 비어 있음"
    assert instruction in system[match.end():], "응답 형식 지시가 chat_prompt 뒤에 그대로 들어 있지 않음"


# AC-013: 대화 중 기분을 바꾸면 그 메시지의 system 프롬프트에 새 기분이 들어간다
def test_ac_013_mood_per_message(make_env):
    env = make_env([profile_json("A"), reply_json("하나"), reply_json("둘")])
    headers, room_id, _ = user_with_room(env)
    assert chat(env, headers, room_id, "첫 질문", mood="기쁨").status_code == 200
    assert chat(env, headers, room_id, "두 번째 질문", mood="슬픔").status_code == 200
    pattern = rendered_prompt_pattern(CHAT_PROMPT_PATH.read_text(encoding="utf-8"))
    moods = [pattern.match(c["messages"][0]["content"]).group("선택한_감정") for c in chat_calls(env.llm)]
    assert moods == ["기쁨", "슬픔"]
    history = history_of(env, headers, room_id)
    assert [m["mood"] for m in history if m["role"] == "user"] == ["기쁨", "슬픔"]


# AC-013 (실패 경로): 감정 목록 밖의 mood나 빈 메시지는 422이고 기록이 남지 않는다
@pytest.mark.parametrize("body", [{"message": "안녕", "mood": "신남"}, {"message": "", "mood": "평온"}])
def test_ac_013_invalid_chat_body(make_env, check_error, body):
    env = make_env([profile_json("A")])
    headers, room_id, _ = user_with_room(env)
    res = env.client.post(f"{PREFIX}/rooms/{room_id}/chat", json=body, headers=headers)
    assert res.status_code == 422
    check_error(res.json(), "VALIDATION_ERROR")
    assert history_of(env, headers, room_id) == []
    assert chat_calls(env.llm) == []


# ---------------------------------------------------------------------------
# AC-014
# ---------------------------------------------------------------------------

# AC-014: 12턴 뒤 13번째 메시지에는 system 1 + 최근 10턴(20) + 새 메시지 1 = 22개를 보낸다
def test_ac_014_only_last_10_turns_sent(make_env):
    replies = [reply_json(f"답{i}") for i in range(1, 14)]
    env = make_env([profile_json("A"), *replies])
    headers, room_id, _ = user_with_room(env)
    for i in range(1, 14):
        res = chat(env, headers, room_id, f"질문{i}")
        assert res.status_code == 200, (i, res.text)
        assert res.json()["reply"] == f"답{i}"

    calls = chat_calls(env.llm)
    assert len(calls) == 13

    # 첫 메시지: system + 새 메시지
    assert [m["role"] for m in calls[0]["messages"]] == ["system", "user"]

    last = calls[12]["messages"]
    assert len(last) == 22
    assert last[0]["role"] == "system"
    expected = []
    for i in range(3, 13):  # 3~12턴
        expected += [("user", f"질문{i}"), ("assistant", f"답{i}")]
    assert [(m["role"], m["content"]) for m in last[1:21]] == expected
    assert (last[21]["role"], last[21]["content"]) == ("user", "질문13")

    # 기록 자체는 13턴 모두 남는다
    assert len(history_of(env, headers, room_id)) == 26


# AC-014 (경계값): 정확히 10턴 뒤(11번째)도 22개, 9턴 뒤(10번째)는 20개다
def test_ac_014_boundary_at_10_turns(make_env):
    replies = [reply_json(f"답{i}") for i in range(1, 12)]
    env = make_env([profile_json("A"), *replies])
    headers, room_id, _ = user_with_room(env)
    for i in range(1, 12):
        assert chat(env, headers, room_id, f"질문{i}").status_code == 200
    calls = chat_calls(env.llm)
    assert len(calls[9]["messages"]) == 20   # 이전 9턴(18) + system + 새 메시지
    assert len(calls[10]["messages"]) == 22  # 이전 10턴(20) + system + 새 메시지
    assert calls[10]["messages"][1]["content"] == "질문1"


# ---------------------------------------------------------------------------
# AC-015
# ---------------------------------------------------------------------------

# AC-015: LLM 응답이 JSON이 아니면 응답 전체(앞뒤 공백 제거)가 reply이고 근거는 빈 목록
def test_ac_015_non_json_reply(make_env):
    env = make_env([profile_json("A"), "  그냥 평범한 문장으로 답할게 ㅋㅋ \n"])
    headers, room_id, _ = user_with_room(env)
    res = chat(env, headers, room_id, "안녕")
    assert res.status_code == 200, res.text
    assert res.json() == {"reply": "그냥 평범한 문장으로 답할게 ㅋㅋ", "evidence": []}
    history = history_of(env, headers, room_id)
    assert history[-1]["role"] == "assistant"
    assert history[-1]["content"] == "그냥 평범한 문장으로 답할게 ㅋㅋ"
    assert history[-1]["evidence"] == []


# AC-015: 방에 없는 날짜는 버려진다 (설문 방에는 일기가 없으므로 설문일이어도 근거가 없다)
def test_ac_015_unknown_dates_dropped(make_env):
    survey_day = T0.date().isoformat()
    env = make_env([profile_json("A"), reply_json("그날 기억나", [survey_day, "2025-12-25", "날짜아님"])])
    headers, room_id, _ = user_with_room(env)
    res = chat(env, headers, room_id, "크리스마스 기억나?")
    assert res.status_code == 200, res.text
    assert res.json() == {"reply": "그날 기억나", "evidence": []}
    assert history_of(env, headers, room_id)[-1]["evidence"] == []


# AC-015: parse_reply는 JSON이면 방에 있는 날짜만 순서를 지켜 중복 없이 남긴다
def test_ac_015_parse_reply_filters_dates():
    from app.core.chat import parse_reply

    raw = json.dumps({"reply": "응", "evidence_dates": ["2026-01-09", "2026-01-02", "2025-01-01", "2026-01-09"]})
    assert parse_reply(raw, {"2026-01-02", "2026-01-09"}) == ("응", ["2026-01-09", "2026-01-02"])
    assert parse_reply(raw, set()) == ("응", [])


# AC-015 (실패 경로): JSON이 아니거나 reply가 문자열이 아니면 (원문 strip, [])
@pytest.mark.parametrize(
    "raw",
    ["  그냥 글 \n", '{"reply": 123, "evidence_dates": ["2026-01-02"]}', '["2026-01-02"]', '{"evidence_dates": []}'],
    ids=["text", "reply-not-str", "array", "no-reply"],
)
def test_ac_015_parse_reply_fallback(raw):
    from app.core.chat import parse_reply

    assert parse_reply(raw, {"2026-01-02"}) == (raw.strip(), [])


# AC-015: evidence_dates가 목록이 아니어도 실패하지 않고 근거는 빈 목록
def test_ac_015_parse_reply_bad_dates_field():
    from app.core.chat import parse_reply

    raw = json.dumps({"reply": "응", "evidence_dates": "2026-01-02"})
    reply, dates = parse_reply(raw, {"2026-01-02"})
    assert reply == "응"
    assert dates == []


# ---------------------------------------------------------------------------
# AC-016
# ---------------------------------------------------------------------------

# AC-016 (실패 경로): built가 아닌 방(failed·building)은 409 ROOM_NOT_READY이고 기록이 남지 않는다
@pytest.mark.parametrize("status", ["failed", "building"])
def test_ac_016_room_not_ready(make_env, check_error, status):
    from app.models import ChatMessage

    env = make_env([profile_json("A")])
    headers, room_id, _ = user_with_room(env)
    set_room_status(env.app, room_id, status)
    res = chat(env, headers, room_id, "안녕")
    assert res.status_code == 409
    check_error(res.json(), "ROOM_NOT_READY")
    assert db_count(env.app, ChatMessage, room_id=room_id) == 0
    assert history_of(env, headers, room_id) == []
    assert chat_calls(env.llm) == []


# AC-016 (실패 경로): 생성이 실패한 방(failed)도 409 ROOM_NOT_READY
def test_ac_016_failed_build_room_not_ready(make_env, check_error):
    from app.models import ChatMessage

    env = make_env(["JSON 아님"])
    headers, room_id, _ = user_with_room(env)
    res = chat(env, headers, room_id, "안녕")
    assert res.status_code == 409
    check_error(res.json(), "ROOM_NOT_READY")
    assert db_count(env.app, ChatMessage, room_id=room_id) == 0


# AC-016 (실패 경로): 다른 사용자의 방은 404 NOT_FOUND이고 기록이 남지 않는다 (기록 조회·삭제도 404)
def test_ac_016_others_room_not_found(make_env, check_error):
    from app.models import ChatMessage

    env = make_env([profile_json("A")])
    owner, room_id, _ = user_with_room(env, email="owner@example.com")
    other = bearer(signup(env.client, email="other@example.com")["access_token"])

    res = chat(env, other, room_id, "남의 방에 말 걸기")
    assert res.status_code == 404
    check_error(res.json(), "NOT_FOUND")
    for method in ("GET", "DELETE"):
        r = env.client.request(method, f"{PREFIX}/rooms/{room_id}/chat", headers=other)
        assert r.status_code == 404, method
        check_error(r.json(), "NOT_FOUND")
    r = env.client.get(f"{PREFIX}/rooms/{room_id}", headers=other)
    assert r.status_code == 404
    assert env.client.get(f"{PREFIX}/rooms", headers=other).json() == []

    assert db_count(env.app, ChatMessage) == 0
    assert history_of(env, owner, room_id) == []
    assert chat_calls(env.llm) == []


# AC-016 (실패 경로): 없는 방은 404 NOT_FOUND
def test_ac_016_missing_room_not_found(make_env, check_error):
    from app.models import ChatMessage

    env = make_env([profile_json("A")])
    headers, _, _ = user_with_room(env)
    res = chat(env, headers, 999999, "안녕")
    assert res.status_code == 404
    check_error(res.json(), "NOT_FOUND")
    assert db_count(env.app, ChatMessage) == 0


# AC-016 (실패 경로): LLM 호출이 실패하면 502 LLM_ERROR이고 사용자 메시지도 저장되지 않는다
def test_ac_016_llm_error(make_env, check_error):
    from app.adapters.llm.base import LLMError
    from app.models import ChatMessage

    env = make_env([profile_json("A"), LLMError("호출 실패")])
    headers, room_id, _ = user_with_room(env)
    res = chat(env, headers, room_id, "비밀스러운 질문 내용")
    assert res.status_code == 502
    check_error(res.json(), "LLM_ERROR")
    assert "비밀스러운 질문 내용" not in res.text
    assert len(chat_calls(env.llm)) == 1  # LLM까지는 갔다
    assert db_count(env.app, ChatMessage, room_id=room_id) == 0
    assert history_of(env, headers, room_id) == []
    # 방은 그대로 built
    assert env.client.get(f"{PREFIX}/rooms/{room_id}", headers=headers).json()["status"] == "built"


# AC-016: LLM 실패 뒤 다시 성공하면 그 대화만 기록된다 (실패한 메시지는 끼어들지 않음)
def test_ac_016_llm_error_then_success(make_env):
    from app.adapters.llm.base import LLMError

    env = make_env([profile_json("A"), LLMError("호출 실패"), reply_json("이번엔 됐다")])
    headers, room_id, _ = user_with_room(env)
    assert chat(env, headers, room_id, "실패할 질문").status_code == 502
    assert chat(env, headers, room_id, "성공할 질문").status_code == 200
    history = history_of(env, headers, room_id)
    assert [(m["role"], m["content"]) for m in history] == [("user", "성공할 질문"), ("assistant", "이번엔 됐다")]
    # 두 번째 요청에도 실패한 질문은 대화 이력으로 보내지 않는다
    assert [m["content"] for m in chat_calls(env.llm)[1]["messages"][1:]] == ["성공할 질문"]


# ---------------------------------------------------------------------------
# AC-017
# ---------------------------------------------------------------------------

# AC-017: DELETE /rooms/{id}/chat은 204, 이후 기록은 빈 목록이고 방과 프로필은 그대로다
def test_ac_017_reset_chat(make_env):
    from app.models import ChatMessage

    env = make_env([profile_json("A"), reply_json("하나"), reply_json("둘"), reply_json("셋")])
    headers, room_id, _ = user_with_room(env)
    assert chat(env, headers, room_id, "첫 질문").status_code == 200
    assert chat(env, headers, room_id, "둘째 질문").status_code == 200
    room_before = env.client.get(f"{PREFIX}/rooms/{room_id}", headers=headers).json()
    profile_before = get_persona_profile(env.app, room_id)

    res = env.client.delete(f"{PREFIX}/rooms/{room_id}/chat", headers=headers)
    assert res.status_code == 204, res.text
    assert res.content == b""
    assert history_of(env, headers, room_id) == []
    assert db_count(env.app, ChatMessage, room_id=room_id) == 0

    assert env.client.get(f"{PREFIX}/rooms/{room_id}", headers=headers).json() == room_before
    assert get_persona_profile(env.app, room_id) == profile_before

    # 지운 뒤 대화하면 이전 턴은 LLM에 가지 않는다
    assert chat(env, headers, room_id, "새 질문").status_code == 200
    assert [m["role"] for m in chat_calls(env.llm)[-1]["messages"]] == ["system", "user"]


# AC-017 (실패 경로): 다른 사용자는 기록을 지울 수 없고 소유자의 기록은 그대로다
def test_ac_017_reset_others_room_forbidden(make_env, check_error):
    env = make_env([profile_json("A"), reply_json("하나")])
    owner, room_id, _ = user_with_room(env, email="owner@example.com")
    assert chat(env, owner, room_id, "질문").status_code == 200
    other = bearer(signup(env.client, email="other@example.com")["access_token"])
    res = env.client.delete(f"{PREFIX}/rooms/{room_id}/chat", headers=other)
    assert res.status_code == 404
    check_error(res.json(), "NOT_FOUND")
    assert len(history_of(env, owner, room_id)) == 2


# AC-017: 기록이 없어도 지우기는 204다
def test_ac_017_reset_empty_history(make_env):
    env = make_env([profile_json("A")])
    headers, room_id, _ = user_with_room(env)
    assert env.client.delete(f"{PREFIX}/rooms/{room_id}/chat", headers=headers).status_code == 204
    assert history_of(env, headers, room_id) == []
