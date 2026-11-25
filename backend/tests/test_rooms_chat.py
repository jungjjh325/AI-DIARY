"""시간의 방 진행률 · 프로필 생성 · 대화(최근 10턴, 근거 일기)."""
import json

import pytest

from app.core.templates import TemplateError
from app.llm import LLMError
from tests.conftest import long_text, profile_json, signup, write_diaries

API = "/api/v1"


def rooms(client, headers):
    return client.get(f"{API}/rooms", headers=headers).json()


def ready_room(client, headers):
    return next(r for r in rooms(client, headers) if r["status"] != "collecting")


def build(client, headers, llm, *replies):
    llm.replies.extend(replies)
    room = ready_room(client, headers)
    r = client.post(f"{API}/rooms/{room['id']}/build", headers=headers)
    assert r.status_code == 202, r.text
    return client.get(f"{API}/rooms/{room['id']}", headers=headers).json()


# ---------------------------------------------------------------- 진행률
def test_progress_n_minus_1_then_n(client, auth):
    write_diaries(client, auth, 9)
    rs = rooms(client, auth)
    assert len(rs) == 1 and rs[0]["status"] == "collecting"
    assert rs[0]["progress"]["diary_count"] == 9 and rs[0]["progress"]["required"] == 10
    assert 0 < rs[0]["progress"]["progress"] < 1

    write_diaries(client, auth, 1, start_day=10)
    rs = rooms(client, auth)
    assert [r["status"] for r in rs] == ["collecting", "ready"]
    assert rs[0]["progress"]["diary_count"] == 0
    assert rs[1]["diary_count"] == 10 and rs[1]["period_start"] == "2026-10-01" and rs[1]["period_end"] == "2026-10-10"
    assert rs[1]["has_persona"] is False


def test_short_diaries_dont_count_and_char_threshold(client, auth):
    for i in range(1, 15):
        client.put(f"{API}/diaries/2026-10-{i:02d}", json={"content": "짧다" * 10}, headers=auth)  # 20자
    assert rooms(client, auth)[0]["progress"]["diary_count"] == 0
    # 100자 이상 10편이지만 합계 3,000자 미만이면 아직 방이 안 닫힌다
    for i in range(1, 11):
        client.put(f"{API}/diaries/2026-10-{i:02d}", json={"content": "가" * 150}, headers=auth)
    rs = rooms(client, auth)
    assert len(rs) == 1 and rs[0]["progress"]["diary_count"] == 10 and rs[0]["progress"]["total_chars"] == 1500
    assert rs[0]["progress"]["progress"] == 0.5


def test_delete_diary_lowers_progress_and_snapshot_is_stable(client, auth):
    write_diaries(client, auth, 12)
    rs = rooms(client, auth)
    assert rs[0]["progress"]["diary_count"] == 2
    client.delete(f"{API}/diaries/2026-10-12", headers=auth)
    assert rooms(client, auth)[0]["progress"]["diary_count"] == 1

    # 이미 닫힌 방은 스냅샷: 원본을 고치거나 지워도 방은 그대로
    room_id = ready_room(client, auth)["id"]
    client.put(f"{API}/diaries/2026-10-01", json={"content": "완전히 바뀐 내용 " * 20}, headers=auth)
    client.delete(f"{API}/diaries/2026-10-02", headers=auth)
    detail = client.get(f"{API}/rooms/{room_id}", headers=auth).json()
    assert detail["diary_count"] == 10 and len(detail["diary_dates"]) == 10
    # 고친 10-01은 이미 방에 들어간 일기라 다음 방으로 가지 않는다
    assert rooms(client, auth)[0]["progress"]["diary_count"] == 1


def test_other_users_room_is_404(client, auth, llm):
    write_diaries(client, auth, 10)
    room_id = ready_room(client, auth)["id"]
    other = signup(client, "b@example.com")
    assert client.get(f"{API}/rooms/{room_id}", headers=other).status_code == 404
    assert client.post(f"{API}/rooms/{room_id}/build", headers=other).status_code == 404
    assert client.post(f"{API}/rooms/{room_id}/chat", json={"message": "안녕"}, headers=other).status_code == 404
    assert client.get(f"{API}/rooms/{room_id}/chat", headers=other).status_code == 404


def test_collecting_room_cannot_build(client, auth):
    room = rooms(client, auth)[0]
    r = client.post(f"{API}/rooms/{room['id']}/build", headers=auth)
    assert r.status_code == 409 and r.json()["error"]["code"] == "room_not_ready"


# ---------------------------------------------------------------- 프로필 생성
def test_build_retries_invalid_json_then_succeeds(client, auth, llm):
    write_diaries(client, auth, 10)
    detail = build(client, auth, llm, "이건 JSON 아님", '{"기본_성향": {}}', profile_json())
    assert len(llm.calls) == 3 and all(c["json_mode"] for c in llm.calls)
    prompt = llm.calls[0]["messages"][0]["content"]
    assert "2026-10-01부터 2026-10-10까지 쓴 일기 10편" in prompt and "[2026-10-01]\n" in prompt and "{{" not in prompt
    assert detail["status"] == "ready" and detail["has_persona"]
    p = detail["persona"]
    assert p["based_on"]["count"] == 10 and p["based_on"]["dates"][0] == "2026-10-01"
    # 근거 문장 불일치 목록 저장 (프로필은 그대로)
    assert p["unmatched_evidence"] == ["이건 일기에 없는 문장이다."]
    assert "1개" in p["unmatched_message"]
    assert p["profile"]["기본_성향"]["말투"]["설명"] == "반말, ㅋㅋ를 자주 씀"


def test_build_fails_after_three_invalid(client, auth, llm, caplog):
    write_diaries(client, auth, 10)
    detail = build(client, auth, llm, "x", "y", '{"z": 1}')
    assert detail["status"] == "failed" and detail["error_code"] == "invalid_profile" and not detail["has_persona"]
    assert len(llm.calls) == 3
    # 일기 내용·원본 응답은 로그에 남지 않는다
    assert "붕어빵" not in caplog.text and '{"z": 1}' not in caplog.text


def test_build_llm_error_marks_failed_and_can_retry(client, auth, llm):
    write_diaries(client, auth, 10)
    assert build(client, auth, llm, LLMError("timeout"))["error_code"] == "llm_error"
    assert build(client, auth, llm, profile_json())["status"] == "ready"


def test_daily_build_limit(client, auth, llm, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "daily_build_limit", 1)
    write_diaries(client, auth, 10)
    build(client, auth, llm, profile_json())
    r = client.post(f"{API}/rooms/{ready_room(client, auth)['id']}/build", headers=auth)
    assert r.status_code == 429 and r.json()["error"]["code"] == "daily_limit"


# ---------------------------------------------------------------- 대화
@pytest.fixture
def built_room(client, auth, llm):
    write_diaries(client, auth, 10)
    detail = build(client, auth, llm, profile_json())
    llm.calls.clear()
    return detail["id"]


def say(client, auth, room_id, msg, mood="평온"):
    return client.post(f"{API}/rooms/{room_id}/chat", json={"message": msg, "mood": mood}, headers=auth)


def test_chat_returns_reply_and_valid_evidence_only(client, auth, llm, built_room):
    llm.replies.append(json.dumps({"reply": "붕어빵 진짜 맛있었지ㅋㅋ",
                                   "evidence_dates": ["2026-10-01", "2025-01-01", "2026-10-01", "2026-10-03"]},
                                  ensure_ascii=False))
    r = say(client, auth, built_room, "그때 뭐 먹었어?", mood="기쁨")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reply"] == "붕어빵 진짜 맛있었지ㅋㅋ" and body["mood"] == "기쁨"
    # 방 밖 날짜(2025-01-01)와 중복은 버린다
    assert [e["date"] for e in body["evidence"]] == ["2026-10-01", "2026-10-03"]
    assert body["evidence"][0]["snippet"] == long_text(1)[:60] + "…"

    system = llm.calls[0]["messages"][0]["content"]
    assert "기쁨  ← 이 감정일 때의 말투로 말해." in system
    assert "이 방의 일기 날짜: 2026-10-01, 2026-10-02" in system
    assert system.rstrip().endswith("설정 속의 '나'로서 답해.")
    assert llm.calls[0]["json_mode"] is True

    hist = client.get(f"{API}/rooms/{built_room}/chat", headers=auth).json()
    assert [m["role"] for m in hist["items"]] == ["user", "assistant"]
    assert [e["date"] for e in hist["items"][1]["evidence"]] == ["2026-10-01", "2026-10-03"]


def test_chat_non_json_reply_falls_back(client, auth, llm, built_room):
    llm.replies.append("음 잘 모르겠는데?")
    body = say(client, auth, built_room, "2030년에 뭐 했어?").json()
    assert body == {"reply": "음 잘 모르겠는데?", "mood": "평온", "evidence": []}


def test_chat_sends_only_last_10_turns(client, auth, llm, built_room):
    for i in range(12):
        llm.replies.append(json.dumps({"reply": f"답{i}", "evidence_dates": []}))
        say(client, auth, built_room, f"질문{i}")
    llm.replies.append(json.dumps({"reply": "마지막", "evidence_dates": []}))
    say(client, auth, built_room, "질문12")
    msgs = llm.calls[-1]["messages"]
    assert msgs[0]["role"] == "system"
    history = msgs[1:-1]
    assert len(history) == 20  # 10턴 = 질문+답 20개
    assert history[0]["content"] == "질문2" and history[-1]["content"] == "답11"
    assert msgs[-1] == {"role": "user", "content": "질문12"}
    # DB에는 전체 저장
    assert len(client.get(f"{API}/rooms/{built_room}/chat?limit=200", headers=auth).json()["items"]) == 26


def test_chat_llm_failure_is_not_recorded(client, auth, llm, built_room):
    llm.replies.append(LLMError("down"))
    r = say(client, auth, built_room, "안녕")
    assert r.status_code == 502 and r.json()["error"]["code"] == "llm_error"
    assert client.get(f"{API}/rooms/{built_room}/chat", headers=auth).json()["items"] == []


def test_chat_reset_and_requires_persona(client, auth, llm, built_room):
    llm.replies.append(json.dumps({"reply": "응", "evidence_dates": []}))
    say(client, auth, built_room, "안녕")
    assert client.delete(f"{API}/rooms/{built_room}/chat", headers=auth).status_code == 204
    assert client.get(f"{API}/rooms/{built_room}/chat", headers=auth).json()["items"] == []
    collecting = rooms(client, auth)[0]["id"]
    r = say(client, auth, collecting, "안녕")
    assert r.status_code == 409 and r.json()["error"]["code"] == "persona_not_ready"


def test_system_prompt_leftover_placeholder_errors(monkeypatch):
    from app.core.schemas_profile import Profile
    from app.services import chat_service
    from tests.conftest import SAMPLE_PROFILE

    monkeypatch.setattr(chat_service, "load_prompt", lambda name: "너는 {{시작날짜}} {{없는_자리}}")
    with pytest.raises(TemplateError):
        chat_service.build_system_prompt(Profile.model_validate(SAMPLE_PROFILE), "2026-10-01", "2026-10-10", "평온")


def test_auto_build_setting(client, auth, llm, monkeypatch):
    from app.config import get_settings
    from app.services import rooms_auto
    monkeypatch.setattr(get_settings(), "auto_build_persona", True)
    monkeypatch.setattr(rooms_auto, "build_llm", lambda: llm)
    llm.replies.append(profile_json())
    write_diaries(client, auth, 10)
    assert ready_room(client, auth)["has_persona"] is True
