"""유효 일기로 '그 시기의 나' 프로필(profile.json)을 만든다."""
import json
import re
from pathlib import Path

from pydantic import ValidationError

from llm import get_client, get_model
from schemas import Profile
from templates import load_prompt, render_template
from validate import Diary, ValidationResult

MAX_RETRIES = 2  # 검증 실패 시 재시도 횟수 (첫 시도 포함 총 3번)


class ProfileBuildError(RuntimeError):
    pass


def format_diaries(diaries: list[Diary]) -> str:
    """[날짜]\\n본문 형식으로 날짜순으로 이어 붙인다."""
    ordered = sorted(diaries, key=lambda d: d.date)
    return "\n\n".join(f"[{d.date}]\n{d.content}" for d in ordered)


def build_profile_prompt(result: ValidationResult) -> str:
    return render_template(
        load_prompt("profile_prompt.txt"),
        {
            "시작날짜": result.start_date,
            "끝날짜": result.end_date,
            "편수": str(len(result.valid)),
            "일기_전체_날짜순": format_diaries(result.valid),
        },
    )


def _normalize(text: str) -> str:
    """비교용: 공백을 모두 지우고 앞뒤 따옴표를 뗀다."""
    text = text.strip().strip("\"'“”‘’")
    return re.sub(r"\s+", "", text)


def mismatch_message(count: int) -> str:
    """근거 문장 경고 문구. (일치/미세 불일치는 구분하지 않는다)"""
    return (
        f"일기 본문과 정확히 일치하지 않는 근거 문장 {count}개 "
        "(표현이 바뀌었을 수 있음, 프로필은 그대로 저장됨):"
    )


def find_missing_evidence(profile: Profile, diaries: list[Diary]) -> list[str]:
    """일기 본문과 정확히 일치하지 않는 근거 문장을 돌려준다.
    (공백/앞뒤 따옴표만 무시하므로, 표현이 조금만 달라도 여기에 잡힌다)"""
    corpus = _normalize("".join(d.content for d in diaries))
    return [s for s in profile.all_evidence() if _normalize(s) and _normalize(s) not in corpus]


def request_profile(
    prompt: str, client=None, model: str | None = None,
    error_path: str | Path | None = "profile_error.txt",
) -> tuple[Profile, str]:
    """모델에 프로필을 요청하고 pydantic으로 검증한다. 실패 시 최대 2번 재시도.
    error_path가 None이면 실패해도 원본 응답을 파일로 남기지 않는다 (웹 배포용)."""
    client = client or get_client()
    model = model or get_model()
    raw_responses: list[str] = []

    for attempt in range(1, MAX_RETRIES + 2):
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},  # JSON 모드
        )
        raw = response.choices[0].message.content or ""
        raw_responses.append(raw)
        try:
            return Profile.model_validate_json(raw), raw
        except ValidationError as e:
            print(f"⚠ 응답 검증 실패 ({attempt}/{MAX_RETRIES + 1}번째 시도): {e.error_count()}개 오류")

    message = f"모델 응답이 프로필 형식에 맞지 않아 {MAX_RETRIES + 1}번 시도 후 중단했습니다."
    if error_path is not None:
        Path(error_path).write_text(
            "\n\n===== 다음 시도 =====\n\n".join(raw_responses), encoding="utf-8"
        )
        message += f" 원본 응답은 {error_path}에 저장했습니다."
    raise ProfileBuildError(message)


def create_profile(
    result: ValidationResult,
    output_path: str | Path | None = "profile.json",
    client=None,
    model: str | None = None,
    error_path: str | Path | None = "profile_error.txt",
) -> tuple[Profile, list[str]]:
    """프로필을 만들어 저장하고 (프로필, 정확히 일치하지 않는 근거 문장 목록)을 돌려준다.
    CLI와 웹 데모가 함께 쓰는 핵심 로직. 화면 출력은 하지 않는다.
    output_path / error_path가 None이면 파일을 쓰지 않는다 (여러 사람이 쓰는 웹 배포용)."""
    if not result.ok:
        raise ProfileBuildError("분석 조건을 만족하지 않아 프로필을 만들 수 없습니다.")

    prompt = build_profile_prompt(result)
    profile, _ = request_profile(prompt, client=client, model=model, error_path=error_path)

    # 근거 문장이 실제 일기에 있는지 검사 (없어도 프로필은 저장)
    missing = find_missing_evidence(profile, result.valid)

    if output_path is not None:
        Path(output_path).write_text(
            json.dumps(profile.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return profile, missing


def build_profile(
    result: ValidationResult,
    output_path: str | Path = "profile.json",
    client=None,
    model: str | None = None,
) -> Profile:
    """CLI용: create_profile을 실행하고 결과를 터미널에 출력한다."""
    if result.ok:
        print(f"일기 {len(result.valid)}편으로 프로필을 만드는 중입니다... (조금 걸릴 수 있어요)")
    profile, missing = create_profile(result, output_path, client=client, model=model)
    if missing:
        print(f"⚠ {mismatch_message(len(missing))}")
        for s in missing:
            print(f"  - {s}")
    print(f"✅ 프로필을 {output_path}에 저장했습니다.")
    return profile
