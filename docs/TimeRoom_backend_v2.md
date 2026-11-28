# 타임룸(TimeRoom) 백엔드 작업 지시서 v2

> 코딩 에이전트(Claude Code / Codex)용. 백엔드를 **처음부터 새로** 만든다.
> 기준: ① 기획 보고서(완성 기준, 마감 2027-02-20) ② GitHub `jungjjh325/AI-DIARY` (커밋 `44b08ec`) ③ 아티팩트 "AI 일기장"(UX 참고)
> 충돌하면 **이 문서 > 보고서 > 레포·아티팩트** 순서로 따른다.
> 피그마 임시 디자인은 이 문서에 반영하지 않았다.

---

## 0. 에이전트 작업 규칙

1. §9의 단계를 **한 번에 하나씩** 진행한다. 테스트가 통과하면 멈추고 보고한 뒤 다음 지시를 기다린다.
2. 새 코드는 `backend/` 폴더(또는 새 저장소)에 만든다. 기존 레포의 `AGENTS.md`는 터미널·Streamlit 프로토타입용 규칙(웹 프레임워크 금지, 20편 조건 등)이라 **새 백엔드에는 적용하지 않는다.** 이어받는 규칙은 이 문서에 적었다.
3. 기존 레포는 읽기 전용 참고 자료다. 접근할 수 없으면 추측해서 만들지 말고 알린다.
4. 이 문서에 없는 결정이 필요하면 임의로 확정하지 말고 질문한다.
5. 코드 주석과 사용자 안내 메시지는 한국어. 테스트는 API 키 없이 통과해야 한다.

## 1. 기본값 (팀 확정 전, 2주차에 확인)

| 항목 | 기본값 | 비고 |
|---|---|---|
| 스택 | Python 3.11 + FastAPI + SQLAlchemy 2 + Alembic + MySQL 8 | 보고서의 임시안은 Spring Boot. 바꾸면 §6 이식 코드를 다시 작성해야 함 |
| 방 생성 조건 | 유효 일기 `ROOM_SIZE=30`편 | 2026-11-28 변경(10 → 30, 데이터 수집량 확보). 레포·아티팩트의 20편은 쓰지 않음 |
| 유효 일기 | `MIN_CHARS_PER_DIARY=100` | |
| 글자 수 합계 조건 | `MIN_TOTAL_CHARS=0` (끔) | 3,000자를 두면 30편을 채워도 방이 안 열릴 수 있음 |
| 인격 생성 시점 | `AUTO_BUILD=true` | 30편이 차면 자동 생성, 실패 시 수동 재시도 |
| LLM | `LLMClient` 인터페이스, 첫 구현은 OpenAI | 키·모델명은 환경변수만, 모델 기본값 없음 |
| 음성 인식 | 인터페이스 + 가짜 구현 | 실제 서비스는 미정 |
| 커플 해제 | 공유본 즉시 삭제, 원본 유지 | |
| 일기 삭제 | 공유본과 방 안의 사본도 삭제, 생성된 프로필은 유지 | 프로필의 근거 문장 처리 여부는 팀 확인 |
| 푸시 알림 | 이번 범위 제외 | |

## 2. 만들 기능 (완성 기준)

1. 가입 설문 → 임시 인격 → 첫날부터 대화
2. 일기 쓰기: 텍스트·음성, 사진, 감정 + 감정 이유
3. 30편마다 "시간의 방" 생성, 진행률 표시
4. 방의 인격과 대화, 답변마다 근거 일기 표시, 지어내지 않기
5. 커플 연결, 고른 일기·사진을 24시간 공유

## 3. 폴더 구조

```
backend/
  app/
    main.py  config.py  db.py  deps.py  errors.py
    models/  schemas/  routers/
    services/   auth, diary, media, room, persona, chat, couple, share, cleanup
    core/       validate.py  templates.py  profile.py  prompts/
    adapters/   llm/  stt/  storage/      # 각각 base.py + 구현체 + fake
  tests/
  alembic/
  .env.example
  docker-compose.yml   # MySQL
```

라우터는 입출력만, 규칙은 `services`에 둔다. `core`는 DB·네트워크를 모르는 순수 코드다.

## 4. DB (utf8mb4, 시각은 UTC)

```
users            id, email UQ, password_hash, nickname, created_at
refresh_tokens   id, user_id, token_hash, expires_at, revoked_at
diaries          id, user_id, diary_date, content, emotion, emotion_reason,
                 source(text|voice), created_at, updated_at
                 UQ(user_id, diary_date)
media            id, user_id, diary_id NULL, kind(photo|audio), storage_key,
                 mime, size_bytes, created_at
surveys          id, user_id UQ, answers JSON, created_at
rooms            id, user_id, kind(survey|diary), seq,
                 status(collecting|ready|building|built|failed),
                 period_start NULL, period_end NULL, created_at
                 UQ(user_id, kind, seq)
room_diaries     room_id, diary_id, diary_date, content_snapshot
                 PK(room_id, diary_id)
personas         room_id PK, profile JSON, unmatched_evidence JSON, built_at
chat_messages    id, room_id, role(user|assistant), content, mood,
                 evidence_dates JSON, created_at
couples          id, status(active|ended), created_at, ended_at
couple_members   user_id PK, couple_id          # 한 사람은 커플 1개. 해제 시 행 삭제
couple_invites   code PK, inviter_id, expires_at, used_at
shares           id, couple_id, owner_id, diary_id UQ, content_snapshot,
                 shared_at, expires_at (INDEX)
share_media      share_id, media_id
```

- 임시 인격도 `rooms(kind=survey)`로 만들어 **대화 코드를 하나로** 쓴다.
- 방은 만들 때의 일기를 복사해 둔다. 이후 일기를 수정해도 방은 바뀌지 않는다.

## 5. API (`/api/v1`, Bearer JWT)

에러: `{"error": {"code": "...", "message": "한국어 안내"}}`

| 메서드·경로 | 동작 |
|---|---|
| `POST /auth/signup` `/login` `/refresh` `/logout` | 인증 |
| `DELETE /users/me` | 계정·일기·파일 전부 삭제 |
| `GET /meta` | 감정 목록, 감정 이유 선택지, 설문 문항, 고지 문구 |
| `PUT /survey`, `GET /survey` | 저장 후 임시 인격 방 생성 → `room_id` |
| `PUT /diaries/{date}` | 생성·수정 `{content, emotion, emotion_reason, source, media_ids}` |
| `GET /diaries?from=&to=`, `GET·DELETE /diaries/{date}` | 목록·상세·삭제 |
| `POST /media` | multipart 업로드 → `media_id` |
| `GET /media/{id}` | 본인 또는 활성 공유를 받은 상대 |
| `POST /media/{id}/transcribe` | 음성 → 텍스트 |
| `GET /rooms`, `GET /rooms/{id}` | 상태, 진행률 `{count, required}`, 프로필 요약 |
| `POST /rooms/{id}/build` | `ready`·`failed`에서 생성 (202). 중복 실행 막기 |
| `POST /rooms/{id}/chat` | `{message, mood}` → `{reply, evidence:[{date, snippet}]}` |
| `GET·DELETE /rooms/{id}/chat` | 기록 조회·초기화 |
| `POST /couple/invites`, `POST /couple/accept` | 초대·연결 (자기 초대, 중복 연결 거부) |
| `GET·DELETE /couple` | 상태·해제 |
| `PUT /diaries/{date}/share` | 24시간 공유 시작 `{media_ids}`. 활성 중이면 시각 유지 |
| `DELETE /diaries/{date}/share` | 공유 취소 |
| `GET /shares/inbox`, `GET /shares/mine` | 활성 공유만, `shared_at`·`expires_at` 포함 |

감정: 기쁨 / 슬픔 / 화남 / 불안 / 평온

## 6. 레포에서 이식

| 원본 | 대상 | 방법 |
|---|---|---|
| `validate.py` | `core/validate.py` | 형식 검사 유지, 기준값은 설정으로, 파일 읽기·`print` 제거 |
| `templates.py` | `core/templates.py` | 그대로. `{{이름}}` + `str.replace`, 남은 `{{`는 에러, `str.format` 금지 |
| `schemas.py` | `core/profile.py` | `Profile` 모델 그대로 (한글 필드명) |
| `prompts/*.txt` | `core/prompts/` | **원문 수정 금지** |
| `profile_builder.py` | `services/persona.py` | 총 3회 시도, 근거 문장 불일치 목록 저장. 오류 원문 파일 저장은 제거 |
| `chat.py` | `services/chat.py` | `build_system_prompt` + 최근 10턴 |

`app.py`, `eval.py`, `main.py`, `llm.py`의 코드는 옮기지 않는다 (`llm.py`는 설정 안내 방식만 참고).

## 7. 핵심 로직

### 7.1 방
- 아직 어느 방에도 없는 유효 일기를 날짜순으로 센다.
- 사용자마다 `collecting` 방 하나. `ROOM_SIZE`에 도달하면 사본을 저장하고 `ready`, 다음 일기부터 새 방.
- 일기 저장·삭제 때 재계산. 같은 요청이 동시에 와도 방이 두 개 생기지 않게 트랜잭션·잠금 처리.

### 7.2 인격 생성
- `ready → building → built | failed`. LLM 호출은 백그라운드에서 하고 그동안 DB 트랜잭션을 열어 두지 않는다.
- 서버 재시작으로 `building`에 멈춘 방은 일정 시간 뒤 `failed`로 바꾼다.
- 임시 인격: 설문용 프롬프트를 `prompts/survey_prompt.txt`로 **새로** 만들고 같은 `Profile` 구조를 쓴다. 근거 문장과 사건 기록은 빈 목록, `추정: true`. 초안은 AI 담당 검토 대상으로 표시한다.
- 설문 방의 `{{시작날짜}}`, `{{끝날짜}}`에는 설문 작성일을 넣는다.

### 7.3 대화와 근거
- LLM에는 system 프롬프트 + 최근 10턴 + 새 메시지만 보낸다.
- `chat_prompt.txt` 뒤에 **서버에서** 출력 지시를 덧붙인다: `{"reply": "...", "evidence_dates": ["YYYY-MM-DD"]}`
- 근거 날짜를 고를 수 있도록 방의 일기(날짜 + 본문)도 별도 섹션으로 함께 붙인다.
- 방에 없는 날짜는 버린다.
- JSON 파싱에 실패하면 응답 전체를 `reply`로, 근거는 빈 목록으로 처리한다.
- 프롬프트의 위험 상황 예외(역할극 중단)는 그대로 두고 서버에서 응답을 바꾸지 않는다.

### 7.4 24시간 공유
- 모든 공유 조회에 `expires_at > now` 조건을 건다.
- 5분마다 만료된 `shares`, `share_media`를 삭제한다. **원본 일기·사진 파일은 지우지 않는다.**
- 공유 중인 일기를 수정하면 사본도 갱신하되 만료 시각은 유지한다.
- 상대가 원본 `diaries`를 읽는 경로는 만들지 않는다.

## 8. 보안

- 비밀번호는 argon2. 비밀값은 환경변수만, `.env`는 커밋 금지.
- 모든 조회는 토큰의 `user_id` 기준. 남의 데이터는 404.
- 업로드는 형식·크기 제한, 파일명은 서버에서 생성.
- 일기 본문·프롬프트·LLM 응답은 로그에 남기지 않는다.
- 사용자별 하루 인격 생성·대화 횟수 제한.
- `GET /meta` 고지: AI가 만든 모방이며 실제 과거의 내가 아님 / 일기가 외부 AI API로 전송됨.

## 9. 작업 단계 (보고서 일정 기준)

| 단계 | 시기 | 내용 | 통과 조건 |
|---|---|---|---|
| 1 | ~12/20 | 골격, 설정, MySQL, Alembic, 에러 형식, `/health` | 마이그레이션·테스트 실행 |
| 2 | 12/21~27 | 인증, `/meta`, `core` 이식, LLM 가짜 구현, 설문 + 임시 인격 + 대화 | 가입 → 설문 → 대화 |
| 3 | 12/28~1/3 | 일기, 미디어, STT 인터페이스 | 같은 날짜 수정, 타인 접근 404 |
| 4 | 1/4~10 | 방, 진행률, 인격 생성 | 29편 미생성, 30편 생성, 2회 실패 후 성공, 3회 실패 `failed` |
| 5 | 1/11~17 | 일기 방 대화 + 근거 | 10턴 제한, 방 밖 날짜 제거, JSON 실패 대응 |
| 6 | 1/18~24 | 커플, 공유, 만료 정리 | 시간 고정 테스트로 만료 전후 확인, 원본 유지 |
| 7 | 1/25~2/7 | 횟수 제한, Dockerfile, DEPLOY.md, 시드 데이터 | 새 환경에서 실행 |

프론트와 병렬로 작업할 수 있게 **1단계에서 §5의 모든 경로를 예시 응답을 주는 목(mock)으로 먼저 만들고** `/docs`에 노출한다. 이후 단계에서 실제 구현으로 교체한다.

## 10. 첫 지시문 (복사해서 사용)

```
이 문서를 읽고 §9의 1단계만 진행해.
시작 전에 만들 파일 목록과 이 문서에서 모호한 점을 먼저 알려 줘.
끝나면 테스트 결과를 보고하고 멈춰.
```
