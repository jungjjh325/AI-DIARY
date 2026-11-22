"""AI 일기장 '과거의 나와 대화' — 웹 데모 (Streamlit).

실행: streamlit run app.py   (인터넷 배포 방법은 DEPLOY.md)
핵심 로직(검증·프로필 생성·대화)은 validate / profile_builder / chat 모듈을 그대로 쓰고,
이 파일에는 화면 코드만 둔다.
"""
import hmac
import json
import os
from datetime import date
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from chat import MAX_TURNS, MOODS, ChatSession, load_profile
from schemas import Profile
from llm import ConfigError, config_problems
from profile_builder import ProfileBuildError, create_profile, mismatch_message
from validate import (
    MIN_CHARS_PER_DIARY, MIN_TOTAL_CHARS, MIN_VALID_COUNT,
    DiaryFormatError, parse_diaries, validate_diaries,
)

BASE_DIR = Path(__file__).resolve().parent
# 결과 파일 저장 위치 (테스트에서는 임시 폴더로 바꾼다)
DATA_DIR = Path(os.getenv("DIARY_AI_DATA_DIR", BASE_DIR))
SAMPLE_PATH = BASE_DIR / "samples" / "diaries.json"
PROFILE_PATH = DATA_DIR / "profile.json"
MY_DIARIES_PATH = DATA_DIR / "my_diaries.json"

DISCLAIMER = "이 대화는 AI가 일기를 바탕으로 만든 모방이며 실제 과거의 내가 아닙니다."
PRIVACY_LOCAL = (
    "🔒 일기와 프로필은 이 컴퓨터(diary_ai 폴더)에만 저장됩니다. "
    "외부로는 '프로필 만들기'와 '대화'를 할 때 OpenAI API 호출로만 전송됩니다."
)
PRIVACY_CLOUD = (
    "🔒 이 웹 버전은 입력한 일기와 프로필을 서버에 파일로 저장하지 않습니다. "
    "새로고침하거나 탭을 닫으면 사라지니, 필요하면 profile.json을 내려받아 두세요. "
    "앱은 Streamlit Community Cloud 서버에서 실행되고, 일기 내용은 '프로필 만들기'와 '대화' 때 OpenAI API로 전송됩니다."
)
SECRET_KEYS = ("OPENAI_API_KEY", "OPENAI_MODEL", "APP_PASSWORD", "DIARY_AI_MODE")
MAX_BUILDS_PER_SESSION = 3     # 웹 배포에서 한 사람(세션)이 만들 수 있는 프로필 수
MAX_MESSAGES_PER_SESSION = 60  # 웹 배포에서 한 사람(세션)이 보낼 수 있는 메시지 수

load_dotenv(BASE_DIR / ".env")
st.set_page_config(page_title="AI 일기장", page_icon="📔", layout="centered")


def load_streamlit_secrets() -> None:
    """Streamlit Cloud의 Secrets 값을 환경변수로 옮긴다. (이미 설정된 값은 그대로 둔다)"""
    try:
        secrets = {k: st.secrets[k] for k in SECRET_KEYS if k in st.secrets}
    except Exception:  # secrets.toml이 없으면 그냥 넘어간다 (로컬 실행)
        return
    for k, v in secrets.items():
        if str(v).strip() and not os.getenv(k, "").strip():
            os.environ[k] = str(v).strip()


load_streamlit_secrets()
# 웹 배포 모드: 여러 사람이 같은 서버를 쓰므로 파일을 저장하지 않고 비밀번호를 요구한다.
# Secrets에 DIARY_AI_MODE="cloud"를 넣거나, Streamlit Cloud 경로(/mount/src/)에서 실행되면 켜진다.
CLOUD = (os.getenv("DIARY_AI_MODE", "").strip().lower() == "cloud"
         or str(BASE_DIR).startswith("/mount/src/"))
APP_PASSWORD = os.getenv("APP_PASSWORD", "").strip()


# ---------------------------------------------------------------- 상태 관리
def init_state() -> None:
    defaults = {
        "raw": None,          # 검증에 쓴 일기 목록 (list[dict])
        "source": "",         # 일기 출처 설명
        "result": None,       # ValidationResult
        "format_error": "",   # 날짜 오류 등 형식 오류 메시지
        "manual": [],         # 직접 입력한 일기
        "upload_id": None,    # 마지막으로 처리한 업로드 파일
        "profile": None,
        "missing": [],        # 정확히 일치하지 않는 근거 문장
        "session": None,      # ChatSession
        "log": [],            # 화면에 보여줄 대화 기록
        "authed": False,      # 비밀번호 통과 여부
        "builds": 0,          # 이 세션에서 프로필을 만든 횟수
        "messages": 0,        # 이 세션에서 보낸 메시지 수
        "profile_upload_id": None,
    }
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def reset_profile_and_chat() -> None:
    st.session_state.profile = None
    st.session_state.missing = []
    reset_chat()


def reset_chat() -> None:
    st.session_state.session = None
    st.session_state.log = []


def set_diaries(raw: list[dict], source: str) -> None:
    """일기를 받아 validate.py로 검증하고 결과를 상태에 저장한다."""
    st.session_state.raw = raw
    st.session_state.source = source
    st.session_state.format_error = ""
    st.session_state.result = None
    reset_profile_and_chat()
    try:
        st.session_state.result = validate_diaries(raw)
    except DiaryFormatError as e:
        st.session_state.format_error = str(e)


def use_profile(profile: Profile, missing: list[str] | None = None) -> None:
    st.session_state.profile = profile
    st.session_state.missing = missing or []
    reset_chat()


def load_sample() -> None:
    set_diaries(parse_diaries(SAMPLE_PATH.read_text(encoding="utf-8")), "샘플 일기 (samples/diaries.json)")


# ---------------------------------------------------------------- 공용 화면 조각
def show_config_help(problems: list[str]) -> None:
    st.error("OpenAI 설정이 없어서 프로필 만들기와 대화는 아직 할 수 없어요. (일기 검증은 가능)")
    with st.expander("설정 방법 보기", expanded=True):
        for p in problems:
            st.markdown(f"- {p.splitlines()[0]}")
        if CLOUD:
            st.markdown(
                "운영자: Streamlit Cloud 앱 화면 오른쪽 아래 **Manage app → ⋮ → Settings → Secrets**에 "
                "아래 값을 넣고 저장하세요. (자세한 방법은 저장소의 DEPLOY.md)\n"
                "```\nOPENAI_API_KEY = \"sk-본인키\"\nOPENAI_MODEL = \"사용할_모델명\"\n```"
            )
            return
        st.markdown(
            "1. `diary_ai` 폴더의 `.env.example`을 복사해서 `.env` 파일을 만듭니다.\n"
            "2. `.env`에 아래 두 줄을 채우고 저장합니다.\n"
            "```\nOPENAI_API_KEY=sk-본인키\nOPENAI_MODEL=사용할_모델명\n```\n"
            "3. 이 페이지를 새로고침(F5)합니다. 그래도 안 되면 터미널에서 Ctrl+C로 끄고 "
            "`streamlit run app.py`로 다시 실행하세요."
        )


def show_validation(result, excluded_note: bool = True) -> None:
    c1, c2, c3 = st.columns(3)
    c1.metric(f"유효 일기 (기준 {MIN_VALID_COUNT}편)", f"{len(result.valid)}편")
    c2.metric(f"글자 수 합계 (기준 {MIN_TOTAL_CHARS:,}자)", f"{result.total_chars:,}자")
    c3.metric("제외된 일기", f"{len(result.excluded)}편")
    if result.valid:
        st.caption(f"기간: {result.start_date} ~ {result.end_date}")
    if result.excluded and excluded_note:
        nums = ", ".join(f"{n}번" for n in result.excluded)
        st.warning(f"{MIN_CHARS_PER_DIARY}자 미만이라 분석에서 제외된 일기: {nums}")
    if result.ok:
        st.success("✅ 분석 조건을 만족합니다. ② 프로필 만들기로 넘어가세요.")
    else:
        st.error("❌ 분석 조건이 부족해서 프로필을 만들 수 없어요.\n\n" + "\n".join(f"- {p}" for p in result.problems))


# ---------------------------------------------------------------- 화면 1: 일기 입력
def page_input() -> None:
    st.subheader("① 일기 입력")
    st.button("📘 샘플로 시작", key="sample", type="primary", on_click=load_sample,
              help="가상의 20대가 쓴 샘플 일기 20편으로 바로 시연합니다.")

    mode = st.radio("입력 방식", ["JSON 파일 업로드", "직접 입력"], horizontal=True, key="input_mode")

    if mode == "JSON 파일 업로드":
        st.caption('형식: `[{"date": "2026-11-01", "content": "일기 본문..."}, ...]`')
        up = st.file_uploader("일기 JSON 파일", type=["json"], key="uploader")
        if up is not None and up.file_id != st.session_state.upload_id:
            st.session_state.upload_id = up.file_id
            try:
                set_diaries(parse_diaries(up.getvalue().decode("utf-8-sig")), f"업로드 파일 ({up.name})")
            except (DiaryFormatError, UnicodeDecodeError) as e:
                st.session_state.result = None
                st.session_state.format_error = f"파일을 읽을 수 없어요: {e}"
    else:
        with st.form("manual_form", clear_on_submit=True):
            d = st.date_input("날짜", value=date.today(), format="YYYY-MM-DD")
            text = st.text_area("본문", height=150, placeholder=f"{MIN_CHARS_PER_DIARY}자 이상 써야 분석에 들어가요.")
            if st.form_submit_button("일기 추가"):
                st.session_state.manual.append({"date": d.isoformat(), "content": text})
        manual = st.session_state.manual
        st.caption(f"직접 입력한 일기 {len(manual)}편")
        for i, item in enumerate(manual):
            col1, col2 = st.columns([6, 1])
            col1.markdown(f"**{i + 1}. [{item['date']}]** ({len(item['content'].strip())}자) "
                          f"{item['content'][:40]}…")
            if col2.button("삭제", key=f"del_{i}"):
                manual.pop(i)
                st.rerun()
        if manual and st.button("이 일기들로 검증하기", key="validate_manual"):
            set_diaries(list(manual), "직접 입력")

    st.divider()
    if st.session_state.format_error:
        st.error(st.session_state.format_error)
    result = st.session_state.result
    if result is not None:
        st.markdown(f"**검증 결과** — {st.session_state.source}")
        show_validation(result)
        st.download_button("입력한 일기 내려받기 (JSON)", key="dl_diaries",
                           data=json.dumps(st.session_state.raw, ensure_ascii=False, indent=2),
                           file_name="my_diaries.json", mime="application/json")
        with st.expander("유효 일기 미리보기"):
            for d in result.valid:
                st.markdown(f"**[{d.date}]** {d.content}")
    elif not st.session_state.format_error:
        st.info("샘플로 시작하거나, 일기 파일을 올리거나, 직접 입력해 주세요.")


# ---------------------------------------------------------------- 화면 2: 프로필
def page_profile(problems: list[str]) -> None:
    st.subheader("② 프로필 만들기")
    result = st.session_state.result
    ready = result is not None and result.ok
    if not ready:
        st.info("먼저 ① 일기 입력에서 분석 조건(20편 이상, 3,000자 이상)을 만족하는 일기를 준비해 주세요.")
    if problems:
        show_config_help(problems)

    limit_hit = CLOUD and st.session_state.builds >= MAX_BUILDS_PER_SESSION
    if limit_hit:
        st.warning(f"이 웹 버전에서는 한 번 접속에 프로필을 {MAX_BUILDS_PER_SESSION}번까지 만들 수 있어요.")

    col1, col2 = st.columns(2)
    clicked = col1.button("🧠 프로필 만들기", key="build", type="primary",
                          disabled=not ready or bool(problems) or limit_hit)
    if not CLOUD and PROFILE_PATH.exists() and ready and col2.button("저장된 profile.json 불러오기", key="load_profile"):
        try:
            use_profile(load_profile(PROFILE_PATH))
            st.success("저장된 프로필을 불러왔어요. (이번에 입력한 일기로 만든 프로필인지 확인하세요)")
        except Exception as e:
            st.error(f"profile.json을 읽을 수 없어요: {e}")
    if CLOUD and ready:
        # 웹 버전: 전에 내려받은 profile.json을 올려서 API 호출 없이 바로 대화
        up = col2.file_uploader("내려받아 둔 profile.json 올리기", type=["json"], key="profile_upload")
        if up is not None and up.file_id != st.session_state.profile_upload_id:
            st.session_state.profile_upload_id = up.file_id
            try:
                use_profile(Profile.model_validate_json(up.getvalue().decode("utf-8-sig")))
                st.success("올린 프로필을 불러왔어요. (이번에 입력한 일기로 만든 프로필인지 확인하세요)")
            except Exception as e:
                st.error(f"profile.json 형식이 맞지 않아요: {e}")

    if clicked and not limit_hit:  # 버튼이 그려진 뒤 들어온 클릭도 한도를 다시 확인
        with st.spinner(f"일기 {len(result.valid)}편을 분석하는 중이에요... (1분 정도 걸릴 수 있어요)"):
            st.session_state.builds += 1
            try:
                # 웹 배포에서는 여러 사람이 서버를 같이 쓰므로 파일로 남기지 않는다
                profile, missing = create_profile(
                    result,
                    output_path=None if CLOUD else PROFILE_PATH,
                    error_path=None if CLOUD else DATA_DIR / "profile_error.txt",
                )
            except (ProfileBuildError, ConfigError) as e:
                st.error(f"프로필을 만들지 못했어요: {e}")
            except Exception as e:  # 네트워크·인증·모델명 오류 등
                st.error(f"OpenAI API 호출 중 오류가 났어요: {e}")
            else:
                use_profile(profile, missing)
                if CLOUD:
                    st.success("✅ 프로필을 만들었어요. 아래에서 profile.json을 내려받아 둘 수 있어요. ③ 대화로 넘어가세요.")
                else:
                    MY_DIARIES_PATH.write_text(
                        json.dumps(st.session_state.raw, ensure_ascii=False, indent=2), encoding="utf-8")
                    st.success(f"✅ 프로필을 만들어 {PROFILE_PATH.name}에 저장했어요. ③ 대화로 넘어가세요.")

    profile = st.session_state.profile
    if profile is None:
        return
    if st.session_state.missing:
        st.warning(mismatch_message(len(st.session_state.missing)) + "\n\n"
                   + "\n".join(f"- {s}" for s in st.session_state.missing))

    b = profile.기본_성향
    st.markdown(f"**말투** — {b.말투.설명}")
    if b.말투.자주_쓰는_표현:
        st.markdown("자주 쓰는 표현: " + " · ".join(f"`{x}`" for x in b.말투.자주_쓰는_표현))
    st.markdown(f"**관심사** — {b.관심사.설명}")
    tag = " _(추정)_" if b.생각하는_방식.추정 else ""
    st.markdown(f"**생각하는 방식** — {b.생각하는_방식.설명}{tag}")
    if profile.감정_패턴:
        st.markdown("**감정 패턴**")
        st.dataframe([{"감정": e.감정, "빈도": e.빈도, "주요 원인": ", ".join(e.주요_원인),
                       "이때 말투": e.이_감정일_때_말투} for e in profile.감정_패턴],
                     hide_index=True, width="stretch")
    with st.expander(f"사건 기록 {len(profile.사건_기록)}개 · 고민/바람 · 모르는 것"):
        st.dataframe([e.model_dump() for e in profile.사건_기록], hide_index=True, width="stretch")
        st.markdown("**반복되는 고민·바람**: " + (", ".join(profile.반복되는_고민_바람) or "없음"))
        st.markdown("**이 시기에 모르는 것**: " + (", ".join(profile.이_시기에_모르는_것) or "없음"))
    data = json.dumps(profile.model_dump(), ensure_ascii=False, indent=2)
    st.download_button("profile.json 내려받기", data, file_name="profile.json", mime="application/json")


# ---------------------------------------------------------------- 화면 3: 대화
def page_chat(problems: list[str]) -> None:
    st.subheader("③ 과거의 나와 대화")
    profile, result = st.session_state.profile, st.session_state.result
    if profile is None or result is None or not result.valid:
        st.info("먼저 ② 프로필 만들기를 끝내 주세요.")
        return
    if problems:
        show_config_help(problems)
        return

    col1, col2 = st.columns([3, 1])
    mood = col1.selectbox("과거의 나의 기분", MOODS, key="mood")
    col2.write("")
    if col2.button("대화 초기화", key="reset_chat"):
        reset_chat()

    if st.session_state.session is None:
        try:
            st.session_state.session = ChatSession(profile, result.start_date, result.end_date, mood)
        except ConfigError as e:
            st.error(str(e))
            return
    session: ChatSession = st.session_state.session
    if session.mood != mood:  # 대화 중 기분 변경
        session.set_mood(mood)
        st.session_state.log.append({"role": "note", "content": f"기분을 '{mood}'(으)로 바꿨어요"})

    st.caption(f"{result.start_date} ~ {result.end_date}의 나 · 최근 {MAX_TURNS}턴만 기억해요 "
               f"(지금 {len(session.turns)}턴)")

    box = st.container()
    with box:
        for m in st.session_state.log:
            render_message(m)

    if CLOUD and st.session_state.messages >= MAX_MESSAGES_PER_SESSION:
        st.warning(f"이 웹 버전에서는 한 번 접속에 메시지를 {MAX_MESSAGES_PER_SESSION}개까지 보낼 수 있어요.")
        return
    text = st.chat_input("지금의 나로서 말을 걸어 보세요", key="chat_text")
    if text:
        st.session_state.messages += 1
        user_msg = {"role": "user", "content": text}
        with box:
            render_message(user_msg)
            with st.spinner("그때의 내가 생각하는 중..."):
                try:
                    reply = session.send(text)
                except Exception as e:
                    st.error(f"답변을 받지 못했어요: {e}")
                    return
        st.session_state.log += [user_msg, {"role": "assistant", "content": reply}]
        st.rerun()


def render_message(m: dict) -> None:
    if m["role"] == "note":
        st.caption(f"— {m['content']} —")
        return
    avatar = "🧑" if m["role"] == "user" else "📔"
    with st.chat_message(m["role"], avatar=avatar):
        st.markdown(m["content"])


# ---------------------------------------------------------------- 비밀번호 잠금
def password_gate() -> bool:
    """APP_PASSWORD가 있으면 비밀번호를 맞혀야 들어갈 수 있다. 통과하면 True."""
    if CLOUD and not APP_PASSWORD:
        st.error(
            "운영자 설정 필요: 웹 배포에서는 Secrets에 APP_PASSWORD를 꼭 넣어야 합니다. "
            "(링크를 아는 누구나 운영자의 OpenAI 키로 요금을 쓰는 것을 막기 위해서예요)\n\n"
            "Manage app → ⋮ → Settings → Secrets에 `APP_PASSWORD = \"원하는_비밀번호\"`를 추가하세요."
        )
        return False
    if not APP_PASSWORD or st.session_state.authed:
        return True
    with st.form("login"):
        pw = st.text_input("접속 비밀번호", type="password")
        if st.form_submit_button("입장"):
            if hmac.compare_digest(pw.encode("utf-8"), APP_PASSWORD.encode("utf-8")):
                st.session_state.authed = True
                st.rerun()
            st.error("비밀번호가 맞지 않아요.")
    return False


# ---------------------------------------------------------------- 메인
def main() -> None:
    init_state()
    st.title("📔 AI 일기장 — 과거의 나와 대화")
    st.warning(f"⚠️ {DISCLAIMER}")
    st.caption(PRIVACY_CLOUD if CLOUD else PRIVACY_LOCAL)
    if not password_gate():
        return

    problems = config_problems()
    tab1, tab2, tab3 = st.tabs(["① 일기 입력", "② 프로필 만들기", "③ 대화"])
    with tab1:
        page_input()
    with tab2:
        page_profile(problems)
    with tab3:
        page_chat(problems)


main()
