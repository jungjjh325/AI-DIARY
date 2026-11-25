"""LLM 공통 인터페이스. 구현체(OpenAI / Anthropic)는 LLM_PROVIDER로 고른다."""
import json
from abc import ABC, abstractmethod


class LLMError(RuntimeError):
    """API 호출 실패 (네트워크, 한도, 인증 등)."""


class LLMNotConfigured(RuntimeError):
    """키·모델명 환경변수가 없을 때."""


class LLMClient(ABC):
    @abstractmethod
    def complete(self, messages: list[dict], json_mode: bool = False) -> str:
        """messages: [{"role": "system"|"user"|"assistant", "content": str}] → 응답 텍스트.
        json_mode=True면 JSON만 출력하게 한다(파싱은 호출한 쪽에서)."""

    def json(self, prompt: str) -> str:
        """단일 프롬프트 → JSON 문자열 (프로필 생성용)."""
        return extract_json(self.complete([{"role": "user", "content": prompt}], json_mode=True))


def extract_json(text: str) -> str:
    """```json 코드블록이나 앞뒤 설명이 붙어 와도 첫 번째 JSON 객체만 꺼낸다.
    못 찾으면 원문을 그대로 돌려준다 (검증 단계에서 실패 처리)."""
    text = (text or "").strip()
    start = text.find("{")
    if start == -1:
        return text
    try:
        _, end = json.JSONDecoder().raw_decode(text[start:])
        return text[start : start + end]
    except json.JSONDecodeError:
        return text
