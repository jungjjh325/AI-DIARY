# 인터넷에 배포하기 (Streamlit Community Cloud, 무료)

배포하면 `https://원하는이름.streamlit.app` 같은 주소가 생기고, 링크와 비밀번호를 아는 사람은 누구나 브라우저로 쓸 수 있습니다.

## 배포 전에 알아둘 것
- **요금:** 모든 사용자가 **운영자(나)의 OpenAI 키**로 호출합니다. 그래서 웹 버전은
  - `APP_PASSWORD`가 없으면 앱이 열리지 않고,
  - 한 번 접속(세션)당 프로필 3번, 메시지 60개까지로 제한합니다 (`app.py`의 `MAX_BUILDS_PER_SESSION`, `MAX_MESSAGES_PER_SESSION`).
  - OpenAI 대시보드(platform.openai.com)에서 **월 사용 한도**도 꼭 걸어 두세요.
- **개인정보:** 웹 버전에서 입력한 일기는 Streamlit Cloud 서버를 거쳐 OpenAI로 전송됩니다.
  서버에 파일로 저장하지는 않으며(`DIARY_AI_MODE="cloud"`), 새로고침하면 사라집니다. 실제 개인 일기는 로컬 실행을 권장합니다.

## 배포 순서
1. https://share.streamlit.io 에 접속해 **GitHub 계정으로 로그인**합니다.
   - 저장소가 Private이면, GitHub 연결할 때 **비공개 저장소 접근 권한**을 허용해야 목록에 보입니다.
2. **Create app**(또는 New app) → **GitHub에서 배포**를 고르고 아래처럼 입력합니다.
   - Repository: `jungjjh325/AI-DIARY`
   - Branch: `main`
   - Main file path: `app.py`
   - App URL: 원하는 이름 (예: `ai-diary-demo`)
3. **Advanced settings**를 열어
   - Python version: `3.12` (3.11 이상이면 됨)
   - **Secrets** 칸에 아래를 붙여 넣고 값을 바꿉니다. (`.streamlit/secrets.toml.example` 참고)
     ```toml
     OPENAI_API_KEY = "sk-본인키"
     OPENAI_MODEL = "사용할_모델명"
     APP_PASSWORD = "친구들에게_알려줄_비밀번호"
     DIARY_AI_MODE = "cloud"
     ```
4. **Deploy**를 누르고 설치가 끝날 때까지 몇 분 기다립니다.
5. 생긴 주소와 `APP_PASSWORD`를 시연할 사람에게 알려줍니다.

## 배포 후
- GitHub `main`에 새 커밋이 올라가면 앱이 자동으로 다시 배포됩니다.
- Secrets 수정: 앱 화면 오른쪽 아래 **Manage app** → **⋮** → **Settings** → **Secrets**.
- 한동안 아무도 안 쓰면 앱이 잠들고, 다음 접속 때 깨우는 데 시간이 조금 걸립니다.
- 오류가 나면 **Manage app**에서 로그를 볼 수 있습니다.
