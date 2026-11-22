"""테스트 공용 도구: 가짜 OpenAI 클라이언트와 샘플 프로필."""
from types import SimpleNamespace

import pytest

SAMPLE_PROFILE = {
    "기본_성향": {
        "말투": {"설명": "반말, ㅋㅋ와 ㅠㅠ를 자주 씀", "자주_쓰는_표현": ["ㅋㅋ", "ㅠㅠ"],
               "근거_문장": ["팥 붕어빵이 최고임 진짜."]},
        "관심사": {"설명": "토익, 운동", "근거_문장": ["헬스장 등록함!!"]},
        "생각하는_방식": {"설명": "걱정이 많지만 다시 일어섬", "근거_문장": ["이건 일기에 없는 문장이다."], "추정": True},
    },
    "감정_패턴": [
        {"감정": "불안", "빈도": "가끔", "주요_원인": ["취업"], "이_감정일_때_말투": "문장이 길어짐",
         "근거_문장": ["이러다 졸업하고 아무 데도 못 가면 어떡하지?"]}
    ],
    "사건_기록": [
        {"날짜": "2026-11-05", "사건": "헬스장 등록", "행동": "스쿼트", "감정": "뿌듯함", "함께한_사람": "트레이너 쌤"}
    ],
    "반복되는_고민_바람": ["토익 800"],
    "이_시기에_모르는_것": ["연애"],
}


class FakeClient:
    """chat.completions.create 호출을 흉내 내고, 준비된 응답을 차례로 돌려준다."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.replies.pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.fixture
def fake_client_factory():
    return FakeClient


@pytest.fixture(autouse=True)
def no_real_api(monkeypatch):
    """테스트에서 실제 키/모델이 쓰이지 않게 한다."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
