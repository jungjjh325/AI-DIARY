"""백엔드 1단계 테스트 공용 fixture.

앱 생성(create_app)은 fixture 안에서 바로 호출하지 않고, 테스트 함수 안에서 호출하는
팩토리(make_app / make_client)로 제공한다. 그래야 구현이 없을 때 생기는 예외가
수집·setup 오류(error)가 아니라 테스트 실패(failed)로 잡힌다.
"""

import re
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
]

VALID_TOKEN = "test-token"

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

        values = {"DATABASE_URL": db_url, "CORS_ORIGINS": []}
        values.update(overrides)
        return Settings(_env_file=None, **values)

    return _make


@pytest.fixture
def make_app(make_settings):
    """create_app 팩토리. settings를 주지 않으면 테스트 DB 설정으로 만든다."""

    def _make(settings=None, **overrides):
        from app.main import create_app

        if settings is None:
            settings = make_settings(**overrides)
        return create_app(settings)

    return _make


@pytest.fixture
def make_client(make_app):
    """TestClient 팩토리. 만든 클라이언트는 테스트가 끝나면 닫는다."""
    from fastapi.testclient import TestClient

    opened = []

    def _make(settings=None, **overrides):
        app = make_app(settings, **overrides)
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


@pytest.fixture
def auth_headers():
    """형식이 올바른 Bearer 헤더 (목 단계는 토큰 내용을 검증하지 않는다)."""
    return {"Authorization": f"Bearer {VALID_TOKEN}"}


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
