"""AI 일기장 웹 백엔드 (FastAPI) — 카카오 로그인.

실행 (저장소 루트에서):
    pip install -r backend/requirements.txt
    uvicorn backend.main:app --reload
API 문서: http://localhost:8000/docs

엔드포인트
- GET  /auth/kakao/login     카카오 로그인 화면으로 보낸다 (프론트의 "카카오로 로그인" 버튼이 이 주소로 이동)
- GET  /auth/kakao/callback  카카오가 인가 코드를 돌려주는 곳 (Redirect URI로 등록)
- GET  /auth/me              로그인한 사용자 정보 (로그인 안 했으면 401)
- POST /auth/logout          우리 서비스에서 로그아웃 (세션 쿠키 삭제)
- GET  /health               서버 상태 확인
"""
import secrets
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from backend import db
from backend.config import Settings, load_settings
from backend.kakao import KakaoAuthError, KakaoClient, build_authorize_url

SESSION_MAX_AGE = 14 * 24 * 60 * 60  # 로그인 유지 기간: 14일


def public_user(user: dict) -> dict:
    """프론트엔드에 내려줄 사용자 정보 (카카오 회원번호는 내보내지 않는다)."""
    return {"id": user["id"], "nickname": user["nickname"], "profile_image": user["profile_image"]}


def create_app(settings: Settings, kakao: KakaoClient | None = None,
               conn: sqlite3.Connection | None = None) -> FastAPI:
    app = FastAPI(title="AI 일기장 백엔드")
    kakao = kakao or KakaoClient(settings.kakao_rest_api_key, settings.kakao_client_secret,
                                 settings.kakao_redirect_uri)
    conn = conn or db.connect(settings.db_path)

    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie="diary_session",
        max_age=SESSION_MAX_AGE,
        same_site=settings.cookie_same_site,
        https_only=settings.cookie_secure,
    )
    # 프론트엔드가 다른 주소(포트)에서 fetch(..., {credentials: "include"})로 부를 수 있게 허용
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def to_frontend(**params: str) -> RedirectResponse:
        return RedirectResponse(f"{settings.frontend_url}/?{urlencode(params)}", status_code=302)

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/auth/kakao/login")
    def kakao_login(request: Request):
        state = secrets.token_urlsafe(24)
        request.session["oauth_state"] = state
        return RedirectResponse(
            build_authorize_url(settings.kakao_rest_api_key, settings.kakao_redirect_uri, state),
            status_code=302,
        )

    @app.get("/auth/kakao/callback")
    def kakao_callback(request: Request, code: str | None = None, state: str | None = None,
                       error: str | None = None):
        expected = request.session.pop("oauth_state", None)
        if error:  # 예: 사용자가 동의 화면에서 취소하면 access_denied
            return to_frontend(login_error=error)
        if not code or not state or not expected or not secrets.compare_digest(state, expected):
            return to_frontend(login_error="invalid_state")
        try:
            kakao_user = kakao.login(code)
        except KakaoAuthError:
            return to_frontend(login_error="kakao_failed")
        user = db.upsert_kakao_user(conn, kakao_user.kakao_id, kakao_user.nickname,
                                    kakao_user.profile_image)
        request.session.clear()  # 로그인 시점에 세션을 새로 만든다
        request.session["user_id"] = user["id"]
        return to_frontend(login="success")

    @app.get("/auth/me")
    def me(request: Request):
        user_id = request.session.get("user_id")
        user = db.get_user(conn, user_id) if user_id else None
        if not user:
            raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
        return public_user(user)

    @app.post("/auth/logout")
    def logout(request: Request):
        request.session.clear()
        return {"ok": True}

    return app


def _make_default_app() -> FastAPI:
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    return create_app(load_settings())


# uvicorn backend.main:app 으로 실행할 때만 만든다 (테스트에서는 create_app을 직접 쓴다)
def __getattr__(name: str):
    if name == "app":
        global app
        app = _make_default_app()
        return app
    raise AttributeError(name)
