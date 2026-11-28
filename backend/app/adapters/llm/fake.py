"""가짜 LLM. 테스트와 키 없는 프론트 개발(LLM_PROVIDER=fake)에서 쓴다."""
import json
from collections.abc import Sequence

_SAMPLE_PROFILE = {
    "기본_성향": {
        "말투": {"설명": "반말로 짧게 말하고 'ㅋㅋ'를 자주 쓴다", "자주_쓰는_표현": ["ㅋㅋ", "진짜"], "근거_문장": []},
        "관심사": {"설명": "산책과 동네 빵집, 요즘은 과제", "근거_문장": []},
        "생각하는_방식": {"설명": "걱정이 많지만 금방 털어낸다", "근거_문장": [], "추정": True},
    },
    "감정_패턴": [
        {"감정": "기쁨", "빈도": "자주", "주요_원인": ["날씨", "친구"], "이_감정일_때_말투": "느낌표와 ㅋㅋ가 많아진다",
         "근거_문장": []},
    ],
    "사건_기록": [],
    "반복되는_고민_바람": ["과제를 미루지 않기"],
    "이_시기에_모르는_것": ["회사 생활"],
}

_DEFAULT_REPLY = {"reply": "음 그건 잘 모르겠는데 ㅋㅋ 너는 요즘 어때?", "evidence_dates": []}


class FakeLLM:
    """responses를 차례로 돌려준다(Exception이면 raise, 다 쓰면 마지막 값 반복).

    responses가 없으면 기본값: system 메시지가 없는 요청(인격 생성)은 올바른 Profile JSON,
    system 메시지가 있는 요청(대화)은 {"reply", "evidence_dates": []}.
    """

    SAMPLE_PROFILE_JSON = json.dumps(_SAMPLE_PROFILE, ensure_ascii=False)

    def __init__(self, responses: Sequence[str | Exception] | None = None):
        self.responses = list(responses or [])
        self.calls: list[dict] = []
        self._index = 0

    def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False) -> str:
        self.calls.append({"messages": [dict(m) for m in messages], "json_mode": json_mode})
        if self.responses:
            value = self.responses[min(self._index, len(self.responses) - 1)]
            self._index += 1
        elif any(m.get("role") == "system" for m in messages):
            value = json.dumps(_DEFAULT_REPLY, ensure_ascii=False)
        else:
            value = self.SAMPLE_PROFILE_JSON
        if isinstance(value, Exception):
            raise value
        return value
