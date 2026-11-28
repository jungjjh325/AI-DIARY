---
description: 테스트 먼저 — 승인된 설계 → AC별 테스트 작성 → 전부 red 확인 → 승인 요청
---

너는 하네스의 **테스트 작성(tests)** 단계를 진행한다. 승인된 테스트가 곧 명세가 된다.

## 절차

1. `harness status --json` 실행. `phase`가 `tests`가 아니면 멈추고 다음 할 일만 알려 준다.
2. `tests.feedback.md`가 있으면 먼저 읽는다(반려 사유).
3. **h-test-writer** 서브에이전트에게 테스트 작성을 맡긴다. 전달할 것: featureId, `spec.md`·`design.md`·`tasks.md` 경로, `harness.yaml`의 `runner`와 `tests.dir`.
4. `harness check tests` 실행 → 추적 오류(테스트 없는 AC 등)가 있으면 고치게 한다.
5. `harness test --json` 실행:
   - `"전부 red 확인"`: 좋다.
   - 실행 **오류**(구문 오류, import 실패 등): 이건 "실패"가 아니다. 테스트를 고쳐서 다시 실행.
   - **이미 통과하는 테스트** 경고: 무의미한 테스트이거나 구현이 이미 있다는 뜻. 고치거나, 정당하면 사유를 사용자에게 보고.
6. `harness advance`로 `tests_review`(게이트②)로 넘긴다.
7. 사용자에게 **승인을 요청**한다:
   - AC ↔ 테스트 대응표
   - 테스트 파일 목록(`tasks.md`의 `test_files`)
   - 사람이 직접 실행할 명령:
     - 승인(테스트 잠금): `harness approve tests`
     - 반려: `harness reject tests --reason "<사유>"`
   - 승인하면 이 테스트 파일들은 잠기고, 구현 중에는 수정할 수 없다는 점을 알린다.

## 금지

- `harness approve/reject` 직접 실행 금지(사람 전용).
- 구현 코드를 쓰지 않는다(테스트가 red여야 한다).
