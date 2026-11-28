"""F-002 AC-009~AC-012: 설문 → 임시 인격 방 생성·검증·재시도·재제출.

앱은 create_app(settings, llm=FakeLLM(responses), clock=Clock(...))으로 만든다.
백그라운드 인격 생성은 TestClient 안에서 응답 전에 끝난다(Starlette BackgroundTasks).
"""

import json
from datetime import UTC, datetime, timedelta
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



def get_room(env, headers, room_id):
    res = env.client.get(f"{PREFIX}/rooms/{room_id}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


# ---------------------------------------------------------------------------
# AC-009
# ---------------------------------------------------------------------------

# AC-009: 모든 문항에 답해 설문을 내면 200과 room_id, 방은 kind=survey·status=built
def test_ac_009_submit_survey_builds_room(make_env):
    env = make_env([profile_json("A")])
    tokens = signup(env.client)
    headers = bearer(tokens["access_token"])
    answers = make_answers(env.client, "A")

    res = env.client.put(f"{PREFIX}/survey", json={"answers": answers}, headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["answers"] == answers
    assert isinstance(body["room_id"], int)

    room = get_room(env, headers, body["room_id"])
    assert room["id"] == body["room_id"]
    assert room["kind"] == "survey"
    assert room["seq"] == 1
    assert room["status"] == "built"
    # 설계: 설문 방 progress {1, 1}, 기간은 설문 작성일(UTC), 소개는 프로필의 관심사 설명
    assert room["progress"] == {"count": 1, "required": 1}
    assert room["period_start"] == room["period_end"] == T0.date().isoformat()
    assert room["profile_summary"] == make_profile("A")["기본_성향"]["관심사"]["설명"]

    listed = env.client.get(f"{PREFIX}/rooms", headers=headers)
    assert listed.status_code == 200
    assert [r["id"] for r in listed.json()] == [body["room_id"]]


# AC-009: 저장된 프로필의 모든 근거 문장·사건 기록은 빈 목록이고 생각하는_방식.추정은 true다
def test_ac_009_survey_profile_is_neutralized(make_env):
    env = make_env([profile_json("A")])
    _, room_id, _ = user_with_room(env)
    stored = get_persona_profile(env.app, room_id)
    assert stored is not None, "인격(personas) 행이 없음"
    profile, unmatched = stored
    base = profile["기본_성향"]
    assert base["말투"]["근거_문장"] == []
    assert base["관심사"]["근거_문장"] == []
    assert base["생각하는_방식"]["근거_문장"] == []
    assert base["생각하는_방식"]["추정"] is True
    assert profile["감정_패턴"], "감정 패턴 자체는 유지돼야 함"
    assert all(item["근거_문장"] == [] for item in profile["감정_패턴"])
    assert profile["사건_기록"] == []
    assert unmatched == []
    # 근거가 아닌 내용은 LLM이 준 그대로다
    assert base["말투"]["설명"] == make_profile("A")["기본_성향"]["말투"]["설명"]


# AC-009: GET /survey는 저장한 답과 같은 room_id를 돌려준다
def test_ac_009_get_survey_returns_saved_answers(make_env):
    env = make_env([profile_json("A")])
    headers, room_id, answers = user_with_room(env)
    res = env.client.get(f"{PREFIX}/survey", headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["answers"] == answers
    assert body["room_id"] == room_id


# AC-009 (실패 경로): 설문을 낸 적 없으면 GET /survey는 404 NOT_FOUND
def test_ac_009_get_survey_before_submit(make_env, check_error):
    env = make_env()
    headers = bearer(signup(env.client)["access_token"])
    res = env.client.get(f"{PREFIX}/survey", headers=headers)
    assert res.status_code == 404
    check_error(res.json(), "NOT_FOUND")


# AC-009: 인격 생성 요청은 JSON 모드 1번이고, 프롬프트에 {{가 남지 않으며 문항과 답이 들어 있다
def test_ac_009_build_prompt_contains_answers(make_env):
    env = make_env([profile_json("A")])
    _, _, answers = user_with_room(env)
    calls = build_calls(env.llm)
    assert len(calls) == 1
    assert len(env.llm.calls) == 1
    text = "\n".join(m["content"] for m in calls[0]["messages"])
    assert "{{" not in text
    questions = env.client.get(f"{PREFIX}/meta").json()["survey_questions"]
    for q in questions:
        assert q["text"] in text, q["id"]
        assert answers[q["id"]] in text, q["id"]


# AC-009: 가짜 LLM의 기본 프로필(SAMPLE_PROFILE_JSON)은 원본 Profile로 검증되고, 기본 응답으로도 방이 built가 된다
def test_ac_009_fake_llm_default_profile(make_env):
    from app.adapters.llm.fake import FakeLLM
    from app.core.profile import Profile

    sample = FakeLLM.SAMPLE_PROFILE_JSON
    assert isinstance(sample, str)
    Profile.model_validate_json(sample)

    env = make_env()  # responses 없음 → 기본값
    headers, room_id, _ = user_with_room(env)
    assert get_room(env, headers, room_id)["status"] == "built"


# AC-009 (실패 경로): 설문은 로그인이 필요하다
def test_ac_009_survey_requires_auth(make_env, check_error):
    env = make_env()
    signup(env.client)
    res = env.client.put(f"{PREFIX}/survey", json={"answers": make_answers(env.client)})
    assert res.status_code == 401
    check_error(res.json(), "UNAUTHORIZED")


# ---------------------------------------------------------------------------
# AC-010
# ---------------------------------------------------------------------------

def _bad_answers(client, case):
    answers = make_answers(client)
    questions = client.get(f"{PREFIX}/meta").json()["survey_questions"]
    if case == "missing":
        answers.pop(questions[-1]["id"])
    elif case == "unknown-id":
        answers["없는_문항_id"] = "아무 답"
    elif case == "bad-choice":
        choice_q = next(q for q in questions if q["kind"] == "choice")
        answers[choice_q["id"]] = "선택지에 없는 값"
    elif case == "empty":
        answers = {}
    return answers


# AC-010 (실패 경로): 문항 누락·없는 문항 id·선택지 밖 값·빈 답은 422 VALIDATION_ERROR이고 방이 만들어지지 않는다
@pytest.mark.parametrize("case", ["missing", "unknown-id", "bad-choice", "empty"])
def test_ac_010_invalid_answers_rejected(make_env, check_error, case):
    from app.models import Room, Survey

    env = make_env()
    headers = bearer(signup(env.client)["access_token"])
    res = env.client.put(f"{PREFIX}/survey", json={"answers": _bad_answers(env.client, case)}, headers=headers)
    assert res.status_code == 422, res.text
    check_error(res.json(), "VALIDATION_ERROR")

    assert env.client.get(f"{PREFIX}/rooms", headers=headers).json() == []
    assert db_count(env.app, Room) == 0
    assert db_count(env.app, Survey) == 0
    assert env.llm.calls == []


# AC-010: 선택형 문항의 모든 선택지는 받아들인다 (거부가 과하지 않다)
def test_ac_010_every_choice_accepted(make_env):
    env = make_env()
    headers = bearer(signup(env.client)["access_token"])
    questions = env.client.get(f"{PREFIX}/meta").json()["survey_questions"]
    choice_q = next(q for q in questions if q["kind"] == "choice")
    for value in choice_q["choices"]:
        answers = make_answers(env.client)
        answers[choice_q["id"]] = value
        res = env.client.put(f"{PREFIX}/survey", json={"answers": answers}, headers=headers)
        assert res.status_code == 200, (value, res.text)


# AC-010 (실패 경로): 잘못된 재제출은 기존 설문과 방을 건드리지 않는다
def test_ac_010_invalid_resubmit_keeps_previous(make_env, check_error):
    env = make_env([profile_json("A")])
    headers, room_id, answers = user_with_room(env)
    res = env.client.put(f"{PREFIX}/survey", json={"answers": _bad_answers(env.client, "bad-choice")},
                         headers=headers)
    assert res.status_code == 422
    check_error(res.json(), "VALIDATION_ERROR")
    assert env.client.get(f"{PREFIX}/survey", headers=headers).json()["answers"] == answers
    assert get_room(env, headers, room_id)["status"] == "built"
    assert len(build_calls(env.llm)) == 1


# ---------------------------------------------------------------------------
# AC-011
# ---------------------------------------------------------------------------

BAD_1 = "이건 JSON이 아니야"
BAD_2 = '{"잘못된": "형식"}'
BAD_3 = '{"기본_성향": {}}'


def json_mode_calls(llm):
    return [c for c in llm.calls if c["json_mode"]]


# AC-011: 처음 2번 형식이 틀리고 3번째가 올바르면 방은 built, LLM 호출은 정확히 3번
def test_ac_011_third_attempt_succeeds(make_env):
    env = make_env([BAD_1, BAD_2, profile_json("A")])
    headers, room_id, _ = user_with_room(env)
    assert get_room(env, headers, room_id)["status"] == "built"
    assert len(json_mode_calls(env.llm)) == 3
    assert get_persona_profile(env.app, room_id) is not None


# AC-011: 3번 모두 틀리면 방은 failed, LLM 호출은 정확히 3번, 인격은 저장되지 않는다
def test_ac_011_three_failures_mark_failed(make_env):
    env = make_env([BAD_1, BAD_2, BAD_3])
    headers, room_id, _ = user_with_room(env)
    room = get_room(env, headers, room_id)
    assert room["status"] == "failed"
    assert room["profile_summary"] is None
    assert len(json_mode_calls(env.llm)) == 3
    assert get_persona_profile(env.app, room_id) is None


# AC-011: failed 방에 POST /rooms/{id}/build는 202(building)이고 다시 생성해 built가 된다
def test_ac_011_rebuild_failed_room(make_env):
    env = make_env([BAD_1, BAD_2, BAD_3, profile_json("A")])
    headers, room_id, _ = user_with_room(env)
    assert get_room(env, headers, room_id)["status"] == "failed"

    res = env.client.post(f"{PREFIX}/rooms/{room_id}/build", headers=headers)
    assert res.status_code == 202, res.text
    body = res.json()
    assert body["id"] == room_id
    assert body["status"] == "building"

    room = get_room(env, headers, room_id)
    assert room["status"] == "built"
    assert room["profile_summary"] == make_profile("A")["기본_성향"]["관심사"]["설명"]
    assert len(json_mode_calls(env.llm)) == 4


# AC-011 (실패 경로): built 방이나 building 방에 build를 보내면 409 ROOM_NOT_BUILDABLE이고 LLM을 부르지 않는다
@pytest.mark.parametrize("status", ["built", "building"])
def test_ac_011_build_not_allowed(make_env, check_error, status):
    env = make_env([profile_json("A")])
    headers, room_id, _ = user_with_room(env)
    if status != "built":
        set_room_status(env.app, room_id, status)
    before = len(env.llm.calls)
    res = env.client.post(f"{PREFIX}/rooms/{room_id}/build", headers=headers)
    assert res.status_code == 409
    check_error(res.json(), "ROOM_NOT_BUILDABLE")
    assert len(env.llm.calls) == before
    assert get_room(env, headers, room_id)["status"] == status


# AC-011 (실패 경로): 다른 사용자의 방이나 없는 방에 build를 보내면 404 NOT_FOUND
def test_ac_011_build_others_or_missing_room(make_env, check_error):
    env = make_env([BAD_1, BAD_2, BAD_3])
    _, room_id, _ = user_with_room(env, email="owner@example.com")
    other = bearer(signup(env.client, email="other@example.com")["access_token"])
    for target in (room_id, 999999):
        res = env.client.post(f"{PREFIX}/rooms/{target}/build", headers=other)
        assert res.status_code == 404, target
        check_error(res.json(), "NOT_FOUND")
    assert len(json_mode_calls(env.llm)) == 3  # 소유자의 첫 생성 3번뿐


# AC-011 (실패 경로): LLM 호출 자체가 실패(LLMError)해도 응답 에러가 아니라 방 status=failed로 알린다
def test_ac_011_llm_error_marks_failed(make_env):
    from app.adapters.llm.base import LLMError

    env = make_env([LLMError("연결 실패")])
    tokens = signup(env.client)
    headers = bearer(tokens["access_token"])
    res = env.client.put(f"{PREFIX}/survey", json={"answers": make_answers(env.client)}, headers=headers)
    assert res.status_code == 200, res.text
    assert get_room(env, headers, res.json()["room_id"])["status"] == "failed"


# ---------------------------------------------------------------------------
# AC-012
# ---------------------------------------------------------------------------

# AC-012: 설문을 다른 답으로 다시 내면 같은 room_id, 새 프로필로 built, 대화 기록은 빈 목록
def test_ac_012_resubmit_rebuilds_and_clears_chat(make_env):
    from app.models import ChatMessage, Room

    env = make_env([profile_json("A"), reply_json("첫 번째 답"), reply_json("두 번째 답"), profile_json("B")])
    headers, room_id, _ = user_with_room(env, tag="A")
    assert chat(env, headers, room_id, "안녕").status_code == 200
    assert chat(env, headers, room_id, "뭐 해?").status_code == 200
    assert len(env.client.get(f"{PREFIX}/rooms/{room_id}/chat", headers=headers).json()) == 4

    questions = env.client.get(f"{PREFIX}/meta").json()["survey_questions"]
    answers_b = make_answers(env.client, "B")
    for q in questions:
        if q["kind"] == "choice":
            answers_b[q["id"]] = q["choices"][-1]
    res = env.client.put(f"{PREFIX}/survey", json={"answers": answers_b}, headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["room_id"] == room_id

    room = get_room(env, headers, room_id)
    assert room["status"] == "built"
    assert room["profile_summary"] == make_profile("B")["기본_성향"]["관심사"]["설명"]
    profile, _ = get_persona_profile(env.app, room_id)
    assert profile["기본_성향"]["말투"]["설명"] == make_profile("B")["기본_성향"]["말투"]["설명"]

    history = env.client.get(f"{PREFIX}/rooms/{room_id}/chat", headers=headers)
    assert history.status_code == 200
    assert history.json() == []
    assert db_count(env.app, ChatMessage, room_id=room_id) == 0

    # 설문 방은 하나뿐이고 GET /survey는 새 답을 돌려준다
    assert db_count(env.app, Room, kind="survey") == 1
    assert env.client.get(f"{PREFIX}/survey", headers=headers).json()["answers"] == answers_b

    # 두 번째 생성 프롬프트에는 새 답이 들어 있다
    builds = build_calls(env.llm)
    assert len(builds) == 2
    text = "\n".join(m["content"] for m in builds[1]["messages"])
    for q in questions:
        if q["kind"] == "text":
            assert answers_b[q["id"]] in text


# AC-012: 다시 낸 설문의 생성이 실패하면 방은 failed가 되고 이전 대화는 남지 않는다
def test_ac_012_resubmit_failure_marks_failed(make_env):
    from app.models import ChatMessage

    env = make_env([profile_json("A"), reply_json("답"), BAD_1, BAD_2, BAD_3])
    headers, room_id, _ = user_with_room(env)
    assert chat(env, headers, room_id, "안녕").status_code == 200
    res = env.client.put(f"{PREFIX}/survey", json={"answers": make_answers(env.client, "B")}, headers=headers)
    assert res.status_code == 200
    assert res.json()["room_id"] == room_id
    assert get_room(env, headers, room_id)["status"] == "failed"
    assert db_count(env.app, ChatMessage, room_id=room_id) == 0
