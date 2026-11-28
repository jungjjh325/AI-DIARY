"""LLM 어댑터. 새 제공자(예: Claude)는 LLMClient를 구현해 make_llm에 추가한다."""
from app.adapters.llm.base import LLMClient, LLMError

__all__ = ["LLMClient", "LLMError", "make_llm"]


def make_llm(settings) -> LLMClient:
    """LLM_PROVIDER에 따라 구현을 만든다 ("openai" | "fake")."""
    provider = (settings.LLM_PROVIDER or "").strip().lower()
    if provider == "fake":
        from app.adapters.llm.fake import FakeLLM

        return FakeLLM()
    if provider == "openai":
        from app.adapters.llm.openai_client import OpenAILLM

        return OpenAILLM(settings)
    raise ValueError(f"알 수 없는 LLM_PROVIDER입니다: {settings.LLM_PROVIDER!r} (openai 또는 fake)")
