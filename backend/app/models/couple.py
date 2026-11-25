from datetime import date, datetime

from sqlalchemy import Column, Date, DateTime, Enum, ForeignKey, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow
from app.models.user import BigID


class Couple(Base):
    """한 사용자는 active/pending 커플을 동시에 1개만 (couple_service에서 보장)."""
    __tablename__ = "couples"
    id: Mapped[int] = mapped_column(BigID, primary_key=True, autoincrement=True)
    user_a: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)   # 초대한 사람
    user_b: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(Enum("pending", "active", "ended", name="couple_status"), default="pending")
    invite_code: Mapped[str | None] = mapped_column(String(16), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    def partner_of(self, user_id: int) -> int | None:
        return self.user_b if user_id == self.user_a else self.user_a


class Share(Base):
    """공유본. 원본 diaries와 분리해 본문을 복사해 둔다 (만료·해제 때 이것만 지운다)."""
    __tablename__ = "shares"
    id: Mapped[int] = mapped_column(BigID, primary_key=True, autoincrement=True)
    couple_id: Mapped[int] = mapped_column(ForeignKey("couples.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    diary_id: Mapped[int] = mapped_column(ForeignKey("diaries.id", ondelete="CASCADE"), index=True)
    diary_date: Mapped[date] = mapped_column(Date)
    content_snapshot: Mapped[str] = mapped_column(Text)
    emotion_snapshot: Mapped[str | None] = mapped_column(String(16), nullable=True)
    shared_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


share_media = Table(
    "share_media",
    Base.metadata,
    Column("share_id", ForeignKey("shares.id", ondelete="CASCADE"), primary_key=True),
    Column("media_id", ForeignKey("media.id", ondelete="CASCADE"), primary_key=True),
)
