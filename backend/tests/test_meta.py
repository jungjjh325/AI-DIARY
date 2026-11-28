"""AC-009: /meta가 감정 목록·선택지·설문·고지 문구를 돌려준다."""

EMOTIONS = ["기쁨", "슬픔", "화남", "불안", "평온"]


def _get_meta(make_client):
    client = make_client()
    res = client.get("/api/v1/meta")  # 헤더 없음
    assert res.status_code == 200, res.text
    return res.json()


# AC-009: 헤더 없이 호출해도 200이고 emotions가 정확히 5개 감정이다 (순서 포함)
def test_ac_009_emotions_exact(make_client):
    meta = _get_meta(make_client)
    assert meta["emotions"] == EMOTIONS


# AC-009: emotion_reasons가 비어 있지 않다
def test_ac_009_emotion_reasons_not_empty(make_client):
    meta = _get_meta(make_client)
    reasons = meta["emotion_reasons"]
    assert reasons, "emotion_reasons가 비어 있음"


# AC-009: survey_questions가 비어 있지 않고 각 문항이 {id, text, kind(text|choice), choices} 모양이다
def test_ac_009_survey_questions_shape(make_client):
    meta = _get_meta(make_client)
    questions = meta["survey_questions"]
    assert isinstance(questions, list) and questions, "survey_questions가 비어 있음"
    ids = []
    for q in questions:
        assert {"id", "text", "kind", "choices"} <= set(q.keys()), q
        assert isinstance(q["text"], str) and q["text"].strip()
        assert q["kind"] in ("text", "choice")
        if q["kind"] == "choice":
            assert isinstance(q["choices"], list) and q["choices"], "선택형 문항에 선택지가 없음"
        ids.append(q["id"])
    assert len(ids) == len(set(ids)), "설문 문항 id가 중복됨"


# AC-009: 임시값이므로 provisional이 true다
def test_ac_009_provisional_true(make_client):
    meta = _get_meta(make_client)
    assert meta["provisional"] is True


# AC-009: notices에 "AI가 만든 모방"과 "외부 AI API" 문구가 들어 있다
def test_ac_009_notices_contain_required_phrases(make_client):
    meta = _get_meta(make_client)
    notices = meta["notices"]
    assert isinstance(notices, list) and notices
    assert all(isinstance(n, str) for n in notices)
    joined = "\n".join(notices)
    assert "AI가 만든 모방" in joined
    assert "외부 AI API" in joined


# AC-009 (실패 경로): /meta는 읽기 전용이다 — POST는 405 METHOD_NOT_ALLOWED 공통 에러 형식
def test_ac_009_meta_post_not_allowed(make_client, check_error):
    client = make_client()
    res = client.post("/api/v1/meta", json={})
    assert res.status_code == 405
    check_error(res.json(), "METHOD_NOT_ALLOWED")
