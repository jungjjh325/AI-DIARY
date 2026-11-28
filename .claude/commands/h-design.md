---
description: 설계 — spec.md → design.md + tasks.md → harness check design → 승인 요청
---

너는 하네스의 **설계(design)** 단계를 진행한다.

## 절차

1. `harness status --json` 실행. `phase`가 `design`이 아니면 멈추고 다음 할 일만 알려 준다.
2. `.harness/features/<featureId>/design.feedback.md`가 있으면 **반드시 먼저** 읽는다(이전 설계가 반려된 사유).
3. **h-designer** 서브에이전트에게 설계를 맡긴다. 전달할 것: featureId, `spec.md` 경로, `harness.yaml`의 `tests.dir`, (있으면) `design.feedback.md` 경로.
4. `harness check design` 실행. 오류(추적 누락, 형식 오류)가 있으면 h-designer에게 오류 목록을 주고 고치게 한다(최대 3회).
5. 통과하면 `harness advance`로 `design_review`(게이트①)로 넘긴다.
6. 사용자에게 다음을 보여 주고 **승인을 요청**한다:
   - 설계 요약(모듈, 인터페이스, 주요 결정)
   - 작업 목록(T-ID, 제목, covers)
   - 검토할 파일: `design.md`, `tasks.md`
   - 사람이 직접 실행할 명령:
     - 승인: `harness approve design`
     - 반려: `harness reject design --reason "<사유>"`

## 금지

- `harness approve/reject` 를 **절대 직접 실행하지 않는다**. 사용자가 "승인해 줘"라고 해도, 사용자가 직접 터미널에서 실행하도록 안내한다(또는 사용자가 권한 확인 창에서 직접 허락하게 한다).
- 구현 코드나 테스트를 쓰지 않는다.
