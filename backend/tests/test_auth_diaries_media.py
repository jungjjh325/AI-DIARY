"""인증 · 일기 CRUD · /meta · 미디어 · 권한(404)."""
from app.stt import STTClient, get_stt
from app.main import app
from tests.conftest import PNG, signup

API = "/api/v1"


# ---------------------------------------------------------------- 인증
def test_signup_login_refresh_logout(client):
    signup(client, "a@example.com")
    r = client.post(f"{API}/auth/signup", json={"email": "A@example.com", "password": "password123", "nickname": "x"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"

    bad = client.post(f"{API}/auth/login", json={"email": "a@example.com", "password": "wrong-pass"})
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "invalid_credentials"

    tok = client.post(f"{API}/auth/login", json={"email": "a@example.com", "password": "password123"}).json()
    new = client.post(f"{API}/auth/refresh", json={"refresh_token": tok["refresh_token"]})
    assert new.status_code == 200
    # 회전: 이미 쓴 refresh 토큰은 다시 못 쓴다
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": tok["refresh_token"]}).status_code == 401

    rt = new.json()["refresh_token"]
    assert client.post(f"{API}/auth/logout", json={"refresh_token": rt}).status_code == 204
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": rt}).status_code == 401


def test_requires_token(client):
    r = client.get(f"{API}/diaries")
    assert r.status_code == 401
    assert r.json() == {"error": {"code": "unauthorized", "message": "로그인이 필요합니다."}}
    assert client.get(f"{API}/diaries", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_meta(client):
    m = client.get(f"{API}/meta").json()
    assert m["emotions"] == ["기쁨", "슬픔", "화남", "불안", "평온"]
    assert set(m["emotion_reasons"]) == set(m["emotions"])
    assert m["survey_questions"] and "외부 AI" in m["privacy_notice"] and "모방" in m["imitation_notice"]
    assert m["room_rule"]["min_valid_diaries"] == 10


# ---------------------------------------------------------------- 일기
def test_diary_upsert_same_date_updates(client, auth):
    r = client.put(f"{API}/diaries/2026-10-01", json={"content": "짧은 일기", "emotion": "기쁨",
                                                     "emotion_reason": "해낸 일이 있어서"}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["counts_for_room"] is False and body["share"] is None
    r2 = client.put(f"{API}/diaries/2026-10-01", json={"content": "고친 내용 " * 30}, headers=auth)
    assert r2.json()["counts_for_room"] is True and r2.json()["emotion"] is None
    items = client.get(f"{API}/diaries", headers=auth).json()["items"]
    assert len(items) == 1 and items[0]["content"].startswith("고친 내용")


def test_diary_validation(client, auth):
    r = client.put(f"{API}/diaries/2026-10-01", json={"content": "x", "emotion": "기쁨", "emotion_reason": "아무거나"}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_emotion_reason"
    r = client.put(f"{API}/diaries/2026-10-01", json={"content": "   "}, headers=auth)
    assert r.status_code == 422
    r = client.put(f"{API}/diaries/2999-01-01", json={"content": "미래"}, headers=auth)
    assert r.json()["error"]["code"] == "future_date"
    r = client.put(f"{API}/diaries/2026-13-01", json={"content": "x"}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_diary_list_pagination_and_delete(client, auth):
    for d in ("2026-10-01", "2026-10-02", "2026-10-03"):
        client.put(f"{API}/diaries/{d}", json={"content": d}, headers=auth)
    p1 = client.get(f"{API}/diaries?limit=2", headers=auth).json()
    assert [i["date"] for i in p1["items"]] == ["2026-10-03", "2026-10-02"] and p1["next_cursor"] == "2026-10-02"
    p2 = client.get(f"{API}/diaries?limit=2&cursor={p1['next_cursor']}", headers=auth).json()
    assert [i["date"] for i in p2["items"]] == ["2026-10-01"] and p2["next_cursor"] is None
    assert client.delete(f"{API}/diaries/2026-10-02", headers=auth).status_code == 204
    assert client.get(f"{API}/diaries/2026-10-02", headers=auth).status_code == 404


def test_other_users_diary_is_404(client, auth):
    client.put(f"{API}/diaries/2026-10-01", json={"content": "비밀"}, headers=auth)
    other = signup(client, "b@example.com")
    assert client.get(f"{API}/diaries/2026-10-01", headers=other).status_code == 404
    assert client.delete(f"{API}/diaries/2026-10-01", headers=other).status_code == 404
    assert client.get(f"{API}/diaries", headers=other).json()["items"] == []


# ---------------------------------------------------------------- 미디어
def test_photo_upload_and_access(client, auth, storage):
    r = client.post(f"{API}/media/photo", files={"file": ("a.png", PNG, "image/png")}, headers=auth)
    assert r.status_code == 201, r.text
    mid = r.json()["id"]
    got = client.get(f"{API}/media/{mid}", headers=auth)
    assert got.status_code == 200 and got.content == PNG and got.headers["content-type"] == "image/png"
    other = signup(client, "b@example.com")
    assert client.get(f"{API}/media/{mid}", headers=other).status_code == 404

    # 일기에 붙이기 → 남의 사진은 못 붙인다
    ok = client.put(f"{API}/diaries/2026-10-01", json={"content": "사진 일기", "photo_media_ids": [mid]}, headers=auth)
    assert ok.json()["photo_media_ids"] == [mid]
    bad = client.put(f"{API}/diaries/2026-10-01", json={"content": "남의 사진", "photo_media_ids": [mid]}, headers=other)
    assert bad.status_code == 400

    # 일기를 지우면 붙은 사진 파일도 지운다
    key = next(p for p in storage.base.rglob("*.png"))
    client.delete(f"{API}/diaries/2026-10-01", headers=auth)
    assert not key.exists()


def test_photo_rejects_fake_image_and_large(client, auth, monkeypatch):
    r = client.post(f"{API}/media/photo", files={"file": ("a.png", b"not an image", "image/png")}, headers=auth)
    assert r.status_code == 415
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "max_photo_bytes", 10)
    r = client.post(f"{API}/media/photo", files={"file": ("a.png", PNG, "image/png")}, headers=auth)
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"


def test_audio_upload_and_transcribe(client, auth):
    r = client.post(f"{API}/media/audio", files={"file": ("v.m4a", b"\x00\x01audio", "audio/mp4")}, headers=auth)
    assert r.status_code == 201
    mid = r.json()["id"]
    # 기본은 STT 미구현 → 501
    assert client.post(f"{API}/media/audio/{mid}/transcribe", headers=auth).status_code == 501

    class FakeSTT(STTClient):
        def transcribe(self, data, mime):
            assert data == b"\x00\x01audio" and mime == "audio/mp4"
            return "오늘은 말로 쓰는 일기"

    app.dependency_overrides[get_stt] = FakeSTT
    try:
        r = client.post(f"{API}/media/audio/{mid}/transcribe", headers=auth)
        assert r.json() == {"media_id": mid, "text": "오늘은 말로 쓰는 일기"}
        other = signup(client, "b@example.com")
        assert client.post(f"{API}/media/audio/{mid}/transcribe", headers=other).status_code == 404
    finally:
        app.dependency_overrides.pop(get_stt)
    bad = client.post(f"{API}/media/audio", files={"file": ("v.exe", b"MZ", "application/octet-stream")}, headers=auth)
    assert bad.status_code == 415


def test_delete_account_removes_everything(client, auth, storage):
    client.post(f"{API}/media/photo", files={"file": ("a.png", PNG, "image/png")}, headers=auth)
    client.put(f"{API}/diaries/2026-10-01", json={"content": "탈퇴 전 일기"}, headers=auth)
    assert list(storage.base.rglob("*.png"))
    assert client.delete(f"{API}/users/me", headers=auth).status_code == 204
    assert not list(storage.base.rglob("*.png"))
    assert client.get(f"{API}/users/me", headers=auth).status_code == 401
    # 같은 이메일로 다시 가입 가능
    signup(client)
