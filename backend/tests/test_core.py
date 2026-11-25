"""core 이식 모듈: 일기 검증 · 템플릿 · 프롬프트 원문 유지 · JSON 추출."""
from pathlib import Path

import pytest

from app.core import templates
from app.core.templates import TemplateError, render_template
from app.core.validate import DiaryFormatError, validate_diaries
from app.llm import extract_json

REPO_ROOT = Path(__file__).resolve().parents[2]


def _d(date, n):
    return {"date": date, "content": "가" * n}


def test_short_diaries_excluded_with_numbers():
    r = validate_diaries([_d("2026-01-02", 150), _d("2026-01-01", 99), _d("2026-01-03", 100)], min_count=1, min_total_chars=0)
    assert r.excluded == [2]
    assert [d.date for d in r.valid] == ["2026-01-02", "2026-01-03"]  # 날짜순
    assert r.total_chars == 250 and r.ok


def test_format_errors():
    with pytest.raises(DiaryFormatError) as e:
        validate_diaries([_d("2026/01/01", 200), _d("2026-01-02", 0), _d("2026-01-03", 200), _d("2026-01-03", 200)],
                         min_count=1, min_total_chars=0)
    msg = str(e.value)
    assert "1번째 일기: 날짜 형식" in msg
    assert "2번째 일기: 내용이 비어" in msg
    assert "4번째 일기: 날짜 2026-01-03가 3번째 일기와 중복" in msg


def test_shortage_messages():
    r = validate_diaries([_d(f"2026-01-{i:02d}", 150) for i in range(1, 4)], min_count=10, min_total_chars=3000)
    assert not r.ok
    assert "유효 일기가 3편입니다. 최소 10편이 필요해서 7편이 더 필요합니다." in r.problems
    assert "유효 일기 글자 수 합계가 450자입니다. 최소 3,000자가 필요해서 2,550자가 더 필요합니다." in r.problems


def test_template_leftover_placeholder_errors():
    with pytest.raises(TemplateError, match=r"\{\{남은것\}\}"):
        render_template("안녕 {{이름}} {{남은것}}", {"이름": "나"})


def test_template_keeps_json_braces():
    # str.format이었다면 깨졌을 JSON 중괄호가 그대로 남아야 한다
    assert render_template('{"a": "{{x}}"}', {"x": "1"}) == '{"a": "1"}'


@pytest.mark.parametrize("name", ["chat_prompt.txt", "profile_prompt.txt"])
def test_prompts_are_verbatim_copies(name):
    assert templates.load_prompt(name) == (REPO_ROOT / "prompts" / name).read_text(encoding="utf-8")


def test_no_str_format_in_app():
    app_dir = Path(__file__).resolve().parents[1] / "app"
    offenders = [p for p in app_dir.rglob("*.py") if ".format(" in p.read_text(encoding="utf-8")]
    assert offenders == []


def test_extract_json():
    assert extract_json('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert extract_json('설명입니다 {"a": {"b": 2}} 끝') == '{"a": {"b": 2}}'
    assert extract_json("그냥 문장") == "그냥 문장"
