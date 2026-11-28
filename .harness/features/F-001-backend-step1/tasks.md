test_files:
  - backend/tests/conftest.py
  - backend/tests/test_health_config.py
  - backend/tests/test_errors_auth.py
  - backend/tests/test_mock_api.py
  - backend/tests/test_meta.py
  - backend/tests/test_migrations.py
  - backend/tests/test_cors.py

## T-001: 설정·DB·앱 팩토리·/health
- covers: AC-001, AC-002
- files: backend/app/config.py, backend/app/db.py, backend/app/main.py
- done_when: 위 AC의 테스트가 통과한다

## T-002: 공통 에러 형식과 Bearer 헤더 검사
- covers: AC-003, AC-005
- files: backend/app/errors.py, backend/app/deps.py, backend/app/main.py
- done_when: 위 AC의 테스트가 통과한다

## T-003: 응답 스키마와 /meta
- covers: AC-009
- files: backend/app/schemas/__init__.py, backend/app/core/meta_values.py, backend/app/routers/meta.py
- done_when: 위 AC의 테스트가 통과한다

## T-004: 인증·사용자·설문·일기·미디어 목 라우터
- covers: AC-004, AC-007
- files: backend/app/routers/account.py, backend/app/routers/diaries.py, backend/app/mock.py
- done_when: 위 AC의 테스트가 통과한다

## T-005: 방·대화·커플·공유 목 라우터와 OpenAPI 노출
- covers: AC-006, AC-007, AC-008
- files: backend/app/routers/rooms.py, backend/app/routers/couple.py, backend/app/main.py
- done_when: 위 AC의 테스트가 통과한다

## T-006: §4 모델과 Alembic 첫 마이그레이션
- covers: AC-010
- files: backend/app/models/__init__.py, backend/alembic/env.py, backend/alembic/versions/0001_initial.py
- done_when: 위 AC의 테스트가 통과한다

## T-007: CORS 설정
- covers: AC-011
- files: backend/app/main.py
- done_when: 위 AC의 테스트가 통과한다
