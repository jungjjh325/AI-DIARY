# 검증 보고서: F-002-backend-step2

- 시각: 2026-11-28T11:03:37.311Z
- 결과: **⏳ 교차 리뷰 필요**
- 리뷰 되돌림: 0/2

## 사유
- 교차 리뷰 필요: review.md에 'round: 1'가 없습니다

## 1. 테스트 (AC + 회귀)
- 상태: pass (315/315 통과)
- 원본 로그: `.harness/features/F-002-backend-step2/runs/verify-tests.log`
- 테스트 잠금: 일치

## 2. 린트 / 타입체크
- lint: 설정 안 됨(건너뜀)
- typecheck: 설정 안 됨(건너뜀)

## 3. AC↔테스트↔작업 추적

| AC | 제목 | 작업 | 테스트 |
|---|---|---|---|
| AC-001 | 가입하면 토큰과 사용자 정보를 받는다 | T-002 | backend/tests/test_f002_auth.py:131<br>backend/tests/test_f002_auth.py:145<br>backend/tests/test_f002_auth.py:163<br>backend/tests/test_f002_auth.py:170<br>backend/tests/test_f002_auth.py:183 |
| AC-002 | 같은 이메일로 다시 가입하면 거부한다 | T-002 | backend/tests/test_f002_auth.py:200<br>backend/tests/test_f002_auth.py:217 |
| AC-003 | 올바른 비밀번호로 로그인하고 틀리면 거부한다 | T-002 | backend/tests/test_f002_auth.py:229<br>backend/tests/test_f002_auth.py:241<br>backend/tests/test_f002_auth.py:251 |
| AC-004 | 보호된 경로는 유효한 access 토큰만 통과한다 | T-002 | backend/tests/test_f002_auth.py:264<br>backend/tests/test_f002_auth.py:273<br>backend/tests/test_f002_auth.py:291<br>backend/tests/test_f002_auth.py:302<br>backend/tests/test_f002_auth.py:312<br>backend/tests/test_f002_auth.py:321 |
| AC-005 | refresh 토큰으로 새 토큰을 받고 쓴 토큰은 다시 못 쓴다 | T-002 | backend/tests/test_f002_auth.py:339<br>backend/tests/test_f002_auth.py:360<br>backend/tests/test_f002_auth.py:369<br>backend/tests/test_f002_auth.py:378<br>backend/tests/test_f002_auth.py:388 |
| AC-006 | 로그아웃하면 그 refresh 토큰을 못 쓴다 | T-002 | backend/tests/test_f002_auth.py:407<br>backend/tests/test_f002_auth.py:430<br>backend/tests/test_f002_auth.py:444<br>backend/tests/test_f002_auth.py:456 |
| AC-007 | 탈퇴하면 사용자와 데이터가 모두 지워진다 | T-003 | backend/tests/test_f002_auth.py:471<br>backend/tests/test_f002_auth.py:508<br>backend/tests/test_f002_auth.py:531 |
| AC-008 | 이식한 core 모듈이 원본 규칙을 지킨다 | T-001 | backend/tests/test_f002_core.py:62<br>backend/tests/test_f002_core.py:70<br>backend/tests/test_f002_core.py:82<br>backend/tests/test_f002_core.py:94<br>backend/tests/test_f002_core.py:103<br>backend/tests/test_f002_core.py:111<br>backend/tests/test_f002_core.py:133<br>backend/tests/test_f002_core.py:151<br>backend/tests/test_f002_core.py:164<br>backend/tests/test_f002_core.py:176<br>backend/tests/test_f002_core.py:196<br>backend/tests/test_f002_core.py:215<br>backend/tests/test_f002_core.py:224<br>backend/tests/test_f002_core.py:232<br>backend/tests/test_f002_core.py:240<br>backend/tests/test_f002_core.py:270<br>backend/tests/test_f002_core.py:278<br>backend/tests/test_f002_core.py:291<br>backend/tests/test_f002_core.py:304 |
| AC-009 | 설문을 내면 임시 인격 방이 만들어진다 | T-004 | backend/tests/test_f002_survey.py:203<br>backend/tests/test_f002_survey.py:231<br>backend/tests/test_f002_survey.py:251<br>backend/tests/test_f002_survey.py:262<br>backend/tests/test_f002_survey.py:271<br>backend/tests/test_f002_survey.py:286<br>backend/tests/test_f002_survey.py:300 |
| AC-010 | 잘못된 설문 답은 거부한다 | T-004 | backend/tests/test_f002_survey.py:329<br>backend/tests/test_f002_survey.py:345<br>backend/tests/test_f002_survey.py:358 |
| AC-011 | 인격 생성은 총 3번 시도하고 결과에 따라 상태가 바뀐다 | T-005 | backend/tests/test_f002_survey.py:384<br>backend/tests/test_f002_survey.py:393<br>backend/tests/test_f002_survey.py:404<br>backend/tests/test_f002_survey.py:423<br>backend/tests/test_f002_survey.py:437<br>backend/tests/test_f002_survey.py:449 |
| AC-012 | 설문을 다시 내면 인격을 새로 만들고 대화 기록을 지운다 | T-004 | backend/tests/test_f002_survey.py:465<br>backend/tests/test_f002_survey.py:508 |
| AC-013 | 임시 인격과 대화하면 답과 근거(빈 목록)를 받고 기록이 남는다 | T-006 | backend/tests/test_f002_chat.py:230<br>backend/tests/test_f002_chat.py:249<br>backend/tests/test_f002_chat.py:286<br>backend/tests/test_f002_chat.py:300 |
| AC-014 | 대화는 최근 10턴만 LLM에 보낸다 | T-006 | backend/tests/test_f002_chat.py:315<br>backend/tests/test_f002_chat.py:344 |
| AC-015 | LLM 응답이 JSON이 아니거나 방에 없는 날짜를 주면 안전하게 처리한다 | T-006 | backend/tests/test_f002_chat.py:361<br>backend/tests/test_f002_chat.py:374<br>backend/tests/test_f002_chat.py:385<br>backend/tests/test_f002_chat.py:399<br>backend/tests/test_f002_chat.py:406 |
| AC-016 | 대화할 수 없는 상황은 알맞은 에러를 준다 | T-006 | backend/tests/test_f002_chat.py:421<br>backend/tests/test_f002_chat.py:436<br>backend/tests/test_f002_chat.py:448<br>backend/tests/test_f002_chat.py:472<br>backend/tests/test_f002_chat.py:484<br>backend/tests/test_f002_chat.py:502 |
| AC-017 | 대화 기록을 지울 수 있다 | T-006 | backend/tests/test_f002_chat.py:520<br>backend/tests/test_f002_chat.py:545<br>backend/tests/test_f002_chat.py:557 |
| AC-018 | 가입 → 설문 → 대화가 한 흐름으로 동작한다 | T-007 | backend/tests/test_f002_flow.py:225<br>backend/tests/test_f002_flow.py:264<br>backend/tests/test_f002_flow.py:288<br>backend/tests/test_f002_flow.py:298<br>backend/tests/test_f002_flow.py:308 |

- 빠진 연결 없음

## 4. 커버리지
- 설정 안 됨(건너뜀)

## 5. 교차 리뷰
- 기대 라운드: 1, review.md 라운드: 없음

## 다음 할 일
- AI: h-reviewer 서브에이전트로 교차 리뷰 → review.md(round: 1) 작성 → `harness verify` 재실행
