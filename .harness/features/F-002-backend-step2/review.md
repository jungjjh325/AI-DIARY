round: 1

# 교차 리뷰

- [major] backend/app/services/persona.py:811-823, 828-843 설문을 다시 내는 시점에 앞선 run_build가 아직 LLM 응답을 기다리고 있으면 결과가 틀어진다. 앞 작업(이전 답으로 만든 프롬프트)이 먼저 끝나면 `_finish`에서 status가 여전히 `building`이라 이전 답의 프로필이 `built`로 저장된다. 그 뒤 새 작업의 `_finish`는 `status != "building"`이라 그냥 돌아가서 새 답의 프로필이 버려진다. 결과적으로 다시 낸 설문이 반영되지 않는다. 빌드 세대 값(요청 시각이나 카운터)을 비교하거나, `_finish`에서 설문 `created_at`/answers가 로드할 때와 같은지 확인해야 한다. 근거: spec 가정 "다시 내면 같은 설문 방의 인격을 새로 만들고", AC-012
- [major] backend/app/deps.py:102-105, backend/app/models/__init__.py:48 탈퇴 뒤 이전 access 토큰을 막는 방법이 "sub의 user_id 행이 없음" 하나뿐이다. SQLite는 `INTEGER PRIMARY KEY`(AUTOINCREMENT 없음)라 가장 큰 id를 지우면 다음 가입자가 같은 id를 받는다. 그러면 탈퇴한 사용자의 토큰이 남은 유효 시간(최대 30분) 동안 새 사용자로 인증된다. MySQL 8은 카운터를 유지하므로 운영 위험은 낮지만, 개발·데모 DB(SQLite)에서는 남의 계정에 접근할 수 있다. 토큰 `iat`와 `users.created_at`을 비교하거나 SQLite에 `sqlite_autoincrement=True`를 거는 방법을 권장한다. 근거: AC-007 "이전 access 토큰으로 호출하면 401", 지시서 §8 보안
- [minor] backend/app/services/auth.py:522-533 refresh 교체가 조회 후 갱신이라, 같은 refresh 토큰으로 동시에 두 번 요청하면 둘 다 새 토큰 쌍을 받을 수 있다. `request_build`처럼 `UPDATE ... WHERE revoked_at IS NULL`의 rowcount로 한 번만 성공하게 하는 편이 안전하다(AC-005의 "쓴 토큰은 다시 못 쓴다").
- [minor] backend/app/services/auth.py:548-558 이메일 중복을 먼저 조회해서 확인하므로, 동시 가입 때 unique 제약 위반(IntegrityError)이 409 `EMAIL_TAKEN`이 아니라 500이 된다. IntegrityError를 잡아 409로 바꾸는 것을 권장한다.
- [minor] backend/app/services/auth.py:562-564 없는 이메일이면 argon2 검증을 건너뛰어 응답 시간 차이로 가입 여부를 알아낼 수 있다. 더미 해시로 한 번 검증하는 것을 권장한다.
- [minor] backend/app/services/chat.py:649-663 LLM을 기다리기 전에 rollback한 뒤 방 상태를 다시 확인하지 않는다. 대화 도중 설문을 다시 내면(방이 `building`이 되고 기록이 지워짐), 새 인격이 만들어지는 방에 이전 인격의 답이 저장된다. 커밋 전에 status가 `built`인지 다시 확인하는 것을 권장한다.
- [minor] backend/app/services/survey.py:958-974 text 문항 답의 길이에 제한이 없어서, 아주 긴 답이 그대로 LLM 프롬프트에 들어간다(비용·남용). 문항별 최대 길이를 두는 것을 권장한다.
- [minor] backend/app/services/persona.py:769-780 `diary_prompt`(일기 방 프롬프트)와 `run_build`의 일기 방 분기는 4단계 범위다(Non-goals: 일기 10편 방 생성). 지금 동작에 영향은 없지만 이번 피처 테스트로 검증되지 않는 코드다.
