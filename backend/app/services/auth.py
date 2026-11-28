"""인증 서비스 (2단계 stub — 구현 단계에서 채운다)."""


def hash_password(pw):
    raise NotImplementedError


def verify_password(hash, pw):
    raise NotImplementedError


def create_access_token(user_id, settings, now):
    raise NotImplementedError


def decode_access_token(token, settings, now):
    raise NotImplementedError


def issue_tokens(db, user, settings, now):
    raise NotImplementedError


def rotate_refresh(db, raw_refresh, settings, now):
    raise NotImplementedError


def revoke_refresh(db, user, raw_refresh, now):
    raise NotImplementedError
