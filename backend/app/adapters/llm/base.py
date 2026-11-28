"""LLM 인터페이스 (2단계 stub — 구현 단계에서 채운다)."""
from typing import Protocol


class LLMError(RuntimeError):
    """LLM 호출 실패·설정 누락 (메시지는 한국어)."""


class LLMClient(Protocol):
    def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False) -> str: ...
