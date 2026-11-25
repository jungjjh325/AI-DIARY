"""가입 설문 → 임시 인격 → 설문 채팅."""
import json

from tests.conftest import profile_json

API = "/api/v1"
ANSWERS = {"personality": "걱정 많은데 금방 털고 일어남", "worry": "취업", "goal": "토익 800"}


def test_survey_builds_temp_persona(client, auth, llm):
    assert client.get(f"{API}/survey", headers=auth).status_code == 404
    llm.replies.append(profile_json())
    r = client.post(f"{API}/survey", json={"answers": ANSWERS}, headers=auth)
    assert r.status_code == 202 and r.json()["temp_persona_status"] == "building"

    prompt = llm.calls[0]["messages"][0]["content"]
    assert "요즘 가장 큰 고민은 뭐예요?\n  취업" in prompt and "{{" not in prompt

    s = client.get(f"{API}/survey", headers=auth).json()
    assert s["temp_persona_status"] == "ready"
    p = s["temp_persona"]
    # 일기가 없으므로 근거 문장은 비우고 추정으로 표시
    assert p["기본_성향"]["말투"]["근거_문장"] == [] and p["기본_성향"]["생각하는_방식"]["추정"] is True
    assert p["사건_기록"] == [] and all(e["근거_문장"] == [] for e in p["감정_패턴"])


def test_survey_failure_and_validation(client, auth, llm):
    llm.replies.extend(["x", "y", "z"])
    client.post(f"{API}/survey", json={"answers": ANSWERS}, headers=auth)
    assert client.get(f"{API}/survey", headers=auth).json()["temp_persona_status"] == "failed"
    r = client.post(f"{API}/survey", json={"answers": {"hack": "x"}}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "unknown_question"
    r = client.post(f"{API}/survey", json={"answers": {"worry": "가" * 301}}, headers=auth)
    assert r.json()["error"]["code"] == "answer_too_long"


def test_survey_chat(client, auth, llm):
    r = client.post(f"{API}/survey/chat", json={"message": "안녕"}, headers=auth)
    assert r.status_code == 409
    llm.replies.append(profile_json())
    client.post(f"{API}/survey", json={"answers": ANSWERS}, headers=auth)
    llm.replies.append("안녕ㅋㅋ 나 요즘 토익 공부 중")
    r = client.post(f"{API}/survey/chat", json={"message": "안녕", "mood": "기쁨"}, headers=auth)
    assert r.json() == {"reply": "안녕ㅋㅋ 나 요즘 토익 공부 중", "mood": "기쁨", "evidence": []}
    call = llm.calls[-1]
    assert call["json_mode"] is False and "근거 일기 표시" not in call["messages"][0]["content"]
    hist = client.get(f"{API}/survey/chat", headers=auth).json()["items"]
    assert [m["content"] for m in hist] == ["안녕", "안녕ㅋㅋ 나 요즘 토익 공부 중"]
    client.delete(f"{API}/survey/chat", headers=auth)
    assert client.get(f"{API}/survey/chat", headers=auth).json()["items"] == []
    json.dumps(hist)  # 직렬화 가능
