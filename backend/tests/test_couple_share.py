"""커플 연결 · 24시간 공유 · 만료 정리 · 연결 해제."""
from datetime import datetime, timedelta

import pytest
from freezegun import freeze_time

from app.db import SessionLocal
from app.models import Share, share_media
from app.services.cleanup import purge_expired_shares
from tests.conftest import PNG, signup

API = "/api/v1"
T0 = datetime(2027, 1, 1, 3, 0, 0)  # UTC (토큰 발급 시각보다 뒤여야 함)


@pytest.fixture
def pair(client):
    a = signup(client, "a@example.com", "가람")
    b = signup(client, "b@example.com", "보라")
    code = client.post(f"{API}/couple/invite", headers=a).json()["invite_code"]
    r = client.post(f"{API}/couple/accept", json={"invite_code": code}, headers=b)
    assert r.status_code == 200 and r.json()["status"] == "active" and r.json()["partner_nickname"] == "가람"
    return a, b


def _diary_with_photo(client, headers, date="2026-10-20"):
    mid = client.post(f"{API}/media/photo", files={"file": ("a.png", PNG, "image/png")}, headers=headers).json()["id"]
    client.put(f"{API}/diaries/{date}", json={"content": "오늘 같이 본 영화 최고", "emotion": "기쁨", "photo_media_ids": [mid]},
               headers=headers)
    return mid


def test_invite_rules(client):
    a = signup(client, "a@example.com")
    code = client.post(f"{API}/couple/invite", headers=a).json()["invite_code"]
    assert client.post(f"{API}/couple/invite", headers=a).json()["invite_code"] == code  # 같은 코드 재사용
    assert client.post(f"{API}/couple/accept", json={"invite_code": code}, headers=a).json()["error"]["code"] == "own_invite"
    assert client.get(f"{API}/couple", headers=a).json() == {"status": "pending", "invite_code": code,
                                                              "partner_nickname": None, "connected_at": None}
    b = signup(client, "b@example.com")
    client.post(f"{API}/couple/accept", json={"invite_code": code.lower()}, headers=b)
    c = signup(client, "c@example.com")
    # 한 번 쓴 코드는 못 쓰고, 이미 연결된 사람은 새 초대를 못 만든다
    assert client.post(f"{API}/couple/accept", json={"invite_code": code}, headers=c).status_code == 404
    assert client.post(f"{API}/couple/invite", headers=a).status_code == 409
    ev = client.get(f"{API}/events", headers=a).json()
    assert ev[0]["type"] == "couple_connected"


def test_share_requires_couple(client, auth):
    client.put(f"{API}/diaries/2026-10-20", json={"content": "혼자"}, headers=auth)
    r = client.post(f"{API}/shares", json={"diary_date": "2026-10-20"}, headers=auth)
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_couple"


def test_share_flow_and_24h_expiry(client, pair, storage):
    a, b = pair
    with freeze_time(T0) as clock:
        mid = _diary_with_photo(client, a)
        r = client.post(f"{API}/shares", json={"diary_date": "2026-10-20"}, headers=a)
        assert r.status_code == 201
        s = r.json()
        assert s["media_ids"] == [mid] and s["remaining_seconds"] == 24 * 3600
        assert s["shared_at"] == "2027-01-01T03:00:00Z" and s["expires_at"] == "2027-01-02T03:00:00Z"

        inbox = client.get(f"{API}/shares/inbox", headers=b).json()
        assert len(inbox) == 1 and inbox[0]["content"] == "오늘 같이 본 영화 최고" and inbox[0]["from_nickname"] == "가람"
        assert client.get(f"{API}/shares/inbox", headers=a).json() == []  # 내 공유는 내 inbox에 없음
        assert client.get(f"{API}/media/{mid}", headers=b).status_code == 200  # 상대는 공유된 사진만
        # 상대는 원본 일기를 못 읽는다
        assert client.get(f"{API}/diaries/2026-10-20", headers=b).status_code == 404
        # 제3자는 사진 접근 불가
        c = signup(client, "c@example.com")
        assert client.get(f"{API}/media/{mid}", headers=c).status_code == 404

        # 이미 활성인 공유를 다시 공유하면 시각 유지
        clock.tick(timedelta(hours=3))
        again = client.post(f"{API}/shares", json={"diary_date": "2026-10-20"}, headers=a).json()
        assert again["shared_at"] == s["shared_at"] and again["remaining_seconds"] == 21 * 3600
        d = client.get(f"{API}/diaries/2026-10-20", headers=a).json()
        assert d["share"]["status"] == "active" and d["share"]["remaining_seconds"] == 21 * 3600

        # 만료 1초 전/후 (정리 잡이 아직 안 돌았어도 조회에서 걸러진다)
        clock.move_to(T0 + timedelta(hours=24) - timedelta(seconds=1))
        assert len(client.get(f"{API}/shares/inbox", headers=b).json()) == 1
        clock.move_to(T0 + timedelta(hours=24))
        assert client.get(f"{API}/shares/inbox", headers=b).json() == []
        assert client.get(f"{API}/shares/mine", headers=a).json() == []
        assert client.get(f"{API}/media/{mid}", headers=b).status_code == 404
        assert client.get(f"{API}/diaries/2026-10-20", headers=a).json()["share"]["status"] == "expired"

        # 정리 잡: 공유본·공유 사진 연결만 지우고, 원본 일기·사진 파일은 유지
        with SessionLocal() as db:
            assert purge_expired_shares(db) == 1
            assert db.query(Share).count() == 0
            assert db.execute(share_media.select()).first() is None
        assert client.get(f"{API}/diaries/2026-10-20", headers=a).json()["content"] == "오늘 같이 본 영화 최고"
        assert client.get(f"{API}/media/{mid}", headers=a).content == PNG
        assert list(storage.base.rglob("*.png"))

        # 만료 후 다시 공유 → 새 시각
        clock.tick(timedelta(hours=1))
        re = client.post(f"{API}/shares", json={"diary_date": "2026-10-20"}, headers=a).json()
        assert re["shared_at"] == "2027-01-02T04:00:00Z"
        assert len(client.get(f"{API}/shares/inbox", headers=b).json()) == 1


def test_cleanup_keeps_active_shares(client, pair):
    a, b = pair
    with freeze_time(T0) as clock:
        for day in ("2026-10-20", "2026-10-21"):
            client.put(f"{API}/diaries/{day}", json={"content": day}, headers=a)
        client.post(f"{API}/shares", json={"diary_date": "2026-10-20"}, headers=a)
        clock.tick(timedelta(hours=12))
        client.post(f"{API}/shares", json={"diary_date": "2026-10-21"}, headers=a)
        clock.tick(timedelta(hours=13))
        with SessionLocal() as db:
            assert purge_expired_shares(db) == 1
        assert [s["diary_date"] for s in client.get(f"{API}/shares/inbox", headers=b).json()] == ["2026-10-21"]


def test_share_toggle_via_diary_save_and_cancel(client, pair):
    a, b = pair
    r = client.put(f"{API}/diaries/2026-10-20", json={"content": "처음", "share": True}, headers=a)
    assert r.json()["share"]["status"] == "active"
    # 공유 중 수정하면 공유본도 최신 내용으로 (프로토타입과 동일)
    client.put(f"{API}/diaries/2026-10-20", json={"content": "고침"}, headers=a)
    assert client.get(f"{API}/shares/inbox", headers=b).json()[0]["content"] == "고침"
    # 끄면 공유 취소
    r = client.put(f"{API}/diaries/2026-10-20", json={"content": "고침", "share": False}, headers=a)
    assert r.json()["share"] is None and client.get(f"{API}/shares/inbox", headers=b).json() == []
    # DELETE /shares/{id}: 주인만
    sid = client.post(f"{API}/shares", json={"diary_date": "2026-10-20"}, headers=a).json()["id"]
    assert client.delete(f"{API}/shares/{sid}", headers=b).status_code == 404
    assert client.delete(f"{API}/shares/{sid}", headers=a).status_code == 204
    assert client.get(f"{API}/shares/inbox", headers=b).json() == []
    assert client.get(f"{API}/events", headers=b).json()[0]["type"] == "share_received"


def test_share_only_photos_of_that_diary(client, pair):
    a, _ = pair
    _diary_with_photo(client, a)
    other_photo = client.post(f"{API}/media/photo", files={"file": ("b.png", PNG, "image/png")}, headers=a).json()["id"]
    r = client.post(f"{API}/shares", json={"diary_date": "2026-10-20", "media_ids": [other_photo]}, headers=a)
    assert r.status_code == 400
    r = client.post(f"{API}/shares", json={"diary_date": "2026-10-20", "media_ids": []}, headers=a)
    assert r.json()["media_ids"] == []


def test_disconnect_deletes_shares_keeps_diaries(client, pair):
    a, b = pair
    mid = _diary_with_photo(client, a)
    client.put(f"{API}/diaries/2026-10-21", json={"content": "보라 일기", "share": True}, headers=b)
    client.post(f"{API}/shares", json={"diary_date": "2026-10-20"}, headers=a)
    assert client.delete(f"{API}/couple", headers=b).status_code == 204

    with SessionLocal() as db:
        assert db.query(Share).count() == 0
    assert client.get(f"{API}/couple", headers=a).json()["status"] == "none"
    assert client.get(f"{API}/shares/inbox", headers=b).json() == []
    assert client.get(f"{API}/media/{mid}", headers=b).status_code == 404
    # 원본은 각자 남는다
    assert client.get(f"{API}/diaries/2026-10-20", headers=a).json()["share"] is None
    assert client.get(f"{API}/diaries/2026-10-21", headers=b).json()["content"] == "보라 일기"
    assert client.get(f"{API}/events", headers=a).json()[0]["type"] == "couple_ended"
    # 해제 뒤 새로 연결 가능
    code = client.post(f"{API}/couple/invite", headers=a).json()["invite_code"]
    assert client.post(f"{API}/couple/accept", json={"invite_code": code}, headers=b).status_code == 200


def test_account_deletion_disconnects_partner(client, pair):
    a, b = pair
    client.put(f"{API}/diaries/2026-10-20", json={"content": "x", "share": True}, headers=a)
    client.delete(f"{API}/users/me", headers=a)
    assert client.get(f"{API}/couple", headers=b).json()["status"] == "none"
    assert client.get(f"{API}/shares/inbox", headers=b).json() == []
