# 설계: TimeRoom 백엔드 1단계

## 구조

```
backend/
  pytest.ini  requirements.txt  requirements-dev.txt  .env.example  docker-compose.yml  alembic.ini
  AGENTS.md  CLAUDE.md            # 새 백엔드용 에이전트 규칙 (기존 루트 AGENTS.md 대신)
  app/
    main.py      # create_app(), app
    config.py    # Settings
    db.py        # 엔진·세션
    deps.py      # require_bearer (목 단계: 헤더 형식만)
    errors.py    # AppError, 예외 처리기 등록
    mock.py      # X-Mock 헤더 부착 도우미
    core/meta_values.py   # 감정·감정 이유·설문 문항·고지 문구 (임시값 포함)
    models/      # SQLAlchemy 모델 (§4)
    schemas/     # 요청·응답 pydantic 모델 = 프론트 계약
    routers/     # auth, users, meta, survey, diaries, media, rooms, couple, shares, health
    services/ adapters/   # 빈 패키지 (2단계 이후)
  alembic/ env.py  versions/0001_initial.py
  tests/
```

- 라우터는 입출력만. 1단계 라우터는 `schemas`의 응답 모델로 고정 예시 값을 만들어 돌려준다.
- 하네스 테스트 명령은 저장소 루트에서 `backend/tests`만 실행한다(`harness.yaml`). 기존 프로토타입 `tests/`와 섞이지 않게 `--import-mode=importlib`, `pythonpath = .`(backend 기준)을 쓴다.

## 모듈

| 모듈 | 책임 |
|---|---|
| `app.config` | 환경변수 → `Settings`. 비밀값은 환경변수만, 기본값 없음 |
| `app.db` | `make_engine(url)`, `make_session_factory(engine)`, `get_db` 의존성 |
| `app.errors` | 모든 에러를 `{"error": {"code", "message"}}`로 통일 |
| `app.deps` | `require_bearer`: 헤더가 `Bearer <비어 있지 않은 값>`이 아니면 401 |
| `app.mock` | `MOCK_HEADERS = {"X-Mock": "true"}` 및 라우터용 의존성 `mark_mock(response)` |
| `app.routers.*` | §5 경로 30개, 목 응답 |
| `app.models` | §4 테이블 14개, `Base.metadata` |

## 인터페이스

```python
# app/config.py
class Settings(BaseSettings):          # pydantic-settings, env_file=".env"
    DATABASE_URL: str = "sqlite:///./timeroom.db"   # 운영은 mysql+pymysql://...?charset=utf8mb4
    ROOM_SIZE: int = 10
    MIN_CHARS_PER_DIARY: int = 100
    MIN_TOTAL_CHARS: int = 0
    AUTO_BUILD: bool = True
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str | None = None     # 기본값 없음
    JWT_SECRET: str | None = None       # 2단계에서 필수화
    CORS_ORIGINS: list[str] = []        # 환경변수는 쉼표 구분 문자열 "a,b"
def get_settings() -> Settings

# app/main.py
def create_app(settings: Settings | None = None) -> FastAPI   # app.state.settings, app.state.engine
app = create_app()

# app/errors.py
class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str): ...
def register_error_handlers(app: FastAPI) -> None
#  - 404(라우트 없음) → NOT_FOUND, 405 → METHOD_NOT_ALLOWED
#  - RequestValidationError → 422 VALIDATION_ERROR (message: "입력값이 올바르지 않습니다: <필드>")
#  - 그 밖의 HTTPException → HTTP_<status>, 처리 안 된 예외 → 500 INTERNAL_ERROR
#  - 에러 응답에도 상세 원문(본문·스택)은 넣지 않는다

# app/deps.py
def require_bearer(authorization: str | None = Header(None)) -> str   # 토큰 문자열 반환, 실패 시 AppError(401, "UNAUTHORIZED", "로그인이 필요합니다.")
```

HTTP (`/health`만 루트, 나머지는 `/api/v1`). 🔓=헤더 불필요, 나머지는 Bearer 필요.

| 메서드·경로 | 성공 | 요청 | 응답 모델 |
|---|---|---|---|
| GET /health 🔓 | 200 | | `{status, db}` |
| POST /auth/signup 🔓 | 201 | `{email, password(8자+), nickname}` | `TokenPair{access_token, refresh_token, token_type="bearer", user: User}` |
| POST /auth/login 🔓 | 200 | `{email, password}` | `TokenPair` |
| POST /auth/refresh 🔓 | 200 | `{refresh_token}` | `TokenPair` |
| POST /auth/logout | 204 | `{refresh_token}` | 없음 |
| DELETE /users/me | 204 | | 없음 |
| GET /meta 🔓 | 200 | | `Meta{emotions, emotion_reasons, survey_questions:[{id, text, kind(text|choice), choices}], notices:[str], provisional}` |
| PUT /survey | 200 | `{answers: {문항id: 값}}` | `SurveyOut{answers, created_at, room_id}` |
| GET /survey | 200 | | `SurveyOut` |
| PUT /diaries/{date} | 200 | `DiaryIn{content(1자+), emotion(Emotion), emotion_reason, source(text|voice), media_ids:[int]}` | `DiaryOut{date, content, emotion, emotion_reason, source, media:[MediaOut], char_count, is_valid, shared, created_at, updated_at}` |
| GET /diaries?from=&to= | 200 | 날짜 쿼리 | `list[DiaryOut]` |
| GET /diaries/{date} | 200 | | `DiaryOut` |
| DELETE /diaries/{date} | 204 | | 없음 |
| POST /media | 201 | multipart `file`, `kind`(photo|audio) | `MediaOut{id, kind, mime, size_bytes, url, created_at}` |
| GET /media/{id} | 200 | | 파일 바이트 (`image/png`) |
| POST /media/{id}/transcribe | 200 | | `{text}` |
| GET /rooms | 200 | | `list[RoomOut]` |
| GET /rooms/{id} | 200 | | `RoomOut{id, kind(survey|diary), seq, status, progress:{count, required}, period_start, period_end, profile_summary, created_at}` |
| POST /rooms/{id}/build | 202 | | `RoomOut` (status=building) |
| POST /rooms/{id}/chat | 200 | `{message(1자+), mood(Emotion)}` | `ChatReply{reply, evidence:[{date, snippet}]}` |
| GET /rooms/{id}/chat | 200 | | `list[ChatMessageOut{id, role, content, mood, evidence:[...], created_at}]` |
| DELETE /rooms/{id}/chat | 204 | | 없음 |
| POST /couple/invites | 201 | | `InviteOut{code, expires_at}` |
| POST /couple/accept | 200 | `{code}` | `CoupleOut{status(none|active), partner:{nickname}|null, since}` |
| GET /couple | 200 | | `CoupleOut` |
| DELETE /couple | 204 | | 없음 |
| PUT /diaries/{date}/share | 200 | `{media_ids:[int]}` | `ShareOut{id, diary_date, owner:{nickname}, content, media:[MediaOut], shared_at, expires_at}` |
| DELETE /diaries/{date}/share | 204 | | 없음 |
| GET /shares/inbox | 200 | | `list[ShareOut]` |
| GET /shares/mine | 200 | | `list[ShareOut]` |

- `{date}`는 `datetime.date` 경로 변수(`YYYY-MM-DD`), `{id}`는 `int`. 잘못되면 422.
- `Emotion = Literal["기쁨","슬픔","화남","불안","평온"]`.
- 모든 목 라우트는 응답에 `X-Mock: true`를 붙인다(204 포함). `/health`, 에러 응답은 제외.
- 예시 값: `shared_at`·`expires_at`은 고정 시각 기준 24시간 차, `progress.required`는 `settings.ROOM_SIZE`.

## 데이터 모델

§4 그대로 14개 테이블: `users, refresh_tokens, diaries, media, surveys, rooms, room_diaries, personas, chat_messages, couples, couple_members, couple_invites, shares, share_media`.
- PK는 `BigInteger` 자동 증가(SQLite 호환 위해 `BigInteger().with_variant(Integer, "sqlite")`), `room_diaries`는 `PK(room_id, diary_id)`, `personas`는 `room_id` PK, `couple_members`는 `user_id` PK, `couple_invites`는 `code` PK, `share_media`는 `PK(share_id, media_id)`.
- 유니크: `users.email`, `surveys.user_id`, `diaries(user_id, diary_date)`=`uq_diaries_user_date`, `rooms(user_id, kind, seq)`=`uq_rooms_user_kind_seq`, `shares.diary_id`=`uq_shares_diary`. 인덱스: `shares.expires_at`.
- 문자열 enum은 `String` + `CheckConstraint`가 아니라 SQLAlchemy `Enum(native_enum=False)`.
- `content` 계열은 `Text`(MySQL에서 `MEDIUMTEXT` variant), JSON 컬럼은 `JSON`.
- 시각은 UTC `DateTime`. 외래키는 `ON DELETE CASCADE`(사용자 삭제 시 전부 삭제), `media.diary_id`는 `SET NULL`.
- MySQL 테이블 옵션: `mysql_charset="utf8mb4"`, `mysql_collate="utf8mb4_unicode_ci"`.
- `alembic/env.py`: `config.get_main_option("sqlalchemy.url")`가 비어 있으면 `Settings().DATABASE_URL`을 쓴다. `target_metadata = Base.metadata`. SQLite는 `render_as_batch=True`.

## 에러 처리

- 응답 형식은 항상 `{"error": {"code": "...", "message": "한국어 안내"}}`.
- 코드: `NOT_FOUND`(404), `METHOD_NOT_ALLOWED`(405), `UNAUTHORIZED`(401), `VALIDATION_ERROR`(422), `HTTP_<n>`, `INTERNAL_ERROR`(500).
- 요청 본문·일기 내용은 로그·에러 메시지에 넣지 않는다(§8).
- `/health`는 DB 연결 실패 시 503 `{"status": "degraded", "db": "error"}`.

## 의존성

새 백엔드 전용 `backend/requirements.txt` (루트 requirements.txt는 그대로):
- `fastapi`, `uvicorn[standard]` — 웹 프레임워크 (지시서 §1 확정 스택)
- `sqlalchemy>=2`, `alembic`, `pymysql`, `cryptography`(MySQL 8 인증) — DB
- `pydantic-settings` — 환경변수 설정
- `python-multipart` — `POST /media` 업로드
- dev: `pytest`, `httpx`(TestClient), `ruff`(린트)

지시서가 스택을 정해 두어서 사용자 확인 없이 쓴다. 드라이버(PyMySQL)만 이 설계에서 고른 것이다.
