"""커플 초대/연결/해제.

연결 해제 정책(§0 기본값): 해당 커플의 공유본·공유 사진 연결을 '즉시 삭제'. 일기 원본은 각자 남는다.
정책을 바꾸려면 disconnect() 한 곳만 고치면 된다.
"""
import secrets

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.db import utcnow
from app.errors import AppError
from app.models import Couple, Diary, Event, Share, User

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 헷갈리는 0/O, 1/I 제외


def _new_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if db.scalar(select(Couple.id).where(Couple.invite_code == code)) is None:
            return code


def current(db: Session, user_id: int) -> Couple | None:
    """active 또는 pending 커플 (사용자당 최대 1개)."""
    return db.scalar(select(Couple).where(
        Couple.status.in_(("pending", "active")),
        or_(Couple.user_a == user_id, Couple.user_b == user_id),
    ))


def invite(db: Session, user_id: int) -> Couple:
    c = current(db, user_id)
    if c is not None and c.status == "active":
        raise AppError(409, "already_connected", "이미 연인과 연결되어 있어요.")
    if c is not None:  # 이미 만든 초대코드가 있으면 그대로 돌려준다
        return c
    c = Couple(user_a=user_id, status="pending", invite_code=_new_code(db))
    db.add(c)
    db.commit()
    return c


def accept(db: Session, user_id: int, code: str) -> Couple:
    code = code.strip().upper()
    c = db.scalar(select(Couple).where(Couple.invite_code == code, Couple.status == "pending"))
    if c is None:
        raise AppError(404, "invalid_invite", "초대코드를 찾을 수 없어요. 다시 확인해 주세요.")
    if c.user_a == user_id:
        raise AppError(400, "own_invite", "내가 만든 초대코드는 쓸 수 없어요. 연인에게 보내 주세요.")
    mine = current(db, user_id)
    if mine is not None and mine.status == "active":
        raise AppError(409, "already_connected", "이미 연인과 연결되어 있어요.")
    if mine is not None:  # 내가 만들어 둔 대기 중 초대는 취소
        mine.status, mine.ended_at, mine.invite_code = "ended", utcnow(), None
    c.user_b = user_id
    c.status = "active"
    c.connected_at = utcnow()
    c.invite_code = None  # 한 번 쓴 코드는 재사용 불가
    me = db.get(User, user_id)
    db.add(Event(user_id=c.user_a, type="couple_connected", payload={"partner_nickname": me.nickname if me else None}))
    db.commit()
    return c


def disconnect(db: Session, user_id: int) -> None:
    """연결 해제 (또는 대기 중 초대 취소). 공유본 전부 삭제 → status='ended'."""
    c = current(db, user_id)
    if c is None:
        raise AppError(404, "no_couple", "연결된 연인이 없어요.")
    diary_ids = list(db.scalars(select(Share.diary_id).where(Share.couple_id == c.id)))
    db.execute(delete(Share).where(Share.couple_id == c.id))  # share_media는 CASCADE
    if diary_ids:
        db.execute(update(Diary).where(Diary.id.in_(diary_ids))
                   .values(last_shared_at=None, last_share_expires_at=None))
    was_active = c.status == "active"
    partner = c.partner_of(user_id)
    c.status, c.ended_at, c.invite_code = "ended", utcnow(), None
    if was_active and partner:
        db.add(Event(user_id=partner, type="couple_ended", payload={}))
    db.commit()
