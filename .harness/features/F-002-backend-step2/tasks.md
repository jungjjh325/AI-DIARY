test_files:
  - backend/tests/test_f002_auth.py
  - backend/tests/test_f002_core.py
  - backend/tests/test_f002_survey.py
  - backend/tests/test_f002_chat.py
  - backend/tests/test_f002_flow.py

## T-001: core 이식 (validate·templates·profile·prompts)
- covers: AC-008
- files: backend/app/core/validate.py, backend/app/core/templates.py, backend/app/core/profile.py
- done_when: 위 AC의 테스트가 통과한다

## T-002: 인증 서비스와 라우터
- covers: AC-001, AC-002, AC-003, AC-004, AC-005, AC-006
- files: backend/app/services/auth.py, backend/app/routers/account.py, backend/app/deps.py
- done_when: 위 AC의 테스트가 통과한다

## T-003: LLM 어댑터·앱 배선(시계·LLM 주입)·탈퇴
- covers: AC-007
- files: backend/app/adapters/llm/__init__.py, backend/app/adapters/llm/fake.py, backend/app/main.py
- done_when: 위 AC의 테스트가 통과한다

## T-004: 설문 → 임시 인격 생성
- covers: AC-009, AC-010, AC-012
- files: backend/app/services/survey.py, backend/app/services/persona.py, backend/app/services/room.py
- done_when: 위 AC의 테스트가 통과한다

## T-005: 인격 생성 재시도·상태 전이
- covers: AC-011
- files: backend/app/routers/rooms.py, backend/app/services/room.py
- done_when: 위 AC의 테스트가 통과한다

## T-006: 대화 (프롬프트 조립·10턴·근거 필터·에러)
- covers: AC-013, AC-014, AC-015, AC-016, AC-017
- files: backend/app/core/chat.py, backend/app/services/chat.py, backend/app/routers/rooms.py
- done_when: 위 AC의 테스트가 통과한다

## T-007: 목 경로 실제 인증 적용과 전체 흐름
- covers: AC-018
- files: backend/app/routers/diaries.py, backend/app/routers/couple.py, backend/app/routers/meta.py
- done_when: 위 AC의 테스트가 통과한다
