"""환경변수 설정. 키·비밀번호는 여기 기본값으로 두지 않고 환경변수(.env)로만 받는다."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- 서버/DB ---
    database_url: str = "sqlite:///./timeroom_dev.db"  # 운영: mysql+pymysql://user:pass@host:3306/timeroom?charset=utf8mb4
    cors_origins: list[str] = []
    scheduler_enabled: bool = True
    max_request_bytes: int = 30 * 1024 * 1024

    # --- 인증 ---
    jwt_secret: str = ""            # 필수. 비어 있으면 서버가 토큰을 발급하지 않는다.
    access_token_minutes: int = 30
    refresh_token_days: int = 30

    # --- 방(시간의 방) 생성 조건 (§0: 보고서 기준 10편, 설정값) ---
    min_valid_diaries: int = 10
    min_total_chars: int = 3000
    min_chars_per_diary: int = 100
    auto_build_persona: bool = False   # True면 방이 차는 즉시 인격 생성 (비용 주의)

    # --- LLM (§0: OpenAI | Anthropic) ---
    llm_provider: str = "openai"
    openai_api_key: str = ""
    openai_model: str = ""
    anthropic_api_key: str = ""
    anthropic_model: str = ""
    llm_max_tokens: int = 4096
    log_llm_raw_on_failure: bool = False  # True여도 DEBUG 레벨에만. 운영에선 끄기 (일기 내용 포함)

    # --- STT (§0: 논의 중 → 인터페이스만) ---
    stt_provider: str = "none"

    # --- 파일 저장소 ---
    storage_dir: str = "./storage_data"
    max_photo_bytes: int = 10 * 1024 * 1024
    max_audio_bytes: int = 25 * 1024 * 1024

    # --- 비용 보호 (사용자별 하루 횟수, KST 기준) ---
    daily_build_limit: int = 5
    daily_chat_limit: int = 200

    # --- 공유 ---
    share_hours: int = 24
    cleanup_interval_minutes: int = 5

    # --- 대화 ---
    chat_max_turns: int = 10
    evidence_snippet_chars: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
