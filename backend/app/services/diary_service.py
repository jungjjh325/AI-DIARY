"""일기 CRUD. 저장·수정·삭제 뒤에는 방 진행률을 다시 계산한다."""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.meta import EMOTION_REASONS
from app.core.validate import is_valid_diary
from app.db import utcnow
from app.errors import AppError, not_found
from app.models import Diary, Media, Room
from app.schemas.api import DiaryIn
from app.services import room_service, share_service
from app.storage import Storage


def get_diary(db: Session, user_id: int, d: date) -> Diary | None:
    return db.scalar(select(Diary).where(Diary.user_id == user_id, Diary.diary_date == d))


def photo_ids(db: Session, diary_id: int) -> list[int]:
    return list(db.scalars(select(Media.id).where(Media.diary_id == diary_id, Media.kind == "photo").order_by(Media.id)))


def _owned_media(db: Session, user_id: int, ids: list[int], kind: str) -> list[Media]:
    if not ids:
        return []
    rows = list(db.scalars(select(Media).where(Media.id.in_(ids), Media.user_id == user_id, Media.kind == kind)))
    if len(rows) != len(set(ids)):
        raise AppError(400, "invalid_media", "첨부한 파일을 찾을 수 없습니다. 다시 올려 주세요.")
    return rows


def upsert_diary(db: Session, user_id: int, d: date, body: DiaryIn) -> tuple[Diary, list[Room]]:
    """같은 날짜면 수정 (하루 1편). 돌려주는 두 번째 값은 이번에 새로 닫힌 방."""
    content = body.content.strip()
    if not content:
        raise AppError(422, "empty_content", "내용이 비어 있어요. 한 줄이라도 써 주세요.")
    if body.emotion_reason and not body.emotion:
        raise AppError(422, "invalid_emotion_reason", "감정을 먼저 골라 주세요.")
    if body.emotion and body.emotion_reason and body.emotion_reason not in EMOTION_REASONS[body.emotion]:
        raise AppError(422, "invalid_emotion_reason", "감정 이유는 선택지에서 골라 주세요.")
    if d > (utcnow() + timedelta(hours=14)).date():  # 가장 빠른 시간대(UTC+14) 기준
        raise AppError(422, "future_date", "미래 날짜의 일기는 쓸 수 없어요.")

    photos = _owned_media(db, user_id, body.photo_media_ids, "photo")
    audio = _owned_media(db, user_id, [body.audio_media_id] if body.audio_media_id else [], "audio")

    diary = get_diary(db, user_id, d)
    if diary is None:
        diary = Diary(user_id=user_id, diary_date=d)
        db.add(diary)
    diary.content = content
    diary.emotion = body.emotion
    diary.emotion_reason = body.emotion_reason if body.emotion else None
    diary.source = body.source
    diary.audio_media_id = audio[0].id if audio else None
    diary.updated_at = utcnow()
    db.flush()

    # 사진 연결: 목록에 없는 기존 사진은 연결만 끊는다
    keep = {p.id for p in photos}
    for m in db.scalars(select(Media).where(Media.diary_id == diary.id, Media.kind == "photo")):
        if m.id not in keep:
            m.diary_id = None
    for p in photos:
        if p.diary_id not in (None, diary.id):
            raise AppError(400, "invalid_media", "다른 일기에 붙은 사진입니다.")
        p.diary_id = diary.id
    for a in audio:
        a.diary_id = diary.id
    db.flush()

    # 공유 토글 (부록 A): None이면 활성 공유본만 최신 내용으로 맞춘다 (프로토타입과 동일)
    share_service.apply_toggle(db, user_id, diary, body.share)

    closed = room_service.refresh_rooms(db, user_id)
    db.commit()
    return diary, closed


def delete_diary(db: Session, storage: Storage, user_id: int, d: date) -> None:
    diary = get_diary(db, user_id, d)
    if diary is None:
        raise not_found("일기")
    media = list(db.scalars(select(Media).where(Media.diary_id == diary.id)))
    keys = [m.storage_key for m in media]
    diary.audio_media_id = None
    db.flush()
    for m in media:
        db.delete(m)
    db.delete(diary)  # 공유본(shares)은 FK CASCADE로 함께 삭제
    db.flush()
    room_service.refresh_rooms(db, user_id)
    db.commit()
    for k in keys:
        storage.delete(k)


def list_diaries(db: Session, user_id: int, frm: date | None, to: date | None, cursor: date | None, limit: int) -> list[Diary]:
    """최신 날짜부터. cursor는 이전 페이지 마지막 날짜 (그보다 이전 것을 준다)."""
    q = select(Diary).where(Diary.user_id == user_id)
    if frm:
        q = q.where(Diary.diary_date >= frm)
    if to:
        q = q.where(Diary.diary_date <= to)
    if cursor:
        q = q.where(Diary.diary_date < cursor)
    return list(db.scalars(q.order_by(Diary.diary_date.desc()).limit(limit)))


def to_out(db: Session, diary: Diary) -> dict:
    s = get_settings()
    now = utcnow()
    share = None
    if diary.last_shared_at and diary.last_share_expires_at:
        active = diary.last_share_expires_at > now
        share = {
            "status": "active" if active else "expired",
            "shared_at": diary.last_shared_at,
            "expires_at": diary.last_share_expires_at,
            "remaining_seconds": max(0, int((diary.last_share_expires_at - now).total_seconds())),
        }
    return {
        "date": diary.diary_date,
        "content": diary.content,
        "emotion": diary.emotion,
        "emotion_reason": diary.emotion_reason,
        "source": diary.source,
        "audio_media_id": diary.audio_media_id,
        "photo_media_ids": photo_ids(db, diary.id),
        "char_count": len(diary.content),
        "counts_for_room": is_valid_diary(diary.content, s.min_chars_per_diary),
        "share": share,
        "created_at": diary.created_at,
        "updated_at": diary.updated_at,
    }
