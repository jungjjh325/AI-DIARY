from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow
from app.models.user import BigID

ROOM_STATUSES = ("collecting", "ready", "building", "failed")


class Room(Base):
    """시간의 방. collecting(모으는 중)은 사용자당 1개, 나머지는 스냅샷이 끝난 방."""
    __tablename__ = "rooms"
    id: Mapped[int] = mapped_column(BigID, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(Enum(*ROOM_STATUSES, name="room_status"), default="collecting")
    diary_count: Mapped[int] = mapped_column(Integer, default=0)
    total_chars: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[str | None] = mapped_column(String(32), nullable=True)  # 생성 실패 이유 (앱 안내용)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RoomDiary(Base):
    """방에 포함된 일기 스냅샷. 원본을 고치거나 지워도 방은 바뀌지 않는다."""
    __tablename__ = "room_diaries"
    __table_args__ = (UniqueConstraint("room_id", "diary_date"),)
    id: Mapped[int] = mapped_column(BigID, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    diary_id: Mapped[int | None] = mapped_column(ForeignKey("diaries.id", ondelete="SET NULL"), nullable=True, index=True)
    diary_date: Mapped[date] = mapped_column(Date)
    content_snapshot: Mapped[str] = mapped_column(Text)


class Persona(Base):
    __tablename__ = "personas"
    id: Mapped[int] = mapped_column(BigID, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), unique=True)
    profile: Mapped[dict] = mapped_column(JSON)
    built_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    based_on: Mapped[dict] = mapped_column(JSON)            # {count, start, end, dates[]}
    unmatched_evidence: Mapped[list] = mapped_column(JSON)  # 일기와 정확히 일치하지 않는 근거 문장


class ChatMessage(Base):
    """room_id가 NULL이면 설문 기반 임시 인격과의 대화."""
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(BigID, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=True, index=True)
    role: Mapped[str] = mapped_column(Enum("user", "assistant", name="chat_role"))
    content: Mapped[str] = mapped_column(Text)
    mood: Mapped[str | None] = mapped_column(String(16), nullable=True)
    evidence_dates: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
