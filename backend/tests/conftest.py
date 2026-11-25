"""테스트 공용 도구. 실제 API 키·MySQL 없이 돈다 (SQLite 파일 + 가짜 LLM/STT/저장소)."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="timeroom-test-")
# app을 불러오기 전에 환경변수를 정한다
os.environ.update({
    # 기본은 SQLite 파일. 실제 MySQL로 돌리려면 TEST_DATABASE_URL을 지정 (테이블을 지우고 다시 만듦!)
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_TMP}/test.db"),
    "JWT_SECRET": "test-secret-test-secret-test-secret-0123",
    "SCHEDULER_ENABLED": "false",
    "STORAGE_DIR": f"{_TMP}/storage",
    "ACCESS_TOKEN_MINUTES": "100000",  # freezegun으로 시간을 옮겨도 토큰이 만료되지 않게
    "MIN_VALID_DIARIES": "10",
    "MIN_TOTAL_CHARS": "3000",
    "LLM_PROVIDER": "openai",
    "OPENAI_API_KEY": "",
    "OPENAI_MODEL": "",
    "ANTHROPIC_API_KEY": "",
})

import copy  # noqa: E402
import json  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.llm import LLMClient, get_llm  # noqa: E402
from app.main import app  # noqa: E402
from app.storage import LocalStorage, get_storage  # noqa: E402

SAMPLE_PROFILE = {
    "기본_성향": {
        "말투": {"설명": "반말, ㅋㅋ를 자주 씀", "자주_쓰는_표현": ["ㅋㅋ", "진짜"],
               "근거_문장": ["팥 붕어빵이 최고임 진짜."]},
        "관심사": {"설명": "토익, 운동", "근거_문장": ["헬스장 등록함!!"]},
        "생각하는_방식": {"설명": "걱정이 많지만 다시 일어섬", "근거_문장": ["이건 일기에 없는 문장이다."], "추정": True},
    },
    "감정_패턴": [
        {"감정": "불안", "빈도": "가끔", "주요_원인": ["취업"], "이_감정일_때_말투": "문장이 길어짐",
         "근거_문장": ["팥 붕어빵이 최고임 진짜."]}
    ],
    "사건_기록": [
        {"날짜": "2026-10-01", "사건": "헬스장 등록", "행동": "스쿼트", "감정": "뿌듯함", "함께한_사람": "트레이너 쌤"}
    ],
    "반복되는_고민_바람": ["토익 800"],
    "이_시기에_모르는_것": ["연애"],
}


def profile_json(**override) -> str:
    p = copy.deepcopy(SAMPLE_PROFILE)
    p.update(override)
    return json.dumps(p, ensure_ascii=False)


class FakeLLM(LLMClient):
    """준비된 응답을 차례로 돌려주고, 받은 메시지를 기록한다. Exception을 넣으면 그걸 던진다."""

    def __init__(self, replies=None):
        self.replies = list(replies or [])
        self.calls: list[dict] = []

    def complete(self, messages, json_mode=False):
        self.calls.append({"messages": messages, "json_mode": json_mode})
        if not self.replies:
            raise AssertionError("FakeLLM에 준비된 응답이 없습니다.")
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def storage(tmp_path):
    return LocalStorage(tmp_path / "files")


@pytest.fixture
def client(llm, storage):
    app.dependency_overrides[get_llm] = lambda: llm
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def signup(client, email="me@example.com", nickname="나") -> dict:
    r = client.post("/api/v1/auth/signup", json={"email": email, "password": "password123", "nickname": nickname})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return signup(client)


# 300자 이상 일기 (방 하나 = 10편 & 3,000자). 첫 일기에는 프로필 근거 문장이 들어 있다.
BASE_TEXT = "오늘 카페 알바 끝나고 집 오는 길에 붕어빵 사먹었다. 팥 붕어빵이 최고임 진짜. 헬스장 등록함!! "


def long_text(i: int) -> str:
    return (BASE_TEXT + f"{i}번째 날의 기록. ") + "평범한 하루였지만 나름 열심히 살았다. " * 12


def write_diaries(client, headers, n: int, start_day: int = 1, month: str = "2026-10"):
    for i in range(n):
        d = f"{month}-{start_day + i:02d}"
        r = client.put(f"/api/v1/diaries/{d}", json={"content": long_text(start_day + i), "emotion": "평온"}, headers=headers)
        assert r.status_code == 200, r.text


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
