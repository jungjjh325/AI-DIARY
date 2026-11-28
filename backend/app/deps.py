"""공용 의존성: DB 세션, 현재 시각, LLM, 로그인 사용자."""
from datetime import datetime

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models import User
from app.services.auth import decode_access_payload, from_db_time

# OpenAPI(/docs)에 Bearer 인증 방식을 노출한다. 오류 형식은 직접 만든다(auto_error=False).
bearer_scheme = HTTPBearer(auto_error=False, description="로그인 후 받은 access_token")

__all__ = ["bearer_scheme", "get_current_user", "get_db", "get_llm", "get_now", "get_settings_dep"]


def get_now(request: Request) -> datetime:
    """현재 시각(UTC). 테스트는 create_app(clock=...)으로 고정한다."""
    return request.app.state.clock()


def get_llm(request: Request):
    return request.app.state.llm


def get_settings_dep(request: Request):
    return request.app.state.settings


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """유효한 access 토큰의 사용자. 없거나 무효하면 401."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials.strip():
        raise AppError(401, "UNAUTHORIZED", "로그인이 필요합니다.")
    user_id, issued_at = decode_access_payload(
        credentials.credentials.strip(), request.app.state.settings, get_now(request)
    )
    user = db.get(User, user_id)
    # 탈퇴한 사용자의 토큰, 또는 탈퇴 후 같은 id로 새로 가입한 사람(가입 전에 발급된 토큰)은 거부
    if user is None or issued_at < int(from_db_time(user.created_at).timestamp()):
        raise AppError(401, "UNAUTHORIZED", "로그인이 필요합니다.")
    return user
