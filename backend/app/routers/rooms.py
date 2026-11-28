"""시간의 방·인격·대화."""
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from sqlalchemy.orm import Session

from app import schemas as s
from app.deps import get_current_user, get_db, get_llm, get_now, get_settings_dep
from app.models import User
from app.services import chat as chat_service
from app.services import persona, room as room_service

router = APIRouter(tags=["rooms"])


@router.get("/rooms", response_model=list[s.RoomOut])
def list_rooms(user: User = Depends(get_current_user), db: Session = Depends(get_db),
               settings=Depends(get_settings_dep)):
    return [room_service.room_out(db, r, settings) for r in room_service.list_rooms(db, user)]


@router.get("/rooms/{id}", response_model=s.RoomOut)
def get_room(id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db),
             settings=Depends(get_settings_dep)):
    return room_service.room_out(db, room_service.get_room(db, user, id), settings)


@router.post("/rooms/{id}/build", response_model=s.RoomOut, status_code=202)
def build_room(id: int, request: Request, background: BackgroundTasks, user: User = Depends(get_current_user),
               db: Session = Depends(get_db), llm=Depends(get_llm), settings=Depends(get_settings_dep)):
    """ready·failed 방의 인격 생성을 시작한다. 그 밖의 상태는 409 ROOM_NOT_BUILDABLE."""
    room = room_service.request_build(db, user, id)
    background.add_task(persona.run_build, request.app.state.session_factory, llm, room.id)
    return room_service.room_out(db, room, settings)


@router.post("/rooms/{id}/chat", response_model=s.ChatReply)
def chat(id: int, body: s.ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db),
         llm=Depends(get_llm), now: datetime = Depends(get_now)):
    """built 방에서만. 아니면 409 ROOM_NOT_READY, AI 호출 실패는 502 LLM_ERROR(기록 안 남음)."""
    return chat_service.send_message(db, llm, user, id, body.message, body.mood, now)


@router.get("/rooms/{id}/chat", response_model=list[s.ChatMessageOut])
def chat_history(id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return chat_service.history(db, user, id)


@router.delete("/rooms/{id}/chat", status_code=204)
def reset_chat(id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    chat_service.reset(db, user, id)
