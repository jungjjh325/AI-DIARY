"""AC-006(OpenAPI 노출), AC-007(목 응답 스키마·상태 코드·X-Mock), AC-008(핵심 응답 모양)."""

import re
from datetime import date, datetime

import pytest

PREFIX = "/api/v1"

# §5 (design.md 표)의 /api/v1 경로 29개 + 루트 /health = 30개
API_ROUTES = [
    ("POST", "/auth/signup"),
    ("POST", "/auth/login"),
    ("POST", "/auth/refresh"),
    ("POST", "/auth/logout"),
    ("DELETE", "/users/me"),
    ("GET", "/meta"),
    ("PUT", "/survey"),
    ("GET", "/survey"),
    ("PUT", "/diaries/{date}"),
    ("GET", "/diaries"),
    ("GET", "/diaries/{date}"),
    ("DELETE", "/diaries/{date}"),
    ("POST", "/media"),
    ("GET", "/media/{id}"),
    ("POST", "/media/{id}/transcribe"),
    ("GET", "/rooms"),
    ("GET", "/rooms/{id}"),
    ("POST", "/rooms/{id}/build"),
    ("POST", "/rooms/{id}/chat"),
    ("GET", "/rooms/{id}/chat"),
    ("DELETE", "/rooms/{id}/chat"),
    ("POST", "/couple/invites"),
    ("POST", "/couple/accept"),
    ("GET", "/couple"),
    ("DELETE", "/couple"),
    ("PUT", "/diaries/{date}/share"),
    ("DELETE", "/diaries/{date}/share"),
    ("GET", "/shares/inbox"),
    ("GET", "/shares/mine"),
]

ALL_ROUTES = [("GET", "/health")] + [(m, PREFIX + p) for m, p in API_ROUTES]

DIARY_BODY = {
    "content": "오늘은 아침 일찍 일어나 산책을 했다.",
    "emotion": "기쁨",
    "emotion_reason": "날씨",
    "source": "text",
    "media_ids": [],
}
PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f"
    b"\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)

# (메서드, OpenAPI 경로, 실제 호출 경로, 요청 인자, 기대 상태, 본문 종류)
# 본문 종류: json = 응답 스키마 검증, empty = 본문 없음, png = image/png 바이트
CASES = [
    ("POST", "/auth/signup", "/auth/signup",
     {"json": {"email": "a@example.com", "password": "password123", "nickname": "하루"}}, 201, "json"),
    ("POST", "/auth/login", "/auth/login",
     {"json": {"email": "a@example.com", "password": "password123"}}, 200, "json"),
    ("POST", "/auth/refresh", "/auth/refresh", {"json": {"refresh_token": "some-refresh-token"}}, 200, "json"),
    ("POST", "/auth/logout", "/auth/logout", {"json": {"refresh_token": "some-refresh-token"}}, 204, "empty"),
    ("DELETE", "/users/me", "/users/me", {}, 204, "empty"),
    ("GET", "/meta", "/meta", {}, 200, "json"),
    ("PUT", "/survey", "/survey", {"json": {"answers": {"q1": "산책", "q2": "아침형"}}}, 200, "json"),
    ("GET", "/survey", "/survey", {}, 200, "json"),
    ("PUT", "/diaries/{date}", "/diaries/2026-01-15", {"json": DIARY_BODY}, 200, "json"),
    ("GET", "/diaries", "/diaries", {"params": {"from": "2026-01-01", "to": "2026-01-31"}}, 200, "json"),
    ("GET", "/diaries/{date}", "/diaries/2026-01-15", {}, 200, "json"),
    ("DELETE", "/diaries/{date}", "/diaries/2026-01-15", {}, 204, "empty"),
    ("POST", "/media", "/media",
     {"files": {"file": ("a.png", PNG_BYTES, "image/png")}, "data": {"kind": "photo"}}, 201, "json"),
    ("GET", "/media/{id}", "/media/1", {}, 200, "png"),
    ("POST", "/media/{id}/transcribe", "/media/1/transcribe", {}, 200, "json"),
    ("GET", "/rooms", "/rooms", {}, 200, "json"),
    ("GET", "/rooms/{id}", "/rooms/1", {}, 200, "json"),
    ("POST", "/rooms/{id}/build", "/rooms/1/build", {}, 202, "json"),
    ("POST", "/rooms/{id}/chat", "/rooms/1/chat", {"json": {"message": "요즘 어때?", "mood": "평온"}}, 200, "json"),
    ("GET", "/rooms/{id}/chat", "/rooms/1/chat", {}, 200, "json"),
    ("DELETE", "/rooms/{id}/chat", "/rooms/1/chat", {}, 204, "empty"),
    ("POST", "/couple/invites", "/couple/invites", {}, 201, "json"),
    ("POST", "/couple/accept", "/couple/accept", {"json": {"code": "ABCD1234"}}, 200, "json"),
    ("GET", "/couple", "/couple", {}, 200, "json"),
    ("DELETE", "/couple", "/couple", {}, 204, "empty"),
    ("PUT", "/diaries/{date}/share", "/diaries/2026-01-15/share", {"json": {"media_ids": [1]}}, 200, "json"),
    ("DELETE", "/diaries/{date}/share", "/diaries/2026-01-15/share", {}, 204, "empty"),
    ("GET", "/shares/inbox", "/shares/inbox", {}, 200, "json"),
    ("GET", "/shares/mine", "/shares/mine", {}, 200, "json"),
]

ROOM_STATUSES = {"collecting", "ready", "building", "built", "failed"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------------------
# OpenAPI 스키마 간이 검증기 (jsonschema 없이 $ref/type/required/properties/items/enum/anyOf/nullable)
# ---------------------------------------------------------------------------

def _resolve(spec, schema):
    while isinstance(schema, dict) and "$ref" in schema:
        ref = schema["$ref"]
        assert ref.startswith("#/"), f"외부 $ref는 지원하지 않음: {ref}"
        node = spec
        for part in ref[2:].split("/"):
            node = node[part]
        schema = node
    return schema


def _type_ok(value, t):
    if t == "null":
        return value is None
    if t == "boolean":
        return isinstance(value, bool)
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "string":
        return isinstance(value, str)
    if t == "array":
        return isinstance(value, list)
    if t == "object":
        return isinstance(value, dict)
    return True


def _format_ok(value, fmt):
    if not isinstance(value, str):
        return True
    try:
        if fmt == "date":
            date.fromisoformat(value)
        elif fmt == "date-time":
            datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def validate(spec, schema, value, path="$"):
    """value가 schema를 따르지 않으면 AssertionError."""
    schema = _resolve(spec, schema)
    if not schema:
        return
    if schema.get("nullable") and value is None:
        return
    for key in ("anyOf", "oneOf"):
        if key in schema:
            errors = []
            for sub in schema[key]:
                try:
                    validate(spec, sub, value, path)
                    break
                except AssertionError as e:
                    errors.append(str(e))
            else:
                raise AssertionError(f"{path}: {key} 어느 것도 맞지 않음: {errors}")
    for sub in schema.get("allOf", []):
        validate(spec, sub, value, path)
    if "const" in schema:
        assert value == schema["const"], f"{path}: const {schema['const']!r} != {value!r}"
    if "enum" in schema:
        assert value in schema["enum"], f"{path}: {value!r} not in {schema['enum']}"
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        assert any(_type_ok(value, x) for x in types), f"{path}: 타입 {types} 아님: {value!r}"
    if "format" in schema:
        assert _format_ok(value, schema["format"]), f"{path}: 형식 {schema['format']} 아님: {value!r}"
    if isinstance(value, dict):
        for req in schema.get("required", []):
            assert req in value, f"{path}: 필수 필드 {req} 없음"
        for name, sub in schema.get("properties", {}).items():
            if name in value:
                validate(spec, sub, value[name], f"{path}.{name}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            validate(spec, schema["items"], item, f"{path}[{i}]")


def _operation(spec, method, path):
    paths = spec.get("paths", {})
    assert path in paths, f"OpenAPI에 경로 없음: {path}"
    op = paths[path].get(method.lower())
    assert op is not None, f"OpenAPI에 {method} {path} 없음"
    return op


def _response_schema(spec, op, status):
    responses = op.get("responses", {})
    assert str(status) in responses, f"문서화된 응답에 {status} 없음: {list(responses)}"
    content = responses[str(status)].get("content", {})
    assert "application/json" in content, f"{status} 응답에 application/json 스키마 없음"
    schema = content["application/json"].get("schema") or {}
    # 응답 모델이 선언돼 있어야 한다 (빈 스키마 {} 는 계약이 아니다)
    assert any(k in schema for k in ("$ref", "type", "anyOf", "oneOf", "allOf")), (
        f"응답 스키마가 선언되지 않음: {schema}"
    )
    return schema


# ---------------------------------------------------------------------------
# AC-006
# ---------------------------------------------------------------------------

# AC-006: 목록이 design.md §5 표와 같은 30개 (메서드, 경로) 조합이다 (테스트 자체 점검)
def test_ac_006_route_list_has_30_entries(make_client):
    assert len(ALL_ROUTES) == 30
    assert len(set(ALL_ROUTES)) == 30
    # AC-007 호출 표도 같은 29개 /api/v1 경로를 빠짐없이 덮는다
    assert {(c[0], c[1]) for c in CASES} == set(API_ROUTES)
    client = make_client()
    assert client.get("/openapi.json").status_code == 200


# AC-006: /docs는 200이다
def test_ac_006_docs_page(make_client):
    client = make_client()
    res = client.get("/docs")
    assert res.status_code == 200
    assert "text/html" in res.headers.get("content-type", "")


# AC-006: OpenAPI에 §5의 모든 (메서드, 경로)가 /api/v1 접두사로 있다
@pytest.mark.parametrize("method,path", API_ROUTES, ids=[f"{m} {p}" for m, p in API_ROUTES])
def test_ac_006_route_in_openapi(make_client, method, path):
    client = make_client()
    spec = client.get("/openapi.json").json()
    full = PREFIX + path
    assert full in spec.get("paths", {}), f"OpenAPI에 {full} 없음"
    assert method.lower() in spec["paths"][full], f"OpenAPI에 {method} {full} 없음"


# AC-006 (실패 경로): 접두사 없는 경로로는 노출하지 않는다
def test_ac_006_no_unprefixed_duplicates(make_client):
    client = make_client()
    spec = client.get("/openapi.json").json()
    paths = spec.get("paths", {})
    assert paths, "OpenAPI paths가 비어 있음"
    for _, path in API_ROUTES:
        assert path not in paths, f"/api/v1 없이 노출됨: {path}"


# ---------------------------------------------------------------------------
# AC-007
# ---------------------------------------------------------------------------

# AC-007: 각 경로가 문서화된 성공 상태 코드, 선언된 응답 스키마를 따르는 본문, X-Mock: true를 돌려준다
@pytest.mark.parametrize(
    "method,oapi_path,real_path,kwargs,status,kind",
    CASES,
    ids=[f"{c[0]} {c[1]}" for c in CASES],
)
def test_ac_007_mock_response_contract(
    make_client, auth_headers, method, oapi_path, real_path, kwargs, status, kind
):
    client = make_client()
    spec = client.get("/openapi.json").json()
    op = _operation(spec, method, PREFIX + oapi_path)

    res = client.request(method, PREFIX + real_path, headers=auth_headers, **kwargs)
    assert res.status_code == status, res.text
    assert str(status) in op.get("responses", {}), "성공 상태 코드가 OpenAPI에 문서화되지 않음"
    assert res.headers.get("X-Mock") == "true"

    if kind == "empty":
        assert res.content == b""
    elif kind == "png":
        assert res.headers.get("content-type", "").startswith("image/png")
        assert res.content.startswith(b"\x89PNG")
    else:
        schema = _response_schema(spec, op, status)
        validate(spec, schema, res.json())


# AC-007: /health는 목이 아니므로 X-Mock 헤더가 없다 (design.md)
def test_ac_007_health_is_not_mock(make_client):
    client = make_client()
    res = client.get("/health")
    assert res.status_code == 200
    assert "X-Mock" not in res.headers


# AC-007 (실패 경로): 에러 응답에는 X-Mock 헤더를 붙이지 않는다 (design.md)
def test_ac_007_error_response_has_no_mock_header(make_client):
    client = make_client()
    res = client.get("/api/v1/rooms")  # 헤더 없음 → 401
    assert res.status_code == 401
    assert "X-Mock" not in res.headers


# AC-007: 검증기 자체 점검 — 스키마를 어기는 본문은 거부한다
def test_ac_007_validator_rejects_wrong_body(make_client):
    client = make_client()
    spec = client.get("/openapi.json").json()
    op = _operation(spec, "GET", PREFIX + "/rooms/{id}")
    schema = _response_schema(spec, op, 200)
    with pytest.raises(AssertionError):
        validate(spec, schema, {"id": "문자열"})


# ---------------------------------------------------------------------------
# AC-008
# ---------------------------------------------------------------------------

# AC-008: 방 목록의 각 항목에 status(5종 중 하나)와 progress {count, required}가 있다
def test_ac_008_rooms_list_shape(make_client, auth_headers):
    client = make_client()
    res = client.get("/api/v1/rooms", headers=auth_headers)
    assert res.status_code == 200
    rooms = res.json()
    assert isinstance(rooms, list) and rooms, "방 목록 예시가 비어 있음"
    for room in rooms:
        assert room["status"] in ROOM_STATUSES
        progress = room["progress"]
        assert set(progress.keys()) >= {"count", "required"}
        assert isinstance(progress["count"], int) and not isinstance(progress["count"], bool)
        assert isinstance(progress["required"], int) and not isinstance(progress["required"], bool)
        assert 0 <= progress["count"]
        assert progress["required"] > 0


# AC-008: 대화 응답은 {reply, evidence: [{date, snippet}]}
def test_ac_008_chat_reply_shape(make_client, auth_headers):
    client = make_client()
    res = client.post(
        "/api/v1/rooms/1/chat", json={"message": "그때 무슨 일 있었어?", "mood": "슬픔"}, headers=auth_headers
    )
    assert res.status_code == 200
    body = res.json()
    assert set(body.keys()) == {"reply", "evidence"}
    assert isinstance(body["reply"], str) and body["reply"].strip()
    assert isinstance(body["evidence"], list) and body["evidence"], "근거 예시가 비어 있음"
    for ev in body["evidence"]:
        assert set(ev.keys()) == {"date", "snippet"}
        assert DATE_RE.match(ev["date"]), ev["date"]
        date.fromisoformat(ev["date"])
        assert isinstance(ev["snippet"], str) and ev["snippet"].strip()


# AC-008: 받은 공유 항목에 shared_at·expires_at이 있고 만료가 공유 시작보다 뒤다
def test_ac_008_shares_inbox_shape(make_client, auth_headers):
    client = make_client()
    res = client.get("/api/v1/shares/inbox", headers=auth_headers)
    assert res.status_code == 200
    items = res.json()
    assert isinstance(items, list) and items, "받은 공유 예시가 비어 있음"
    for item in items:
        assert "shared_at" in item and "expires_at" in item
        shared = datetime.fromisoformat(item["shared_at"].replace("Z", "+00:00"))
        expires = datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00"))
        assert expires > shared


# AC-008 (실패 경로): 헤더 없이 핵심 경로를 부르면 모양 대신 401 에러 형식이다
@pytest.mark.parametrize(
    "method,path,body",
    [
        ("GET", "/api/v1/rooms", None),
        ("POST", "/api/v1/rooms/1/chat", {"message": "안녕", "mood": "기쁨"}),
        ("GET", "/api/v1/shares/inbox", None),
    ],
)
def test_ac_008_core_paths_require_bearer(make_client, check_error, method, path, body):
    client = make_client()
    res = client.request(method, path, json=body)
    assert res.status_code == 401
    check_error(res.json(), "UNAUTHORIZED")
