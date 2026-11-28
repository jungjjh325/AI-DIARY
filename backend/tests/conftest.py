"""백엔드 테스트 공용 fixture.

2단계(F-002)에서 바뀐 점: 실제 인증(JWT)이 들어와서 아무 Bearer 값은 더 이상 통과하지 않는다.
- make_settings는 테스트용 JWT_SECRET을 넣는다.
- make_app은 가짜 LLM(FakeLLM)과 고정 시계를 주입한다 (실제 OpenAI 호출·현재 시각 의존 없음).
- make_client는 DB 스키마를 만들고 고정 테스트 사용자(id=1)를 넣는다.
- auth_headers는 같은 JWT_SECRET·고정 시각으로 그 사용자의 실제 access 토큰을 발급한다.

앱 생성(create_app)은 fixture 안에서 바로 호출하지 않고, 테스트 함수 안에서 호출하는
팩토리(make_app / make_client)로 제공한다. 그래야 구현이 없을 때 생기는 예외가
수집·setup 오류(error)가 아니라 테스트 실패(failed)로 잡힌다.
"""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]

# 테스트 결과에 영향을 주는 환경변수 (실행 환경 값이 새어 들어오지 않게 지운다)
SETTINGS_ENV_VARS = [
    "DATABASE_URL",
    "ROOM_SIZE",
    "MIN_CHARS_PER_DIARY",
    "MIN_TOTAL_CHARS",
    "AUTO_BUILD",
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
    "JWT_SECRET",
    "CORS_ORIGINS",
    # 2단계 설정
    "LLM_PROVIDER",
    "ACCESS_TOKEN_MINUTES",
    "REFRESH_TOKEN_DAYS",
]

# 2단계: 형식만 맞는 값. 이제는 실제 토큰이 아니므로 401이어야 한다 (거부 테스트에서 사용)
VALID_TOKEN = "test-token"

# 2단계: 테스트 전용 JWT 비밀값과 고정 시각, make_client가 넣는 고정 사용자
TEST_JWT_SECRET = "test-jwt-secret-for-pytest-only-0123456789"
FIXED_NOW = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
TEST_USER_ID = 1
TEST_EMAIL = "a@example.com"
TEST_PASSWORD = "password123"

HANGUL_RE = re.compile(r"[가-힣]")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path):
    """설정 관련 환경변수를 지우고, 작업 디렉터리를 tmp로 옮겨 .env 파일 영향을 막는다."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def db_url(tmp_path, request):
    """TEST_DATABASE_URL이 있으면 그 DB, 없으면 tmp_path의 SQLite 파일."""
    import os

    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    return f"sqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def make_settings(db_url):
    """Settings 팩토리. .env 파일은 읽지 않는다. 호출은 테스트 함수 안에서 한다."""

    def _make(**overrides):
        from app.config import Settings

        # 2단계: 실제 JWT 발급·검증에 필요한 비밀값 (테스트 전용 값)
        values = {"DATABASE_URL": db_url, "CORS_ORIGINS": [], "JWT_SECRET": TEST_JWT_SECRET, "LLM_PROVIDER": "fake"}
        values.update(overrides)
        return Settings(_env_file=None, **values)

    return _make


@pytest.fixture
def make_app(make_settings):
    """create_app 팩토리. settings를 주지 않으면 테스트 DB 설정으로 만든다.

    2단계: 가짜 LLM(기본 응답)과 고정 시계(FIXED_NOW)를 주입한다.
    """

    def _make(settings=None, **overrides):
        from app.adapters.llm.fake import FakeLLM
        from app.main import create_app

        if settings is None:
            settings = make_settings(**overrides)
        return create_app(settings, llm=FakeLLM(), clock=lambda: FIXED_NOW)

    return _make


@pytest.fixture
def make_client(make_app):
    """TestClient 팩토리. 만든 클라이언트는 테스트가 끝나면 닫는다."""
    from fastapi.testclient import TestClient

    opened = []

    def _make(settings=None, **overrides):
        app = make_app(settings, **overrides)
        _prepare_db(app)
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        return client

    yield _make

    for client in opened:
        try:
            client.__exit__(None, None, None)
        except Exception:  # 정리 단계 예외는 결과(error)로 번지지 않게 무시
            pass


def _prepare_db(app):
    """2단계: 스키마를 만들고 고정 테스트 사용자(id=1)를 넣는다.

    DB에 연결할 수 없는 앱(/health 503 테스트)은 그대로 둔다.
    """
    from sqlalchemy.exc import OperationalError

    from app.models import Base, User
    from app.services.auth import hash_password

    try:
        Base.metadata.drop_all(app.state.engine)
        Base.metadata.create_all(app.state.engine)
    except OperationalError:
        return
    with app.state.session_factory() as db:
        db.add(User(id=TEST_USER_ID, email=TEST_EMAIL, password_hash=hash_password(TEST_PASSWORD), nickname="하루",
                    created_at=FIXED_NOW.replace(tzinfo=None)))
        db.commit()


@pytest.fixture
def auth_headers(make_settings):
    """고정 테스트 사용자(id=1)의 실제 access 토큰 헤더.

    1단계에서는 형식만 맞는 값이었으나 2단계부터 JWT를 검증하므로 실제 토큰을 발급한다.
    make_client가 같은 사용자·같은 JWT_SECRET·같은 고정 시각을 쓰므로 그 클라이언트에서 유효하다.
    """
    try:
        from app.services.auth import create_access_token

        token = create_access_token(TEST_USER_ID, make_settings(), FIXED_NOW)
    except Exception:  # 구현 전(stub)에는 setup 오류 대신 테스트 실패(401)로 드러나게 한다
        token = "token-unavailable"
    return {"Authorization": f"Bearer {token}"}


def survey_answers(client):
    """/meta의 모든 문항에 답한 올바른 설문 답 (2단계: 설문 답을 검증하므로 필요)."""
    questions = client.get("/api/v1/meta").json()["survey_questions"]
    return {q["id"]: (q["choices"][0] if q["kind"] == "choice" else "산책하고 빵 사 먹는 게 낙이야") for q in questions}


@pytest.fixture
def valid_survey_answers():
    """survey_answers 함수를 테스트에 넘긴다 (conftest는 import 대상이 아니므로 fixture로 제공)."""
    return survey_answers


@pytest.fixture
def make_survey_room():
    """설문을 내서 고정 사용자의 설문 방을 만들고 room_id를 돌려준다 (2단계: 방 경로에 실제 데이터가 필요)."""

    def _make(client, headers):
        res = client.put("/api/v1/survey", json={"answers": survey_answers(client)}, headers=headers)
        assert res.status_code == 200, res.text
        return res.json()["room_id"]

    return _make


@pytest.fixture
def login_tokens():
    """고정 사용자로 로그인해 실제 토큰 쌍을 받는다 (2단계: refresh·logout에 실제 refresh 토큰이 필요)."""

    def _login(client):
        res = client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": TEST_PASSWORD})
        assert res.status_code == 200, res.text
        return res.json()

    return _login


def assert_error_body(body, code):
    """공통 에러 형식 {"error": {"code", "message"}} 확인. message는 비어 있지 않은 한국어."""
    assert isinstance(body, dict), body
    assert set(body.keys()) == {"error"}, body
    err = body["error"]
    assert isinstance(err, dict), body
    assert err.get("code") == code, body
    message = err.get("message")
    assert isinstance(message, str) and message.strip(), body
    assert HANGUL_RE.search(message), f"한국어 메시지가 아님: {message!r}"


@pytest.fixture
def check_error():
    """테스트에서 공통 에러 형식 검사기를 쓰기 위한 fixture."""
    return assert_error_body


# ---------------------------------------------------------------------------
# 테스트 인프라 자체 점검 (pytest.ini의 python_files에 conftest.py를 넣어 수집된다)
# ---------------------------------------------------------------------------

# AC-001: 테스트용 설정(테스트 DB URL)으로 만든 앱은 그 설정과 엔진을 app.state에 가진다
def test_ac_001_app_uses_test_database(make_settings, make_app, db_url):
    settings = make_settings()
    assert settings.DATABASE_URL == db_url
    app = make_app(settings)
    assert app.state.settings is settings
    assert app.state.engine is not None
    assert app.state.engine.url.render_as_string(hide_password=False) == db_url
