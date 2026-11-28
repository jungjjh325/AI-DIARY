"""F-002 AC-018: 가입 → 설문 → 대화 흐름과 실제/목 경로의 X-Mock 구분."""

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



MOCK_HEADER = "X-Mock"

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f"
    b"\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)
DIARY_BODY = {"content": "오늘은 아침 일찍 일어나 산책을 했다.", "emotion": "기쁨", "emotion_reason": "날씨",
              "source": "text", "media_ids": []}

# 목으로 남은 경로 (일기·미디어·커플·공유): (메서드, 경로, 요청 인자, 기대 상태)
MOCK_CASES = [
    ("PUT", "/diaries/2026-01-15", {"json": DIARY_BODY}, 200),
    ("GET", "/diaries", {}, 200),
    ("GET", "/diaries/2026-01-15", {}, 200),
    ("POST", "/media", {"files": {"file": ("a.png", PNG_BYTES, "image/png")}, "data": {"kind": "photo"}}, 201),
    ("GET", "/media/1", {}, 200),
    ("POST", "/media/1/transcribe", {}, 200),
    ("POST", "/couple/invites", {}, 201),
    ("GET", "/couple", {}, 200),
    ("PUT", "/diaries/2026-01-15/share", {"json": {"media_ids": []}}, 200),
    ("GET", "/shares/inbox", {}, 200),
    ("GET", "/shares/mine", {}, 200),
]


def assert_real(res, expected_status):
    """실제 구현 경로: 기대 상태이고 X-Mock 헤더가 없다."""
    assert res.status_code == expected_status, res.text
    assert MOCK_HEADER not in res.headers, f"실제 구현 경로에 X-Mock이 붙음: {res.request.method} {res.request.url}"


# ---------------------------------------------------------------------------
# AC-018
# ---------------------------------------------------------------------------

# AC-018: 가입 → /meta → 설문 → 방 상태 → 대화 2번 → 기록 조회가 모두 성공하고 X-Mock이 없다
def test_ac_018_signup_survey_chat_flow(make_env):
    env = make_env()  # 가짜 LLM 기본 응답만 쓴다
    c = env.client

    res = c.post(f"{PREFIX}/auth/signup", json={"email": "flow@example.com", "password": PASSWORD, "nickname": "하루"})
    assert_real(res, 201)
    headers = bearer(res.json()["access_token"])

    res = c.get(f"{PREFIX}/meta")
    assert_real(res, 200)
    answers = {}
    for i, q in enumerate(res.json()["survey_questions"]):
        answers[q["id"]] = q["choices"][0] if q["kind"] == "choice" else f"흐름 테스트 답 {i}"

    res = c.put(f"{PREFIX}/survey", json={"answers": answers}, headers=headers)
    assert_real(res, 200)
    room_id = res.json()["room_id"]

    res = c.get(f"{PREFIX}/rooms/{room_id}", headers=headers)
    assert_real(res, 200)
    assert res.json()["kind"] == "survey"
    assert res.json()["status"] == "built"

    for text in ("안녕, 과거의 나", "요즘 뭐가 제일 재밌어?"):
        res = c.post(f"{PREFIX}/rooms/{room_id}/chat", json={"message": text, "mood": "평온"}, headers=headers)
        assert_real(res, 200)
        body = res.json()
        assert isinstance(body["reply"], str) and body["reply"].strip()
        assert body["evidence"] == []

    res = c.get(f"{PREFIX}/rooms/{room_id}/chat", headers=headers)
    assert_real(res, 200)
    history = res.json()
    assert len(history) == 4
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    assert [history[0]["content"], history[2]["content"]] == ["안녕, 과거의 나", "요즘 뭐가 제일 재밌어?"]


# AC-018: 실제 구현으로 바뀐 나머지 경로(auth·users·survey·rooms)에도 X-Mock이 없다 (에러 응답 포함)
def test_ac_018_real_paths_have_no_mock_header(make_env):
    env = make_env()
    c = env.client
    tokens = signup(env.client, email="real@example.com")
    headers = bearer(tokens["access_token"])

    res = c.post(f"{PREFIX}/auth/login", json={"email": "real@example.com", "password": PASSWORD})
    assert_real(res, 200)
    res = c.post(f"{PREFIX}/auth/refresh", json={"refresh_token": res.json()["refresh_token"]})
    assert_real(res, 200)
    assert_real(c.get(f"{PREFIX}/rooms", headers=headers), 200)
    assert_real(c.get(f"{PREFIX}/survey", headers=headers), 404)

    room_id = submit_survey(c, headers, make_answers(c))
    assert_real(c.get(f"{PREFIX}/survey", headers=headers), 200)
    assert_real(c.get(f"{PREFIX}/rooms", headers=headers), 200)
    assert_real(c.post(f"{PREFIX}/rooms/{room_id}/build", headers=headers), 409)  # built → ROOM_NOT_BUILDABLE
    assert_real(c.delete(f"{PREFIX}/rooms/{room_id}/chat", headers=headers), 204)
    assert_real(c.post(f"{PREFIX}/auth/logout", json={"refresh_token": tokens["refresh_token"]}, headers=headers), 204)
    assert_real(c.delete(f"{PREFIX}/users/me", headers=headers), 204)


# AC-018: 목으로 남은 경로(일기·미디어·커플·공유)는 유효한 토큰으로 호출하면 X-Mock: true
@pytest.mark.parametrize("method,path,kwargs,status", MOCK_CASES, ids=[f"{m} {p}" for m, p, _, _ in MOCK_CASES])
def test_ac_018_mock_paths_with_valid_token(make_env, method, path, kwargs, status):
    env = make_env()
    headers = bearer(signup(env.client)["access_token"])
    res = env.client.request(method, PREFIX + path, headers=headers, **kwargs)
    assert res.status_code == status, res.text
    assert res.headers.get(MOCK_HEADER) == "true"


# AC-018 (실패 경로): 목 경로도 실제 로그인 토큰을 요구한다 — 아무 Bearer 값은 401 UNAUTHORIZED
@pytest.mark.parametrize("method,path,kwargs,status", MOCK_CASES, ids=[f"{m} {p}" for m, p, _, _ in MOCK_CASES])
def test_ac_018_mock_paths_reject_fake_token(make_env, check_error, method, path, kwargs, status):
    env = make_env()
    signup(env.client)
    res = env.client.request(method, PREFIX + path, headers=bearer("test-token"), **kwargs)
    assert res.status_code == 401
    check_error(res.json(), "UNAUTHORIZED")
    assert MOCK_HEADER not in res.headers


# AC-018 (실패 경로): 목 경로에서도 만료된 access 토큰은 401 TOKEN_EXPIRED
def test_ac_018_mock_path_rejects_expired_token(make_env, check_error):
    env = make_env()
    headers = bearer(signup(env.client)["access_token"])
    assert env.client.get(f"{PREFIX}/diaries", headers=headers).status_code == 200
    env.clock.advance(minutes=31)
    res = env.client.get(f"{PREFIX}/diaries", headers=headers)
    assert res.status_code == 401
    check_error(res.json(), "TOKEN_EXPIRED")
