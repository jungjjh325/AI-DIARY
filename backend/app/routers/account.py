"""인증·사용자·설문 (1단계 목)."""
from fastapi import APIRouter, Depends, Request

from app import mock
from app import schemas as s
from app.deps import require_bearer

public = APIRouter(dependencies=[Depends(mock.mark_mock)])
protected = APIRouter(dependencies=[Depends(require_bearer), Depends(mock.mark_mock)])


@public.post("/auth/signup", response_model=s.TokenPair, status_code=201, tags=["auth"])
def signup(body: s.SignupIn):
    return mock.tokens()


@public.post("/auth/login", response_model=s.TokenPair, tags=["auth"])
def login(body: s.LoginIn):
    return mock.tokens()


@public.post("/auth/refresh", response_model=s.TokenPair, tags=["auth"])
def refresh(body: s.RefreshIn):
    return mock.tokens()


@protected.post("/auth/logout", status_code=204, tags=["auth"])
def logout(body: s.RefreshIn):
    return None


@protected.delete("/users/me", status_code=204, tags=["users"])
def delete_me():
    """계정과 일기·파일을 모두 삭제한다."""
    return None


@protected.put("/survey", response_model=s.SurveyOut, tags=["survey"])
def put_survey(body: s.SurveyIn):
    """설문을 저장하고 임시 인격 방을 만든다."""
    return s.SurveyOut(answers=body.answers, created_at=mock.NOW, room_id=1)


@protected.get("/survey", response_model=s.SurveyOut, tags=["survey"])
def get_survey(request: Request):
    return s.SurveyOut(answers={"q1": "바쁘지만 소소하게 즐거운 하루", "q2": "반말·편하게"},
                       created_at=mock.NOW, room_id=1)
