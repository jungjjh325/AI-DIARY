# 설계: TimeRoom 백엔드 2단계

## 구조

```
backend/app/
  config.py            # + ACCESS_TOKEN_MINUTES=30, REFRESH_TOKEN_DAYS=14, LLM_PROVIDER="openai"
  main.py              # create_app(settings=None, *, llm=None, clock=None)
  db.py                # + SQLite 외래키(PRAGMA foreign_keys=ON)
  deps.py              # get_current_user, get_db, get_llm, get_now
  core/
    validate.py  templates.py  profile.py  chat.py      # 순수 코드
    prompts/ profile_prompt.txt  chat_prompt.txt (원문 복사)
             survey_prompt.txt  chat_output_instruction.txt (AI 담당 작성, 백엔드는 틀만)  README.md(파일별 담당·자리표시자)
  adapters/llm/ base.py  fake.py  openai_client.py  __init__.py(make_llm)
  services/ auth.py  survey.py  persona.py  room.py  chat.py
  routers/  account.py(인증·사용자·설문)  rooms.py(방·대화)  meta.py  diaries.py  couple.py
```

- 라우터는 입출력만, 규칙은 services, LLM·시각은 주입한다(테스트는 가짜 LLM과 고정 시각).
- 실제 구현된 경로(auth, users, survey, rooms, meta)에서는 `X-Mock` 의존성을 뺀다. 일기·미디어·커플·공유는 목을 유지하고 인증만 실제(`get_current_user`)로 바꾼다.
- 1단계 테스트 중 목 전제(아무 Bearer 값 통과, 모든 경로 X-Mock, rooms 목 데이터)는 tests 단계에서 실제 동작에 맞게 고친다. 1단계 테스트 파일은 이번 피처 `test_files`에 넣지 않는다(AC ID가 피처마다 따로라 섞이면 추적이 틀어짐). 대신 게이트②에서 변경 내용을 함께 검토한다.

## 모듈

| 모듈 | 책임 |
|---|---|
| `core.validate` | 원본 validate.py 형식 검사. 기준값은 인자. 파일 읽기·print 없음 |
| `core.templates` | 원본 그대로. `PROMPT_DIR`만 `core/prompts` |
| `core.profile` | 원본 `schemas.Profile` 그대로(한글 필드) |
| `core.chat` | system 프롬프트 조립, 출력 형식 지시 덧붙이기, LLM 응답 파싱 |
| `adapters.llm` | `LLMClient` 인터페이스, `FakeLLM`, `OpenAILLM`, `make_llm(settings)` |
| `services.auth` | argon2 해시, JWT 발급·검증, refresh 토큰 발급·교체·폐기 |
| `services.survey` | 설문 답 검증, 저장, 설문 방 준비(building, 대화·프로필 초기화) |
| `services.persona` | 프롬프트 → LLM → Profile 검증(총 3회), 근거 불일치 목록, 백그라운드 생성 작업 |
| `services.room` | 방 조회(본인만), 응답 변환, 생성 재시도 요청 |
| `services.chat` | 대화 전송·기록 조회·초기화, 최근 10턴 |

## 인터페이스

```python
# adapters/llm/base.py
class LLMError(RuntimeError): ...                 # 호출 실패·설정 누락 (메시지 한국어)
class LLMClient(Protocol):
    def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False) -> str: ...

# adapters/llm/fake.py
class FakeLLM:
    def __init__(self, responses: list[str | Exception] | None = None): ...
    calls: list[dict]          # [{"messages": [...], "json_mode": bool}, ...]
    # responses가 있으면 차례로 돌려준다(Exception이면 raise). 다 쓰면 마지막 값을 반복.
    # 없으면 기본값: system 메시지가 없는 요청(인격 생성) → 올바른 Profile JSON,
    #               system 메시지가 있는 요청(대화) → {"reply": "...", "evidence_dates": []}
    SAMPLE_PROFILE_JSON: str   # 클래스 속성, 테스트에서 재사용

# adapters/llm/__init__.py
def make_llm(settings) -> LLMClient     # LLM_PROVIDER: "fake" | "openai"

# adapters/llm/openai_client.py
class OpenAILLM:  # 키·모델이 없으면 complete()에서 LLMError(한국어 안내). 앱 시작은 막지 않는다

# core/validate.py
class DiaryFormatError(ValueError)
@dataclass Diary(date: str, content: str);  @dataclass ValidationResult(valid, excluded, total_chars, problems; ok, start_date, end_date)
def parse_diaries(text: str) -> list[dict]
def validate_diaries(raw: list[dict], *, min_chars: int = 100, min_count: int = 1, min_total_chars: int = 0) -> ValidationResult

# core/templates.py
class TemplateError(ValueError);  PROMPT_DIR: Path
def load_prompt(name: str) -> str;  def render_template(template: str, values: dict[str, str]) -> str

# core/profile.py — Profile, 기본_성향, 말투, 관심사, 생각하는_방식, 감정_패턴_항목, 사건_기록_항목 (원본 그대로)

# core/chat.py
MAX_TURNS = 10
def build_system_prompt(profile: Profile, start: str, end: str, mood: str, today: str,
                        diaries: list[tuple[str, str]]) -> str
    # = render(chat_prompt.txt) + "\n\n" + load_prompt("chat_output_instruction.txt")
    #   + "\n\n[근거로 고를 수 있는 일기]\n" + ("[날짜]\n본문" 목록 또는 "(없음)")
    # 응답 형식 지시 문구는 파일(AI 담당)에 있고 코드에는 없다
def parse_reply(raw: str, allowed_dates: set[str]) -> tuple[str, list[str]]
    # JSON이고 reply가 문자열이면 (reply, 방에 있는 날짜만 순서 유지·중복 제거), 아니면 (raw.strip(), [])

# services/auth.py
def hash_password(pw) -> str;  def verify_password(hash, pw) -> bool
def create_access_token(user_id: int, settings, now: datetime) -> str      # sub, iat, exp, type="access"
def decode_access_token(token: str, settings, now: datetime) -> int        # AppError 401 TOKEN_EXPIRED | UNAUTHORIZED
def issue_tokens(db, user, settings, now) -> schemas.TokenPair             # refresh는 secrets.token_urlsafe, DB엔 sha256
def rotate_refresh(db, raw_refresh, settings, now) -> schemas.TokenPair    # 401 INVALID_REFRESH_TOKEN
def revoke_refresh(db, user, raw_refresh, now) -> None

# services/persona.py
MAX_ATTEMPTS = 3
class ProfileBuildError(RuntimeError)
def request_profile(prompt: str, llm: LLMClient) -> Profile                # json_mode, 3회
def find_missing_evidence(profile: Profile, contents: list[str]) -> list[str]
def survey_prompt(answers: dict, questions: list[dict], survey_date: str) -> str   # survey_prompt.txt에 {{시작날짜}}={{끝날짜}}=작성일, {{설문_문항과_답}}="Q. 문항\nA. 답" 목록
def neutralize_survey_profile(profile: Profile) -> Profile                 # 근거 문장·사건 기록 [], 추정 True
def run_build(session_factory, llm: LLMClient, room_id: int) -> None       # 백그라운드. LLM 호출 중 DB 트랜잭션 없음

# services/survey.py
def validate_answers(answers: dict, questions: list[dict]) -> None          # AppError 422 VALIDATION_ERROR
def submit_survey(db, user, answers, now) -> Room                           # 저장 + 설문 방 building + 대화·프로필 삭제

# services/room.py
def get_room(db, user, room_id) -> Room                                     # 남의 방·없는 방 404
def room_out(db, room, settings) -> schemas.RoomOut
def request_build(db, user, room_id) -> Room                                # ready|failed만, 아니면 409 ROOM_NOT_BUILDABLE

# services/chat.py
def send_message(db, llm, user, room_id, message, mood, now) -> schemas.ChatReply   # 409 ROOM_NOT_READY, 502 LLM_ERROR
def history(db, user, room_id) -> list[schemas.ChatMessageOut]
def reset(db, user, room_id) -> None

# main.py
def create_app(settings=None, *, llm: LLMClient | None = None, clock: Callable[[], datetime] | None = None) -> FastAPI
# app.state.llm = llm or make_llm(settings);  app.state.clock = clock or (lambda: datetime.now(UTC))
```

HTTP 변경 (응답 모델은 1단계와 같다):

| 경로 | 동작 |
|---|---|
| POST /auth/signup | 201 TokenPair. 이메일 중복 409 `EMAIL_TAKEN` |
| POST /auth/login | 200 TokenPair. 실패 401 `INVALID_CREDENTIALS` |
| POST /auth/refresh | 200 새 TokenPair. 무효·사용됨·만료 401 `INVALID_REFRESH_TOKEN` |
| POST /auth/logout | 204. 본인 refresh 토큰 폐기(이미 무효여도 204) |
| DELETE /users/me | 204. 사용자 행 삭제 → 외래키 CASCADE로 전부 삭제 |
| PUT /survey | 200 SurveyOut. 백그라운드로 run_build |
| GET /survey | 200 SurveyOut. 설문 없으면 404 |
| GET /rooms, GET /rooms/{id} | 본인 방만. 설문 방 progress `{count:1, required:1}`, 기간은 설문 작성일, profile_summary는 프로필의 관심사 설명(없으면 null) |
| POST /rooms/{id}/build | 202 RoomOut(building) + 백그라운드 run_build |
| POST /rooms/{id}/chat | 200 ChatReply |
| GET /rooms/{id}/chat | 오래된 순 ChatMessageOut 목록 |
| DELETE /rooms/{id}/chat | 204 |

## 데이터 모델

1단계 마이그레이션의 테이블을 그대로 쓴다. 스키마 변경 없음.
- `refresh_tokens.token_hash` = sha256(raw) hex. 교체·로그아웃 시 `revoked_at` 기록.
- 설문 방: `rooms(kind=survey, seq=1)`, `period_start=period_end=설문 작성일(UTC 날짜)`.
- `personas.profile` = Profile JSON(ensure_ascii 무관, JSON 컬럼), `unmatched_evidence` = 근거 불일치 목록(설문 방은 []).
- `chat_messages.evidence_dates` = 날짜 문자열 목록. 응답의 evidence snippet은 방 사본 일기 본문 앞 80자(설문 방은 항상 []).

## 에러 처리

- 새 코드: `EMAIL_TAKEN`(409), `INVALID_CREDENTIALS`(401), `TOKEN_EXPIRED`(401), `INVALID_REFRESH_TOKEN`(401), `ROOM_NOT_READY`(409), `ROOM_NOT_BUILDABLE`(409), `LLM_ERROR`(502), `SERVER_MISCONFIGURED`(500, JWT_SECRET 없음).
- 인격 생성 실패(3회 형식 오류, LLMError)는 응답 에러가 아니라 방 `status=failed`로 알린다.
- 대화 중 LLM 실패 시 사용자 메시지도 저장하지 않는다(기록은 둘 다 성공했을 때 한 번에 커밋).
- 프롬프트·일기·LLM 응답 원문은 로그에 남기지 않는다. 실패 로그는 방 id와 예외 종류만.

## 역할 분담

| 부분 | 담당 | 이번 단계에서 백엔드가 하는 일 |
|---|---|---|
| `survey_prompt.txt` 문구 | AI(지현석) | 자리표시자와 출력 JSON 형식만 있는 틀 |
| `chat_output_instruction.txt` 문구·답변 품질 | AI(지현석) | 형식 지시 틀, 파싱·근거 필터·실패 처리 |
| 프롬프트 조립·LLM 호출·저장·상태 전이 | 백엔드 | 전부 |

## 의존성

- `argon2-cffi` — 비밀번호 해시 (지시서 §8 확정)
- `PyJWT` — access 토큰
- `openai` — OpenAI 구현체 (지시서 §1 확정. 테스트에서는 import하지 않는다)
