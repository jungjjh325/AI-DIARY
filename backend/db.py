"""사용자 저장소 (SQLite, 파이썬 기본 sqlite3).

지금은 카카오 회원번호로 사용자를 만들고 찾는 것만 한다.
일기·커플 연결 테이블은 팀에서 구조를 정한 뒤 추가한다.
"""
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kakao_id INTEGER NOT NULL UNIQUE,
    nickname TEXT,
    profile_image TEXT,
    created_at TEXT NOT NULL,
    last_login_at TEXT NOT NULL
)
"""


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    conn.commit()
    return conn


def upsert_kakao_user(conn: sqlite3.Connection, kakao_id: int,
                      nickname: str | None, profile_image: str | None) -> dict:
    """처음 로그인하면 가입시키고, 이미 있으면 닉네임·사진·마지막 로그인 시각을 갱신한다."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        """
        INSERT INTO users (kakao_id, nickname, profile_image, created_at, last_login_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(kakao_id) DO UPDATE SET
            nickname = excluded.nickname,
            profile_image = excluded.profile_image,
            last_login_at = excluded.last_login_at
        """,
        (kakao_id, nickname, profile_image, now, now),
    )
    conn.commit()
    return get_user_by_kakao_id(conn, kakao_id)


def get_user_by_kakao_id(conn: sqlite3.Connection, kakao_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM users WHERE kakao_id = ?", (kakao_id,)).fetchone()
    return dict(row) if row else None


def get_user(conn: sqlite3.Connection, user_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None
