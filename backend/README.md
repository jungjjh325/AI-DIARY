# 타임룸(TimeRoom) 백엔드

FastAPI + SQLAlchemy 2 + Alembic + MySQL 8. 작업 지시서는 `../docs/TimeRoom_backend_v2.md`.

**현재 2단계:** 인증·탈퇴·설문(임시 인격)·방·대화·`/meta`는 실제로 동작한다. 일기·미디어·커플·공유는 아직 목(mock)이고 응답 헤더 `X-Mock: true`로 구분한다(이 경로도 실제 로그인 토큰이 필요). 응답 모양은 실제 구현에서도 그대로 유지한다. 프론트는 `/docs`(또는 `/openapi.json`)를 계약서로 쓰면 된다.

## 실행

```bash
cd backend && pip install -r requirements-dev.txt
```

```bash
cp .env.example .env
```

MySQL을 쓸 때 (Docker 필요):

```bash
docker compose up -d
```

```bash
alembic upgrade head
```

```bash
uvicorn app.main:app --reload
```

http://127.0.0.1:8000/docs 에서 API 목록을 보고 바로 호출해 볼 수 있다. `POST /auth/signup`으로 가입해서 받은 `access_token`을 오른쪽 위 **Authorize**에 넣으면 인증이 필요한 경로도 호출할 수 있다.

`.env`에 `JWT_SECRET`은 꼭 넣는다(없으면 로그인 경로가 500 `SERVER_MISCONFIGURED`). OpenAI 키 없이 해 보려면 `LLM_PROVIDER=fake`.

MySQL 없이 해 보려면 `.env`의 `DATABASE_URL`을 지우면 `sqlite:///./timeroom.db`를 쓴다.

## 테스트

저장소 루트에서:

```bash
harness test
```

하네스 없이:

```bash
python3 -m pytest backend/tests -q -c backend/pytest.ini --rootdir=. --import-mode=importlib
```

MySQL로 테스트하려면 `TEST_DATABASE_URL=mysql+pymysql://...`를 주고 실행한다(빈 DB 사용).

## 프론트 연동 메모

- 기본 주소: `/api/v1`. 서버 상태: `/health`.
- 에러는 항상 `{"error": {"code": "...", "message": "한국어 안내"}}`. `code`로 분기하고 `message`는 그대로 보여 줘도 된다.
- 인증: `Authorization: Bearer <access_token>`. 없거나 무효하면 401 `UNAUTHORIZED`, 만료(30분)면 401 `TOKEN_EXPIRED` → `POST /auth/refresh`로 새 토큰을 받는다. refresh 토큰은 한 번 쓰면 폐기되고 새로 온다(14일). refresh도 401이면 다시 로그인.
- 설문: `PUT /survey`는 바로 응답하고 방은 `building`. `GET /rooms/{room_id}`를 몇 초마다 확인해 `built`가 되면 대화, `failed`면 `POST /rooms/{id}/build`로 다시 시도.
- 대화: `POST /rooms/{id}/chat` → `{reply, evidence}`. 방이 `built`가 아니면 409 `ROOM_NOT_READY`, AI 실패는 502 `LLM_ERROR`(다시 보내면 됨).
- CORS: `.env`의 `CORS_ORIGINS`에 프론트 개발 서버 주소를 쉼표로 넣는다.
- `GET /meta`의 `emotion_reasons`, `survey_questions`는 팀 확정 전 임시값(`provisional: true`). 값은 `app/core/meta_values.py`.
