# TimeRoom 백엔드 2단계: 인증·core 이식·LLM 가짜 구현·설문 → 임시 인격 → 대화

## 배경/목표
작업 지시서 `docs/TimeRoom_backend_v2.md` §9 2단계. 통과 조건은 "가입 → 설문 → 대화"가 실제로 동작하는 것이다.
1단계 목 중 인증·사용자·설문·방·대화 경로를 실제 구현으로 바꾸고, 나머지(일기·미디어·커플·공유)는 목으로 두되 실제 로그인 토큰을 요구한다.

가정 (questions.md 답변 포함):
- 토큰: access 토큰(JWT, HS256) 30분, refresh 토큰 14일. refresh는 쓸 때마다 새로 발급하고 이전 것은 폐기한다(DB에는 해시만 저장). 만료·위조 access 토큰은 401.
- 비밀번호는 argon2로 저장한다. 8자 이상.
- 설문은 다시 제출할 수 있다. 다시 내면 같은 설문 방(`kind=survey, seq=1`)의 인격을 새로 만들고 그 방의 대화 기록을 지운다.
- `PUT /survey`는 즉시 응답하고 방 상태는 `building`이다. 인격 생성은 백그라운드에서 하고 끝나면 `built`, 3번 다 실패하면 `failed`. 실패한 방은 `POST /rooms/{id}/build`로 다시 시도한다.
- 설문 답은 `/meta`의 모든 문항에 답해야 하고, 선택형 문항은 선택지 안의 값이어야 한다.
- LLM은 `LLMClient` 인터페이스 뒤에 둔다. 구현은 OpenAI와 가짜(fake). `LLM_PROVIDER=fake`면 키 없이 정해진 답을 준다(프론트 개발용). 기본값은 `openai`이고 키·모델명이 없으면 한국어 안내와 함께 생성이 실패한다.
- **역할 분담(기획 보고서 역할표):** 설문용 프롬프트 문구와 대화 응답 형식 지시 문구·답변 품질은 AI 담당(지현석)의 몫이다. 백엔드는 두 파일의 자리와 최소한의 동작용 틀만 만든다.
  - `core/prompts/survey_prompt.txt`: 자리표시자(`{{시작날짜}}`, `{{끝날짜}}`, `{{설문_문항과_답}}`)와 Profile JSON 출력 형식만 있는 틀. 파일 맨 위가 아니라 `core/prompts/README.md`에 "AI 담당 작성 필요"로 표시한다.
  - `core/prompts/chat_output_instruction.txt`: 대화 때 `chat_prompt.txt` 뒤에 서버가 덧붙이는 응답 형식 지시(`{"reply", "evidence_dates"}`). 틀만 두고 문구는 AI 담당이 다듬는다.
  - 테스트는 두 파일의 문구에 의존하지 않는다(파일 내용이 그대로 들어갔는지, 자리표시자가 모두 채워졌는지만 본다). 그래서 AI 담당이 문구를 고쳐도 테스트가 깨지지 않는다.
- 기존 `profile_prompt.txt`, `chat_prompt.txt`는 원문 그대로 옮긴다. 설문 방에는 일기가 없으므로 근거는 항상 빈 목록이다.
- 1단계 테스트 중 "아무 Bearer 값이나 통과", "모든 경로에 X-Mock"을 전제로 한 부분은 이번 단계에서 실제 동작에 맞게 고친다.

## 범위 밖 (Non-goals)
- 일기·미디어·STT·커플·공유의 실제 동작 (3·6단계) — 목으로 유지
- 일기 10편 방 생성과 일기 방 대화 근거 (4·5단계)
- `building`에 멈춘 방을 `failed`로 바꾸는 정리 작업 (4단계)
- 사용자별 하루 횟수 제한 (7단계)
- 실제 OpenAI API 호출 테스트 (테스트는 가짜 LLM만 사용)
- 이메일 인증, 비밀번호 찾기
- 설문 프롬프트·대화 응답 형식 지시의 문구 작성과 답변 품질 조정 (AI 담당 몫)
- Claude SDK 구현체 (기획 메모의 "GPT/클로드 SDK"는 `LLMClient` 뒤에 나중에 추가)

## 완료 조건
### AC-001: 가입하면 토큰과 사용자 정보를 받는다
- Given: 아직 가입하지 않은 이메일
- When: `POST /api/v1/auth/signup`에 이메일·비밀번호(8자 이상)·닉네임을 보낸다
- Then: 201과 `access_token`, `refresh_token`, `user{id, email, nickname}`을 받고, DB에는 비밀번호 원문이 아닌 argon2 해시가 저장된다

### AC-002: 같은 이메일로 다시 가입하면 거부한다
- Given: 이미 가입한 이메일
- When: 같은 이메일로 다시 가입한다
- Then: 409와 에러 코드 `EMAIL_TAKEN`

### AC-003: 올바른 비밀번호로 로그인하고 틀리면 거부한다
- Given: 가입한 사용자
- When: 맞는 비밀번호와 틀린 비밀번호로 각각 로그인한다
- Then: 맞으면 200과 토큰, 틀리거나 없는 이메일이면 401 `INVALID_CREDENTIALS`

### AC-004: 보호된 경로는 유효한 access 토큰만 통과한다
- Given: 가입한 사용자의 access 토큰
- When: 유효한 토큰, 위조된 토큰, 만료된 토큰(시각 고정), 헤더 없음으로 `GET /api/v1/rooms`를 호출한다
- Then: 유효한 토큰만 200, 나머지는 401이며 만료된 토큰의 에러 코드는 `TOKEN_EXPIRED`, 그 외는 `UNAUTHORIZED`

### AC-005: refresh 토큰으로 새 토큰을 받고 쓴 토큰은 다시 못 쓴다
- Given: 로그인해서 받은 refresh 토큰
- When: `POST /api/v1/auth/refresh`를 두 번 같은 토큰으로 호출한다
- Then: 첫 번째는 200과 새 토큰 쌍, 두 번째는 401 `INVALID_REFRESH_TOKEN`. 14일이 지난 refresh 토큰도 401

### AC-006: 로그아웃하면 그 refresh 토큰을 못 쓴다
- Given: 로그인한 사용자
- When: `POST /api/v1/auth/logout`에 refresh 토큰을 보낸 뒤 그 토큰으로 refresh를 시도한다
- Then: 로그아웃은 204, 이후 refresh는 401 `INVALID_REFRESH_TOKEN`

### AC-007: 탈퇴하면 사용자와 데이터가 모두 지워진다
- Given: 설문과 대화 기록이 있는 사용자
- When: `DELETE /api/v1/users/me`를 호출한다
- Then: 204, 그 사용자의 users·surveys·rooms·personas·chat_messages·refresh_tokens 행이 없고, 이전 access 토큰으로 호출하면 401

### AC-008: 이식한 core 모듈이 원본 규칙을 지킨다
- Given: `app.core`의 validate, templates, profile 모듈
- When: 템플릿에 남은 `{{`, 100자 미만 일기, 날짜 형식 오류, 원본 Profile JSON을 넣는다
- Then: 템플릿은 `TemplateError`, 100자 미만 일기는 유효 일기에서 빠지고(기준값은 인자), 형식 오류는 `DiaryFormatError`, Profile은 원본과 같은 한글 필드로 검증된다. `core/prompts/profile_prompt.txt`·`chat_prompt.txt`는 원본 파일과 내용이 같다

### AC-009: 설문을 내면 임시 인격 방이 만들어진다
- Given: 로그인한 사용자, 가짜 LLM이 올바른 프로필 JSON을 돌려줌
- When: `/meta`의 모든 문항에 답해 `PUT /api/v1/survey`를 보낸다
- Then: 200과 `room_id`를 받고, `GET /api/v1/rooms/{room_id}`는 `kind=survey`, `status=built`이며, 저장된 프로필의 모든 근거 문장과 사건 기록은 빈 목록이고 `생각하는_방식.추정`은 true다. `GET /api/v1/survey`는 저장한 답을 돌려준다

### AC-010: 잘못된 설문 답은 거부한다
- Given: 로그인한 사용자
- When: 문항을 빠뜨리거나, 없는 문항 id를 넣거나, 선택형 문항에 선택지 밖의 값을 넣어 보낸다
- Then: 422 `VALIDATION_ERROR`이고 방이 만들어지지 않는다

### AC-011: 인격 생성은 총 3번 시도하고 결과에 따라 상태가 바뀐다
- Given: 가짜 LLM이 처음 2번은 형식이 틀린 응답, 3번째는 올바른 응답을 주는 경우와 3번 모두 틀린 응답을 주는 경우
- When: 설문을 제출한다
- Then: 앞의 경우 방은 `built`, 뒤의 경우 `failed`이고 LLM 호출은 각각 정확히 3번이다. `failed` 방에 `POST /api/v1/rooms/{id}/build`를 보내면 202이고 다시 생성한다. `built`나 `building` 방이면 409 `ROOM_NOT_BUILDABLE`

### AC-012: 설문을 다시 내면 인격을 새로 만들고 대화 기록을 지운다
- Given: 설문 방에서 대화를 2턴 한 사용자
- When: 설문을 다른 답으로 다시 제출한다
- Then: 같은 `room_id`가 돌아오고, 방은 새 프로필로 `built`이며, `GET /api/v1/rooms/{id}/chat`은 빈 목록이다

### AC-013: 임시 인격과 대화하면 답과 근거(빈 목록)를 받고 기록이 남는다
- Given: `built` 상태의 설문 방
- When: `POST /api/v1/rooms/{id}/chat`에 `{message, mood}`를 보낸다
- Then: 200과 `{reply, evidence: []}`를 받고, `GET /api/v1/rooms/{id}/chat`에 사용자 메시지와 답이 순서대로 있다. LLM에 보낸 system 메시지는 채운 `chat_prompt.txt`로 시작하고 `{{`가 남아 있지 않으며 `chat_output_instruction.txt`의 내용이 그대로 들어 있다

### AC-014: 대화는 최근 10턴만 LLM에 보낸다
- Given: 이미 12턴 대화한 설문 방
- When: 13번째 메시지를 보낸다
- Then: LLM에 보낸 메시지는 system 1개 + 최근 10턴(20개) + 새 메시지 1개, 총 22개다

### AC-015: LLM 응답이 JSON이 아니거나 방에 없는 날짜를 주면 안전하게 처리한다
- Given: 가짜 LLM이 JSON이 아닌 글, 또는 `evidence_dates`에 방에 없는 날짜를 준다
- When: 대화 메시지를 보낸다
- Then: JSON이 아니면 응답 전체가 `reply`이고 근거는 빈 목록, 방에 없는 날짜는 버려진다

### AC-016: 대화할 수 없는 상황은 알맞은 에러를 준다
- Given: `built`가 아닌 방, 다른 사용자의 방, LLM 호출 자체가 실패하는 경우
- When: 대화 메시지를 보낸다
- Then: 각각 409 `ROOM_NOT_READY`, 404 `NOT_FOUND`, 502 `LLM_ERROR`이고 어느 경우에도 대화 기록이 남지 않는다

### AC-017: 대화 기록을 지울 수 있다
- Given: 대화 기록이 있는 방
- When: `DELETE /api/v1/rooms/{id}/chat`
- Then: 204, 이후 기록 조회는 빈 목록이고 방과 프로필은 그대로다

### AC-018: 가입 → 설문 → 대화가 한 흐름으로 동작한다
- Given: 가짜 LLM을 쓰는 새 앱
- When: 가입 → `/meta` 조회 → 설문 제출 → 방 상태 조회 → 대화 2번 → 기록 조회를 차례로 한다
- Then: 모든 요청이 성공하고 기록에 4개 메시지가 있으며, 실제 구현으로 바뀐 경로(auth·users·survey·rooms·meta) 응답에는 `X-Mock` 헤더가 없고, 목으로 남은 경로(일기·미디어·커플·공유)는 유효한 토큰으로 호출하면 `X-Mock: true`다
