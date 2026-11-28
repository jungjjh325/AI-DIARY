"""시간의 방·인격·대화 (1단계 목)."""
from fastapi import APIRouter, Depends, Request

from app import mock
from app import schemas as s
from app.deps import require_bearer

router = APIRouter(tags=["rooms"], dependencies=[Depends(require_bearer), Depends(mock.mark_mock)])


def _required(request: Request) -> int:
    return request.app.state.settings.ROOM_SIZE


@router.get("/rooms", response_model=list[s.RoomOut])
def list_rooms(request: Request):
    return mock.rooms(_required(request))


@router.get("/rooms/{id}", response_model=s.RoomOut)
def get_room(id: int, request: Request):
    room = mock.rooms(_required(request))[1]
    room.id = id
    return room


@router.post("/rooms/{id}/build", response_model=s.RoomOut, status_code=202)
def build_room(id: int, request: Request):
    """ready·failed 상태의 방에서 인격 생성을 시작한다."""
    room = mock.rooms(_required(request))[1]
    room.id, room.status, room.profile_summary = id, "building", None
    return room


@router.post("/rooms/{id}/chat", response_model=s.ChatReply)
def chat(id: int, body: s.ChatIn):
    return mock.chat_reply()


@router.get("/rooms/{id}/chat", response_model=list[s.ChatMessageOut])
def chat_history(id: int):
    return mock.chat_history()


@router.delete("/rooms/{id}/chat", status_code=204)
def reset_chat(id: int):
    return None
