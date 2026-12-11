# AI 일기장 — "과거의 나와 대화" (프로토타입)

> **빠른 시작 (Windows, `diary_ai` 폴더의 PowerShell에서)**
> 1. `python -m venv .venv` → `.venv\Scripts\activate` → `pip install -r requirements.txt`
> 2. `copy .env.example .env` 후 `.env`에 `OPENAI_API_KEY`, `OPENAI_MODEL` 입력
> 3. `streamlit run app.py` → 브라우저에서 **📘 샘플로 시작** → 프로필 만들기 → 대화
>
> 인터넷 주소로 공개하려면 → [DEPLOY.md](DEPLOY.md) (Streamlit Community Cloud, 비밀번호 잠금 포함)
> 웹 앱 백엔드(FastAPI, 카카오 로그인) → [backend/README.md](backend/README.md)

내가 쓴 일기 20편 이상을 분석해 "그 시기의 나" 프로필(`profile.json`)을 만들고,
그 프로필로 과거의 나처럼 말하는 상대와 터미널에서 대화하는 프로그램입니다.
모델을 학습시키지 않고, 프롬프트 + 프로필 방식으로 동작합니다.

## 1. 설치

Python 3.11 이상이 필요합니다.

```bash
cd diary_ai
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 2. API 키와 모델 설정

`.env.example`을 복사해 `.env`를 만들고 값을 채웁니다.

```bash
cp .env.example .env
```

```
OPENAI_API_KEY=sk-...본인 키...
OPENAI_MODEL=사용할_모델명
```

- `OPENAI_MODEL`은 기본값이 없습니다. 비어 있으면 실행 시 안내 메시지가 나옵니다.
  JSON 모드(`response_format={"type": "json_object"}`)를 지원하는 모델을 쓰세요.
- `.env`는 `.gitignore`에 들어 있으니 저장소에 올라가지 않습니다. 키를 코드에 직접 쓰지 마세요.

## 3. 실행 순서

```bash
python main.py check                  # ① 일기 검증만 (API 키 불필요)
python main.py build-profile          # ② 검증 후 profile.json 생성
python main.py chat --mood 슬픔       # ③ 과거의 나와 대화
```

내 일기 파일을 쓰려면 `--diaries` 옵션을 붙입니다.

```bash
python main.py build-profile --diaries my.json
python main.py chat --diaries my.json
```

### 웹 데모 (Streamlit)

```bash
streamlit run app.py
```

브라우저가 열리면(안 열리면 http://localhost:8501) 세 탭을 차례로 진행합니다.
1. **① 일기 입력** — `📘 샘플로 시작`, JSON 파일 업로드, 또는 날짜+본문 직접 입력. 검증 결과가 바로 나옵니다.
2. **② 프로필 만들기** — 버튼을 누르면 `profile.json`이 저장되고, 근거 문장 경고가 표시됩니다.
   이미 만든 `profile.json`이 있으면 `저장된 profile.json 불러오기`로 API 호출 없이 바로 대화할 수 있습니다.
3. **③ 대화** — 기분을 고르고 대화합니다. 대화 중에도 기분을 바꿀 수 있고, 최근 10턴만 기억합니다.

API 키나 모델이 없어도 앱은 열리고, 설정 방법을 안내합니다 (일기 검증은 키 없이 가능).
일기와 프로필은 이 폴더에만 저장되며, 외부로는 OpenAI API 호출 때만 전송됩니다.
(Streamlit 사용 통계 전송은 `.streamlit/config.toml`에서 꺼 두었습니다.)

### 평가 스크립트

```bash
python eval.py
```

앞 15편으로 프로필을 만들고, 남은 5편의 첫 문장(상황)을 질문으로 던져 답변을 모읍니다.
결과는 `eval_result.md`에 마크다운 표(AI 답변 vs 실제 일기, 점수 칸 비어 있음)로 저장됩니다.

### 대화 중 명령어 (CLI)
| 입력 | 동작 |
|---|---|
| `/mood 기쁨` | 기분 바꾸기 (기쁨/슬픔/화남/불안/평온) |
| `/quit` | 종료 |

`--mood`를 빼면 시작할 때 기분을 고르라고 물어봅니다. 대화 기록은 최근 10턴만 기억합니다.

## 4. 일기 파일 형식

```json
[
  {"date": "2026-11-01", "content": "일기 본문..."}
]
```

검증 규칙:
- 100자 미만 일기는 분석에서 제외되고, 몇 번째 일기인지 알려 줍니다.
- 유효 일기 **20편 이상**, 글자 수 합계 **3,000자 이상**이어야 프로필을 만듭니다.
- 날짜 형식 오류(YYYY-MM-DD 아님), 빈 내용, 날짜 중복은 에러입니다.

`samples/diaries.json`에 가상의 20대가 쓴 샘플 일기 20편이 들어 있습니다.

## 5. 결과 파일

- `profile.json` — 생성된 프로필 (말투, 감정 패턴, 사건 기록 등)
- `my_diaries.json` — 웹 데모에서 프로필을 만들 때 쓴 일기 사본 (CLI에서 `--diaries my_diaries.json`으로 재사용 가능)
- `eval_result.md`, `eval_profile.json` — 평가 스크립트 결과
- `profile_error.txt` — 모델 응답이 3번 모두 형식에 맞지 않을 때 원본 응답 저장
- 프로필의 근거 문장이 실제 일기에 없으면 경고로 표시됩니다 (프로필은 그대로 저장).

## 6. 테스트

API 키 없이 실행됩니다 (API 호출은 가짜 클라이언트로 대체).

```bash
pytest
```

## 폴더 구조

```
app.py              웹 데모 (Streamlit)
eval.py             15편/5편 비교 평가 스크립트
main.py             CLI 진입점
validate.py         일기 검증
profile_builder.py  프로필 생성
chat.py             대화
schemas.py          pydantic 프로필 모델
templates.py        {{자리표시자}} 치환 도구
llm.py              환경변수에서 OpenAI 클라이언트/모델 읽기
prompts/            프로필 생성/대화 프롬프트
samples/            샘플 일기
backend/            웹 백엔드 (FastAPI, 카카오 로그인) — backend/README.md
tests/              테스트
```
