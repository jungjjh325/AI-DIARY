"""시간의 방 생성 규칙 (§5.3).

- 유효 일기(100자 이상)를 날짜순으로 모아, 편수 N(기본 10)과 글자 수 합계 기준을 모두 채우면 방 하나가 닫힌다.
- 닫힌 방은 room_diaries에 본문까지 스냅샷 → 이후 일기를 고치거나 지워도 방은 그대로.
- 아직 어느 방에도 안 들어간 일기는 사용자당 1개인 collecting 방에 모이고, 진행률을 보여준다.
- 일기 저장·수정·삭제 때마다 refresh_rooms()로 다시 계산한다.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.validate import is_valid_diary
from app.models import Diary, Room, RoomDiary


def _snapshotted_diary_ids(db: Session, user_id: int) -> set[int]:
    rows = db.execute(
        select(RoomDiary.diary_id).join(Room, Room.id == RoomDiary.room_id)
        .where(Room.user_id == user_id, Room.status != "collecting", RoomDiary.diary_id.is_not(None))
    ).scalars()
    return set(rows)


def get_collecting_room(db: Session, user_id: int) -> Room:
    room = db.scalar(select(Room).where(Room.user_id == user_id, Room.status == "collecting"))
    if room is None:
        room = Room(user_id=user_id, status="collecting", diary_count=0, total_chars=0)
        db.add(room)
        db.flush()
    return room


def pending_diaries(db: Session, user_id: int) -> list[Diary]:
    """아직 어느 방에도 들어가지 않은 유효 일기 (날짜순)."""
    s = get_settings()
    used = _snapshotted_diary_ids(db, user_id)
    diaries = db.scalars(select(Diary).where(Diary.user_id == user_id).order_by(Diary.diary_date)).all()
    return [d for d in diaries if d.id not in used and is_valid_diary(d.content, s.min_chars_per_diary)]


def refresh_rooms(db: Session, user_id: int) -> list[Room]:
    """방을 다시 계산하고, 이번에 새로 닫힌(ready) 방 목록을 돌려준다. commit은 호출한 쪽에서."""
    s = get_settings()
    collecting = get_collecting_room(db, user_id)
    closed: list[Room] = []
    bucket: list[Diary] = []
    chars = 0

    for d in pending_diaries(db, user_id):
        bucket.append(d)
        chars += len(d.content.strip())
        if len(bucket) >= s.min_valid_diaries and chars >= s.min_total_chars:
            room = Room(
                user_id=user_id, status="ready",
                period_start=bucket[0].diary_date, period_end=bucket[-1].diary_date,
                diary_count=len(bucket), total_chars=chars,
            )
            db.add(room)
            db.flush()
            for b in bucket:
                db.add(RoomDiary(room_id=room.id, diary_id=b.id, diary_date=b.diary_date, content_snapshot=b.content.strip()))
            closed.append(room)
            bucket, chars = [], 0

    collecting.diary_count = len(bucket)
    collecting.total_chars = chars
    collecting.period_start = bucket[0].diary_date if bucket else None
    collecting.period_end = bucket[-1].diary_date if bucket else None
    db.flush()
    return closed


def progress_of(room: Room) -> dict:
    s = get_settings()
    by_count = room.diary_count / s.min_valid_diaries if s.min_valid_diaries else 1.0
    by_chars = room.total_chars / s.min_total_chars if s.min_total_chars else 1.0
    return {
        "diary_count": room.diary_count,
        "required": s.min_valid_diaries,
        "total_chars": room.total_chars,
        "required_chars": s.min_total_chars,
        "progress": round(min(1.0, by_count, by_chars), 4),
    }


def get_owned_room(db: Session, user_id: int, room_id: int) -> Room | None:
    room = db.get(Room, room_id)
    return room if room is not None and room.user_id == user_id else None


def room_diaries(db: Session, room_id: int) -> list[RoomDiary]:
    return list(db.scalars(select(RoomDiary).where(RoomDiary.room_id == room_id).order_by(RoomDiary.diary_date)))
