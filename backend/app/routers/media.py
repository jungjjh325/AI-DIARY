from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError, not_found
from app.models import Diary, Media, User
from app.schemas.api import MediaOut, TranscribeOut
from app.security import get_current_user
from app.services import media_service, share_service
from app.storage import Storage, get_storage
from app.stt import STTClient, STTError, get_stt

router = APIRouter(tags=["미디어"])


@router.post("/media/photo", response_model=MediaOut, status_code=201)
async def upload_photo(file: UploadFile = File(...), user: User = Depends(get_current_user),
                       db: Session = Depends(get_db), storage: Storage = Depends(get_storage)):
    return await media_service.save_photo(db, storage, user.id, file)


@router.post("/media/audio", response_model=MediaOut, status_code=201)
async def upload_audio(file: UploadFile = File(...), user: User = Depends(get_current_user),
                       db: Session = Depends(get_db), storage: Storage = Depends(get_storage)):
    return await media_service.save_audio(db, storage, user.id, file)


def _own(db: Session, user_id: int, media_id: int, kind: str | None = None) -> Media:
    m = db.get(Media, media_id)
    if m is None or m.user_id != user_id or (kind and m.kind != kind):
        raise not_found("파일")
    return m


@router.post("/media/audio/{media_id}/transcribe", response_model=TranscribeOut)
def transcribe(media_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db),
               storage: Storage = Depends(get_storage), stt: STTClient = Depends(get_stt)):
    m = _own(db, user.id, media_id, "audio")
    try:
        text = stt.transcribe(storage.read(m.storage_key), m.mime)
    except STTError:
        raise AppError(502, "stt_failed", "음성을 글로 바꾸지 못했어요. 다시 시도해 주세요.")
    return {"media_id": m.id, "text": text}


@router.get("/media/{media_id}")
def get_media(media_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db),
              storage: Storage = Depends(get_storage)):
    """소유자, 또는 활성 공유 중인 연인만. 그 외에는 존재 여부도 알리지 않는다(404)."""
    m = db.get(Media, media_id)
    if m is None:
        raise not_found("파일")
    if m.user_id != user.id and not (m.kind == "photo" and share_service.partner_can_view_media(db, user.id, m)):
        raise not_found("파일")
    try:
        data = storage.read(m.storage_key)
    except FileNotFoundError:
        raise not_found("파일")
    return Response(content=data, media_type=m.mime,
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.delete("/media/{media_id}", status_code=204)
def delete_media(media_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                 storage: Storage = Depends(get_storage)):
    m = _own(db, user.id, media_id)
    key = m.storage_key
    db.execute(update(Diary).where(Diary.audio_media_id == m.id).values(audio_media_id=None))
    db.delete(m)
    db.commit()
    storage.delete(key)
    return Response(status_code=204)
