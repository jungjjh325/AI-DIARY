import json

import pytest

from chat import MOODS, ChatSession, build_system_prompt
from profile_builder import (
    ProfileBuildError, build_profile, build_profile_prompt, find_missing_evidence, format_diaries,
)
from schemas import Profile
from templates import TemplateError, load_prompt, render_template
from validate import check_file
from tests.conftest import SAMPLE_PROFILE
from tests.test_validate import SAMPLES


@pytest.fixture
def result():
    return check_file(SAMPLES)


@pytest.fixture
def profile():
    return Profile.model_validate(SAMPLE_PROFILE)


def test_render_leaves_json_braces():
    out = render_template('{"a": {{x}}}', {"x": "1"})
    assert out == '{"a": 1}'


def test_render_raises_on_leftover():
    with pytest.raises(TemplateError):
        render_template("{{x}} {{y}}", {"x": "1"})


def test_profile_prompt_fully_rendered(result):
    prompt = build_profile_prompt(result)
    assert "{{" not in prompt
    assert "2026-11-01부터 2026-11-20까지 쓴 일기 20편" in prompt
    assert '"기본_성향"' in prompt  # JSON 예시가 깨지지 않음
    assert prompt.rstrip().endswith(result.valid[-1].content)


def test_diary_format(result):
    text = format_diaries(result.valid[:2])
    assert text == f"[2026-11-01]\n{result.valid[0].content}\n\n[2026-11-02]\n{result.valid[1].content}"


@pytest.mark.parametrize("mood", MOODS)
def test_chat_prompt_fully_rendered(profile, mood):
    prompt = build_system_prompt(profile, "2026-11-01", "2026-11-20", mood, today="2026-11-22")
    assert "{{" not in prompt
    assert f"{mood}  ← 이 감정일 때의 말투로 말해." in prompt
    assert "지금은 2026-11-22이고" in prompt
    assert "트레이너 쌤" in prompt  # 한글이 이스케이프되지 않음


def test_prompt_files_only_use_known_placeholders():
    import re
    assert set(re.findall(r"\{\{(.+?)\}\}", load_prompt("profile_prompt.txt"))) == {
        "시작날짜", "끝날짜", "편수", "일기_전체_날짜순"}
    assert set(re.findall(r"\{\{(.+?)\}\}", load_prompt("chat_prompt.txt"))) == {
        "시작날짜", "끝날짜", "현재날짜", "프로필_기본_성향", "프로필_감정_패턴",
        "프로필_사건_기록", "프로필_반복되는_고민_바람", "프로필_이_시기에_모르는_것",
        "선택한_감정"}


def test_missing_evidence_detected(profile, result):
    missing = find_missing_evidence(profile, result.valid)
    assert missing == ["이건 일기에 없는 문장이다."]


def test_build_profile_with_mock(tmp_path, result, fake_client_factory, capsys):
    client = fake_client_factory([json.dumps(SAMPLE_PROFILE, ensure_ascii=False)])
    out = tmp_path / "profile.json"
    build_profile(result, output_path=out, client=client, model="test-model")

    saved = out.read_text(encoding="utf-8")
    assert "트레이너 쌤" in saved  # ensure_ascii=False
    assert Profile.model_validate_json(saved).사건_기록[0].날짜 == "2026-11-05"
    assert client.calls[0]["response_format"] == {"type": "json_object"}
    assert "정확히 일치하지 않는 근거 문장 1개 (표현이 바뀌었을 수 있음" in capsys.readouterr().out


def test_build_profile_retries_then_saves_error(tmp_path, monkeypatch, result, fake_client_factory):
    monkeypatch.chdir(tmp_path)
    client = fake_client_factory(["잘못된 응답", '{"기본_성향": {}}', "또 실패"])
    with pytest.raises(ProfileBuildError):
        build_profile(result, output_path=tmp_path / "profile.json", client=client, model="m")
    assert len(client.calls) == 3
    assert "또 실패" in (tmp_path / "profile_error.txt").read_text(encoding="utf-8")
    assert not (tmp_path / "profile.json").exists()


def test_build_profile_retry_succeeds(tmp_path, result, fake_client_factory):
    client = fake_client_factory(["{}", json.dumps(SAMPLE_PROFILE, ensure_ascii=False)])
    build_profile(result, output_path=tmp_path / "p.json", client=client, model="m")
    assert len(client.calls) == 2


def test_chat_keeps_last_10_turns_and_mood(profile, fake_client_factory):
    client = fake_client_factory([f"답{i}" for i in range(15)])
    session = ChatSession(profile, "2026-11-01", "2026-11-20", "기쁨", client=client, model="m")
    for i in range(15):
        session.send(f"질문{i}")
    msgs = client.calls[-1]["messages"]
    assert msgs[0]["role"] == "system"
    assert len(msgs) == 1 + 20 + 1  # system + 최근 10턴(20개) + 이번 질문
    assert msgs[1] == {"role": "user", "content": "질문4"}
    assert msgs[-1] == {"role": "user", "content": "질문14"}
    assert len(session.turns) == 10
    assert session.turns[0] == ("질문5", "답5")

    session.set_mood("슬픔")
    assert "슬픔  ← 이 감정일" in session.messages()[0]["content"]
    with pytest.raises(ValueError):
        session.set_mood("배고픔")


def test_missing_model_env_gives_korean_error():
    from llm import ConfigError, get_model
    with pytest.raises(ConfigError, match="OPENAI_MODEL"):
        get_model()


def test_chat_prompt_includes_worries_and_unknowns(profile):
    prompt = build_system_prompt(profile, "2026-11-01", "2026-11-20", "평온", today="2026-11-22")
    assert "{{프로필_반복되는_고민_바람}}" not in prompt
    assert "{{프로필_이_시기에_모르는_것}}" not in prompt
    # 값이 해당 섹션 바로 아래에 JSON으로 들어갔는지
    assert '[네가 반복해서 고민하고 바라던 것]\n[\n  "토익 800"\n]' in prompt
    assert '[네가 모르는 것 (일기에 한 번도 나오지 않은 영역)]\n[\n  "연애"\n]' in prompt
    assert "[네가 모르는 것]에 해당하는 질문도 지어내지 말고 모른다고 반응해." in prompt


def test_chat_prompt_new_placeholders_empty_lists(profile):
    empty = profile.model_copy(update={"반복되는_고민_바람": [], "이_시기에_모르는_것": []})
    prompt = build_system_prompt(empty, "2026-11-01", "2026-11-20", "평온", today="2026-11-22")
    assert "{{" not in prompt


@pytest.mark.parametrize("missing_key", ["프로필_반복되는_고민_바람", "프로필_이_시기에_모르는_것"])
def test_chat_prompt_errors_when_new_placeholder_not_filled(missing_key):
    values = {k: "x" for k in [
        "시작날짜", "끝날짜", "현재날짜", "프로필_기본_성향", "프로필_감정_패턴",
        "프로필_사건_기록", "프로필_반복되는_고민_바람", "프로필_이_시기에_모르는_것", "선택한_감정"]}
    del values[missing_key]
    with pytest.raises(TemplateError, match=missing_key):
        render_template(load_prompt("chat_prompt.txt"), values)


def test_mismatch_message_wording():
    from profile_builder import mismatch_message
    assert mismatch_message(3).startswith("일기 본문과 정확히 일치하지 않는 근거 문장 3개 (표현이 바뀌었을 수 있음")


def test_create_profile_without_files(tmp_path, monkeypatch, result, fake_client_factory):
    from profile_builder import create_profile
    monkeypatch.chdir(tmp_path)
    ok = fake_client_factory([json.dumps(SAMPLE_PROFILE, ensure_ascii=False)])
    profile, missing = create_profile(result, output_path=None, client=ok, model="m", error_path=None)
    assert profile.사건_기록 and missing == ["이건 일기에 없는 문장이다."]

    bad = fake_client_factory(["x", "y", "z"])
    with pytest.raises(ProfileBuildError) as e:
        create_profile(result, output_path=None, client=bad, model="m", error_path=None)
    assert "저장했습니다" not in str(e.value)
    assert list(tmp_path.iterdir()) == []
