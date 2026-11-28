"""가짜 LLM (2단계 stub — 구현 단계에서 채운다).

설계: responses를 차례로 돌려주고(Exception이면 raise, 다 쓰면 마지막 값 반복),
calls에 {"messages", "json_mode"}를 기록한다. 클래스 속성 SAMPLE_PROFILE_JSON을 둔다.
"""


class FakeLLM:
    def __init__(self, responses=None):
        raise NotImplementedError

    def complete(self, messages, *, json_mode=False):
        raise NotImplementedError
