round: 1

# 교차 리뷰

- [major] backend/app/config.py:15 `env_file=".env"`가 현재 작업 디렉터리 기준이라, 하네스처럼 저장소 루트에서 실행하면 프로토타입용 루트 `.env`(OPENAI_API_KEY·OPENAI_MODEL 포함)를 읽는다. 그러면 "환경변수가 없는 상태"에서도 `OPENAI_MODEL`이 None이 아니게 되어 AC-002가 실행 환경에 따라 달라지고, 프로토타입 비밀값이 새 백엔드 설정에 섞인다. alembic/env.py의 `Settings()`도 같다. `Path(__file__).resolve().parents[1] / ".env"`처럼 backend 기준 절대 경로로 고정하기를 권한다. 근거: AC-002, design.md 인터페이스(app.config)
- [major] backend/alembic/versions/0001_initial.py:470, backend/app/models/__init__.py:1129 `shares.diary_id` 유니크 제약에 이름이 없다(`UniqueConstraint('diary_id')` / `unique=True`). design.md는 `uq_shares_diary`로 이름을 정했고, AGENTS.md 규칙상 머지된 마이그레이션은 고칠 수 없으므로 지금 맞춰야 한다(MySQL에서는 자동 이름 `diary_id`가 붙어 이후 drop/alter 마이그레이션에서 다루기 어렵다). 근거: design.md 데이터 모델 "유니크: ... `shares.diary_id`=`uq_shares_diary`"
- [minor] backend/app/routers/diaries.py:1339 설계에 없는 catch-all 경로 `/diaries/{rest:path}`(GET/PUT/DELETE)가 날짜와 상관없는 하위 경로까지 모두 받는다. 예를 들어 `GET /api/v1/diaries/2026-01-15/share`나 `/diaries/2026-01-15/foo`가 404/405 대신 "date (YYYY-MM-DD 형식)" 422를 돌려줘 프론트가 잘못된 원인을 보게 된다. `rest`가 실제로 날짜처럼 보일 때만 422를 주고 나머지는 NOT_FOUND로 돌려주거나, 이 경로를 빼는 쪽을 검토하기를 권한다.
- [minor] backend/app/deps.py:10 design.md의 시그니처 `require_bearer(authorization: str | None = Header(None))` 대신 `HTTPBearer(auto_error=False)`를 쓴다. /docs의 Authorize 노출을 위한 합리적인 변경이지만 scheme 비교가 대소문자를 구분한다(`bearer xyz`는 401). 의도한 것이라면 design.md에 반영하기를 권한다.
- [minor] backend/app/mock.py:888 `is_valid=len(content) >= 100`이 하드코딩돼 있다. `progress.required`처럼 `settings.MIN_CHARS_PER_DIARY`를 쓰면 설정을 바꿔도 목과 실제 규칙이 같아진다.
- [minor] backend/app/routers/account.py, diaries.py 라우터 모듈 구성(account = auth+users+survey, diaries = diaries+media+shares)이 design.md 구조(auth, users, meta, survey, diaries, media, rooms, couple, shares, health)와 다르다. 동작에는 문제가 없으나 2단계 이후 실제 구현을 붙일 때 경계를 맞추기를 권한다.
- [minor] .gitignore:73 `*.db`가 저장소 전체에 적용된다. 백엔드 SQLite 파일만 막으려는 의도라면 `backend/*.db`로 좁히기를 권한다.
