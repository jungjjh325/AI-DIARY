"""방의 인격과 대화: 전송, 기록 조회, 초기화."""
import logging
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import schemas as s
from app.adapters.llm.base import LLMClient, LLMError
from app.core.chat import MAX_TURNS, build_system_prompt, parse_reply
from app.core.profile import Profile
from app.errors import AppError
from app.models import ChatMessage, Persona, RoomDiary, User
from app.services.auth import from_db_time, to_db_time
from app.services.room import get_room

logger = logging.getLogger(__name__)

SNIPPET_MAX = 80


def _snippets(db: Session, room_id: int) -> dict[str, str]:
    """방 사본 일기: 날짜 → 본문."""
    rows = db.scalars(select(RoomDiary).where(RoomDiary.room_id == room_id))
    return {r.diary_date.isoformat(): r.content_snapshot for r in rows}


def _evidence(dates: list[str], diaries: dict[str, str]) -> list[s.Evidence]:
    out = []
    for d in dates:
        text = diaries.get(d, "").strip()
        snippet = text if len(text) <= SNIPPET_MAX else text[: SNIPPET_MAX - 1] + "…"
        out.append(s.Evidence(date=date.fromisoformat(d), snippet=snippet or "(내용 없음)"))
    return out


def _recent_turns(db: Session, room_id: int) -> list[dict[str, str]]:
    """최근 10턴(사용자+답변 = 1턴)을 오래된 순으로."""
    rows = list(db.scalars(
        select(ChatMessage).where(ChatMessage.room_id == room_id)
        .order_by(ChatMessage.id.desc()).limit(MAX_TURNS * 2)
    ))
    rows.reverse()
    # 잘린 경계가 assistant로 시작하면 짝이 맞지 않으므로 버린다
    while rows and rows[0].role != "user":
        rows.pop(0)
    return [{"role": r.role, "content": r.content} for r in rows]


def send_message(db: Session, llm: LLMClient, user: User, room_id: int, message: str, mood: str,
                 now: datetime) -> s.ChatReply:
    room = get_room(db, user, room_id)
    if room.status != "built":
        raise AppError(409, "ROOM_NOT_READY", "아직 대화할 수 없는 방입니다.")
    persona = db.get(Persona, room.id)
    if persona is None:
        raise AppError(409, "ROOM_NOT_READY", "아직 대화할 수 없는 방입니다.")

    diaries = _snippets(db, room.id)
    system = build_system_prompt(
        Profile.model_validate(persona.profile),
        room.period_start.isoformat() if room.period_start else "",
        room.period_end.isoformat() if room.period_end else "",
        mood,
        now.date().isoformat(),
        sorted(diaries.items()),
    )
    messages = [{"role": "system", "content": system}, *_recent_turns(db, room.id),
                {"role": "user", "content": message}]
    persona_built_at = persona.built_at
    db.rollback()  # LLM을 기다리는 동안 트랜잭션을 열어 두지 않는다

    try:
        raw = llm.complete(messages, json_mode=True)
    except LLMError as e:
        logger.warning("대화 LLM 실패: room_id=%s (%s)", room_id, type(e).__name__)
        raise AppError(502, "LLM_ERROR", "AI 응답을 받지 못했습니다. 잠시 후 다시 시도해 주세요.") from None

    reply, dates = parse_reply(raw, set(diaries))
    # AI를 기다리는 사이 방이 다시 만들어졌으면(설문 재제출 등) 옛 인격의 답은 저장하지 않는다
    db.refresh(room)
    current = db.get(Persona, room.id)
    if room.status != "built" or current is None or current.built_at != persona_built_at:
        raise AppError(409, "ROOM_NOT_READY", "그 사이 인격이 다시 만들어졌습니다. 다시 보내 주세요.")
    when = to_db_time(now)
    db.add(ChatMessage(room_id=room.id, role="user", content=message, mood=mood, evidence_dates=[], created_at=when))
    db.add(ChatMessage(room_id=room.id, role="assistant", content=reply, mood=mood, evidence_dates=dates,
                       created_at=when))
    db.commit()  # 사용자 메시지와 답을 한 번에 저장
    return s.ChatReply(reply=reply, evidence=_evidence(dates, diaries))


def history(db: Session, user: User, room_id: int) -> list[s.ChatMessageOut]:
    room = get_room(db, user, room_id)
    diaries = _snippets(db, room.id)
    rows = db.scalars(select(ChatMessage).where(ChatMessage.room_id == room.id).order_by(ChatMessage.id))
    return [
        s.ChatMessageOut(id=r.id, role=r.role, content=r.content, mood=r.mood,
                         evidence=_evidence([d for d in (r.evidence_dates or []) if d in diaries], diaries),
                         created_at=from_db_time(r.created_at))
        for r in rows
    ]


def reset(db: Session, user: User, room_id: int) -> None:
    room = get_room(db, user, room_id)
    db.execute(delete(ChatMessage).where(ChatMessage.room_id == room.id))
    db.commit()
