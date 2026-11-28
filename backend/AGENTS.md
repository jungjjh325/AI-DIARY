# backend/AGENTS.md — 타임룸 백엔드 작업 규칙

> 루트의 `AGENTS.md`는 터미널·Streamlit 프로토타입용이다. **이 폴더(backend/)에는 이 파일을 적용한다.**
> 기준 문서: `docs/TimeRoom_backend_v2.md` (작업 지시서). 충돌하면 지시서 > 이 파일.

## 진행 방식: 하네스(jungjjh325/harness)
- 지시서 §9의 단계 하나 = 하네스 피처 하나 (`harness new "..."`). 한 번에 한 단계만.
- 순서: `/h-spec` → `/h-design` → 게이트①(사람) → `/h-tests` → 게이트②(사람, 테스트 잠금) → `/h-build` → `/h-verify`.
- `harness approve/reject/unlock/resume`은 사람 전용. AI는 사용자가 채팅으로 명시적으로 요청했을 때만 실행하고, 권한 확인 창에서 사람이 허락한다.
- 잠긴 테스트(`.harness/features/<id>/lock.json`의 파일), `harness.yaml`, `.harness/` 상태 파일은 구현 중 수정 금지.
- 지시서에 없는 결정은 임의로 확정하지 말고 질문한다. 답을 `questions.md`에 남긴다.

## 기술 규칙
- Python 3.11+, FastAPI, SQLAlchemy 2(동기), Alembic, MySQL 8(PyMySQL). 테스트는 기본 SQLite, `TEST_DATABASE_URL`로 MySQL.
- 구조: 라우터는 입출력만, 규칙은 `services/`, `core/`는 DB·네트워크를 모르는 순수 코드, 외부 연동은 `adapters/`(base + 구현 + fake).
- 응답 모델은 `app/schemas`에 두고 OpenAPI가 프론트 계약이다. 필드 변경은 프론트와 먼저 맞춘다.
- 에러는 항상 `{"error": {"code", "message"}}`, 메시지는 한국어. `app.errors.AppError`를 던진다.
- 스키마 변경은 Alembic 마이그레이션으로만 한다(`alembic revision --autogenerate`). 이미 머지된 마이그레이션은 고치지 않는다.

## 이어받는 규칙 (기존 프로토타입에서)
- 비밀값(OPENAI_API_KEY, JWT_SECRET 등)은 환경변수만. 코드·저장소에 넣지 않는다. `.env`는 커밋 금지.
- 모델명은 환경변수 `OPENAI_MODEL`에서만 읽고 코드에 기본값을 두지 않는다. 없으면 한국어로 안내.
- 프롬프트 템플릿은 `{{이름}}` + `str.replace`. 치환 후 `{{`가 남으면 에러. `str.format` 금지.
- `core/prompts/*.txt`는 원문 수정 금지.
- 일기 본문·프롬프트·LLM 응답은 로그와 에러 메시지에 남기지 않는다.
- 코드 주석과 사용자 안내 메시지는 한국어. 테스트는 API 키 없이 통과해야 한다(외부 API는 fake).

## 명령 (저장소 루트에서)
- 테스트: `harness test` (또는 harness.yaml의 commands.test)
- 린트: `cd backend && ruff check app alembic`
- 서버: `cd backend && uvicorn app.main:app --reload` → http://127.0.0.1:8000/docs
