"""설정 stub. 구현 단계에서 pydantic-settings 기반 Settings로 교체한다."""


class Settings:
    """환경변수 → 설정 (stub)."""

    def __init__(self, *args, **kwargs):
        raise NotImplementedError


def get_settings() -> Settings:
    raise NotImplementedError
