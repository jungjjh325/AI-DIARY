"""대화 프롬프트 조립·응답 파싱 (2단계 stub — 구현 단계에서 채운다)."""

MAX_TURNS = 10


def build_system_prompt(profile, start, end, mood, today, diaries) -> str:
    raise NotImplementedError


def parse_reply(raw: str, allowed_dates: set[str]) -> tuple[str, list[str]]:
    raise NotImplementedError
