"""앱 팩토리."""
from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.llm import LLMClient, make_llm
from app.config import Settings, get_settings
from app.db import make_engine, make_session_factory
from app.errors import register_error_handlers
from app.routers import account, couple, diaries, health, meta, rooms

API_PREFIX = "/api/v1"

DESCRIPTION = """
타임룸(TimeRoom) 백엔드 API.

2단계: 인증·사용자·설문·방·대화·meta는 실제 구현이다. 일기·미디어·커플·공유는 아직 **목(mock)** 이며
응답 헤더 `X-Mock: true`로 구분한다(로그인은 실제 토큰이 필요). 응답 모양(스키마)은 실제 구현에서도 그대로 유지한다.

에러는 항상 `{"error": {"code": "...", "message": "한국어 안내"}}` 형식이다.
"""


def _utcnow() -> datetime:
    return datetime.now(UTC)


def create_app(
    settings: Settings | None = None,
    *,
    llm: LLMClient | None = None,
    clock: Callable[[], datetime] | None = None,
) -> FastAPI:
    """llm·clock은 테스트에서 가짜 LLM과 고정 시각을 넣을 때 쓴다."""
    settings = settings or get_settings()
    app = FastAPI(title="TimeRoom API", version="0.1.0", description=DESCRIPTION)
    app.state.settings = settings
    app.state.engine = make_engine(settings.DATABASE_URL)
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.llm = llm or make_llm(settings)
    app.state.clock = clock or _utcnow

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
