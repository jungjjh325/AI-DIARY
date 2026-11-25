"""프롬프트 템플릿 로딩/치환 (레포 루트 templates.py에서 이식).

프롬프트에 JSON 중괄호가 들어 있으므로 str.format 대신
{{이름}} 자리표시자를 str.replace로 치환한다.
"""
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"          # 원문 그대로 (수정 금지)
EXTRA_PROMPT_DIR = Path(__file__).resolve().parent / "prompts_extra"  # 백엔드에서 추가한 섹션


class TemplateError(ValueError):
    """치환되지 않은 자리표시자가 남아 있을 때 발생한다."""


def load_prompt(name: str) -> str:
    return (PROMPT_DIR / name).read_text(encoding="utf-8")


def load_extra_prompt(name: str) -> str:
    return (EXTRA_PROMPT_DIR / name).read_text(encoding="utf-8")


def render_template(template: str, values: dict[str, str]) -> str:
    """{{키}}를 값으로 바꾸고, 남은 {{가 있으면 에러를 낸다."""
    result = template
    for key, value in values.items():
        result = result.replace("{{" + key + "}}", str(value))
    if "{{" in result:
        start = result.index("{{")
        end = result.find("}}", start)
        leftover = result[start : end + 2] if end != -1 else result[start : start + 20]
        raise TemplateError(f"치환되지 않은 자리표시자가 남아 있습니다: {leftover}")
    return result
