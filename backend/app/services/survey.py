"""가입 설문: 답 검증, 저장, 설문 방(임시 인격) 준비."""
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import schemas as s
from app.core import meta_values
from app.errors import AppError
from app.models import ChatMessage, Persona, Room, Survey, User
from app.services.auth import from_db_time, to_db_time

SURVEY_ROOM_SEQ = 1
MAX_ANSWER_CHARS = 500  # 답 하나의 최대 글자 수 (프롬프트가 너무 길어지지 않게)


def _invalid(detail: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", f"입력값이 올바르지 않습니다: {detail}")


def validate_answers(answers: dict, questions: list[dict]) -> None:
    """모든 문항에 답해야 하고, 없는 문항은 안 되며, 선택형은 선택지 안의 값이어야 한다."""
    ids = [q["id"] for q in questions]
    unknown = sorted(set(answers) - set(ids))
    if unknown:
        raise _invalid(f"없는 문항 {', '.join(unknown)}")
    missing = [i for i in ids if i not in answers]
    if missing:
        raise _invalid(f"답하지 않은 문항 {', '.join(missing)}")
    for q in questions:
        value = answers[q["id"]]
        values = value if isinstance(value, list) else [value]
        if not values or any(not isinstance(v, str) or not v.strip() for v in values):
            raise _invalid(f"{q['id']} 답이 비어 있음")
        if any(len(v) > MAX_ANSWER_CHARS for v in values):
            raise _invalid(f"{q['id']} 답이 {MAX_ANSWER_CHARS}자를 넘음")
        if q["kind"] == "choice":
            if isinstance(value, list) or value not in q["choices"]:
                raise _invalid(f"{q['id']}는 선택지 중 하나여야 함")


def get_survey(db: Session, user: User) -> Survey | None:
    return db.scalar(select(Survey).where(Survey.user_id == user.id))


def survey_room(db: Session, user: User) -> Room | None:
    return db.scalar(select(Room).where(Room.user_id == user.id, Room.kind == "survey", Room.seq == SURVEY_ROOM_SEQ))


def submit_survey(db: Session, user: User, answers: dict, now: datetime) -> Room:
    """설문을 저장(다시 내면 덮어씀)하고 설문 방을 building으로 만든다.

    다시 낸 경우 같은 방을 쓰고, 그 방의 프로필과 대화 기록은 지운다. 생성은 호출한 쪽이 백그라운드로 시작한다.
    """
    validate_answers(answers, meta_values.SURVEY_QUESTIONS)
    when = to_db_time(now)
    survey = get_survey(db, user)
    if survey is None:
        survey = Survey(user_id=user.id, answers=answers, created_at=when)
        db.add(survey)
    else:
        survey.answers = answers
        survey.created_at = when
    room = survey_room(db, user)
    if room is None:
        room = Room(user_id=user.id, kind="survey", seq=SURVEY_ROOM_SEQ, created_at=when)
        db.add(room)
        db.flush()
    else:
        db.execute(delete(ChatMessage).where(ChatMessage.room_id == room.id))
        db.execute(delete(Persona).where(Persona.room_id == room.id))
    room.status = "building"
    room.period_start = room.period_end = when.date()
    db.commit()
    return room


def survey_out(survey: Survey, room: Room) -> s.SurveyOut:
    return s.SurveyOut(answers=survey.answers, created_at=from_db_time(survey.created_at), room_id=room.id)
