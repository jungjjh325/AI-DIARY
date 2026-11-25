# 타임룸(TimeRoom) 백엔드

앱(안드로이드/iOS)이 쓰는 REST API 서버. Python 3.11 + FastAPI + MySQL 8.
레포 루트의 프로필 생성·대화 로직(`validate.py`, `templates.py`, `schemas.py`, `prompts/`)을 `app/core/`로 이식해 재사용한다.

## 빠르게 실행

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env          # JWT_SECRET, DATABASE_URL, LLM 키·모델명 채우기
alembic upgrade head          # 테이블 만들기
uvicorn app.main:app --reload # http://localhost:8000/docs 에서 API 문서 확인
```

DATABASE_URL을 비우면 SQLite 파일(`timeroom_dev.db`)로 돈다 (로컬 확인용).
샘플 일기 넣기: `python -m scripts.seed_samples --password demo-password` (레포 `samples/diaries.json` 사용)

## 테스트 (API 키·MySQL 없이)

```bash
cd backend && python -m pytest -q
# 실제 MySQL로 돌리려면 (테이블을 지우고 다시 만드니 테스트 전용 DB에만!)
TEST_DATABASE_URL="mysql+pymysql://user:pw@localhost/timeroom_test?charset=utf8mb4" python -m pytest -q
```

LLM·STT·파일 저장소는 테스트에서 가짜 구현으로 바꿔 끼운다 (`tests/conftest.py`).

## 구조

```
app/
  main.py  config.py  db.py  security.py  errors.py
  models/      users·surveys·diaries·media·rooms·room_diaries·personas·chat_messages·couples·shares·events·usage_counters
  schemas/     요청/응답 pydantic
  routers/     auth, diaries(+meta), media, rooms(+chat), survey, couple(+shares, events)
  services/    diary / room / persona / chat / couple / share / media / cleanup / usage / account
  core/        레포에서 이식한 순수 로직: validate, templates, schemas_profile, prompts/(원문 그대로), prompts_extra/(백엔드 추가분), meta
  llm/         LLMClient 인터페이스 + OpenAI / Anthropic 구현 (LLM_PROVIDER로 선택)
  stt/         STT 어댑터 인터페이스 (구현체는 후속)
  storage/     파일 저장소 인터페이스 + 로컬 디스크 구현
alembic/       DB 마이그레이션
scripts/       seed_samples.py
```

## 결정 사항 (작업 지시서 §0 기본값 그대로)

| 항목 | 현재 값 | 바꾸는 곳 |
|---|---|---|
| 서버 스택 | Python + FastAPI + MySQL 8 | — |
| 방(인격) 생성 조건 | 유효 일기(100자↑) **10편** + 글자 수 합계 **3,000자** 둘 다 | `MIN_VALID_DIARIES`, `MIN_TOTAL_CHARS` |
| LLM | `LLM_PROVIDER=openai` \| `anthropic`, 모델명은 환경변수만 | `.env` |
| 음성 인식 | 오디오 저장 + 어댑터 인터페이스만 (`/transcribe`는 501) | `app/stt/` |
| 커플 해제 시 공유 기록 | 즉시 삭제, 일기 원본은 각자 유지 | `couple_service.disconnect()` |
| 알림 | `events` 테이블 + `GET /events`까지 (FCM은 후속) | — |

## 지시서에서 조금 바꾸거나 더한 것

- `rooms.status`에 **`building`** 추가 (202 이후 폴링용). `rooms.total_chars`, `rooms.error_code` 추가.
- `room_diaries`는 `diary_id` 대신 (`room_id`, `diary_date`) 유니크 + **본문 스냅샷**(`content_snapshot`)을 저장 → 원본을 고치거나 지워도 방·인격은 그대로.
- `chat_messages.user_id` 추가, `room_id`가 NULL이면 설문 임시 인격과의 대화.
- `shares.diary_date`, `emotion_snapshot` 추가 (상대가 원본 diaries를 안 읽어도 되게).
- `diaries.last_shared_at / last_share_expires_at`: 공유본이 정리된 뒤에도 "만료됨 · 다시 공유" 표시용.
- `PUT /diaries/{date}`의 `share`(true/false/null): 부록 A의 "저장 시 공유 토글". 공유 중 수정하면 공유본도 최신 내용으로.
- `usage_counters` 테이블: 사용자별 하루 인격 생성·채팅 횟수 제한.
- `users.deleted_at` 대신 **탈퇴 시 즉시 완전 삭제**(행 CASCADE + 파일 삭제).
- 실패한 LLM 원본 응답: §5.1(서버 로그에만)과 §7(로그에 남기지 않음)이 충돌해서, 기본은 **남기지 않고** `LOG_LLM_RAW_ON_FAILURE=true`일 때만 DEBUG 레벨로 남긴다.

## 근거 일기 표시 (§5.2)

`chat_prompt.txt` 원문 뒤에 `core/prompts_extra/chat_evidence.txt`(이 방의 일기 날짜 목록 + JSON 출력 지시)와
`chat_separator.txt`("여기까지가 너의 설정이야…")를 붙인다. 서버는 `evidence_dates` 중 방의 실제 일기 날짜만 남기고
앞 60자 스니펫을 붙여 내려준다. 모델이 JSON을 안 지키면 응답 전체를 답변으로 쓰고 근거는 빈 목록.

## 아직 남은 것 (TODO)

- 임시 인격 프롬프트(`core/prompts_extra/temp_persona_prompt.txt`)는 **초안** — AI 파트와 문구 확정 필요
- STT 구현체 (방식 결정 후 `app/stt/`에 추가)
- FCM 푸시, 응답 스트리밍, S3 호환 저장소
- 감정·감정 이유를 프로필 프롬프트에 넣을지 (지금은 원문 형식 `[YYYY-MM-DD]\n본문` 그대로)
