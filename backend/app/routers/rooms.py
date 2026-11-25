from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.schemas_profile import Profile
from app.db import get_db
from app.errors import AppError, not_found
from app.llm import LLMClient, LLMError, get_llm
from app.models import Persona, Room, User
from app.schemas.api import ChatHistoryOut, ChatIn, ChatOut, RoomDetailOut, RoomOut
from app.security import get_current_user
from app.services import chat_service, persona_service, room_service, usage

router = APIRouter(tags=["시간의 방 · 대화"])


def _persona(db: Session, room_id: int) -> Persona | None:
    return db.scalar(select(Persona).where(Persona.room_id == room_id))


def _room_out(db: Session, room: Room) -> dict:
    p = _persona(db, room.id)
    return {
        "id": room.id, "status": room.status, "period_start": room.period_start, "period_end": room.period_end,
        "diary_count": room.diary_count,
        "progress": room_service.progress_of(room) if room.status == "collecting" else None,
        "has_persona": p is not None, "built_at": p.built_at if p else None,
        "error_code": room.error_code, "created_at": room.created_at,
    }


def _owned(db: Session, user_id: int, room_id: int) -> Room:
    room = room_service.get_owned_room(db, user_id, room_id)
    if room is None:
        raise not_found("방")
    return room


@router.get("/rooms", response_model=list[RoomOut])
def list_rooms(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    room_service.get_collecting_room(db, user.id)
    db.commit()
    rooms = db.scalars(select(Room).where(Room.user_id == user.id)).all()
    # 모으는 중인 방을 맨 앞에, 나머지는 기간 순
    rooms = sorted(rooms, key=lambda r: (r.status != "collecting", r.period_start or r.created_at.date(), r.id))
    return [_room_out(db, r) for r in rooms]


@router.get("/rooms/{room_id}", response_model=RoomDetailOut)
def get_room(room_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    room = _owned(db, user.id, room_id)
    out = _room_out(db, room)
    if room.status == "collecting":
        out["diary_dates"] = [d.diary_date for d in room_service.pending_diaries(db, user.id)]
    else:
        out["diary_dates"] = [r.diary_date for r in room_service.room_diaries(db, room.id)]
    p = _persona(db, room.id)
    out["persona"] = None if p is None else {
        "profile": p.profile, "based_on": p.based_on, "unmatched_evidence": p.unmatched_evidence,
        "unmatched_message": persona_service.mismatch_message(len(p.unmatched_evidence)) if p.unmatched_evidence else None,
        "built_at": p.built_at,
    }
    return out


@router.post("/rooms/{room_id}/build", response_model=RoomOut, status_code=202)
def build_room(room_id: int, background: BackgroundTasks, user: User = Depends(get_current_user),
               db: Session = Depends(get_db), llm: LLMClient = Depends(get_llm)):
    """인격 생성/재생성. 오래 걸리므로 202를 돌려주고, GET /rooms/{id}의 status로 진행을 확인한다."""
    room = _owned(db, user.id, room_id)
    if room.status == "collecting":
        s = get_settings()
        raise AppError(409, "room_not_ready",
                       f"아직 일기가 모이는 중이에요. 유효 일기 {s.min_valid_diaries}편, 글자 수 {s.min_total_chars:,}자가 모이면 만들 수 있어요.")
    if room.status == "building":
        raise AppError(409, "already_building", "인격을 만드는 중이에요. 잠시만 기다려 주세요.")
    usage.consume(db, user.id, "build")
    persona_service.start_room_build(db, room)
    background.add_task(persona_service.run_room_build, room.id, llm)
    return _room_out(db, room)


def _chat_ready(db: Session, user_id: int, room_id: int) -> tuple[Room, Persona]:
    room = _owned(db, user_id, room_id)
    p = _persona(db, room.id)
    if p is None:
        raise AppError(409, "persona_not_ready", "아직 이 방의 '그 시절의 나'가 만들어지지 않았어요.")
    return room, p


@router.post("/rooms/{room_id}/chat", response_model=ChatOut)
def chat(room_id: int, body: ChatIn, user: User = Depends(get_current_user),
         db: Session = Depends(get_db), llm: LLMClient = Depends(get_llm)):
    room, p = _chat_ready(db, user.id, room_id)
    snaps = room_service.room_diaries(db, room.id)
    texts = {r.diary_date.isoformat(): r.content_snapshot for r in snaps}
    usage.consume(db, user.id, "chat")
    try:
        reply, dates = chat_service.send(
            db, llm, user_id=user.id, room_id=room.id, profile=Profile.model_validate(p.profile),
            start_date=p.based_on["start"], end_date=p.based_on["end"], mood=body.mood,
            message=body.message.strip(), diary_dates=sorted(texts),
        )
    except LLMError:
        db.rollback()
        raise AppError(502, "llm_error", "답변을 받지 못했어요. 잠시 뒤 다시 시도해 주세요.")
    return {"reply": reply, "mood": body.mood, "evidence": chat_service.snippets(texts, dates)}


@router.get("/rooms/{room_id}/chat", response_model=ChatHistoryOut)
def chat_history(room_id: int, limit: int = Query(default=50, ge=1, le=200),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    room = _owned(db, user.id, room_id)
    texts = {r.diary_date.isoformat(): r.content_snapshot for r in room_service.room_diaries(db, room.id)}
    items = [{
        "id": m.id, "role": m.role, "content": m.content, "mood": m.mood, "created_at": m.created_at,
        "evidence": chat_service.snippets(texts, [d for d in (m.evidence_dates or []) if d in texts]),
    } for m in chat_service.history(db, user.id, room.id, limit)]
    return {"items": items, "max_turns": get_settings().chat_max_turns}


@router.delete("/rooms/{room_id}/chat", status_code=204)
def clear_chat(room_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    room = _owned(db, user.id, room_id)
    chat_service.clear(db, user.id, room.id)
    return Response(status_code=204)
