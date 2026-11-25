# AGENTS.md — 작업 규칙 요약

## 목표
일기 20편 이상으로 "그 시기의 나" 프로필(profile.json)을 만들고, 그 프로필로 과거의 나처럼 대화하는 터미널 프로그램.
파인튜닝 없음. 프롬프트 + 프로필 방식.

## 기술 규칙
- Python 3.11+, `openai` SDK, `pydantic` v2, `python-dotenv`만 사용.
- 모델명은 환경변수 `OPENAI_MODEL`에서만 읽는다. 코드에 기본값을 두지 않고, 없으면 한국어 에러로 안내.
- API 키는 환경변수 `OPENAI_API_KEY`로만. 키를 코드/저장소에 넣지 않는다. `.env`는 `.gitignore`에 있다.
- OpenAI API 외 외부 서비스 금지 (벡터 DB, 웹 프레임워크 금지). 일기 전체를 프롬프트에 통째로 넣는다.
  - **예외:** 웹 데모 `app.py`에 한해 Streamlit 사용을 허용한다 (requirements.txt에 추가됨).
    Streamlit 사용 통계 전송은 `.streamlit/config.toml`에서 끈다.
  - **웹 배포:** Streamlit Community Cloud 배포를 허용한다 (DEPLOY.md). 배포 시 `DIARY_AI_MODE="cloud"`로
    - 서버에 profile.json / my_diaries.json / profile_error.txt를 쓰지 않는다 (여러 사람이 서버를 공유하므로).
    - `APP_PASSWORD`가 없으면 앱을 열지 않는다. 세션당 프로필 3번, 메시지 60개로 제한한다.
    - 개인정보 안내문을 클라우드용(서버 경유, 파일 미저장)으로 바꿔 표시한다.
    - 키·모델·비밀번호는 Streamlit Secrets로만 받는다 (코드/저장소에 넣지 않음).
    그 외 웹 프레임워크, 외부 서비스, 벡터 DB는 여전히 금지.
  - 데모 UI에는 검증·프로필 생성·대화 로직을 복붙하지 않고 validate / profile_builder / chat 모듈을 재사용한다.
  - **예외: `backend/` (타임룸 앱 서버).** 「타임룸 백엔드 작업 지시서」에 따라 FastAPI, SQLAlchemy/Alembic, MySQL,
    APScheduler, Anthropic SDK 사용을 허용한다. 규칙은 `backend/README.md`를 따른다.
    - 루트의 validate / templates / schemas / prompts는 `backend/app/core/`로 이식해 쓴다. prompts는 원문 그대로 복사
      (테스트로 같은지 검사). 백엔드에서 붙이는 지시는 `backend/app/core/prompts_extra/`에만 둔다.
    - 키·비밀번호는 환경변수로만, 로그에 일기 본문·프롬프트·LLM 응답 원문을 남기지 않는다.
    - 테스트는 `cd backend && python -m pytest`, API 키·MySQL 없이 통과해야 한다.
    - 벡터 DB·파인튜닝은 여전히 금지.

## 검증 규칙 (validate.py)
- 100자 미만 일기는 유효 일기에서 제외하고 편 번호를 출력.
- 분석 조건: 유효 일기 20편 이상 AND 글자 수 합계 3,000자 이상. 미달 시 부족한 수치를 한국어로 안내하고 중단.
- 날짜 형식 오류(YYYY-MM-DD 아님), 빈 내용, 날짜 중복은 에러.

## 프로필 생성 (profile_builder.py)
- 유효 일기를 날짜순으로 `[YYYY-MM-DD]\n본문` 형식으로 이어 붙여 프롬프트에 넣는다.
- JSON 모드로 응답을 받고 `schemas.Profile`로 검증. 실패 시 최대 2번 재시도, 그래도 실패하면 원본을 `profile_error.txt`에 저장.
- 성공 시 `profile.json` 저장 (`ensure_ascii=False`).
- 근거 문장이 일기 본문과 정확히 일치하지 않으면 "정확히 일치하지 않는 문장 N개(표현이 바뀌었을 수 있음)" 경고만 출력 (프로필은 저장). 일치/미세 불일치는 구분하지 않는다.
- 핵심 로직은 `create_profile()`(출력 없음, 프로필과 경고 목록 반환). CLI는 `build_profile()`이 이를 감싸 출력한다.

## 대화 (chat.py)
- profile.json으로 chat_prompt.txt를 채워 system 메시지로 사용.
- 기분: 기쁨/슬픔/화남/불안/평온. `--mood` 또는 선택 입력. 대화 중 `/mood 슬픔`으로 변경.
- 최근 10턴만 유지. `/quit`로 종료.

## 프롬프트 템플릿
- `str.format` 금지. `{{이름}}`을 `str.replace`로 치환 (templates.py).
- 치환 후 `{{`가 남으면 에러.
- prompts/*.txt 내용은 지시서 원문 그대로 유지.
  - 허용된 유일한 추가: chat_prompt.txt의 `{{프로필_반복되는_고민_바람}}`, `{{프로필_이_시기에_모르는_것}}` 섹션과,
    규칙 2번 아래 "[네가 모르는 것]에 해당하는 질문도 지어내지 말고 모른다고 반응해." 한 줄.

## 코드 스타일
- 코드 주석과 사용자 안내 메시지는 한국어.
- 테스트는 API 키 없이 통과해야 한다 (API 호출은 mock).

## 부가 도구
- `app.py`: Streamlit 로컬 데모 (일기 입력 → 프로필 → 대화). 상단에 "AI가 만든 모방" 고지문을 항상 표시.
- `eval.py`: 앞 15편으로 프로필을 만들고 남은 5편 상황을 질문해 `eval_result.md` 마크다운 표로 저장.
