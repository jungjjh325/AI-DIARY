"""사용자별 하루 사용량 제한 (비용 보호). 날짜는 KST 기준."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.errors import AppError
from app.models import UsageCounter

KST = timedelta(hours=9)
LABELS = {"build": "인격 만들기", "chat": "대화"}


def consume(db: Session, user_id: int, kind: str) -> None:
    """한도를 넘으면 429. 넘지 않으면 1 올린다 (commit은 호출한 쪽에서)."""
    s = get_settings()
    limit = {"build": s.daily_build_limit, "chat": s.daily_chat_limit}[kind]
    day = (utcnow() + KST).date()
    row = db.scalar(select(UsageCounter).where(
        UsageCounter.user_id == user_id, UsageCounter.day == day, UsageCounter.kind == kind))
    if row is None:
        row = UsageCounter(user_id=user_id, day=day, kind=kind, count=0)
        db.add(row)
    if row.count >= limit:
        raise AppError(429, "daily_limit", f"오늘 {LABELS[kind]} 횟수({limit}번)를 다 썼어요. 내일 다시 해 주세요.")
    row.count += 1
    db.flush()
