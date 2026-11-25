"""요청/응답 pydantic 모델."""
from datetime import date, datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, PlainSerializer

from app.core.meta import MOODS


def _utc_iso(dt: datetime) -> str:
    """DB의 naive UTC 시각을 'Z'가 붙은 ISO 문자열로 내려준다 (앱에서 KST 변환)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UTCDateTime = Annotated[datetime, PlainSerializer(_utc_iso, return_type=str)]
Mood = Literal["기쁨", "슬픔", "화남", "불안", "평온"]
assert list(Mood.__args__) == MOODS  # type: ignore[attr-defined]


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- 인증
class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    nickname: str = Field(min_length=1, max_length=20)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str = Field(max_length=200)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(_Out):
    id: int
    email: str
    nickname: str
    prefs: dict | None = None
    created_at: UTCDateTime


class PrefsIn(BaseModel):
    prefs: dict[str, list[str]] = Field(default_factory=dict)


# ---------------------------------------------------------------- 일기
class DiaryIn(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    emotion: Mood | None = None
    emotion_reason: str | None = Field(default=None, max_length=100)
    source: Literal["text", "voice"] = "text"
    audio_media_id: int | None = None
    photo_media_ids: list[int] = Field(default_factory=list, max_length=10)
    # 부록 A의 공유 토글: true=24시간 공유 시작(활성이면 시각 유지), false=공유 취소, null=그대로
    share: bool | None = None


class ShareState(BaseModel):
    status: Literal["active", "expired"]
    shared_at: UTCDateTime
    expires_at: UTCDateTime
    remaining_seconds: int


class DiaryOut(BaseModel):
    date: date
    content: str
    emotion: str | None
    emotion_reason: str | None
    source: str
    audio_media_id: int | None
    photo_media_ids: list[int]
    char_count: int
    counts_for_room: bool  # 100자 이상이라 '시간의 방'에 들어가는지
    share: ShareState | None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class DiaryListOut(BaseModel):
    items: list[DiaryOut]
    next_cursor: str | None


# ---------------------------------------------------------------- 미디어
class MediaOut(_Out):
    id: int
    kind: str
    mime: str
    size_bytes: int
    diary_id: int | None
    created_at: UTCDateTime


class TranscribeOut(BaseModel):
    media_id: int
    text: str


# ---------------------------------------------------------------- 방 / 대화
class Progress(BaseModel):
    diary_count: int
    required: int
    total_chars: int
    required_chars: int
    progress: float  # 0~1, 편수·글자 수 중 더 덜 찬 쪽


class RoomOut(BaseModel):
    id: int
    status: str
    period_start: date | None
    period_end: date | None
    diary_count: int
    progress: Progress | None  # collecting 방만
    has_persona: bool
    built_at: UTCDateTime | None
    error_code: str | None
    created_at: UTCDateTime


class PersonaOut(BaseModel):
    profile: dict[str, Any]
    based_on: dict[str, Any]
    unmatched_evidence: list[str]
    unmatched_message: str | None
    built_at: UTCDateTime


class RoomDetailOut(RoomOut):
    diary_dates: list[date]
    persona: PersonaOut | None


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    mood: Mood = "평온"


class Evidence(BaseModel):
    date: date
    snippet: str


class ChatOut(BaseModel):
    reply: str
    mood: str
    evidence: list[Evidence]


class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str
    mood: str | None
    evidence: list[Evidence]
    created_at: UTCDateTime


class ChatHistoryOut(BaseModel):
    items: list[ChatMessageOut]
    max_turns: int


# ---------------------------------------------------------------- 설문
class SurveyIn(BaseModel):
    answers: dict[str, str] = Field(min_length=1)


class SurveyOut(BaseModel):
    answers: dict[str, str]
    temp_persona: dict[str, Any] | None
    temp_persona_status: str
    created_at: UTCDateTime


# ---------------------------------------------------------------- 커플 / 공유
class InviteOut(BaseModel):
    invite_code: str
    status: str


class AcceptIn(BaseModel):
    invite_code: str = Field(min_length=4, max_length=16)


class CoupleOut(BaseModel):
    status: Literal["none", "pending", "active"]
    invite_code: str | None = None
    partner_nickname: str | None = None
    connected_at: UTCDateTime | None = None


class ShareIn(BaseModel):
    diary_date: date
    media_ids: list[int] | None = Field(default=None, max_length=10)  # null이면 일기에 붙은 사진 전부


class ShareOut(BaseModel):
    id: int
    diary_date: date
    content: str
    emotion: str | None
    media_ids: list[int]
    shared_at: UTCDateTime
    expires_at: UTCDateTime
    remaining_seconds: int
    from_nickname: str | None = None


class EventOut(_Out):
    id: int
    type: str
    payload: dict | None
    created_at: UTCDateTime
    read_at: UTCDateTime | None
