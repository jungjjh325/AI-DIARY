"""커플 공유 (§6). 상대는 공유본(shares)만 읽는다. 원본 diaries를 읽는 경로는 없다.

공유 사진은 원본 media를 참조하고, 접근 권한은 '활성 공유가 있는가'로 판단한다 (파일 중복 없음).
24시간이 지나면 상대가 못 보게 될 뿐, 내 원본 일기·사진은 그대로다.
"""
from datetime import timedelta

from sqlalchemy import delete, insert, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.errors import AppError, not_found
from app.models import Couple, Diary, Event, Media, Share, User, share_media


def active_couple(db: Session, user_id: int) -> Couple | None:
    return db.scalar(select(Couple).where(
        Couple.status == "active", or_(Couple.user_a == user_id, Couple.user_b == user_id)))


def share_media_ids(db: Session, share_id: int) -> list[int]:
    return list(db.scalars(select(share_media.c.media_id).where(share_media.c.share_id == share_id).order_by(share_media.c.media_id)))


def _diary_photo_ids(db: Session, diary: Diary) -> set[int]:
    return set(db.scalars(select(Media.id).where(Media.diary_id == diary.id, Media.kind == "photo")))


def _set_media(db: Session, share_id: int, media_ids: list[int]) -> None:
    db.execute(delete(share_media).where(share_media.c.share_id == share_id))
    for mid in sorted(set(media_ids)):
        db.execute(insert(share_media).values(share_id=share_id, media_id=mid))


def _current_share(db: Session, couple_id: int, diary_id: int) -> Share | None:
    return db.scalar(select(Share).where(Share.couple_id == couple_id, Share.diary_id == diary_id))


def start_share(db: Session, user_id: int, diary: Diary, media_ids: list[int] | None) -> Share:
    """24시간 공유 시작. 이미 활성이면 시각은 그대로 두고 내용·사진만 맞춘다. 만료됐으면 '다시 공유'."""
    couple = active_couple(db, user_id)
    if couple is None:
        raise AppError(409, "no_couple", "연결된 연인이 없어요. 먼저 커플을 연결해 주세요.")
    photos = _diary_photo_ids(db, diary)
    if media_ids is None:
        media_ids = sorted(photos)
    elif not set(media_ids) <= photos:
        raise AppError(400, "invalid_media", "이 일기에 붙은 사진만 공유할 수 있어요.")

    now = utcnow()
    share = _current_share(db, couple.id, diary.id)
    if share is not None and share.expires_at <= now:
        db.delete(share)  # 만료본은 지우고 새로 공유
        db.flush()
        share = None
    is_new = share is None
    if is_new:
        share = Share(couple_id=couple.id, owner_id=user_id, diary_id=diary.id, diary_date=diary.diary_date,
                      shared_at=now, expires_at=now + timedelta(hours=get_settings().share_hours),
                      content_snapshot="")
        db.add(share)
    share.content_snapshot = diary.content
    share.emotion_snapshot = diary.emotion
    db.flush()
    _set_media(db, share.id, media_ids)
    diary.last_shared_at, diary.last_share_expires_at = share.shared_at, share.expires_at
    if is_new:
        db.add(Event(user_id=couple.partner_of(user_id), type="share_received",
                     payload={"share_id": share.id, "diary_date": diary.diary_date.isoformat()}))
    db.flush()
    return share


def cancel_share_for_diary(db: Session, user_id: int, diary: Diary) -> None:
    db.execute(delete(Share).where(Share.owner_id == user_id, Share.diary_id == diary.id))
    diary.last_shared_at = diary.last_share_expires_at = None
    db.flush()


def apply_toggle(db: Session, user_id: int, diary: Diary, toggle: bool | None) -> None:
    """일기 저장 시 공유 토글. None이면 활성 공유본만 최신 내용으로 맞춘다."""
    if toggle is True:
        couple = active_couple(db, user_id)
        existing = _current_share(db, couple.id, diary.id) if couple else None
        keep_media = None
        if existing is not None and existing.expires_at > utcnow():
            # 이미 공유 중이면 고른 사진을 유지하되, 일기에서 뗀 사진은 뺀다
            keep_media = sorted(set(share_media_ids(db, existing.id)) & _diary_photo_ids(db, diary))
        start_share(db, user_id, diary, keep_media)
    elif toggle is False:
        cancel_share_for_diary(db, user_id, diary)
    else:
        couple = active_couple(db, user_id)
        share = _current_share(db, couple.id, diary.id) if couple else None
        if share is not None and share.expires_at > utcnow():
            share.content_snapshot = diary.content
            share.emotion_snapshot = diary.emotion
            _set_media(db, share.id, sorted(set(share_media_ids(db, share.id)) & _diary_photo_ids(db, diary)))
            db.flush()


def cancel_share(db: Session, user_id: int, share_id: int) -> None:
    share = db.get(Share, share_id)
    if share is None or share.owner_id != user_id:
        raise not_found("공유")
    diary = db.get(Diary, share.diary_id)
    db.delete(share)
    if diary is not None:
        diary.last_shared_at = diary.last_share_expires_at = None
    db.commit()


def to_out(db: Session, share: Share, nickname: str | None = None) -> dict:
    now = utcnow()
    return {
        "id": share.id, "diary_date": share.diary_date, "content": share.content_snapshot,
        "emotion": share.emotion_snapshot, "media_ids": share_media_ids(db, share.id),
        "shared_at": share.shared_at, "expires_at": share.expires_at,
        "remaining_seconds": max(0, int((share.expires_at - now).total_seconds())),
        "from_nickname": nickname,
    }


def inbox(db: Session, user_id: int) -> list[dict]:
    """상대가 공유한 활성 항목만 (expires_at > now). 스케줄러가 늦어도 만료본은 안 내려간다."""
    couple = active_couple(db, user_id)
    if couple is None:
        return []
    partner_id = couple.partner_of(user_id)
    partner = db.get(User, partner_id)
    rows = db.scalars(select(Share).where(
        Share.couple_id == couple.id, Share.owner_id == partner_id, Share.expires_at > utcnow(),
    ).order_by(Share.shared_at.desc()))
    return [to_out(db, s, partner.nickname if partner else None) for s in rows]


def mine(db: Session, user_id: int) -> list[dict]:
    couple = active_couple(db, user_id)
    if couple is None:
        return []
    rows = db.scalars(select(Share).where(
        Share.couple_id == couple.id, Share.owner_id == user_id, Share.expires_at > utcnow(),
    ).order_by(Share.shared_at.desc()))
    return [to_out(db, s) for s in rows]


def partner_can_view_media(db: Session, viewer_id: int, media: Media) -> bool:
    """viewer가 활성 커플의 상대이고, 이 사진이 아직 만료되지 않은 공유에 들어 있을 때만 True."""
    couple = active_couple(db, viewer_id)
    if couple is None or couple.partner_of(viewer_id) != media.user_id:
        return False
    hit = db.scalar(
        select(Share.id).join(share_media, share_media.c.share_id == Share.id)
        .where(share_media.c.media_id == media.id, Share.couple_id == couple.id,
               Share.owner_id == media.user_id, Share.expires_at > utcnow())
        .limit(1)
    )
    return hit is not None
