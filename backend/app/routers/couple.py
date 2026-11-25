from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, utcnow
from app.errors import not_found
from app.models import Event, User
from app.schemas.api import AcceptIn, CoupleOut, EventOut, InviteOut, ShareIn, ShareOut
from app.security import get_current_user
from app.services import couple_service, diary_service, share_service

router = APIRouter(tags=["커플 · 공유"])


@router.post("/couple/invite", response_model=InviteOut, status_code=201)
def invite(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = couple_service.invite(db, user.id)
    return {"invite_code": c.invite_code, "status": c.status}


@router.post("/couple/accept", response_model=CoupleOut)
def accept(body: AcceptIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    couple_service.accept(db, user.id, body.invite_code)
    return get_couple(user, db)


@router.get("/couple", response_model=CoupleOut)
def get_couple(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = couple_service.current(db, user.id)
    if c is None:
        return {"status": "none"}
    if c.status == "pending":
        return {"status": "pending", "invite_code": c.invite_code if c.user_a == user.id else None}
    partner = db.get(User, c.partner_of(user.id))
    return {"status": "active", "partner_nickname": partner.nickname if partner else None, "connected_at": c.connected_at}


@router.delete("/couple", status_code=204)
def disconnect(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    couple_service.disconnect(db, user.id)
    return Response(status_code=204)


@router.post("/shares", response_model=ShareOut, status_code=201)
def create_share(body: ShareIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    diary = diary_service.get_diary(db, user.id, body.diary_date)
    if diary is None:
        raise not_found("일기")
    share = share_service.start_share(db, user.id, diary, body.media_ids)
    db.commit()
    return share_service.to_out(db, share)


@router.delete("/shares/{share_id}", status_code=204)
def delete_share(share_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    share_service.cancel_share(db, user.id, share_id)
    return Response(status_code=204)


@router.get("/shares/inbox", response_model=list[ShareOut])
def inbox(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return share_service.inbox(db, user.id)


@router.get("/shares/mine", response_model=list[ShareOut])
def mine(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return share_service.mine(db, user.id)


@router.get("/events", response_model=list[EventOut], tags=["알림"])
def events(unread_only: bool = False, limit: int = Query(default=50, ge=1, le=200),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Event).where(Event.user_id == user.id)
    if unread_only:
        q = q.where(Event.read_at.is_(None))
    return list(db.scalars(q.order_by(Event.id.desc()).limit(limit)))


@router.post("/events/{event_id}/read", status_code=204, tags=["알림"])
def read_event(event_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ev = db.get(Event, event_id)
    if ev is None or ev.user_id != user.id:
        raise not_found("알림")
    ev.read_at = ev.read_at or utcnow()
    db.commit()
    return Response(status_code=204)
