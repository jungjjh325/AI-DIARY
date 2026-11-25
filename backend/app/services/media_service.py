"""사진·음성 업로드 검증과 저장. 파일명은 서버가 UUID로 만든다."""
import uuid

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import Media
from app.storage import Storage

PHOTO_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
AUDIO_TYPES = {
    "audio/mp4": ".m4a", "audio/x-m4a": ".m4a", "audio/m4a": ".m4a", "audio/aac": ".aac",
    "audio/mpeg": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/webm": ".webm", "audio/ogg": ".ogg",
}


def sniff_image(data: bytes) -> str | None:
    """확장자/헤더만 믿지 않고 파일 앞부분(매직 넘버)으로 실제 형식을 확인한다."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def _read_limited(file: UploadFile, limit: int) -> bytes:
    chunks, size = [], 0
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > limit:
            raise AppError(413, "file_too_large", f"파일이 너무 커요. 최대 {limit // (1024 * 1024)}MB까지 올릴 수 있어요.")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise AppError(400, "empty_file", "빈 파일이에요.")
    return data


async def save_photo(db: Session, storage: Storage, user_id: int, file: UploadFile) -> Media:
    data = await _read_limited(file, get_settings().max_photo_bytes)
    mime = sniff_image(data)
    if mime is None or (file.content_type and file.content_type not in PHOTO_TYPES):
        raise AppError(415, "unsupported_type", "사진은 JPG, PNG, WEBP만 올릴 수 있어요.")
    return _store(db, storage, user_id, "photo", mime, PHOTO_TYPES[mime], data)


async def save_audio(db: Session, storage: Storage, user_id: int, file: UploadFile) -> Media:
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in AUDIO_TYPES:
        raise AppError(415, "unsupported_type", "음성은 m4a, aac, mp3, wav, webm, ogg만 올릴 수 있어요.")
    data = await _read_limited(file, get_settings().max_audio_bytes)
    return _store(db, storage, user_id, "audio", mime, AUDIO_TYPES[mime], data)


def _store(db: Session, storage: Storage, user_id: int, kind: str, mime: str, ext: str, data: bytes) -> Media:
    key = f"{user_id}/{kind}/{uuid.uuid4().hex}{ext}"
    storage.save(key, data)
    m = Media(user_id=user_id, kind=kind, storage_key=key, mime=mime, size_bytes=len(data))
    db.add(m)
    try:
        db.commit()
    except Exception:
        storage.delete(key)
        raise
    return m
