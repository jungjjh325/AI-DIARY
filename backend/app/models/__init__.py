"""SQLAlchemy 모델 (지시서 §4). 문자셋 utf8mb4, 시각은 UTC로 저장한다."""
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# SQLite는 INTEGER PRIMARY KEY만 자동 증가하므로 variant를 둔다
BigId = BigInteger().with_variant(Integer, "sqlite")
LongText = Text().with_variant(MEDIUMTEXT(), "mysql")

EMOTIONS = ("기쁨", "슬픔", "화남", "불안", "평온")

MYSQL_OPTS = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _enum(*values: str, name: str) -> Enum:
    return Enum(*values, name=name, native_enum=False, create_constraint=False, length=20)


class Base(DeclarativeBase):
    pass


def _user_fk() -> ForeignKey:
    return ForeignKey("users.id", ondelete="CASCADE")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (MYSQL_OPTS,)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    nickname: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (MYSQL_OPTS,)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, _user_fk(), index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Diary(Base):
    __tablename__ = "diaries"
    __table_args__ = (UniqueConstraint("user_id", "diary_date", name="uq_diaries_user_date"), MYSQL_OPTS)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, _user_fk())
    diary_date: Mapped[date] = mapped_column(Date)
    content: Mapped[str] = mapped_column(LongText)
    emotion: Mapped[str] = mapped_column(_enum(*EMOTIONS, name="emotion"))
    emotion_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source: Mapped[str] = mapped_column(_enum("text", "voice", name="diary_source"), default="text")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Media(Base):
    __tablename__ = "media"
    __table_args__ = (MYSQL_OPTS,)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, _user_fk(), index=True)
    diary_id: Mapped[int | None] = mapped_column(
        BigId, ForeignKey("diaries.id", ondelete="SET NULL"), nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(_enum("photo", "audio", name="media_kind"))
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    mime: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Survey(Base):
    __tablename__ = "surveys"
    __table_args__ = (MYSQL_OPTS,)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, _user_fk(), unique=True)
    answers: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (UniqueConstraint("user_id", "kind", "seq", name="uq_rooms_user_kind_seq"), MYSQL_OPTS)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigId, _user_fk())
    kind: Mapped[str] = mapped_column(_enum("survey", "diary", name="room_kind"))
    seq: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(
        _enum("collecting", "ready", "building", "built", "failed", name="room_status"), default="collecting"
    )
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RoomDiary(Base):
    """방을 만들 때 복사해 둔 일기 사본. 이후 원본을 고쳐도 바뀌지 않는다."""
    __tablename__ = "room_diaries"
    __table_args__ = (MYSQL_OPTS,)
    room_id: Mapped[int] = mapped_column(BigId, ForeignKey("rooms.id", ondelete="CASCADE"), primary_key=True)
    # 원본 일기를 지우면 사본도 지운다 (지시서 §1)
    diary_id: Mapped[int] = mapped_column(BigId, ForeignKey("diaries.id", ondelete="CASCADE"), primary_key=True)
    diary_date: Mapped[date] = mapped_column(Date)
    content_snapshot: Mapped[str] = mapped_column(LongText)


class Persona(Base):
    __tablename__ = "personas"
    __table_args__ = (MYSQL_OPTS,)
    room_id: Mapped[int] = mapped_column(BigId, ForeignKey("rooms.id", ondelete="CASCADE"), primary_key=True)
    profile: Mapped[dict] = mapped_column(JSON)
    unmatched_evidence: Mapped[list] = mapped_column(JSON)
    built_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (Index("ix_chat_messages_room_created", "room_id", "created_at"), MYSQL_OPTS)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(BigId, ForeignKey("rooms.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(_enum("user", "assistant", name="chat_role"))
    content: Mapped[str] = mapped_column(LongText)
    mood: Mapped[str | None] = mapped_column(_enum(*EMOTIONS, name="emotion"), nullable=True)
    evidence_dates: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Couple(Base):
    __tablename__ = "couples"
    __table_args__ = (MYSQL_OPTS,)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(_enum("active", "ended", name="couple_status"), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CoupleMember(Base):
    """한 사람은 커플 1개. 해제 시 행을 삭제한다."""
    __tablename__ = "couple_members"
    __table_args__ = (MYSQL_OPTS,)
    user_id: Mapped[int] = mapped_column(BigId, _user_fk(), primary_key=True)
    couple_id: Mapped[int] = mapped_column(BigId, ForeignKey("couples.id", ondelete="CASCADE"), index=True)


class CoupleInvite(Base):
    __tablename__ = "couple_invites"
    __table_args__ = (MYSQL_OPTS,)
    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    inviter_id: Mapped[int] = mapped_column(BigId, _user_fk(), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Share(Base):
    __tablename__ = "shares"
    __table_args__ = (UniqueConstraint("diary_id", name="uq_shares_diary"), MYSQL_OPTS)
    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    couple_id: Mapped[int] = mapped_column(BigId, ForeignKey("couples.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[int] = mapped_column(BigId, _user_fk(), index=True)
    diary_id: Mapped[int] = mapped_column(BigId, ForeignKey("diaries.id", ondelete="CASCADE"))
    content_snapshot: Mapped[str] = mapped_column(LongText)
    shared_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class ShareMedia(Base):
    __tablename__ = "share_media"
    __table_args__ = (MYSQL_OPTS,)
    share_id: Mapped[int] = mapped_column(BigId, ForeignKey("shares.id", ondelete="CASCADE"), primary_key=True)
    media_id: Mapped[int] = mapped_column(BigId, ForeignKey("media.id", ondelete="CASCADE"), primary_key=True)
