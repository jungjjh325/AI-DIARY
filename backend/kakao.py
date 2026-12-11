"""카카오 로그인 REST API 호출.

흐름 (공식 문서: https://developers.kakao.com/docs/latest/ko/kakaologin/rest-api)
1. 인가 코드 받기: 사용자를 kauth.kakao.com/oauth/authorize 로 보낸다.
2. 토큰 받기: 받은 code로 kauth.kakao.com/oauth/token 에 POST.
3. 사용자 정보 가져오기: access_token으로 kapi.kakao.com/v2/user/me 호출.
우리 서비스는 회원번호(id)·닉네임·프로필 사진만 쓴다. (비즈 앱/검수 없이 쓸 수 있는 항목)
카카오 토큰은 사용자 정보를 받은 뒤 버리고, 로그인 상태는 우리 세션 쿠키로 관리한다.
"""
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

AUTHORIZE_URL = "https://kauth.kakao.com/oauth/authorize"
TOKEN_URL = "https://kauth.kakao.com/oauth/token"
USER_ME_URL = "https://kapi.kakao.com/v2/user/me"
TIMEOUT = 10.0


class KakaoAuthError(RuntimeError):
    """카카오 로그인 과정에서 실패했을 때 발생한다."""


@dataclass(frozen=True)
class KakaoUser:
    kakao_id: int
    nickname: str | None
    profile_image: str | None


def build_authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    """사용자를 보낼 카카오 인가 코드 요청 주소를 만든다."""
    query = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "state": state,  # CSRF 방지용, 콜백에서 같은 값인지 확인한다
    })
    return f"{AUTHORIZE_URL}?{query}"


class KakaoClient:
    def __init__(self, client_id: str, client_secret: str, redirect_uri: str,
                 http: httpx.Client | None = None):
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        # 테스트에서는 가짜 응답을 주는 httpx.Client를 넣는다
        self.http = http or httpx.Client(timeout=TIMEOUT)

    def exchange_code(self, code: str) -> str:
        """인가 코드를 access_token으로 바꾼다."""
        try:
            res = self.http.post(
                TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "client_id": self.client_id,
                    "redirect_uri": self.redirect_uri,
                    "code": code,
                    "client_secret": self.client_secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"},
            )
        except httpx.HTTPError as e:
            raise KakaoAuthError(f"카카오 토큰 요청에 실패했습니다: {e}") from e
        body = _json(res)
        if res.status_code != 200 or "access_token" not in body:
            raise KakaoAuthError(
                f"카카오 토큰 발급 실패 (HTTP {res.status_code}): "
                f"{body.get('error_code') or body.get('error')} {body.get('error_description', '')}".strip()
            )
        return body["access_token"]

    def get_user(self, access_token: str) -> KakaoUser:
        """access_token으로 회원번호·닉네임·프로필 사진을 가져온다."""
        try:
            res = self.http.get(USER_ME_URL, headers={"Authorization": f"Bearer {access_token}"})
        except httpx.HTTPError as e:
            raise KakaoAuthError(f"카카오 사용자 정보 요청에 실패했습니다: {e}") from e
        body = _json(res)
        if res.status_code != 200 or "id" not in body:
            raise KakaoAuthError(f"카카오 사용자 정보 조회 실패 (HTTP {res.status_code}): {body.get('msg', '')}".strip())
        # 동의하지 않은 항목은 응답에 없을 수 있다
        profile = (body.get("kakao_account") or {}).get("profile") or {}
        return KakaoUser(
            kakao_id=int(body["id"]),
            nickname=profile.get("nickname"),
            profile_image=profile.get("profile_image_url"),
        )

    def login(self, code: str) -> KakaoUser:
        return self.get_user(self.exchange_code(code))


def _json(res: httpx.Response) -> dict:
    try:
        data = res.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
