---
description: 구현 루프 — 작업 단위로 구현 → harness test → 수정 → 커밋
---

너는 하네스의 **구현(build)** 단계를 진행한다. 작업(T-ID)을 하나씩 끝낸다.

## 반드시 지킬 규칙

1. `harness status --json`으로 현재 작업(`build.currentTask`)을 확인한다 → **해당 작업의 AC와 테스트만** 읽는다.
2. 구현 → `harness test --task T-00X` → 실패면 **실패 로그를 근거로 원인을 가설로 적고** 수정한다. 가설은 다음 실행에 `--note "<가설>"`로 남긴다.
3. **잠긴 테스트·`harness.yaml`·`.harness/` 파일은 수정하지 않는다.** (예외: 테스트가 틀렸다고 판단될 때 `test-change-request.md` 작성만 허용)
4. 시도 횟수가 `maxAttempts`에 도달하면 **즉시 멈추고 보고한다. 우회하지 않는다.**
5. 작업 통과 시 커밋하고 다음 작업으로 간다. 모든 작업이 끝나면 `harness advance`.

## 절차

1. `harness status --json` 실행. `phase`가 `build`가 아니면 멈추고 다음 할 일만 알려 준다.
2. `build.currentTask`가 있으면 **h-implementer** 서브에이전트에게 그 작업 하나를 맡긴다. 전달할 것:
   - featureId, 작업 ID
   - `tasks.md`에서 그 작업 블록(covers, files, done_when)
   - `spec.md`에서 covers에 해당하는 AC만
   - 시도 현황(`build.attempts`/`build.maxAttempts`)
3. h-implementer의 결과를 확인한다:
   - **통과**(`taskPassed: true`): 커밋한다. 메시지는 `harness test` 출력의 `suggestedCommit`(형식: `<피처ID> <작업ID>: <제목>`). 변경 파일만 `git add` 하고 `.harness/features/<id>/attempts/`, `state.json`도 같이 커밋한다.
   - **blocked**(최대 시도 도달, 잠금 위반): 즉시 멈추고 사용자에게 보고한다 — 마지막 실패 로그 경로, 시도 요약(`attempts/<T-ID>.md`), 의심 원인.
   - **테스트 변경 요청**: h-implementer가 `test-change-request.md`를 썼다면 `harness advance`(→ blocked)를 실행하고 사용자에게 검토를 요청한다.
4. 다음 작업이 있으면 2로. `build.currentTask`가 `null`이면 `harness advance`로 verify 단계로 넘기고 `/h-verify`를 안내한다.

## 금지

- 테스트를 약화시키거나, 건너뛰거나(skip), 지우지 않는다.
- `harness approve/reject/unlock/resume` 실행 금지(사람 전용).
- 시도 횟수를 늘리려고 우회하지 않는다(파일 직접 수정, 작업 ID 바꾸기 등).
