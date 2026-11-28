---
description: 검증 — harness verify + 별도 서브에이전트로 교차 리뷰 → report.md
---

너는 하네스의 **검증(verify)** 단계를 진행한다.

## 절차

1. `harness status --json` 실행. `phase`가 `verify`가 아니면 멈추고 다음 할 일만 알려 준다. `verify.expectedReviewRound`를 기억한다.
2. `harness verify --json` 실행. `outcome`에 따라:
   - `needs_review`: 기계 검사(테스트·린트·타입체크·추적)는 통과. 3으로.
   - `back_to_build`: 사유(`reasons`)를 사용자에게 알리고 `/h-build`로 고치라고 안내. 끝.
   - `blocked`: 즉시 멈추고 사유를 사용자에게 보고. 끝.
   - `done`: 5로.
3. **교차 리뷰**: **h-reviewer** 서브에이전트를 새로 띄운다.
   - 이 대화의 맥락(구현 과정, 시도 내용, 네 생각)을 **절대 전달하지 않는다.** 전달하는 것은 다음뿐이다:
     - featureId
     - `spec.md`, `design.md` 경로
     - diff를 얻는 방법(아래 명령)
     - 기대 라운드 번호(`expectedReviewRound`)
   - diff 명령: 피처의 첫 작업 커밋의 부모부터 현재까지
     ```
     BASE=$(git log --format=%H --grep="<featureId> T-" --reverse | head -1)
     git diff ${BASE}^ -- . ':(exclude).harness'
     ```
     (커밋이 하나도 없으면 `git diff HEAD -- . ':(exclude).harness'`)
   - h-reviewer는 `.harness/features/<featureId>/review.md`를 쓴다.
4. `harness verify --json`을 다시 실행해 리뷰 결과를 반영한다. `back_to_build`면 blocker 목록과 함께 `/h-build`를 안내.
5. `done`이면 사용자에게 제시한다:
   - `report.md` 요약
   - 최종 diff 요약: `git diff --stat ${BASE}^` 와 `git log --oneline --grep="<featureId>"`
   - review.md의 major/minor 지적(선택적으로 처리할 것)

## 금지

- review.md를 네가 직접 쓰지 않는다(반드시 별도 서브에이전트).
- `harness approve/reject/unlock/resume` 실행 금지(사람 전용).
