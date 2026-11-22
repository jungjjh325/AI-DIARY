"""Streamlit 데모 화면 테스트. 실제 API 대신 가짜 클라이언트를 쓴다."""
import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

import chat  # noqa: E402
import profile_builder  # noqa: E402
from tests.conftest import SAMPLE_PROFILE, FakeClient  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")
DISCLAIMER = "이 대화는 AI가 일기를 바탕으로 만든 모방이며 실제 과거의 내가 아닙니다."


@pytest.fixture
def app_env(monkeypatch, tmp_path):
    # 사용자 컴퓨터의 .env가 테스트에 섞이지 않게 막고, 결과 파일은 임시 폴더에 저장
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("DIARY_AI_DATA_DIR", str(tmp_path))
    # 앱이 Secrets를 환경변수로 옮기므로, 테스트가 끝나면 원래대로 지워지게 등록해 둔다
    for k in ("OPENAI_API_KEY", "OPENAI_MODEL", "APP_PASSWORD", "DIARY_AI_MODE"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def texts(elements):
    return " ".join(str(e.value) for e in elements)


def test_no_key_shows_guide_and_does_not_crash(app_env):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert DISCLAIMER in texts(at.warning)
    assert "OpenAI API 호출로만 전송" in texts(at.caption)

    at.button(key="sample").click().run()
    assert not at.exception
    assert "분석 조건을 만족합니다" in texts(at.success)
    assert "OPENAI_API_KEY" in texts(at.markdown) or "OPENAI_API_KEY" in texts(at.error)
    assert at.button(key="build").disabled  # 키가 없으면 프로필 버튼 비활성화


def test_manual_input_shows_shortage(app_env):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.radio(key="input_mode").set_value("직접 입력").run()
    at.text_area[0].set_value("가" * 150)
    at.button[1].click().run()  # 폼의 '일기 추가' 버튼 (0번은 샘플 버튼)
    assert "직접 입력한 일기 1편" in texts(at.caption)

    at.button(key="validate_manual").click().run()
    assert not at.exception
    err = texts(at.error)
    assert "유효 일기가 1편입니다" in err and "19편이 더 필요" in err
    assert "2,850자가 더 필요" in err


def test_full_demo_flow_with_fake_client(app_env, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    fake = FakeClient([json.dumps(SAMPLE_PROFILE, ensure_ascii=False)]
                      + [f"그때의 답{i}ㅋㅋ" for i in range(20)])
    monkeypatch.setattr(profile_builder, "get_client", lambda: fake)
    monkeypatch.setattr(chat, "get_client", lambda: fake)

    at = AppTest.from_file(APP, default_timeout=30).run()
    at.button(key="sample").click().run()
    at.button(key="build").click().run()
    assert not at.exception
    assert "프로필을 만들어" in texts(at.success)
    assert "정확히 일치하지 않는 근거 문장 1개" in texts(at.warning)
    assert (app_env / "profile.json").exists()
    assert (app_env / "my_diaries.json").exists()

    at.chat_input(key="chat_text").set_value("조별과제 기억나?").run()
    assert not at.exception
    assert "그때의 답0ㅋㅋ" in texts(at.markdown)

    # 대화 중 기분 변경 → 다음 호출의 system 프롬프트에 반영
    at.selectbox(key="mood").set_value("화남").run()
    at.chat_input(key="chat_text").set_value("지금 기분 어때?").run()
    assert "기분을 '화남'(으)로 바꿨어요" in texts(at.caption)
    system = fake.calls[-1]["messages"][0]["content"]
    assert "화남  ← 이 감정일 때의 말투로 말해." in system
    assert len(fake.calls[-1]["messages"]) == 1 + 2 + 1  # system + 이전 1턴 + 이번 질문


# ---------------------------------------------------------------- 웹 배포(클라우드) 모드
def cloud_app(secrets: dict) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=30)
    for k, v in secrets.items():
        at.secrets[k] = v
    return at.run()


def test_cloud_without_password_is_blocked(app_env):
    at = cloud_app({"DIARY_AI_MODE": "cloud", "OPENAI_API_KEY": "k", "OPENAI_MODEL": "m"})
    assert not at.exception
    assert "APP_PASSWORD를 꼭 넣어야" in texts(at.error)
    assert len(at.tabs) == 0  # 본 화면이 열리지 않음
    assert "서버에 파일로 저장하지 않습니다" in texts(at.caption)


def test_cloud_password_gate(app_env):
    at = cloud_app({"DIARY_AI_MODE": "cloud", "APP_PASSWORD": "pw1234",
                    "OPENAI_API_KEY": "k", "OPENAI_MODEL": "m"})
    assert len(at.tabs) == 0
    at.text_input[0].set_value("틀림")
    at.button[0].click().run()
    assert "비밀번호가 맞지 않아요" in texts(at.error)
    assert len(at.tabs) == 0

    at.text_input[0].set_value("pw1234")
    at.button[0].click().run()
    assert not at.exception
    assert len(at.tabs) == 3


def test_cloud_flow_writes_no_files_and_limits(app_env, monkeypatch):
    fake = FakeClient([json.dumps(SAMPLE_PROFILE, ensure_ascii=False) for _ in range(3)]
                      + [f"답{i}" for i in range(5)])
    monkeypatch.setattr(profile_builder, "get_client", lambda: fake)
    monkeypatch.setattr(chat, "get_client", lambda: fake)
    monkeypatch.setattr(profile_builder.Path, "write_text", _forbid_write)

    at = cloud_app({"DIARY_AI_MODE": "cloud", "APP_PASSWORD": "pw",
                    "OPENAI_API_KEY": "k", "OPENAI_MODEL": "m"})
    at.text_input[0].set_value("pw")
    at.button[0].click().run()
    at.button(key="sample").click().run()
    at.button(key="build").click().run()
    assert "profile.json을 내려받아 둘 수 있어요" in texts(at.success)
    for _ in range(3):  # 4번째 클릭은 무시돼야 함
        at.button(key="build").click().run()
    assert not at.exception
    assert sum("response_format" in c for c in fake.calls) == 3
    assert at.button(key="build").disabled
    assert "3번까지" in texts(at.warning)
    assert list(app_env.iterdir()) == []  # 서버에 아무 파일도 남기지 않음

    at.chat_input(key="chat_text").set_value("안녕").run()
    assert "답0" in texts(at.markdown)


def _forbid_write(self, *a, **k):
    raise AssertionError(f"클라우드 모드에서 파일을 쓰면 안 됩니다: {self}")
