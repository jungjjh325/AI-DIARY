# 타임룸(TimeRoom) 백엔드

FastAPI + SQLAlchemy 2 + Alembic + MySQL 8. 작업 지시서는 `../docs/TimeRoom_backend_v2.md`.

**현재 1단계:** `/health`를 뺀 모든 API는 목(mock)이다. 응답 헤더 `X-Mock: true`로 구분하고, 응답 모양은 실제 구현에서도 그대로 유지한다. 프론트는 `/docs`(또는 `/openapi.json`)를 계약서로 쓰면 된다.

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

http://127.0.0.1:8000/docs 에서 API 목록을 보고 바로 호출해 볼 수 있다. 인증이 필요한 경로는 오른쪽 위 **Authorize**에 아무 값이나 넣으면 된다(1단계는 형식만 검사).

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
- 인증: `Authorization: Bearer <access_token>`. 없거나 형식이 틀리면 401 `UNAUTHORIZED`.
- CORS: `.env`의 `CORS_ORIGINS`에 프론트 개발 서버 주소를 쉼표로 넣는다.
- `GET /meta`의 `emotion_reasons`, `survey_questions`는 팀 확정 전 임시값(`provisional: true`). 값은 `app/core/meta_values.py`.
