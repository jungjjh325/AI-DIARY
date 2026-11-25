from datetime import timedelta

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.errors import AppError
from app.models import RefreshToken, User
from app.schemas.api import LoginIn, PrefsIn, RefreshIn, SignupIn, TokenOut, UserOut
from app.security import create_access_token, get_current_user, hash_password, hash_token, new_refresh_token, verify_password
from app.services import account_service
from app.storage import Storage, get_storage

router = APIRouter(tags=["인증"])

# 존재하지 않는 이메일도 같은 시간이 걸리게 하는 더미 해시
_DUMMY_HASH = hash_password("timeroom-dummy-password")


def _issue(db: Session, user_id: int) -> TokenOut:
    s = get_settings()
    access = create_access_token(user_id)
    raw, hashed = new_refresh_token()
    db.add(RefreshToken(user_id=user_id, token_hash=hashed, expires_at=utcnow() + timedelta(days=s.refresh_token_days)))
    db.commit()
    return TokenOut(access_token=access, refresh_token=raw, expires_in=s.access_token_minutes * 60)


@router.post("/auth/signup", response_model=TokenOut, status_code=201)
def signup(body: SignupIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise AppError(409, "email_taken", "이미 가입된 이메일이에요.")
    user = User(email=email, password_hash=hash_password(body.password), nickname=body.nickname.strip())
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "email_taken", "이미 가입된 이메일이에요.")
    return _issue(db, user.id)


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    ok = verify_password(user.password_hash if user else _DUMMY_HASH, body.password)
    if user is None or not ok:
        raise AppError(401, "invalid_credentials", "이메일 또는 비밀번호가 맞지 않아요.")
    return _issue(db, user.id)


@router.post("/auth/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: Session = Depends(get_db)):
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if token is None or token.revoked_at is not None or token.expires_at <= utcnow():
        raise AppError(401, "invalid_refresh_token", "다시 로그인해 주세요.")
    token.revoked_at = utcnow()  # 회전: 한 번 쓴 refresh 토큰은 폐기
    return _issue(db, token.user_id)


@router.post("/auth/logout", status_code=204)
def logout(body: RefreshIn, db: Session = Depends(get_db)):
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if token is not None and token.revoked_at is None:
        token.revoked_at = utcnow()
        db.commit()
    return Response(status_code=204)


@router.get("/users/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.put("/users/me/prefs", response_model=UserOut)
def set_prefs(body: PrefsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """부록 A: 첫 가입 취향(드라마/장르/주제) — 글감 추천용 후순위 기능."""
    user = db.merge(user)
    user.prefs = {k: v[:20] for k, v in list(body.prefs.items())[:10]}
    db.commit()
    return user


@router.delete("/users/me", status_code=204)
def delete_me(user: User = Depends(get_current_user), db: Session = Depends(get_db),
              storage: Storage = Depends(get_storage)):
    account_service.delete_account(db, storage, user)
    return Response(status_code=204)
