"""타임룸(TimeRoom) 백엔드 진입점. 실행: uvicorn app.main:app --reload"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.errors import install_error_handlers
from app.routers import auth, couple, diaries, media, rooms, survey

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("timeroom")


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    scheduler = None
    if s.scheduler_enabled:
        from apscheduler.schedulers.background import BackgroundScheduler

        from app.services.cleanup import run_cleanup_job

        scheduler = BackgroundScheduler(timezone="UTC")
        scheduler.add_job(run_cleanup_job, "interval", minutes=s.cleanup_interval_minutes,
                          id="purge_expired_shares", coalesce=True, max_instances=1)
        scheduler.start()
        log.info("공유본 정리 잡 시작 (%d분마다)", s.cleanup_interval_minutes)
    if len(s.jwt_secret) < 32:
        log.warning("JWT_SECRET이 비어 있거나 32자 미만입니다. 로그인 기능이 동작하지 않습니다.")
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title="TimeRoom API",
    version="0.1.0",
    description="타임룸 — 일기로 만든 '그 시절의 나'와 대화하는 AI 일기 앱의 백엔드",
    lifespan=lifespan,
)
install_error_handlers(app)

_settings = get_settings()
if _settings.cors_origins:
    app.add_middleware(CORSMiddleware, allow_origins=_settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    """요청 크기 제한 (Content-Length 기준). 업로드는 media_service에서 한 번 더 막는다."""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > get_settings().max_request_bytes:
        return JSONResponse(status_code=413, content={"error": {"code": "payload_too_large", "message": "요청이 너무 큽니다."}})
    return await call_next(request)


@app.get("/health", tags=["상태"])
def health():
    return {"status": "ok"}


API = "/api/v1"
for r in (auth.router, diaries.meta_router, diaries.router, media.router, rooms.router, survey.router, couple.router):
    app.include_router(r, prefix=API)
