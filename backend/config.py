"""백엔드 설정을 환경변수에서 읽는다. 키·시크릿은 코드에 두지 않는다."""
import os
from dataclasses import dataclass

REQUIRED = {
    "KAKAO_REST_API_KEY": "카카오디벨로퍼스 > 내 애플리케이션 > 앱 키의 REST API 키",
    "KAKAO_CLIENT_SECRET": "카카오 로그인 > 보안의 Client Secret 코드",
    "KAKAO_REDIRECT_URI": "카카오 로그인에 등록한 Redirect URI (예: http://localhost:8000/auth/kakao/callback)",
    "SESSION_SECRET": "세션 쿠키 서명용 임의의 긴 문자열 (예: python -c \"import secrets;print(secrets.token_urlsafe(32))\")",
}


class BackendConfigError(RuntimeError):
    """필수 환경변수가 없을 때 발생한다."""


@dataclass(frozen=True)
class Settings:
    kakao_rest_api_key: str
    kakao_client_secret: str
    kakao_redirect_uri: str
    session_secret: str
    frontend_url: str
    db_path: str
    cookie_secure: bool
    cookie_same_site: str


def config_problems() -> list[str]:
    """빠진 필수 설정을 한국어 안내 목록으로 돌려준다. (빈 목록이면 정상)"""
    return [
        f"환경변수 {name}이(가) 설정되지 않았습니다. → {help_text}"
        for name, help_text in REQUIRED.items()
        if not os.getenv(name, "").strip()
    ]


def load_settings() -> Settings:
    problems = config_problems()
    if problems:
        raise BackendConfigError("\n".join(problems) + "\n(.env.example 참고)")
    same_site = os.getenv("COOKIE_SAME_SITE", "lax").strip().lower()
    if same_site not in ("lax", "strict", "none"):
        raise BackendConfigError("COOKIE_SAME_SITE는 lax / strict / none 중 하나여야 합니다.")
    return Settings(
        kakao_rest_api_key=os.environ["KAKAO_REST_API_KEY"].strip(),
        kakao_client_secret=os.environ["KAKAO_CLIENT_SECRET"].strip(),
        kakao_redirect_uri=os.environ["KAKAO_REDIRECT_URI"].strip(),
        session_secret=os.environ["SESSION_SECRET"].strip(),
        # 로그인이 끝나면 돌아갈 프론트엔드 주소
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:3000").strip().rstrip("/"),
        db_path=os.getenv("DIARY_DB_PATH", "diary.db").strip(),
        # 배포(https)에서는 COOKIE_SECURE=true
        cookie_secure=os.getenv("COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes"),
        cookie_same_site=same_site,
    )
