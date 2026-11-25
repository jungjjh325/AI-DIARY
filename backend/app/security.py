"""비밀번호 해시(argon2), JWT 액세스 토큰, refresh 토큰, 현재 사용자 의존성."""
import hashlib
import secrets
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.errors import AppError
from app.models import User

_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _secret() -> str:
    secret = get_settings().jwt_secret
    if len(secret) < 32:
        raise AppError(503, "server_not_configured", "서버 설정(JWT_SECRET)이 비어 있거나 너무 짧습니다. 관리자에게 알려 주세요.")
    return secret


def create_access_token(user_id: int) -> str:
    now = utcnow()
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=get_settings().access_token_minutes)}
    return jwt.encode(payload, _secret(), algorithm="HS256")


def new_refresh_token() -> tuple[str, str]:
    """(원문 토큰, DB에 저장할 해시)"""
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def get_current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if cred is None or cred.scheme.lower() != "bearer":
        raise AppError(401, "unauthorized", "로그인이 필요합니다.")
    try:
        payload = jwt.decode(cred.credentials, _secret(), algorithms=["HS256"])
        user_id = int(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise AppError(401, "token_expired", "로그인이 만료됐어요. 다시 로그인해 주세요.")
    except (jwt.PyJWTError, KeyError, ValueError):
        raise AppError(401, "unauthorized", "로그인 정보가 올바르지 않습니다.")
    user = db.get(User, user_id)
    if user is None:
        raise AppError(401, "unauthorized", "로그인 정보가 올바르지 않습니다.")
    return user
