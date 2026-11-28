"""LLM 인터페이스. 서비스는 이 인터페이스만 알고 제공자(OpenAI·가짜 등)는 모른다."""
from typing import Protocol


class LLMError(RuntimeError):
    """LLM 호출 실패·설정 누락 (메시지는 한국어)."""


class LLMClient(Protocol):
    def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False) -> str: ...
