"""앱 팩토리."""
from fastapi import FastAPI

from app.config import Settings, get_settings
from app.db import make_engine, make_session_factory
from app.routers import health

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="TimeRoom API", version="0.1.0")
    app.state.settings = settings
    app.state.engine = make_engine(settings.DATABASE_URL)
    app.state.session_factory = make_session_factory(app.state.engine)

    app.include_router(health.router)
    return app


app = create_app()
