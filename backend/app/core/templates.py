"""프롬프트 템플릿 (2단계 stub — 원본 templates.py를 구현 단계에서 이식한다)."""
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"


class TemplateError(ValueError):
    """치환되지 않은 자리표시자가 남아 있을 때 발생한다."""


def load_prompt(name: str) -> str:
    raise NotImplementedError


def render_template(template: str, values: dict[str, str]) -> str:
    raise NotImplementedError
