"""profile.json을 바탕으로 '과거의 나'와 대화한다."""
import json
from collections import deque
from datetime import date
from pathlib import Path

from llm import get_client, get_model
from schemas import Profile
from templates import load_prompt, render_template

MOODS = ["기쁨", "슬픔", "화남", "불안", "평온"]
MAX_TURNS = 10  # 최근 10턴(사용자+답변 한 쌍 = 1턴)만 기억


def load_profile(path: str | Path = "profile.json") -> Profile:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"{path} 파일이 없습니다. 먼저 'python main.py build-profile'로 프로필을 만들어 주세요."
        )
    return Profile.model_validate_json(path.read_text(encoding="utf-8"))


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def build_system_prompt(
    profile: Profile, start_date: str, end_date: str, mood: str, today: str | None = None
) -> str:
    data = profile.model_dump()
    return render_template(
        load_prompt("chat_prompt.txt"),
        {
            "시작날짜": start_date,
            "끝날짜": end_date,
            "현재날짜": today or date.today().isoformat(),
            "프로필_기본_성향": _dump(data["기본_성향"]),
            "프로필_감정_패턴": _dump(data["감정_패턴"]),
            "프로필_사건_기록": _dump(data["사건_기록"]),
            "프로필_반복되는_고민_바람": _dump(data["반복되는_고민_바람"]),
            "프로필_이_시기에_모르는_것": _dump(data["이_시기에_모르는_것"]),
            "선택한_감정": mood,
        },
    )


def ask_mood() -> str:
    """기분을 번호나 이름으로 입력받는다."""
    while True:
        print("오늘 과거의 나는 어떤 기분일까요?")
        for i, m in enumerate(MOODS, start=1):
            print(f"  {i}. {m}")
        choice = input("번호 또는 감정 이름: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(MOODS):
            return MOODS[int(choice) - 1]
        if choice in MOODS:
            return choice
        print("잘못 입력했어요. 다시 골라 주세요.\n")


class ChatSession:
    """대화 상태(기분, 최근 기록)를 관리한다."""

    def __init__(self, profile: Profile, start_date: str, end_date: str, mood: str,
                 client=None, model: str | None = None):
        self.profile = profile
        self.start_date = start_date
        self.end_date = end_date
        self.mood = mood
        self.client = client or get_client()
        self.model = model or get_model()
        # (질문, 답변) 한 쌍을 1턴으로 저장. 오래된 턴은 자동으로 밀려난다.
        self.turns: deque[tuple[str, str]] = deque(maxlen=MAX_TURNS)

    def set_mood(self, mood: str) -> None:
        if mood not in MOODS:
            raise ValueError(f"감정은 {', '.join(MOODS)} 중 하나여야 합니다.")
        self.mood = mood

    def messages(self, new_text: str | None = None) -> list[dict]:
        """system + 최근 10턴 기록 (+ 이번 질문)."""
        system = build_system_prompt(self.profile, self.start_date, self.end_date, self.mood)
        msgs = [{"role": "system", "content": system}]
        for user, assistant in self.turns:
            msgs.append({"role": "user", "content": user})
            msgs.append({"role": "assistant", "content": assistant})
        if new_text is not None:
            msgs.append({"role": "user", "content": new_text})
        return msgs

    def send(self, text: str) -> str:
        # API 호출이 실패하면 기록에 남지 않는다.
        response = self.client.chat.completions.create(model=self.model, messages=self.messages(text))
        reply = (response.choices[0].message.content or "").strip()
        self.turns.append((text, reply))
        return reply


def run_chat(profile: Profile, start_date: str, end_date: str, mood: str | None = None) -> None:
    if mood is None:
        mood = ask_mood()
    session = ChatSession(profile, start_date, end_date, mood)

    print(f"\n{start_date}~{end_date}의 나와 연결됐어요. (기분: {mood})")
    print("종료: /quit   기분 바꾸기: /mood 슬픔\n")

    while True:
        try:
            text = input("지금의 나> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n대화를 종료합니다.")
            break
        if not text:
            continue
        if text == "/quit":
            print("대화를 종료합니다. 안녕!")
            break
        if text.startswith("/mood"):
            new_mood = text[len("/mood"):].strip()
            try:
                session.set_mood(new_mood)
                print(f"(기분을 '{new_mood}'(으)로 바꿨어요)")
            except ValueError as e:
                print(f"({e})")
            continue
        try:
            reply = session.send(text)
        except Exception as e:  # 네트워크/API 오류는 대화를 끊지 않고 알려준다
            print(f"(답변을 받지 못했어요: {e})")
            continue
        print(f"그때의 나> {reply}\n")
