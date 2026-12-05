## 라운드 1 — 2026-12-05T13:31:11Z

1. MongoDB 실행·테스트 방식 (PyMongo Async는 쓸 만한 인메모리 가짜 구현이 없음)
   - 선택지: replica set + 실제 mongod(추천) / 트랜잭션 없음 + 인메모리 가짜
   - 답변: replica set + 실제 mongod. 트랜잭션 사용. 로컬은 docker 단일 노드 replica set, 운영은 Atlas. 테스트는 TEST_MONGODB_URI의 실제 MongoDB에 테스트마다 임시 DB를 만들고 지운다.
2. F-002에서 잠긴 테스트(test_f002_*.py, conftest.py, test_migrations.py)가 SQLAlchemy를 직접 씀
   - 선택지: F-003 테스트로 재작성(추천) / F-002 잠금 해제 후 직접 수정
   - 답변: F-003 테스트로 재작성. 검증하는 동작은 유지하고 DB 접근만 MongoDB로 바꾼다. Alembic 테스트는 인덱스 생성 테스트로 대체.
3. 이메일·비밀번호 가입/로그인 (카카오는 2단계)
   - 선택지: 1단계는 유지(추천) / 1단계에서 바로 제거
   - 답변: 1단계는 유지. 2단계에서 카카오로 교체하며 제거.
4. 사용자·방 ID 형식 (현재 정수)
   - 선택지: ObjectId 문자열(추천) / 정수 유지(counters)
   - 답변: ObjectId 문자열. API 계약이 int → string으로 바뀐다.
