"""샘플 데이터 시드: 데모 계정을 만들고 레포의 samples/diaries.json을 일기로 넣는다.

사용법 (backend 폴더에서):
    python -m scripts.seed_samples --email demo@timeroom.app --password demo-password
"""
import argparse
import json
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User
from app.schemas.api import DiaryIn
from app.security import hash_password
from app.services import diary_service

DEFAULT_SAMPLES = Path(__file__).resolve().parents[2] / "samples" / "diaries.json"


def main() -> None:
    ap = argparse.ArgumentParser(description="데모 계정 + 샘플 일기 넣기")
    ap.add_argument("--email", default="demo@timeroom.app")
    ap.add_argument("--password", required=True, help="데모 계정 비밀번호 (8자 이상)")
    ap.add_argument("--nickname", default="데모")
    ap.add_argument("--samples", type=Path, default=DEFAULT_SAMPLES)
    args = ap.parse_args()
    if len(args.password) < 8:
        raise SystemExit("비밀번호는 8자 이상이어야 합니다.")

    items = json.loads(args.samples.read_text(encoding="utf-8-sig"))
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.lower()))
        if user is None:
            user = User(email=args.email.lower(), password_hash=hash_password(args.password), nickname=args.nickname)
            db.add(user)
            db.commit()
        closed_total = 0
        for it in items:
            _, closed = diary_service.upsert_diary(db, user.id, date.fromisoformat(it["date"]), DiaryIn(content=it["content"]))
            closed_total += len(closed)
    print(f"✅ {args.email} 계정에 일기 {len(items)}편을 넣었습니다. 새로 닫힌 방: {closed_total}개")


if __name__ == "__main__":
    main()
