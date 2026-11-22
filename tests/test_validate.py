from pathlib import Path

import pytest

from validate import DiaryFormatError, check_file, validate_diaries

SAMPLES = Path(__file__).resolve().parent.parent / "samples" / "diaries.json"


def make(n, length=200, start_day=1):
    return [{"date": f"2026-11-{start_day + i:02d}", "content": "가" * length} for i in range(n)]


def test_samples_pass():
    result = check_file(SAMPLES)
    assert result.ok
    assert len(result.valid) >= 20
    assert result.total_chars >= 3000
    assert result.start_date == "2026-11-01"
    assert result.end_date == "2026-11-20"


def test_sample_lengths_within_spec():
    result = check_file(SAMPLES)
    assert all(150 <= len(d.content) <= 300 for d in result.valid)


def test_short_diaries_excluded_with_numbers():
    raw = make(22)
    raw[2]["content"] = "짧은 일기"
    raw[5]["content"] = "나" * 99
    result = validate_diaries(raw)
    assert result.excluded == [3, 6]
    assert len(result.valid) == 20
    assert result.ok


def test_not_enough_diaries():
    result = validate_diaries(make(19))
    assert not result.ok
    assert any("1편이 더 필요" in p for p in result.problems)


def test_not_enough_chars():
    result = validate_diaries(make(20, length=120))  # 2,400자
    assert not result.ok
    assert any("600자가 더 필요" in p for p in result.problems)


def test_sorted_by_date():
    raw = list(reversed(make(20)))
    result = validate_diaries(raw)
    dates = [d.date for d in result.valid]
    assert dates == sorted(dates)


@pytest.mark.parametrize("bad", ["2026/11/01", "2026-13-01", "어제", ""])
def test_bad_date_is_error(bad):
    raw = make(20)
    raw[0]["date"] = bad
    with pytest.raises(DiaryFormatError, match="날짜 형식"):
        validate_diaries(raw)


def test_empty_content_is_error():
    raw = make(20)
    raw[4]["content"] = "   "
    with pytest.raises(DiaryFormatError, match="비어"):
        validate_diaries(raw)


def test_duplicate_date_is_error():
    raw = make(20)
    raw[7]["date"] = raw[0]["date"]
    with pytest.raises(DiaryFormatError, match="중복"):
        validate_diaries(raw)
