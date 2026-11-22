"""AI 일기장 '과거의 나와 대화' CLI 진입점."""
import argparse
import sys

from dotenv import load_dotenv

from chat import MOODS
from llm import ConfigError
from validate import DiaryFormatError, check_file, print_report

DEFAULT_DIARIES = "samples/diaries.json"
DEFAULT_PROFILE = "profile.json"


def cmd_check(args) -> int:
    result = check_file(args.diaries)
    print_report(result)
    return 0 if result.ok else 1


def cmd_build_profile(args) -> int:
    from profile_builder import ProfileBuildError, build_profile

    result = check_file(args.diaries)
    print_report(result)
    if not result.ok:
        return 1
    try:
        build_profile(result, output_path=args.profile)
    except ProfileBuildError as e:
        print(f"❌ {e}")
        return 1
    return 0


def cmd_chat(args) -> int:
    from chat import load_profile, run_chat

    # 시작/끝 날짜는 유효 일기의 첫날과 마지막 날
    result = check_file(args.diaries)
    if not result.valid:
        print("❌ 유효 일기가 없어 대화 기간을 정할 수 없습니다.")
        return 1
    try:
        profile = load_profile(args.profile)
    except FileNotFoundError as e:
        print(f"❌ {e}")
        return 1
    run_chat(profile, result.start_date, result.end_date, args.mood)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AI 일기장: 과거의 나와 대화")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p):
        p.add_argument("--diaries", default=DEFAULT_DIARIES, help=f"일기 JSON 파일 (기본: {DEFAULT_DIARIES})")

    p = sub.add_parser("check", help="일기 검증만 합니다")
    add_common(p)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("build-profile", help="검증 후 profile.json을 만듭니다")
    add_common(p)
    p.add_argument("--profile", default=DEFAULT_PROFILE, help="저장할 프로필 파일 경로")
    p.set_defaults(func=cmd_build_profile)

    p = sub.add_parser("chat", help="과거의 나와 대화합니다")
    add_common(p)
    p.add_argument("--profile", default=DEFAULT_PROFILE, help="읽을 프로필 파일 경로")
    p.add_argument("--mood", choices=MOODS, help="대화 시작 기분 (없으면 선택 입력)")
    p.set_defaults(func=cmd_chat)
    return parser


def main(argv=None) -> int:
    load_dotenv()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except DiaryFormatError as e:
        print(f"❌ {e}")
        return 1
    except ConfigError as e:
        print(f"❌ {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
