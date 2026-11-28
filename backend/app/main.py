"""앱 팩토리."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.db import make_engine, make_session_factory
from app.errors import register_error_handlers
from app.routers import account, couple, diaries, health, meta, rooms

API_PREFIX = "/api/v1"

DESCRIPTION = """
타임룸(TimeRoom) 백엔드 API.

1단계: `/health`를 뺀 모든 경로는 **목(mock)** 이다. 응답 헤더 `X-Mock: true`로 구분한다.
응답 모양(스키마)은 실제 구현에서도 그대로 유지한다.

에러는 항상 `{"error": {"code": "...", "message": "한국어 안내"}}` 형식이다.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="TimeRoom API", version="0.1.0", description=DESCRIPTION)
    app.state.settings = settings
    app.state.engine = make_engine(settings.DATABASE_URL)
    app.state.session_factory = make_session_factory(app.state.engine)

    if settings.CORS_ORIGINS:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ORIGINS,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Mock"],
        )

    register_error_handlers(app)

    app.include_router(health.router)
    for router in (account.public, account.protected, meta.router, diaries.router, rooms.router, couple.router):
        app.include_router(router, prefix=API_PREFIX)
    return app


app = create_app()
