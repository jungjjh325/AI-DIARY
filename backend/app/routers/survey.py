from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.meta import SURVEY_QUESTIONS
from app.core.schemas_profile import Profile
from app.db import get_db
from app.errors import AppError, not_found
from app.llm import LLMClient, LLMError, get_llm
from app.models import Survey, User
from app.schemas.api import ChatHistoryOut, ChatIn, ChatOut, SurveyIn, SurveyOut
from app.security import get_current_user
from app.services import chat_service, persona_service, usage

router = APIRouter(tags=["가입 설문 · 임시 인격"])
_LIMITS = {q["id"]: q.get("max_length", 300) for q in SURVEY_QUESTIONS}


def _get(db: Session, user_id: int) -> Survey | None:
    return db.scalar(select(Survey).where(Survey.user_id == user_id))


@router.post("/survey", response_model=SurveyOut, status_code=202)
def submit(body: SurveyIn, background: BackgroundTasks, user: User = Depends(get_current_user),
           db: Session = Depends(get_db), llm: LLMClient = Depends(get_llm)):
    """설문 저장 → 임시 인격 생성(백그라운드). GET /survey의 temp_persona_status로 확인."""
    answers = {}
    for k, v in body.answers.items():
        if k not in _LIMITS:
            raise AppError(422, "unknown_question", f"알 수 없는 설문 문항입니다: {k}")
        v = v.strip()
        if len(v) > _LIMITS[k]:
            raise AppError(422, "answer_too_long", f"답변은 {_LIMITS[k]}자까지 쓸 수 있어요.")
        if v:
            answers[k] = v
    if not answers:
        raise AppError(422, "empty_survey", "설문에 하나 이상 답해 주세요.")

    survey = _get(db, user.id)
    if survey is not None and survey.temp_persona_status == "building":
        raise AppError(409, "already_building", "임시 인격을 만드는 중이에요. 잠시만 기다려 주세요.")
    usage.consume(db, user.id, "build")
    if survey is None:
        survey = Survey(user_id=user.id, answers=answers)
        db.add(survey)
    survey.answers = answers
    survey.temp_persona = None
    survey.temp_persona_status = "building"
    db.commit()
    background.add_task(persona_service.run_temp_persona_build, user.id, llm)
    return survey


@router.get("/survey", response_model=SurveyOut)
def get_survey(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    survey = _get(db, user.id)
    if survey is None:
        raise not_found("설문")
    return survey


@router.post("/survey/chat", response_model=ChatOut)
def survey_chat(body: ChatIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db), llm: LLMClient = Depends(get_llm)):
    """방 없이 임시 인격과 대화. 일기가 없으므로 근거 일기는 항상 빈 목록."""
    survey = _get(db, user.id)
    if survey is None or survey.temp_persona is None:
        raise AppError(409, "persona_not_ready", "아직 임시 인격이 만들어지지 않았어요.")
    day = survey.created_at.date().isoformat()
    usage.consume(db, user.id, "chat")
    try:
        reply, _ = chat_service.send(
            db, llm, user_id=user.id, room_id=None, profile=Profile.model_validate(survey.temp_persona),
            start_date=day, end_date=day, mood=body.mood, message=body.message.strip(), diary_dates=None,
        )
    except LLMError:
        db.rollback()
        raise AppError(502, "llm_error", "답변을 받지 못했어요. 잠시 뒤 다시 시도해 주세요.")
    return {"reply": reply, "mood": body.mood, "evidence": []}


@router.get("/survey/chat", response_model=ChatHistoryOut)
def survey_chat_history(limit: int = Query(default=50, ge=1, le=200),
                        user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = [{"id": m.id, "role": m.role, "content": m.content, "mood": m.mood, "created_at": m.created_at,
              "evidence": []} for m in chat_service.history(db, user.id, None, limit)]
    return {"items": items, "max_turns": get_settings().chat_max_turns}


@router.delete("/survey/chat", status_code=204)
def survey_chat_clear(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    chat_service.clear(db, user.id, None)
    return Response(status_code=204)
