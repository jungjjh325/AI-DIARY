"""GET /meta: 앱이 쓰는 고정 목록과 고지 문구."""
from fastapi import APIRouter, Depends

from app import schemas as s
from app.core import meta_values as mv
from app.mock import mark_mock

router = APIRouter(tags=["meta"], dependencies=[Depends(mark_mock)])


@router.get("/meta", response_model=s.Meta)
def get_meta():
    return s.Meta(
        emotions=mv.EMOTIONS,
        emotion_reasons=mv.EMOTION_REASONS,
        survey_questions=[s.SurveyQuestion(**q) for q in mv.SURVEY_QUESTIONS],
        notices=mv.NOTICES,
        provisional=mv.PROVISIONAL,
    )
