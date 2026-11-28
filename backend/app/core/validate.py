"""일기 형식 검사 (2단계 stub — 원본 validate.py를 구현 단계에서 이식한다)."""


class DiaryFormatError(ValueError):
    """날짜 형식 오류, 빈 내용, 날짜 중복 등 일기 자체의 오류."""


def parse_diaries(text: str) -> list[dict]:
    raise NotImplementedError


def validate_diaries(raw, *, min_chars: int = 100, min_count: int = 1, min_total_chars: int = 0):
    raise NotImplementedError
