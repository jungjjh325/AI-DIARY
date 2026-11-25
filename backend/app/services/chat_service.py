"""그 시절의 나와 대화 (§5.2). 레포 루트 chat.py의 build_system_prompt + 최근 10턴 유지 로직을 따른다.

새로 추가한 것: 답변에 근거 일기 날짜(evidence_dates)를 함께 받아, 방의 실제 일기 날짜만 남긴다.
"""
import json
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.schemas_profile import Profile
from app.core.templates import load_extra_prompt, load_prompt, render_template
from app.db import utcnow
from app.llm import LLMClient, extract_json
from app.models import ChatMessage


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def build_system_prompt(profile: Profile, start_date: str, end_date: str, mood: str, today: str | None = None) -> str:
    """chat_prompt.txt 원문을 프로필로 채운다 (원문은 수정하지 않음)."""
    data = profile.model_dump()
    return render_template(
        load_prompt("chat_prompt.txt"),
        {
            "시작날짜": start_date,
            "끝날짜": end_date,
            "현재날짜": today or utcnow().date().isoformat(),
            "프로필_기본_성향": _dump(data["기본_성향"]),
            "프로필_감정_패턴": _dump(data["감정_패턴"]),
            "프로필_사건_기록": _dump(data["사건_기록"]),
            "프로필_반복되는_고민_바람": _dump(data["반복되는_고민_바람"]),
            "프로필_이_시기에_모르는_것": _dump(data["이_시기에_모르는_것"]),
            "선택한_감정": mood,
        },
    )


def evidence_section(diary_dates: list[str]) -> str:
    """근거 일기 표시용 추가 섹션 (prompts_extra/chat_evidence.txt)."""
    return render_template(load_extra_prompt("chat_evidence.txt"), {"방_일기_날짜": ", ".join(diary_dates)})


def recent_history(db: Session, user_id: int, room_id: int | None) -> list[dict]:
    """DB에는 전체를 저장하고, LLM에는 최근 N턴(질문+답변 한 쌍 = 1턴)만 보낸다."""
    max_turns = get_settings().chat_max_turns
    q = select(ChatMessage).where(ChatMessage.user_id == user_id)
    q = q.where(ChatMessage.room_id.is_(None) if room_id is None else ChatMessage.room_id == room_id)
    rows = list(db.scalars(q.order_by(ChatMessage.id.desc()).limit(max_turns * 2 + 1)))[::-1]
    # 질문/답변 쌍만 모아 최근 N턴을 남긴다 (짝이 안 맞는 앞부분은 버림)
    turns: list[tuple[str, str]] = []
    i = 0
    while i < len(rows) - 1:
        if rows[i].role == "user" and rows[i + 1].role == "assistant":
            turns.append((rows[i].content, rows[i + 1].content))
            i += 2
        else:
            i += 1
    msgs: list[dict] = []
    for u, a in turns[-max_turns:]:
        msgs += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
    return msgs


def parse_reply(raw: str, allowed_dates: set[str]) -> tuple[str, list[str]]:
    """{"reply", "evidence_dates"} JSON을 읽는다. JSON이 아니면 원문 전체를 답변으로 쓰고 근거는 비운다.
    evidence_dates 중 방의 실제 일기 날짜가 아닌 것은 버린다."""
    try:
        data = json.loads(extract_json(raw))
        if not isinstance(data, dict) or not isinstance(data.get("reply"), str):
            raise ValueError
    except (ValueError, json.JSONDecodeError):
        return raw.strip(), []
    dates: list[str] = []
    for d in data.get("evidence_dates") or []:
        d = str(d).strip()
        if d in allowed_dates and d not in dates:
            dates.append(d)
    return data["reply"].strip(), dates


def send(
    db: Session, llm: LLMClient, *, user_id: int, room_id: int | None, profile: Profile,
    start_date: str, end_date: str, mood: str, message: str, diary_dates: list[str] | None,
) -> tuple[str, list[str]]:
    """한 번 대화하고 (답변, 근거 날짜)를 돌려준다. LLM 호출이 실패하면 기록에 남기지 않는다.
    diary_dates가 None이면(설문 임시 인격) 근거 표시 섹션 없이 일반 답변을 받는다."""
    system = build_system_prompt(profile, start_date, end_date, mood)
    if diary_dates is not None:
        system += evidence_section(diary_dates)
    system += load_extra_prompt("chat_separator.txt")

    messages = [{"role": "system", "content": system}, *recent_history(db, user_id, room_id),
                {"role": "user", "content": message}]
    raw = llm.complete(messages, json_mode=diary_dates is not None)

    if diary_dates is not None:
        reply, evidence = parse_reply(raw, set(diary_dates))
    else:
        reply, evidence = raw.strip(), []

    db.add(ChatMessage(user_id=user_id, room_id=room_id, role="user", content=message, mood=mood))
    db.add(ChatMessage(user_id=user_id, room_id=room_id, role="assistant", content=reply, mood=mood,
                       evidence_dates=evidence if diary_dates is not None else None))
    db.commit()
    return reply, evidence


def history(db: Session, user_id: int, room_id: int | None, limit: int) -> list[ChatMessage]:
    q = select(ChatMessage).where(ChatMessage.user_id == user_id)
    q = q.where(ChatMessage.room_id.is_(None) if room_id is None else ChatMessage.room_id == room_id)
    return list(db.scalars(q.order_by(ChatMessage.id.desc()).limit(limit)))[::-1]


def clear(db: Session, user_id: int, room_id: int | None) -> None:
    q = delete(ChatMessage).where(ChatMessage.user_id == user_id)
    q = q.where(ChatMessage.room_id.is_(None) if room_id is None else ChatMessage.room_id == room_id)
    db.execute(q)
    db.commit()


def snippets(diary_texts: dict[str, str], dates: list[str]) -> list[dict]:
    n = get_settings().evidence_snippet_chars
    out = []
    for d in dates:
        text = diary_texts.get(d, "").strip()
        out.append({"date": date.fromisoformat(d), "snippet": text[:n] + ("…" if len(text) > n else "")})
    return out
