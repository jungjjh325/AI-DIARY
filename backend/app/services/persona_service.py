"""프로필(인격) 생성 (§5.1). 레포 루트 profile_builder.py의 create_profile 흐름을 그대로 따른다.

프롬프트 생성 → JSON 응답 → Profile 검증 → 최대 2번 재시도 → 근거 문장 불일치 목록 반환.
파일 저장은 하지 않고, 실패한 원본 응답은 DB·파일에 남기지 않는다.
"""
import json
import logging
import re

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.schemas_profile import Profile
from app.core.templates import load_extra_prompt, load_prompt, render_template
from app.core.validate import Diary, validate_diaries
from app.db import SessionLocal, utcnow
from app.llm import LLMClient, LLMError
from app.models import Persona, Room, Survey
from app.services import room_service

log = logging.getLogger("timeroom.persona")

MAX_RETRIES = 2  # 검증 실패 시 재시도 횟수 (첫 시도 포함 총 3번)


class ProfileBuildError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def format_diaries(diaries: list[Diary]) -> str:
    """[날짜]\\n본문 형식으로 날짜순으로 이어 붙인다."""
    ordered = sorted(diaries, key=lambda d: d.date)
    return "\n\n".join(f"[{d.date}]\n{d.content}" for d in ordered)


def build_profile_prompt(valid: list[Diary]) -> str:
    ordered = sorted(valid, key=lambda d: d.date)
    return render_template(
        load_prompt("profile_prompt.txt"),
        {
            "시작날짜": ordered[0].date,
            "끝날짜": ordered[-1].date,
            "편수": str(len(ordered)),
            "일기_전체_날짜순": format_diaries(ordered),
        },
    )


def _normalize(text: str) -> str:
    """비교용: 공백을 모두 지우고 앞뒤 따옴표를 뗀다."""
    text = text.strip().strip("\"'“”‘’")
    return re.sub(r"\s+", "", text)


def mismatch_message(count: int) -> str:
    return (
        f"일기 본문과 정확히 일치하지 않는 근거 문장 {count}개 "
        "(표현이 바뀌었을 수 있음, 프로필은 그대로 저장됨)"
    )


def find_missing_evidence(profile: Profile, diaries: list[Diary]) -> list[str]:
    corpus = _normalize("".join(d.content for d in diaries))
    return [s for s in profile.all_evidence() if _normalize(s) and _normalize(s) not in corpus]


def request_profile(prompt: str, llm: LLMClient) -> Profile:
    """모델에 프로필을 요청하고 pydantic으로 검증한다. 실패 시 최대 2번 재시도."""
    s = get_settings()
    for attempt in range(1, MAX_RETRIES + 2):
        raw = llm.json(prompt)  # LLMError는 그대로 올려 보낸다
        try:
            return Profile.model_validate_json(raw)
        except ValidationError as e:
            # 일기 내용이 들어 있으므로 원문은 남기지 않는다 (설정으로 켜도 DEBUG에만)
            log.warning("프로필 응답 검증 실패 (%d/%d번째): 오류 %d개, 길이 %d자",
                        attempt, MAX_RETRIES + 1, e.error_count(), len(raw))
            if s.log_llm_raw_on_failure:
                log.debug("프로필 원본 응답: %s", raw)
    raise ProfileBuildError("invalid_profile", f"모델 응답이 프로필 형식에 맞지 않아 {MAX_RETRIES + 1}번 시도 후 중단했습니다.")


def create_profile(diaries: list[Diary], llm: LLMClient) -> tuple[Profile, list[str], list[Diary]]:
    """(프로필, 정확히 일치하지 않는 근거 문장, 사용한 유효 일기)를 돌려준다."""
    s = get_settings()
    # 방은 닫힐 때 이미 기준을 채웠으므로 편수 기준은 1로 두고 형식·정렬만 검사한다
    result = validate_diaries([{"date": d.date, "content": d.content} for d in diaries],
                              min_count=1, min_total_chars=0, min_chars=s.min_chars_per_diary)
    if not result.ok:
        raise ProfileBuildError("not_enough_diaries", "유효 일기가 없어 프로필을 만들 수 없습니다.")
    profile = request_profile(build_profile_prompt(result.valid), llm)
    return profile, find_missing_evidence(profile, result.valid), result.valid


# ---------------------------------------------------------------- 방 단위 빌드
def start_room_build(db: Session, room: Room) -> None:
    room.status = "building"
    room.error_code = None
    db.commit()


def run_room_build(room_id: int, llm: LLMClient) -> None:
    """백그라운드 태스크. 자기 DB 세션을 연다."""
    with SessionLocal() as db:
        room = db.get(Room, room_id)
        if room is None:
            return
        snaps = room_service.room_diaries(db, room_id)
        diaries = [Diary(date=r.diary_date.isoformat(), content=r.content_snapshot) for r in snaps]
        try:
            profile, missing, valid = create_profile(diaries, llm)
        except ProfileBuildError as e:
            room.status, room.error_code = "failed", e.code
            db.commit()
            return
        except LLMError as e:
            log.warning("프로필 생성 중 LLM 호출 실패: %s", e)
            room.status, room.error_code = "failed", "llm_error"
            db.commit()
            return
        except Exception:
            log.exception("프로필 생성 중 예기치 못한 오류 (room_id=%s)", room_id)
            room.status, room.error_code = "failed", "internal_error"
            db.commit()
            return

        dates = [d.date for d in valid]
        persona = db.query(Persona).filter_by(room_id=room_id).one_or_none() or Persona(room_id=room_id)
        persona.profile = json.loads(profile.model_dump_json())
        persona.based_on = {"count": len(dates), "start": dates[0], "end": dates[-1], "dates": dates}
        persona.unmatched_evidence = missing
        persona.built_at = utcnow()
        db.add(persona)
        room.status, room.error_code = "ready", None
        db.commit()


# ---------------------------------------------------------------- 설문 기반 임시 인격
def build_temp_persona_prompt(answers: dict[str, str]) -> str:
    from app.core.meta import SURVEY_QUESTIONS

    labels = {q["id"]: q["question"] for q in SURVEY_QUESTIONS}
    lines = [f"- {labels.get(k, k)}\n  {v.strip()}" for k, v in answers.items() if v and v.strip()]
    return render_template(load_extra_prompt("temp_persona_prompt.txt"), {"설문_답변": "\n".join(lines)})


def request_temp_persona(answers: dict[str, str], llm: LLMClient) -> Profile:
    profile = request_profile(build_temp_persona_prompt(answers), llm)
    # 일기가 없으므로 근거 문장은 비우고 '추정'으로 표시한다
    b = profile.기본_성향
    b.말투.근거_문장, b.관심사.근거_문장, b.생각하는_방식.근거_문장 = [], [], []
    b.생각하는_방식.추정 = True
    for item in profile.감정_패턴:
        item.근거_문장 = []
    profile.사건_기록 = []
    return profile


def run_temp_persona_build(user_id: int, llm: LLMClient) -> None:
    with SessionLocal() as db:
        survey = db.query(Survey).filter_by(user_id=user_id).one_or_none()
        if survey is None:
            return
        try:
            profile = request_temp_persona(survey.answers, llm)
        except (ProfileBuildError, LLMError) as e:
            log.warning("임시 인격 생성 실패: %s", type(e).__name__)
            survey.temp_persona_status = "failed"
            db.commit()
            return
        except Exception:
            log.exception("임시 인격 생성 중 예기치 못한 오류 (user_id=%s)", user_id)
            survey.temp_persona_status = "failed"
            db.commit()
            return
        survey.temp_persona = json.loads(profile.model_dump_json())
        survey.temp_persona_status = "ready"
        db.commit()
