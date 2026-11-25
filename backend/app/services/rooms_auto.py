"""AUTO_BUILD_PERSONA=true일 때 방이 닫히는 즉시 인격 생성을 예약한다 (기본은 꺼짐: 비용 통제)."""
import logging

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.config import get_settings
from app.llm import LLMNotConfigured, build_llm
from app.models import Room
from app.services import persona_service

log = logging.getLogger("timeroom.rooms")


def maybe_auto_build(db: Session, background: BackgroundTasks, closed: list[Room]) -> None:
    if not closed or not get_settings().auto_build_persona:
        return
    try:
        llm = build_llm()
    except LLMNotConfigured:
        log.warning("AUTO_BUILD_PERSONA가 켜져 있지만 LLM 설정이 없어 자동 생성을 건너뜁니다.")
        return
    for room in closed:
        persona_service.start_room_build(db, room)
        background.add_task(persona_service.run_room_build, room.id, llm)
