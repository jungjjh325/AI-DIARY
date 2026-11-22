"""간단 비교 평가: 앞 15편으로 프로필을 만들고, 남은 5편의 상황을 질문해 답변을 모은다.

사람이 읽고 채점할 수 있게 마크다운 표(eval_result.md)로 저장한다.
실행: python eval.py [--diaries samples/diaries.json] [--mood 평온] [--out eval_result.md]
"""
import argparse
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

from chat import MOODS, ChatSession
from llm import ConfigError
from profile_builder import ProfileBuildError, create_profile, mismatch_message
from validate import DiaryFormatError, ValidationResult, check_file

TRAIN_COUNT = 15  # 프로필에 쓸 앞쪽 일기 수
TEST_COUNT = 5    # 질문으로 쓸 뒤쪽 일기 수


def first_sentence(text: str, limit: int = 60) -> str:
    """일기의 첫 문장(상황)만 뽑는다. 감정·결말은 질문에 넣지 않는다."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)
    sentence = parts[0]
    return sentence if len(sentence) <= limit else sentence[:limit] + "…"


def make_question(diary) -> str:
    return f"만약 이런 일이 있었다고 해 봐. \"{first_sentence(diary.content)}\" 그럼 넌 어땠을 것 같아?"


def split_diaries(result: ValidationResult):
    """앞 15편은 프로필용, 그다음 5편은 질문용으로 나눈다."""
    need = TRAIN_COUNT + TEST_COUNT
    if len(result.valid) < need:
        raise ValueError(f"평가에는 유효 일기가 {need}편 필요합니다. (현재 {len(result.valid)}편)")
    train = ValidationResult(valid=result.valid[:TRAIN_COUNT])
    train.total_chars = sum(len(d.content) for d in train.valid)
    # 평가용 프로필은 15편이라 20편 기준을 일부러 적용하지 않는다 (problems를 비워 둠)
    return train, result.valid[TRAIN_COUNT:need]


def _cell(text: str) -> str:
    """마크다운 표 칸에 맞게 줄바꿈과 | 를 바꾼다."""
    return text.replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def to_markdown(rows: list[dict], train: ValidationResult, mood: str, warnings: list[str]) -> str:
    lines = [
        "# 과거의 나 대화 평가표",
        "",
        f"- 프로필: 앞 {len(train.valid)}편 ({train.start_date} ~ {train.end_date})",
        f"- 질문: 남은 {len(rows)}편의 첫 문장(상황)만 주고 반응을 물음",
        f"- 기분: {mood}",
        "- 채점: 말투(1~5) = 실제 일기 말투와 비슷한가, 반응(1~5) = 실제 일기의 감정/행동과 비슷한가",
        "",
        "| 날짜 | 질문 | AI 답변 | 실제 일기 | 말투(1~5) | 반응(1~5) | 메모 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['date']} | {_cell(r['question'])} | {_cell(r['answer'])} | {_cell(r['actual'])} |  |  |  |")
    if warnings:
        lines += ["", f"> ⚠ {mismatch_message(len(warnings))}"]
        lines += [f"> - {_cell(w)}" for w in warnings]
    return "\n".join(lines) + "\n"


def run_eval(diaries_path, out_path="eval_result.md", mood="평온", client=None, model=None,
             profile_path="eval_profile.json") -> str:
    train, tests = split_diaries(check_file(diaries_path))
    print(f"앞 {len(train.valid)}편으로 평가용 프로필을 만드는 중입니다...")
    profile, missing = create_profile(train, profile_path, client=client, model=model)

    rows = []
    for d in tests:
        # 질문마다 새 대화로 시작해 앞 질문의 영향이 없게 한다
        session = ChatSession(profile, train.start_date, train.end_date, mood, client=client, model=model)
        q = make_question(d)
        print(f"[{d.date}] 질문 중...")
        rows.append({"date": d.date, "question": q, "answer": session.send(q), "actual": d.content})

    md = to_markdown(rows, train, mood, missing)
    Path(out_path).write_text(md, encoding="utf-8")
    print(f"✅ 평가표를 {out_path}에 저장했습니다. 열어서 점수 칸을 채워 보세요.")
    return md


def main(argv=None) -> int:
    load_dotenv()
    p = argparse.ArgumentParser(description="앞 15편 프로필로 남은 5편 상황에 대한 반응을 비교합니다")
    p.add_argument("--diaries", default="samples/diaries.json")
    p.add_argument("--mood", choices=MOODS, default="평온")
    p.add_argument("--out", default="eval_result.md")
    args = p.parse_args(argv)
    try:
        run_eval(args.diaries, args.out, args.mood)
    except (DiaryFormatError, ConfigError, ProfileBuildError, ValueError) as e:
        print(f"❌ {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
