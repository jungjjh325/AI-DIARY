# TimeRoom 백엔드 1단계: 골격·설정·DB·에러 형식·목 API

## 배경/목표
작업 지시서 `docs/TimeRoom_backend_v2.md` §9 1단계. `backend/`에 FastAPI 백엔드 골격을 새로 만든다.
프론트가 병렬로 작업할 수 있도록 §5의 모든 경로를 **최종 응답 스키마 그대로** 예시 응답을 주는 목(mock)으로 먼저 만들고 `/docs`(OpenAPI)에 노출한다. 이후 단계에서 같은 스키마를 유지한 채 실제 구현으로 교체한다.

가정:
- 스택: Python 3.11+ / FastAPI / SQLAlchemy 2(동기) / Alembic / MySQL 8(드라이버 PyMySQL). 테스트는 기본 SQLite, `TEST_DATABASE_URL`을 주면 그 DB(MySQL)로도 실행한다.
- 첫 마이그레이션에 §4 테이블 14개를 모두 만든다(utf8mb4, 시각 UTC).
- 목 API도 인증이 필요한 경로는 `Authorization: Bearer <값>` 헤더 형식만 검사한다(토큰 내용은 검증하지 않음).
- `/meta`의 감정 이유 선택지·설문 문항은 지시서에 없어서 임시값을 쓰고 `provisional: true`로 표시한다. 값은 한 파일(`app/core/meta_values.py`)에 모은다.
- 모든 목 응답에는 `X-Mock: true` 헤더를 붙여 프론트가 목인지 구분할 수 있게 한다.
- 프론트 개발 서버용 CORS 허용 출처는 환경변수 `CORS_ORIGINS`(쉼표 구분)로 받는다.
- 기존 레포의 `AGENTS.md`(터미널 프로토타입 규칙)는 새 백엔드에 적용하지 않는다. 기존 프로토타입 파일은 수정하지 않는다.

## 범위 밖 (Non-goals)
- 실제 인증(가입·JWT 발급·argon2), 일기·방·대화·커플·공유의 실제 동작 (2단계 이후)
- `core` 이식(validate/templates/profile/prompts), LLM·STT·저장소 어댑터 (2단계 이후)
- 횟수 제한, 앱 Dockerfile, DEPLOY.md, 시드 데이터 (7단계)
- 이 환경에서 실제 MySQL 서버를 띄워 테스트하는 것 (docker-compose.yml만 제공)
- 푸시 알림

## 완료 조건
### AC-001: /health가 서버와 DB 상태를 돌려준다
- Given: 테스트 DB에 연결된 앱
- When: `GET /health`를 호출한다
- Then: 200과 `{"status": "ok", "db": "ok"}`를 돌려준다

### AC-002: 설정 기본값이 지시서 §1과 같고 환경변수로 바꿀 수 있다
- Given: 관련 환경변수가 없는 상태
- When: 설정 객체를 만든다
- Then: `ROOM_SIZE=10`, `MIN_CHARS_PER_DIARY=100`, `MIN_TOTAL_CHARS=0`, `AUTO_BUILD=True`이고 `OPENAI_MODEL`은 `None`이며, 환경변수 `ROOM_SIZE=5`를 주면 5가 된다

### AC-003: 없는 경로는 공통 에러 형식의 404를 돌려준다
- Given: 실행 중인 앱
- When: `GET /api/v1/없는경로`를 호출한다
- Then: 404와 `{"error": {"code": "NOT_FOUND", "message": <비어 있지 않은 한국어 문자열>}}`를 돌려준다

### AC-004: 입력 검증 실패는 공통 에러 형식의 422를 돌려준다
- Given: 유효한 Bearer 헤더
- When: `PUT /api/v1/diaries/2026-13-40`처럼 잘못된 날짜나, 감정 목록에 없는 `emotion`으로 요청한다
- Then: 422와 `{"error": {"code": "VALIDATION_ERROR", "message": <한국어 문자열>}}`를 돌려준다

### AC-005: 인증이 필요한 목 경로는 Bearer 헤더가 없으면 401
- Given: Authorization 헤더가 없거나 `Bearer ` 형식이 아닌 요청
- When: `GET /api/v1/rooms` 등 인증이 필요한 경로를 호출한다
- Then: 401과 `{"error": {"code": "UNAUTHORIZED", "message": <한국어 문자열>}}`를 돌려준다. `/auth/signup`, `/auth/login`, `/auth/refresh`, `/meta`, `/health`는 헤더 없이도 성공한다

### AC-006: §5의 모든 경로가 OpenAPI와 /docs에 노출된다
- Given: 실행 중인 앱
- When: `GET /openapi.json`과 `GET /docs`를 호출한다
- Then: `/docs`는 200이고, OpenAPI에 §5의 모든 (메서드, 경로) 조합이 `/api/v1` 접두사로 존재한다

### AC-007: 목 응답은 선언된 응답 스키마를 따르고 X-Mock 헤더를 가진다
- Given: 유효한 Bearer 헤더
- When: §5의 각 경로를 올바른 예시 입력으로 호출한다
- Then: 각 경로의 문서화된 성공 상태 코드(예: `POST /rooms/{id}/build`는 202, 삭제는 204)를 돌려주고, 본문이 OpenAPI에 선언된 응답 스키마를 통과하며, 헤더 `X-Mock: true`가 있다

### AC-008: 핵심 목 응답의 모양이 지시서와 같다
- Given: 유효한 Bearer 헤더
- When: `GET /api/v1/rooms`, `POST /api/v1/rooms/1/chat`, `GET /api/v1/shares/inbox`를 호출한다
- Then: 방 목록의 각 항목에 `status`(collecting|ready|building|built|failed)와 `progress: {count, required}`가 있고, 대화 응답은 `{reply, evidence: [{date, snippet}]}`이며, 공유 항목에 `shared_at`·`expires_at`이 있다

### AC-009: /meta가 감정 목록·선택지·설문·고지 문구를 돌려준다
- Given: 헤더 없는 요청
- When: `GET /api/v1/meta`를 호출한다
- Then: `emotions`가 정확히 `["기쁨", "슬픔", "화남", "불안", "평온"]`이고, `emotion_reasons`와 `survey_questions`가 비어 있지 않으며 `provisional: true`이고, `notices`에 "AI가 만든 모방"과 "외부 AI API" 문구가 들어 있다

### AC-010: Alembic 마이그레이션이 §4 테이블을 만들고 되돌린다
- Given: 빈 데이터베이스
- When: `alembic upgrade head` 후 `alembic downgrade base`를 실행한다
- Then: upgrade 후 §4의 테이블 14개가 모두 있고 `diaries(user_id, diary_date)`, `rooms(user_id, kind, seq)`, `shares(diary_id)` 유니크 제약이 걸려 있으며, downgrade 후에는 그 테이블이 모두 없다

### AC-011: CORS 허용 출처가 환경변수를 따른다
- Given: `CORS_ORIGINS=http://localhost:5173`으로 만든 앱
- When: `Origin: http://localhost:5173`과 `Origin: http://evil.example`로 각각 사전 요청(OPTIONS)을 보낸다
- Then: 앞의 요청에만 `Access-Control-Allow-Origin: http://localhost:5173`이 붙는다
