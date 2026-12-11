# 웹 백엔드 (FastAPI) — 카카오 로그인

동아리 앱을 웹으로 만들기 위한 백엔드입니다. 지금은 **카카오 로그인**만 들어 있습니다.
기존 Streamlit 데모(`app.py`)와 CLI는 그대로 두고, 이 폴더만 따로 실행합니다.

## 1. 카카오디벨로퍼스에서 직접 해야 할 설정
[카카오디벨로퍼스](https://developers.kakao.com) > 내 애플리케이션에서 (팀 대표 1명이 하고 나머지는 멤버로 초대)

1. **애플리케이션 추가** (앱 이름, 회사명은 동아리명으로 충분)
2. **앱 키**에서 `REST API 키` 확인 → `.env`의 `KAKAO_REST_API_KEY`
3. **플랫폼 > Web**에 사이트 도메인 등록 (로컬: `http://localhost:8000`, 프론트 주소도 함께)
4. **카카오 로그인 > 사용 설정**을 ON (꺼져 있으면 `KOE004` 에러)
5. **카카오 로그인 > Redirect URI**에 `http://localhost:8000/auth/kakao/callback` 등록
   (배포하면 `https://배포주소/auth/kakao/callback`도 추가, 다르면 `KOE006` 에러)
6. **카카오 로그인 > 보안**의 Client Secret 코드 확인 → `.env`의 `KAKAO_CLIENT_SECRET`
   (REST API 키는 Client Secret이 기본으로 켜져 있어 토큰 요청에 꼭 넣어야 함)
7. **카카오 로그인 > 동의항목**에서 `닉네임`, `프로필 사진`을 필수 또는 선택 동의로 설정 + 수집 목적 입력
   - 이 두 항목과 회원번호는 **비즈 앱 전환·검수 없이** 쓸 수 있습니다.
   - 이메일(`account_email`)은 비즈 앱이어야 해서 지금은 쓰지 않습니다.

## 2. 실행
```bash
pip install -r backend/requirements.txt
cp .env.example .env        # 아래 카카오/세션 값 채우기
uvicorn backend.main:app --reload    # 저장소 루트에서 실행
```
- API 문서: http://localhost:8000/docs
- 브라우저로 http://localhost:8000/auth/kakao/login 에 들어가면 카카오 로그인 화면이 뜹니다.

## 3. 환경변수 (`.env`)
| 이름 | 필수 | 설명 |
|---|---|---|
| `KAKAO_REST_API_KEY` | ✅ | 앱 키의 REST API 키 |
| `KAKAO_CLIENT_SECRET` | ✅ | 카카오 로그인 > 보안의 Client Secret |
| `KAKAO_REDIRECT_URI` | ✅ | 등록한 Redirect URI와 **완전히 같은** 값 |
| `SESSION_SECRET` | ✅ | 세션 쿠키 서명용 랜덤 문자열 (`python -c "import secrets;print(secrets.token_urlsafe(32))"`) |
| `FRONTEND_URL` | | 로그인 후 돌아갈 프론트 주소 (기본 `http://localhost:3000`) |
| `DIARY_DB_PATH` | | SQLite 파일 경로 (기본 `diary.db`) |
| `COOKIE_SECURE` | | https 배포에서는 `true` |
| `COOKIE_SAME_SITE` | | 기본 `lax`. 프론트와 백엔드 도메인이 완전히 다르면 `none` + `COOKIE_SECURE=true` |

키·시크릿은 `.env`에만 넣고 커밋하지 마세요 (`.gitignore`에 있음).

## 4. 로그인 흐름과 API
```
[프론트] "카카오로 로그인" 버튼 → GET /auth/kakao/login
   → 카카오 로그인/동의 화면 (kauth.kakao.com/oauth/authorize)
   → GET /auth/kakao/callback?code=...&state=...   (백엔드)
        state 확인 → code로 토큰 발급 → /v2/user/me로 회원번호·닉네임·사진 조회
        → users 테이블에 가입/갱신 → 세션 쿠키(diary_session) 발급
   → FRONTEND_URL/?login=success 로 이동  (실패하면 ?login_error=사유)
[프론트] GET /auth/me (credentials: "include") 로 로그인 사용자 확인
```

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/auth/kakao/login` | 카카오 로그인 화면으로 리다이렉트 |
| GET | `/auth/kakao/callback` | 카카오가 인가 코드를 돌려주는 곳 |
| GET | `/auth/me` | `{"id", "nickname", "profile_image"}`, 로그인 안 했으면 401 |
| POST | `/auth/logout` | 우리 서비스 로그아웃 (세션 삭제) |
| GET | `/health` | 서버 상태 확인 |

`login_error` 값: `access_denied`(사용자가 동의 취소), `invalid_state`(잘못된 요청), `kakao_failed`(카카오 토큰/정보 조회 실패)

프론트에서 부를 때:
```js
const res = await fetch("http://localhost:8000/auth/me", { credentials: "include" });
```

## 5. 설계 메모
- 카카오 access/refresh 토큰은 사용자 정보를 받은 뒤 저장하지 않습니다. 로그인 상태는 우리 세션 쿠키(14일)로만 관리합니다.
  나중에 카카오 API(메시지 등)를 더 쓰게 되면 그때 토큰 저장을 추가합니다.
- 로그아웃은 우리 서비스 세션만 지웁니다. 카카오계정 자체 로그아웃은 하지 않습니다.
- DB는 파이썬 기본 `sqlite3`. 일기·커플 연결 테이블은 팀 설계가 정해지면 추가합니다.

## 6. 테스트
```bash
pytest tests/test_backend_kakao.py
```
실제 카카오 서버는 부르지 않습니다 (가짜 응답 사용). `backend/requirements.txt`를 설치하지 않으면 이 테스트는 건너뜁니다.

참고 문서: [카카오 로그인 REST API](https://developers.kakao.com/docs/latest/ko/kakaologin/rest-api), [설정하기](https://developers.kakao.com/docs/ko/kakaologin/prerequisite), [동의항목](https://developers.kakao.com/docs/latest/ko/kakaologin/utilize)
