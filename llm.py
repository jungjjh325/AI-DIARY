"""OpenAI 클라이언트와 모델 설정을 환경변수에서 읽는다."""
import os

MODEL_HELP = (
    "환경변수 OPENAI_MODEL이 설정되지 않았습니다.\n"
    ".env 파일에 OPENAI_MODEL=사용할_모델명 을 추가해 주세요. (.env.example 참고)"
)
KEY_HELP = (
    "환경변수 OPENAI_API_KEY가 설정되지 않았습니다.\n"
    ".env 파일에 OPENAI_API_KEY=본인의_키 를 추가해 주세요. (.env.example 참고)"
)


class ConfigError(RuntimeError):
    """필수 환경변수가 없을 때 발생한다."""


def config_problems() -> list[str]:
    """API 호출 전에 빠진 설정을 한국어 안내 목록으로 돌려준다. (빈 목록이면 정상)"""
    problems = []
    if not os.getenv("OPENAI_API_KEY", "").strip():
        problems.append(KEY_HELP)
    if not os.getenv("OPENAI_MODEL", "").strip():
        problems.append(MODEL_HELP)
    return problems


def get_model() -> str:
    model = os.getenv("OPENAI_MODEL", "").strip()
    if not model:
        raise ConfigError(MODEL_HELP)
    return model


def get_client():
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise ConfigError(KEY_HELP)
    from openai import OpenAI  # API를 실제로 쓸 때만 불러온다

    return OpenAI()
