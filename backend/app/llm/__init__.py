"""get_llm(): FastAPI 의존성. 테스트에서는 dependency_overrides로 가짜 클라이언트를 넣는다."""
from app.config import get_settings
from app.errors import AppError
from app.llm.base import LLMClient, LLMError, LLMNotConfigured, extract_json

__all__ = ["LLMClient", "LLMError", "LLMNotConfigured", "extract_json", "get_llm", "build_llm"]


def build_llm() -> LLMClient:
    s = get_settings()
    provider = s.llm_provider.strip().lower()
    if provider == "openai":
        if not s.openai_api_key or not s.openai_model:
            raise LLMNotConfigured("OPENAI_API_KEY / OPENAI_MODEL 환경변수가 필요합니다.")
        from app.llm.openai_client import OpenAIClient
        return OpenAIClient(s.openai_api_key, s.openai_model, s.llm_max_tokens)
    if provider == "anthropic":
        if not s.anthropic_api_key or not s.anthropic_model:
            raise LLMNotConfigured("ANTHROPIC_API_KEY / ANTHROPIC_MODEL 환경변수가 필요합니다.")
        from app.llm.anthropic_client import AnthropicClient
        return AnthropicClient(s.anthropic_api_key, s.anthropic_model, s.llm_max_tokens)
    raise LLMNotConfigured(f"LLM_PROVIDER는 openai 또는 anthropic이어야 합니다 (현재: {provider!r}).")


def get_llm() -> LLMClient:
    try:
        return build_llm()
    except LLMNotConfigured:
        raise AppError(503, "llm_not_configured", "AI 기능이 아직 설정되지 않았어요. 관리자에게 알려 주세요.")
