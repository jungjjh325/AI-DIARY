# 검증 보고서: F-001-backend-step1

- 시각: 2026-11-28T10:15:41.823Z
- 결과: **⏳ 교차 리뷰 필요**
- 리뷰 되돌림: 0/2

## 사유
- 교차 리뷰 필요: review.md에 'round: 1'가 없습니다

## 1. 테스트 (AC + 회귀)
- 상태: pass (177/177 통과)
- 원본 로그: `.harness/features/F-001-backend-step1/runs/verify-tests.log`
- 테스트 잠금: 일치

## 2. 린트 / 타입체크
- lint: 설정 안 됨(건너뜀)
- typecheck: 설정 안 됨(건너뜀)

## 3. AC↔테스트↔작업 추적

| AC | 제목 | 작업 | 테스트 |
|---|---|---|---|
| AC-001 | /health가 서버와 DB 상태를 돌려준다 | T-001 | backend/tests/conftest.py:132<br>backend/tests/test_health_config.py:7<br>backend/tests/test_health_config.py:15<br>backend/tests/test_health_config.py:22 |
| AC-002 | 설정 기본값이 지시서 §1과 같고 환경변수로 바꿀 수 있다 | T-001 | backend/tests/test_health_config.py:32<br>backend/tests/test_health_config.py:44<br>backend/tests/test_health_config.py:53<br>backend/tests/test_health_config.py:62<br>backend/tests/test_health_config.py:77<br>backend/tests/test_health_config.py:88 |
| AC-003 | 없는 경로는 공통 에러 형식의 404를 돌려준다 | T-002 | backend/tests/test_errors_auth.py:15<br>backend/tests/test_errors_auth.py:23<br>backend/tests/test_errors_auth.py:31 |
| AC-004 | 입력 검증 실패는 공통 에러 형식의 422를 돌려준다 | T-004 | backend/tests/test_errors_auth.py:39<br>backend/tests/test_errors_auth.py:48<br>backend/tests/test_errors_auth.py:56<br>backend/tests/test_errors_auth.py:65<br>backend/tests/test_errors_auth.py:75<br>backend/tests/test_errors_auth.py:84<br>backend/tests/test_errors_auth.py:92 |
| AC-005 | 인증이 필요한 목 경로는 Bearer 헤더가 없으면 401 | T-002 | backend/tests/test_errors_auth.py:128<br>backend/tests/test_errors_auth.py:137<br>backend/tests/test_errors_auth.py:155 |
| AC-006 | §5의 모든 경로가 OpenAPI와 /docs에 노출된다 | T-005 | backend/tests/test_mock_api.py:212<br>backend/tests/test_mock_api.py:222<br>backend/tests/test_mock_api.py:231<br>backend/tests/test_mock_api.py:240 |
| AC-007 | 목 응답은 선언된 응답 스키마를 따르고 X-Mock 헤더를 가진다 | T-004, T-005 | backend/tests/test_mock_api.py:259<br>backend/tests/test_mock_api.py:282<br>backend/tests/test_mock_api.py:290<br>backend/tests/test_mock_api.py:298 |
| AC-008 | 핵심 목 응답의 모양이 지시서와 같다 | T-005 | backend/tests/test_mock_api.py:312<br>backend/tests/test_mock_api.py:329<br>backend/tests/test_mock_api.py:347<br>backend/tests/test_mock_api.py:369 |
| AC-009 | /meta가 감정 목록·선택지·설문·고지 문구를 돌려준다 | T-003 | backend/tests/test_meta.py:14<br>backend/tests/test_meta.py:20<br>backend/tests/test_meta.py:27<br>backend/tests/test_meta.py:43<br>backend/tests/test_meta.py:49<br>backend/tests/test_meta.py:60 |
| AC-010 | Alembic 마이그레이션이 §4 테이블을 만들고 되돌린다 | T-006 | backend/tests/test_migrations.py:88<br>backend/tests/test_migrations.py:98<br>backend/tests/test_migrations.py:108<br>backend/tests/test_migrations.py:118<br>backend/tests/test_migrations.py:127<br>backend/tests/test_migrations.py:158<br>backend/tests/test_migrations.py:170 |
| AC-011 | CORS 허용 출처가 환경변수를 따른다 | T-007 | backend/tests/test_cors.py:35<br>backend/tests/test_cors.py:43<br>backend/tests/test_cors.py:53<br>backend/tests/test_cors.py:65<br>backend/tests/test_cors.py:72<br>backend/tests/test_cors.py:80 |

- 빠진 연결 없음

## 4. 커버리지
- 설정 안 됨(건너뜀)

## 5. 교차 리뷰
- 기대 라운드: 1, review.md 라운드: 없음

## 다음 할 일
- AI: h-reviewer 서브에이전트로 교차 리뷰 → review.md(round: 1) 작성 → `harness verify` 재실행
