"""시간의 방: 조회(본인 것만), 응답 변환, 인격 생성 재요청."""
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import schemas as s
from app.errors import AppError
from app.models import Persona, Room, RoomDiary, User
from app.services.auth import from_db_time

SUMMARY_MAX = 80


def not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "요청한 경로나 데이터를 찾을 수 없습니다.")


def get_room(db: Session, user: User, room_id: int) -> Room:
    """본인 방만. 남의 방이나 없는 방은 404."""
    room = db.get(Room, room_id)
    if room is None or room.user_id != user.id:
        raise not_found()
    return room


def list_rooms(db: Session, user: User) -> list[Room]:
    return list(db.scalars(select(Room).where(Room.user_id == user.id).order_by(Room.kind.desc(), Room.seq)))


def _summary(persona: Persona | None) -> str | None:
    if persona is None:
        return None
    try:
        text = persona.profile["기본_성향"]["관심사"]["설명"]
    except (KeyError, TypeError):
        return None
    if not isinstance(text, str) or not text.strip():
        return None
    text = text.strip()
    return text if len(text) <= SUMMARY_MAX else text[: SUMMARY_MAX - 1] + "…"


def room_out(db: Session, room: Room, settings) -> s.RoomOut:
    if room.kind == "survey":
        progress = s.Progress(count=1, required=1)  # 설문 방: 설문 1개로 완성
    else:
        count = db.scalar(select(func.count()).select_from(RoomDiary).where(RoomDiary.room_id == room.id)) or 0
        progress = s.Progress(count=count, required=settings.ROOM_SIZE)
    persona = db.get(Persona, room.id) if room.status == "built" else None
    return s.RoomOut(
        id=room.id, kind=room.kind, seq=room.seq, status=room.status, progress=progress,
        period_start=room.period_start, period_end=room.period_end,
        profile_summary=_summary(persona), created_at=from_db_time(room.created_at),
    )


def request_build(db: Session, user: User, room_id: int) -> Room:
    """ready·failed 방만 다시 만들 수 있다. 상태를 building으로 바꾸고 커밋한다(중복 실행 방지)."""
    room = get_room(db, user, room_id)
    # 조건부 UPDATE로 바꿔서, 같은 요청이 동시에 와도 한 번만 building이 된다
    changed = db.execute(
        update(Room).where(Room.id == room.id, Room.status.in_(("ready", "failed"))).values(status="building")
    ).rowcount
    db.commit()
    if changed != 1:
        raise AppError(409, "ROOM_NOT_BUILDABLE", "지금은 인격을 만들 수 없는 상태입니다.")
    db.refresh(room)
    return room
