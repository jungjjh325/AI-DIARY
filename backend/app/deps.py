"""공용 의존성."""
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.errors import AppError

# OpenAPI(/docs)에 Bearer 인증 방식을 노출한다. 오류 형식은 직접 만든다(auto_error=False).
bearer_scheme = HTTPBearer(auto_error=False, description="로그인 후 받은 access_token")


def require_bearer(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """Authorization: Bearer <토큰>을 요구한다.

    1단계(목)에서는 형식만 검사한다. 2단계에서 JWT 검증으로 교체한다.
    """
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials.strip():
        raise AppError(401, "UNAUTHORIZED", "로그인이 필요합니다.")
    return credentials.credentials.strip()
