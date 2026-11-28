"""AC-010: Alembic 마이그레이션이 §4 테이블을 만들고 되돌린다."""

import os
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"
ALEMBIC_DIR = BACKEND_DIR / "alembic"

TABLES = {
    "users",
    "refresh_tokens",
    "diaries",
    "media",
    "surveys",
    "rooms",
    "room_diaries",
    "personas",
    "chat_messages",
    "couples",
    "couple_members",
    "couple_invites",
    "shares",
    "share_media",
}


def _migration_url(tmp_path):
    return os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'migrate.db'}"


def _alembic_config(url):
    """backend/alembic.ini를 절대경로로 읽는 Config. 파일이 없으면 테스트 실패."""
    assert ALEMBIC_INI.is_file(), f"alembic.ini가 없음: {ALEMBIC_INI}"
    assert (ALEMBIC_DIR / "env.py").is_file(), f"alembic/env.py가 없음: {ALEMBIC_DIR}"
    from alembic.config import Config

    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_DIR))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _unique_column_sets(insp, table):
    """테이블의 유니크 제약·유니크 인덱스를 {이름: 컬럼 집합}과 컬럼 집합 목록으로 돌려준다."""
    named = {}
    sets = []
    for uc in insp.get_unique_constraints(table):
        cols = frozenset(uc["column_names"])
        sets.append(cols)
        if uc.get("name"):
            named[uc["name"]] = cols
    for ix in insp.get_indexes(table):
        if ix.get("unique"):
            cols = frozenset(ix["column_names"])
            sets.append(cols)
            if ix.get("name"):
                named[ix["name"]] = cols
    return named, sets


@pytest.fixture
def migrated(tmp_path):
    """upgrade head 상태를 만드는 팩토리 (호출은 테스트 안에서)."""
    from sqlalchemy import create_engine

    engines = []

    def _run():
        from alembic import command

        url = _migration_url(tmp_path)
        cfg = _alembic_config(url)
        command.upgrade(cfg, "head")
        engine = create_engine(url)
        engines.append(engine)
        return cfg, engine

    yield _run

    for e in engines:
        e.dispose()


# AC-010: upgrade head 후 §4의 테이블 14개가 모두 있다
def test_ac_010_upgrade_creates_all_tables(migrated):
    from sqlalchemy import inspect

    _, engine = migrated()
    names = set(inspect(engine).get_table_names())
    missing = TABLES - names
    assert not missing, f"없는 테이블: {sorted(missing)}"


# AC-010: diaries(user_id, diary_date) 유니크 제약 uq_diaries_user_date
def test_ac_010_unique_diaries_user_date(migrated):
    from sqlalchemy import inspect

    _, engine = migrated()
    named, sets = _unique_column_sets(inspect(engine), "diaries")
    assert frozenset({"user_id", "diary_date"}) in sets
    assert named.get("uq_diaries_user_date") == frozenset({"user_id", "diary_date"})


# AC-010: rooms(user_id, kind, seq) 유니크 제약 uq_rooms_user_kind_seq
def test_ac_010_unique_rooms_user_kind_seq(migrated):
    from sqlalchemy import inspect

    _, engine = migrated()
    named, sets = _unique_column_sets(inspect(engine), "rooms")
    assert frozenset({"user_id", "kind", "seq"}) in sets
    assert named.get("uq_rooms_user_kind_seq") == frozenset({"user_id", "kind", "seq"})


# AC-010: shares(diary_id) 유니크
def test_ac_010_unique_shares_diary(migrated):
    from sqlalchemy import inspect

    _, engine = migrated()
    _, sets = _unique_column_sets(inspect(engine), "shares")
    assert frozenset({"diary_id"}) in sets


# AC-010 (실패 경로): 유니크 제약이 실제로 같은 사용자·같은 날짜 일기 중복 삽입을 막는다
def test_ac_010_unique_constraint_enforced(migrated):
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    _, engine = migrated()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, nickname, created_at) "
                "VALUES (1, 'a@example.com', 'h', '하루', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO diaries (id, user_id, diary_date, content, emotion, emotion_reason, "
                "source, created_at, updated_at) VALUES (1, 1, '2026-01-15', '내용', '기쁨', '날씨', "
                "'text', '2026-01-15 00:00:00', '2026-01-15 00:00:00')"
            )
        )
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO diaries (id, user_id, diary_date, content, emotion, emotion_reason, "
                    "source, created_at, updated_at) VALUES (2, 1, '2026-01-15', '다른 내용', '슬픔', "
                    "'날씨', 'text', '2026-01-15 00:00:00', '2026-01-15 00:00:00')"
                )
            )


# AC-010: downgrade base 후에는 §4 테이블이 모두 없다
def test_ac_010_downgrade_removes_all_tables(migrated):
    from alembic import command
    from sqlalchemy import inspect

    cfg, engine = migrated()
    command.downgrade(cfg, "base")
    engine.dispose()
    left = TABLES & set(inspect(engine).get_table_names())
    assert not left, f"남은 테이블: {sorted(left)}"


# AC-010: downgrade 후 다시 upgrade 해도 성공한다 (되돌리기가 깨끗하다)
def test_ac_010_upgrade_after_downgrade(migrated):
    from alembic import command
    from sqlalchemy import inspect

    cfg, engine = migrated()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine.dispose()
    assert TABLES <= set(inspect(engine).get_table_names())
