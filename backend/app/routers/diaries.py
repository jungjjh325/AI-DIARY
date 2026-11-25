from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.meta import EMOTION_REASONS, IMITATION_NOTICE, MOODS, PRIVACY_NOTICE, SURVEY_QUESTIONS
from app.db import get_db
from app.errors import not_found
from app.models import User
from app.schemas.api import DiaryIn, DiaryListOut, DiaryOut
from app.security import get_current_user
from app.services import diary_service
from app.services.rooms_auto import maybe_auto_build
from app.storage import Storage, get_storage

router = APIRouter(tags=["일기"])
meta_router = APIRouter(tags=["메타"])


@meta_router.get("/meta")
def meta():
    s = get_settings()
    return {
        "emotions": MOODS,
        "emotion_reasons": EMOTION_REASONS,
        "survey_questions": SURVEY_QUESTIONS,
        "privacy_notice": PRIVACY_NOTICE,
        "imitation_notice": IMITATION_NOTICE,
        "room_rule": {
            "min_valid_diaries": s.min_valid_diaries,
            "min_total_chars": s.min_total_chars,
            "min_chars_per_diary": s.min_chars_per_diary,
        },
        "share_hours": s.share_hours,
        "chat_max_turns": s.chat_max_turns,
    }


@router.put("/diaries/{d}", response_model=DiaryOut)
def put_diary(d: date, body: DiaryIn, background: BackgroundTasks,
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    diary, closed = diary_service.upsert_diary(db, user.id, d, body)
    maybe_auto_build(db, background, closed)
    return diary_service.to_out(db, diary)


@router.get("/diaries", response_model=DiaryListOut)
def list_diaries(
    frm: date | None = Query(default=None, alias="from"),
    to: date | None = None,
    cursor: date | None = None,
    limit: int = Query(default=31, ge=1, le=100),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    rows = diary_service.list_diaries(db, user.id, frm, to, cursor, limit + 1)
    more = len(rows) > limit
    rows = rows[:limit]
    return {"items": [diary_service.to_out(db, r) for r in rows],
            "next_cursor": rows[-1].diary_date.isoformat() if more and rows else None}


@router.get("/diaries/{d}", response_model=DiaryOut)
def get_diary(d: date, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    diary = diary_service.get_diary(db, user.id, d)
    if diary is None:
        raise not_found("일기")
    return diary_service.to_out(db, diary)


@router.delete("/diaries/{d}", status_code=204)
def delete_diary(d: date, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                 storage: Storage = Depends(get_storage)):
    diary_service.delete_diary(db, storage, user.id, d)
    return Response(status_code=204)
