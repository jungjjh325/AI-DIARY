"""카카오 로그인 백엔드 테스트. 실제 카카오 서버를 부르지 않는다 (httpx.MockTransport 사용)."""
from urllib.parse import parse_qs, urlparse

import pytest

pytest.importorskip("fastapi", reason="웹 백엔드 의존성이 없습니다: pip install -r backend/requirements.txt")
import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend import config, db  # noqa: E402
from backend.config import Settings  # noqa: E402
from backend.kakao import KakaoAuthError, KakaoClient, build_authorize_url  # noqa: E402
from backend.main import create_app  # noqa: E402

SETTINGS = Settings(
    kakao_rest_api_key="test-rest-key",
    kakao_client_secret="test-secret",
    kakao_redirect_uri="http://testserver/auth/kakao/callback",
    session_secret="test-session-secret",
    frontend_url="http://front.test",
    db_path=":memory:",
    cookie_secure=False,
    cookie_same_site="lax",
)

USER_ME = {
    "id": 4242,
    "kakao_account": {"profile": {"nickname": "종훈", "profile_image_url": "https://img.test/a.jpg"}},
}


def kakao_transport(calls, token_status=200, me_body=USER_ME):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/oauth/token":
            if token_status != 200:
                return httpx.Response(token_status, json={"error": "invalid_grant", "error_code": "KOE320"})
            return httpx.Response(200, json={"access_token": "kakao-access", "token_type": "bearer"})
        if request.url.path == "/v2/user/me":
            assert request.headers["Authorization"] == "Bearer kakao-access"
            return httpx.Response(200, json=me_body)
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def make_client(calls, **kw):
    kakao = KakaoClient(SETTINGS.kakao_rest_api_key, SETTINGS.kakao_client_secret,
                        SETTINGS.kakao_redirect_uri, http=httpx.Client(transport=kakao_transport(calls, **kw)))
    conn = db.connect(":memory:")
    app = create_app(SETTINGS, kakao=kakao, conn=conn)
    return TestClient(app, follow_redirects=False), conn


def start_login(client) -> str:
    res = client.get("/auth/kakao/login")
    assert res.status_code == 302
    return parse_qs(urlparse(res.headers["location"]).query)["state"][0]


def test_authorize_url_has_required_params():
    url = build_authorize_url("key", "http://x/cb", "abc")
    parsed = urlparse(url)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == "https://kauth.kakao.com/oauth/authorize"
    q = parse_qs(parsed.query)
    assert q == {"client_id": ["key"], "redirect_uri": ["http://x/cb"], "response_type": ["code"], "state": ["abc"]}


def test_full_login_flow_creates_user_and_session():
    calls = []
    client, conn = make_client(calls)
    assert client.get("/auth/me").status_code == 401

    state = start_login(client)
    res = client.get("/auth/kakao/callback", params={"code": "the-code", "state": state})
    assert res.status_code == 302
    assert res.headers["location"] == "http://front.test/?login=success"

    # 토큰 요청에 client_secret과 등록한 redirect_uri가 들어갔는지
    token_req = calls[0]
    form = parse_qs(token_req.content.decode())
    assert form["grant_type"] == ["authorization_code"]
    assert form["code"] == ["the-code"]
    assert form["client_secret"] == ["test-secret"]
    assert form["redirect_uri"] == [SETTINGS.kakao_redirect_uri]

    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json() == {"id": 1, "nickname": "종훈", "profile_image": "https://img.test/a.jpg"}
    assert "kakao_id" not in me.json()
    assert db.get_user_by_kakao_id(conn, 4242)["nickname"] == "종훈"

    assert client.post("/auth/logout").status_code == 200
    assert client.get("/auth/me").status_code == 401


def test_second_login_reuses_same_user():
    calls = []
    client, conn = make_client(calls)
    for _ in range(2):
        state = start_login(client)
        client.get("/auth/kakao/callback", params={"code": "c", "state": state})
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1


def test_wrong_state_is_rejected_without_calling_kakao():
    calls = []
    client, _ = make_client(calls)
    start_login(client)
    res = client.get("/auth/kakao/callback", params={"code": "c", "state": "forged"})
    assert res.headers["location"] == "http://front.test/?login_error=invalid_state"
    assert calls == []
    assert client.get("/auth/me").status_code == 401


def test_callback_without_login_start_is_rejected():
    client, _ = make_client([])
    res = client.get("/auth/kakao/callback", params={"code": "c", "state": "x"})
    assert res.headers["location"] == "http://front.test/?login_error=invalid_state"


def test_user_cancelled_consent():
    client, _ = make_client([])
    start_login(client)
    res = client.get("/auth/kakao/callback", params={"error": "access_denied", "state": "x"})
    assert res.headers["location"] == "http://front.test/?login_error=access_denied"


def test_kakao_token_failure_redirects_with_error():
    client, _ = make_client([], token_status=400)
    state = start_login(client)
    res = client.get("/auth/kakao/callback", params={"code": "bad", "state": state})
    assert res.headers["location"] == "http://front.test/?login_error=kakao_failed"
    assert client.get("/auth/me").status_code == 401


def test_user_without_profile_consent():
    calls = []
    kakao = KakaoClient("k", "s", "r", http=httpx.Client(
        transport=kakao_transport(calls, me_body={"id": 7, "kakao_account": {}})))
    user = kakao.login("code")
    assert (user.kakao_id, user.nickname, user.profile_image) == (7, None, None)


def test_token_error_raises():
    kakao = KakaoClient("k", "s", "r", http=httpx.Client(transport=kakao_transport([], token_status=401)))
    with pytest.raises(KakaoAuthError, match="KOE320"):
        kakao.exchange_code("x")


def test_missing_env_is_reported_in_korean(monkeypatch):
    for name in config.REQUIRED:
        monkeypatch.delenv(name, raising=False)
    problems = config.config_problems()
    assert len(problems) == len(config.REQUIRED)
    with pytest.raises(config.BackendConfigError, match="KAKAO_REST_API_KEY"):
        config.load_settings()
