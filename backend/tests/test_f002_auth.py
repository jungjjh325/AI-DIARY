"""F-002 AC-001~AC-007: 가입·로그인·토큰 검증·refresh 교체·로그아웃·탈퇴.

앱은 create_app(settings, llm=FakeLLM(...), clock=Clock(...))으로 만든다.
시각은 주입한 가변 시계로 고정하고, 만료 테스트는 시계를 앞으로 돌린다.
"""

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


def assert_tokens(body, email, nickname):
    assert isinstance(body.get("access_token"), str) and body["access_token"]
    assert isinstance(body.get("refresh_token"), str) and body["refresh_token"]
    assert body["access_token"] != body["refresh_token"]
    user = body["user"]
    assert isinstance(user["id"], int)
    assert user["email"] == email
    assert user["nickname"] == nickname


# ---------------------------------------------------------------------------
# AC-001
# ---------------------------------------------------------------------------

# AC-001: 가입하면 201과 토큰 쌍, 사용자 정보를 받는다
def test_ac_001_signup_returns_tokens_and_user(make_env):
    env = make_env()
    res = env.client.post(
        f"{PREFIX}/auth/signup", json={"email": "me@example.com", "password": PASSWORD, "nickname": "하루"}
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert_tokens(body, "me@example.com", "하루")
    assert body["token_type"] == "bearer"
    # 받은 access 토큰은 바로 보호된 경로에 쓸 수 있다
    assert env.client.get(f"{PREFIX}/rooms", headers=bearer(body["access_token"])).status_code == 200


# AC-001: DB에는 비밀번호 원문이 아니라 argon2 해시가 저장된다
def test_ac_001_password_stored_as_argon2_hash(make_env):
    from argon2 import PasswordHasher
    from sqlalchemy import select

    from app.models import User

    env = make_env()
    body = signup(env.client)
    with env.app.state.session_factory() as db:
        user = db.scalars(select(User).where(User.id == body["user"]["id"])).one()
        stored = user.password_hash
    assert stored != PASSWORD
    assert PASSWORD not in stored
    assert stored.startswith("$argon2")
    assert PasswordHasher().verify(stored, PASSWORD)


# AC-001 (경계값): 비밀번호 정확히 8자는 가입된다
def test_ac_001_password_exactly_8_chars_ok(make_env):
    env = make_env()
    body = signup(env.client, email="eight@example.com", password="abcd1234")
    assert body["user"]["email"] == "eight@example.com"


# AC-001 (실패 경로): 8자 미만 비밀번호는 422 VALIDATION_ERROR이고 사용자가 만들어지지 않는다
def test_ac_001_short_password_rejected(make_env, check_error):
    from app.models import User

    env = make_env()
    res = env.client.post(
        f"{PREFIX}/auth/signup", json={"email": "short@example.com", "password": "abc1234", "nickname": "하루"}
    )
    assert res.status_code == 422
    check_error(res.json(), "VALIDATION_ERROR")
    assert db_count(env.app, User) == 0


# AC-001 (실패 경로): 이메일 형식이 아니면 422이고 사용자가 만들어지지 않는다
def test_ac_001_invalid_email_rejected(make_env, check_error):
    from app.models import User

    env = make_env()
    res = env.client.post(
        f"{PREFIX}/auth/signup", json={"email": "not-an-email", "password": PASSWORD, "nickname": "하루"}
    )
    assert res.status_code == 422
    check_error(res.json(), "VALIDATION_ERROR")
    assert db_count(env.app, User) == 0


# ---------------------------------------------------------------------------
# AC-002
# ---------------------------------------------------------------------------

# AC-002: 같은 이메일로 다시 가입하면 409 EMAIL_TAKEN이고 사용자는 1명뿐이다
def test_ac_002_duplicate_email_rejected(make_env, check_error):
    from app.models import User

    env = make_env()
    signup(env.client, email="dup@example.com")
    res = env.client.post(
        f"{PREFIX}/auth/signup", json={"email": "dup@example.com", "password": "other-pass-99", "nickname": "별"}
    )
    assert res.status_code == 409
    check_error(res.json(), "EMAIL_TAKEN")
    assert db_count(env.app, User) == 1
    # 기존 사용자의 비밀번호는 바뀌지 않는다
    assert login(env.client, "dup@example.com", PASSWORD).status_code == 200
    assert login(env.client, "dup@example.com", "other-pass-99").status_code == 401


# AC-002: 다른 이메일은 가입된다 (중복 판정이 과하지 않다)
def test_ac_002_different_email_ok(make_env):
    env = make_env()
    a = signup(env.client, email="a@example.com")
    b = signup(env.client, email="b@example.com")
    assert a["user"]["id"] != b["user"]["id"]


# ---------------------------------------------------------------------------
# AC-003
# ---------------------------------------------------------------------------

# AC-003: 맞는 비밀번호로 로그인하면 200과 토큰, 사용자 정보를 받는다
def test_ac_003_login_success(make_env):
    env = make_env()
    created = signup(env.client, email="me@example.com", nickname="하루")
    res = login(env.client, "me@example.com", PASSWORD)
    assert res.status_code == 200, res.text
    body = res.json()
    assert_tokens(body, "me@example.com", "하루")
    assert body["user"]["id"] == created["user"]["id"]
    assert env.client.get(f"{PREFIX}/rooms", headers=bearer(body["access_token"])).status_code == 200


# AC-003 (실패 경로): 틀린 비밀번호는 401 INVALID_CREDENTIALS
def test_ac_003_wrong_password(make_env, check_error):
    env = make_env()
    signup(env.client, email="me@example.com")
    res = login(env.client, "me@example.com", "wrong-password")
    assert res.status_code == 401
    check_error(res.json(), "INVALID_CREDENTIALS")
    assert "access_token" not in res.text


# AC-003 (실패 경로): 가입하지 않은 이메일은 401 INVALID_CREDENTIALS
def test_ac_003_unknown_email(make_env, check_error):
    env = make_env()
    signup(env.client, email="me@example.com")
    res = login(env.client, "nobody@example.com", PASSWORD)
    assert res.status_code == 401
    check_error(res.json(), "INVALID_CREDENTIALS")


# ---------------------------------------------------------------------------
# AC-004
# ---------------------------------------------------------------------------

# AC-004: 유효한 access 토큰은 GET /rooms를 통과한다
def test_ac_004_valid_token_passes(make_env):
    env = make_env()
    tokens = signup(env.client)
    res = env.client.get(f"{PREFIX}/rooms", headers=bearer(tokens["access_token"]))
    assert res.status_code == 200, res.text
    assert res.json() == []


# AC-004 (실패 경로): 다른 비밀값으로 서명한 위조 토큰은 401 UNAUTHORIZED
def test_ac_004_forged_token_rejected(make_env, check_error):
    import jwt

    env = make_env()
    tokens = signup(env.client)
    user_id = tokens["user"]["id"]
    now = int(T0.timestamp())
    forged = jwt.encode(
        {"sub": str(user_id), "type": "access", "iat": now, "exp": now + 1800},
        "attacker-secret-0123456789abcdef-xyz",
        algorithm="HS256",
    )
    res = env.client.get(f"{PREFIX}/rooms", headers=bearer(forged))
    assert res.status_code == 401
    check_error(res.json(), "UNAUTHORIZED")


# AC-004 (실패 경로): 서명 부분을 고친 토큰은 401 UNAUTHORIZED
def test_ac_004_tampered_token_rejected(make_env, check_error):
    env = make_env()
    token = signup(env.client)["access_token"]
    head, payload, sig = token.split(".")
    tampered = ".".join([head, payload, ("A" if sig[0] != "A" else "B") + sig[1:]])
    res = env.client.get(f"{PREFIX}/rooms", headers=bearer(tampered))
    assert res.status_code == 401
    check_error(res.json(), "UNAUTHORIZED")


# AC-004 (실패 경로): JWT가 아닌 값과 refresh 토큰은 access 토큰으로 통과하지 못한다
def test_ac_004_non_jwt_and_refresh_token_rejected(make_env, check_error):
    env = make_env()
    tokens = signup(env.client)
    for value in ("test-token", tokens["refresh_token"]):
        res = env.client.get(f"{PREFIX}/rooms", headers=bearer(value))
        assert res.status_code == 401, value
        check_error(res.json(), "UNAUTHORIZED")


# AC-004 (실패 경로): 헤더가 없으면 401 UNAUTHORIZED
def test_ac_004_missing_header(make_env, check_error):
    env = make_env()
    signup(env.client)
    res = env.client.get(f"{PREFIX}/rooms")
    assert res.status_code == 401
    check_error(res.json(), "UNAUTHORIZED")


# AC-004 (경계값): 발급 29분 뒤에는 통과하고, 31분 뒤(30분 만료)에는 401 TOKEN_EXPIRED
def test_ac_004_expired_token(make_env, check_error):
    env = make_env()
    token = signup(env.client)["access_token"]

    env.clock.advance(minutes=29)
    assert env.client.get(f"{PREFIX}/rooms", headers=bearer(token)).status_code == 200

    env.clock.advance(minutes=2)  # 발급 후 31분
    res = env.client.get(f"{PREFIX}/rooms", headers=bearer(token))
    assert res.status_code == 401
    check_error(res.json(), "TOKEN_EXPIRED")


# ---------------------------------------------------------------------------
# AC-005
# ---------------------------------------------------------------------------

# AC-005: refresh 토큰으로 새 토큰 쌍을 받고, 같은 토큰을 다시 쓰면 401 INVALID_REFRESH_TOKEN
def test_ac_005_refresh_rotates_and_old_token_rejected(make_env, check_error):
    env = make_env()
    signup(env.client, email="me@example.com", nickname="하루")
    old = login(env.client).json()

    first = refresh(env.client, old["refresh_token"])
    assert first.status_code == 200, first.text
    new = first.json()
    assert_tokens(new, "me@example.com", "하루")
    assert new["refresh_token"] != old["refresh_token"]
    assert env.client.get(f"{PREFIX}/rooms", headers=bearer(new["access_token"])).status_code == 200

    second = refresh(env.client, old["refresh_token"])
    assert second.status_code == 401
    check_error(second.json(), "INVALID_REFRESH_TOKEN")

    # 새로 받은 refresh 토큰은 한 번 쓸 수 있다
    assert refresh(env.client, new["refresh_token"]).status_code == 200


# AC-005 (실패 경로): 발급한 적 없는 refresh 토큰은 401 INVALID_REFRESH_TOKEN
def test_ac_005_unknown_refresh_token(make_env, check_error):
    env = make_env()
    signup(env.client)
    res = refresh(env.client, "never-issued-refresh-token")
    assert res.status_code == 401
    check_error(res.json(), "INVALID_REFRESH_TOKEN")


# AC-005 (경계값): 14일이 조금 안 지난 refresh 토큰은 쓸 수 있다
def test_ac_005_refresh_before_14_days_ok(make_env):
    env = make_env()
    tokens = signup(env.client)
    env.clock.advance(days=13, hours=23)
    res = refresh(env.client, tokens["refresh_token"])
    assert res.status_code == 200, res.text


# AC-005 (실패 경로): 14일이 지난 refresh 토큰은 401 INVALID_REFRESH_TOKEN
def test_ac_005_refresh_after_14_days_rejected(make_env, check_error):
    env = make_env()
    tokens = signup(env.client)
    env.clock.advance(days=14, minutes=1)
    res = refresh(env.client, tokens["refresh_token"])
    assert res.status_code == 401
    check_error(res.json(), "INVALID_REFRESH_TOKEN")


# AC-005: DB에는 refresh 토큰 원문을 저장하지 않는다 (해시만)
def test_ac_005_refresh_token_not_stored_raw(make_env):
    from sqlalchemy import select

    from app.models import RefreshToken

    env = make_env()
    tokens = signup(env.client)
    with env.app.state.session_factory() as db:
        hashes = list(db.scalars(select(RefreshToken.token_hash)))
    assert hashes, "refresh 토큰 행이 없음"
    assert tokens["refresh_token"] not in hashes
    assert all(tokens["refresh_token"] not in h for h in hashes)


# ---------------------------------------------------------------------------
# AC-006
# ---------------------------------------------------------------------------

# AC-006: 로그아웃은 204이고 이후 그 refresh 토큰은 401 INVALID_REFRESH_TOKEN
def test_ac_006_logout_revokes_refresh(make_env, check_error):
    env = make_env()
    tokens = signup(env.client)
    res = env.client.post(
        f"{PREFIX}/auth/logout", json={"refresh_token": tokens["refresh_token"]},
        headers=bearer(tokens["access_token"]),
    )
    assert res.status_code == 204, res.text
    assert res.content == b""

    after = refresh(env.client, tokens["refresh_token"])
    assert after.status_code == 401
    check_error(after.json(), "INVALID_REFRESH_TOKEN")

    # 이미 무효인 토큰으로 다시 로그아웃해도 204
    again = env.client.post(
        f"{PREFIX}/auth/logout", json={"refresh_token": tokens["refresh_token"]},
        headers=bearer(tokens["access_token"]),
    )
    assert again.status_code == 204


# AC-006: 로그아웃한 토큰만 폐기되고 같은 사용자의 다른 로그인 세션은 유지된다
def test_ac_006_logout_only_that_session(make_env):
    env = make_env()
    signup(env.client)
    s1 = login(env.client).json()
    s2 = login(env.client).json()
    res = env.client.post(
        f"{PREFIX}/auth/logout", json={"refresh_token": s1["refresh_token"]}, headers=bearer(s1["access_token"])
    )
    assert res.status_code == 204
    assert refresh(env.client, s1["refresh_token"]).status_code == 401
    assert refresh(env.client, s2["refresh_token"]).status_code == 200


# AC-006 (실패 경로): 남의 refresh 토큰을 보내도 그 토큰은 폐기되지 않는다
def test_ac_006_logout_cannot_revoke_others_token(make_env):
    env = make_env()
    a = signup(env.client, email="a@example.com")
    b = signup(env.client, email="b@example.com")
    res = env.client.post(
        f"{PREFIX}/auth/logout", json={"refresh_token": b["refresh_token"]}, headers=bearer(a["access_token"])
    )
    assert res.status_code == 204
    assert refresh(env.client, b["refresh_token"]).status_code == 200


# AC-006 (실패 경로): 로그아웃은 access 토큰이 필요하다
def test_ac_006_logout_requires_access_token(make_env, check_error):
    env = make_env()
    tokens = signup(env.client)
    res = env.client.post(f"{PREFIX}/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert res.status_code == 401
    check_error(res.json(), "UNAUTHORIZED")
    # 거부된 요청은 토큰을 폐기하지 않는다
    assert refresh(env.client, tokens["refresh_token"]).status_code == 200


# ---------------------------------------------------------------------------
# AC-007
# ---------------------------------------------------------------------------

# AC-007: 탈퇴하면 204이고 그 사용자의 users·surveys·rooms·personas·chat_messages·refresh_tokens 행이 없다
def test_ac_007_delete_me_removes_all_rows(make_env):
    from app.models import ChatMessage, Persona, RefreshToken, Room, Survey, User

    env = make_env()
    me = signup(env.client, email="me@example.com")
    other = signup(env.client, email="other@example.com")
    me_h, other_h = bearer(me["access_token"]), bearer(other["access_token"])
    my_room = submit_survey(env.client, me_h, make_answers(env.client, "A"))
    other_room = submit_survey(env.client, other_h, make_answers(env.client, "B"))
    chat = env.client.post(f"{PREFIX}/rooms/{my_room}/chat", json={"message": "안녕", "mood": "평온"}, headers=me_h)
    assert chat.status_code == 200, chat.text
    login(env.client, "me@example.com")  # refresh 토큰 행을 하나 더 만든다

    my_id, other_id = me["user"]["id"], other["user"]["id"]
    # 지우기 전에는 데이터가 있다 (테스트 자체 점검)
    assert db_count(env.app, ChatMessage, room_id=my_room) >= 2
    assert db_count(env.app, RefreshToken, user_id=my_id) >= 2

    res = env.client.delete(f"{PREFIX}/users/me", headers=me_h)
    assert res.status_code == 204, res.text

    assert db_count(env.app, User, id=my_id) == 0
    assert db_count(env.app, Survey, user_id=my_id) == 0
    assert db_count(env.app, Room, user_id=my_id) == 0
    assert db_count(env.app, Persona, room_id=my_room) == 0
    assert db_count(env.app, ChatMessage, room_id=my_room) == 0
    assert db_count(env.app, RefreshToken, user_id=my_id) == 0

    # 다른 사용자의 데이터는 그대로다
    assert db_count(env.app, User, id=other_id) == 1
    assert db_count(env.app, Survey, user_id=other_id) == 1
    assert db_count(env.app, Room, user_id=other_id) == 1
    assert db_count(env.app, Persona, room_id=other_room) == 1
    assert env.client.get(f"{PREFIX}/rooms/{other_room}", headers=other_h).status_code == 200


# AC-007 (실패 경로): 탈퇴 후 이전 access 토큰은 401, refresh 토큰과 로그인도 거부된다
def test_ac_007_old_tokens_rejected_after_delete(make_env, check_error):
    env = make_env()
    me = signup(env.client, email="me@example.com")
    h = bearer(me["access_token"])
    assert env.client.delete(f"{PREFIX}/users/me", headers=h).status_code == 204

    res = env.client.get(f"{PREFIX}/rooms", headers=h)
    assert res.status_code == 401
    check_error(res.json(), "UNAUTHORIZED")

    again = env.client.delete(f"{PREFIX}/users/me", headers=h)
    assert again.status_code == 401

    r = refresh(env.client, me["refresh_token"])
    assert r.status_code == 401
    check_error(r.json(), "INVALID_REFRESH_TOKEN")

    lg = login(env.client, "me@example.com")
    assert lg.status_code == 401
    check_error(lg.json(), "INVALID_CREDENTIALS")


# AC-007: 탈퇴한 이메일로 다시 가입할 수 있다 (사용자 행이 실제로 지워짐)
def test_ac_007_can_signup_again_after_delete(make_env):
    env = make_env()
    me = signup(env.client, email="me@example.com")
    assert env.client.delete(f"{PREFIX}/users/me", headers=bearer(me["access_token"])).status_code == 204
    again = signup(env.client, email="me@example.com")
    assert again["user"]["email"] == "me@example.com"
