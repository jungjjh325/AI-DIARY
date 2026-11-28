"""인격 생성 서비스 (2단계 stub — 구현 단계에서 채운다)."""

MAX_ATTEMPTS = 3


class ProfileBuildError(RuntimeError):
    """3번 시도해도 올바른 프로필을 받지 못했다."""


def request_profile(prompt, llm):
    raise NotImplementedError


def find_missing_evidence(profile, contents):
    raise NotImplementedError


def survey_prompt(answers, questions, survey_date):
    raise NotImplementedError


def neutralize_survey_profile(profile):
    raise NotImplementedError


def run_build(session_factory, llm, room_id):
    raise NotImplementedError
