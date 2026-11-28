"""인격(프로필) 생성. 원본 profile_builder.py의 요청·검증·근거 검사를 이식했다.

- 총 3번 시도한다. 실패한 응답 원문은 파일·로그에 남기지 않는다.
- LLM 호출 중에는 DB 트랜잭션을 열어 두지 않는다(run_build).
"""
import json
import logging
import re

from pydantic import ValidationError
from sqlalchemy import delete

from app.adapters.llm.base import LLMClient, LLMError
from app.core.profile import Profile
from app.core.templates import load_prompt, render_template
from app.models import Persona, Room, RoomDiary, Survey, utcnow

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3  # 첫 시도 포함 총 3번


class ProfileBuildError(RuntimeError):
    pass


def request_profile(prompt: str, llm: LLMClient) -> Profile:
    """LLM에 프로필을 요청하고 Profile로 검증한다. 형식이 틀리면 총 3번까지 다시 요청한다."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        raw = llm.complete([{"role": "user", "content": prompt}], json_mode=True)
        try:
            return Profile.model_validate_json(raw)
        except ValidationError as e:
            logger.warning("프로필 응답 검증 실패 (%d/%d번째 시도, 오류 %d개)", attempt, MAX_ATTEMPTS, e.error_count())
    raise ProfileBuildError(f"모델 응답이 프로필 형식에 맞지 않아 {MAX_ATTEMPTS}번 시도 후 중단했습니다.")


def _normalize(text: str) -> str:
    """비교용: 공백을 모두 지우고 앞뒤 따옴표를 뗀다."""
    text = text.strip().strip("\"'“”‘’")
    return re.sub(r"\s+", "", text)


def find_missing_evidence(profile: Profile, contents: list[str]) -> list[str]:
    """일기 본문과 정확히 일치하지 않는 근거 문장 (공백·앞뒤 따옴표만 무시)."""
    corpus = _normalize("".join(contents))
    return [x for x in profile.all_evidence() if _normalize(x) and _normalize(x) not in corpus]


# ----- 설문 인격 -----

def _answer_text(value) -> str:
    return ", ".join(value) if isinstance(value, list) else str(value)


def survey_prompt(answers: dict, questions: list[dict], survey_date: str) -> str:
    """survey_prompt.txt를 채운다. 기간(시작·끝)은 설문 작성일."""
    lines = [f"Q. {q['text']}\nA. {_answer_text(answers.get(q['id'], ''))}" for q in questions]
    return render_template(
        load_prompt("survey_prompt.txt"),
        {"시작날짜": survey_date, "끝날짜": survey_date, "설문_문항과_답": "\n\n".join(lines)},
    )


def neutralize_survey_profile(profile: Profile) -> Profile:
    """설문 인격은 일기 근거가 없으므로 근거 문장·사건 기록을 비우고 추정으로 표시한다."""
    data = profile.model_dump()
    basic = data["기본_성향"]
    for key in ("말투", "관심사", "생각하는_방식"):
        basic[key]["근거_문장"] = []
    basic["생각하는_방식"]["추정"] = True
    for item in data["감정_패턴"]:
        item["근거_문장"] = []
    data["사건_기록"] = []
    return Profile.model_validate(data)


def diary_prompt(room: Room, snapshots: list[RoomDiary]) -> str:
    """일기 방용 profile_prompt.txt (4단계에서 사용)."""
    ordered = sorted(snapshots, key=lambda d: d.diary_date)
    return render_template(
        load_prompt("profile_prompt.txt"),
        {
            "시작날짜": ordered[0].diary_date.isoformat(),
            "끝날짜": ordered[-1].diary_date.isoformat(),
            "편수": str(len(ordered)),
            "일기_전체_날짜순": "\n\n".join(f"[{d.diary_date.isoformat()}]\n{d.content_snapshot}" for d in ordered),
        },
    )


# ----- 백그라운드 생성 -----

def _load_prompt_input(session_factory, room_id: int):
    """짧은 트랜잭션으로 프롬프트에 필요한 값만 읽는다."""
    from app.core import meta_values

    with session_factory() as db:
        room = db.get(Room, room_id)
        if room is None or room.status != "building":
            return None
        if room.kind == "survey":
            survey = db.query(Survey).filter(Survey.user_id == room.user_id).one_or_none()
            if survey is None:
                return ("error", None, None, None)
            prompt = survey_prompt(survey.answers, meta_values.SURVEY_QUESTIONS, room.period_start.isoformat())
            return ("survey", prompt, [], (dict(survey.answers), survey.created_at))
        snapshots = db.query(RoomDiary).filter(RoomDiary.room_id == room_id).all()
        if not snapshots:
            return ("error", None, None, None)
        return ("diary", diary_prompt(room, snapshots), [d.content_snapshot for d in snapshots], None)


def _finish(session_factory, room_id: int, profile: Profile | None, unmatched: list[str], source=None) -> None:
    """결과를 저장한다. source(설문 답, 작성 시각)가 지금 설문과 다르면 그 사이 다시 낸 것이므로 버린다."""
    with session_factory() as db:
        room = db.get(Room, room_id)
        if room is None or room.status != "building":  # 그 사이 삭제·재요청된 방
            return
        if source is not None:
            survey = db.query(Survey).filter(Survey.user_id == room.user_id).one_or_none()
            if survey is None or (dict(survey.answers), survey.created_at) != source:
                return  # 새 설문의 생성 작업이 결과를 저장한다
        db.execute(delete(Persona).where(Persona.room_id == room_id))
        if profile is None:
            room.status = "failed"
        else:
            db.add(Persona(room_id=room_id, profile=json.loads(profile.model_dump_json()),
                           unmatched_evidence=unmatched, built_at=utcnow()))
            room.status = "built"
        db.commit()


def run_build(session_factory, llm: LLMClient, room_id: int) -> None:
    """방의 인격을 만든다. 성공하면 built, 실패하면 failed. 예외를 밖으로 내보내지 않는다."""
    try:
        loaded = _load_prompt_input(session_factory, room_id)
        if loaded is None:
            return
        kind, prompt, contents, source = loaded
        if kind == "error":
            _finish(session_factory, room_id, None, [])
            return
        profile = request_profile(prompt, llm)  # 트랜잭션 밖에서 호출
        if kind == "survey":
            profile, unmatched = neutralize_survey_profile(profile), []
        else:
            unmatched = find_missing_evidence(profile, contents)
        _finish(session_factory, room_id, profile, unmatched, source)
    except (ProfileBuildError, LLMError) as e:
        logger.warning("인격 생성 실패: room_id=%s (%s)", room_id, type(e).__name__)
        _finish(session_factory, room_id, None, [], locals().get("source"))
    except Exception:
        logger.exception("인격 생성 중 예기치 않은 오류: room_id=%s", room_id)
        _finish(session_factory, room_id, None, [], locals().get("source"))
