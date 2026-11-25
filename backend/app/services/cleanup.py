"""24시간 자동 삭제 잡 (§6). APScheduler가 5분마다 실행한다.

만료된 shares와 share_media(공유 사진 연결)를 지운다. 공유 사진은 원본 media를 참조하므로
원본 파일·원본 일기는 지우지 않는다 (상대가 못 보게 되는 것).
조회 쪽에서도 항상 expires_at > now 로 거르므로, 이 잡이 늦어도 만료본은 내려가지 않는다.
"""
import logging

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import SessionLocal, utcnow
from app.models import Share, share_media

log = logging.getLogger("timeroom.cleanup")


def purge_expired_shares(db: Session) -> int:
    now = utcnow()
    ids = list(db.scalars(select(Share.id).where(Share.expires_at <= now)))
    if not ids:
        return 0
    db.execute(delete(share_media).where(share_media.c.share_id.in_(ids)))
    db.execute(delete(Share).where(Share.id.in_(ids)))
    db.commit()
    return len(ids)


def run_cleanup_job() -> None:
    try:
        with SessionLocal() as db:
            n = purge_expired_shares(db)
        if n:
            log.info("만료된 공유본 %d개를 삭제했습니다.", n)
    except Exception:
        log.exception("공유본 정리 잡 실패")
