"""회원 탈퇴: 모든 데이터와 파일을 지운다."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Media, User
from app.services import couple_service
from app.storage import Storage


def delete_account(db: Session, storage: Storage, user: User) -> None:
    if couple_service.current(db, user.id) is not None:
        couple_service.disconnect(db, user.id)  # 상대에게 해제 알림 + 공유본 삭제
    keys = list(db.scalars(select(Media.storage_key).where(Media.user_id == user.id)))
    db.delete(db.merge(user))  # 나머지 행은 FK ON DELETE CASCADE
    db.commit()
    for k in keys:
        storage.delete(k)
