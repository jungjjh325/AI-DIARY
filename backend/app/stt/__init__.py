"""음성 인식(STT) 어댑터. 방식이 아직 논의 중이라(§0) 인터페이스만 두고 구현체는 후속.

구현체를 추가하려면 STTClient를 상속해 transcribe를 만들고 get_stt()에 provider를 등록한다.
"""
from abc import ABC, abstractmethod

from app.config import get_settings
from app.errors import AppError


class STTError(RuntimeError):
    pass


class STTClient(ABC):
    @abstractmethod
    def transcribe(self, data: bytes, mime: str) -> str:
        """오디오 바이트 → 한국어 텍스트."""


def get_stt() -> STTClient:
    provider = get_settings().stt_provider.strip().lower()
    # TODO: 방식 확정 후 구현체 등록 (예: "openai" → Whisper 계열)
    raise AppError(
        501, "stt_not_configured",
        f"서버 음성 인식이 아직 준비되지 않았어요 (STT_PROVIDER={provider}). 기기 음성 인식을 사용해 주세요.",
    )
