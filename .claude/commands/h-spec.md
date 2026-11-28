---
description: 요구사항 정리 — 질문(최대 5개) → spec.md 작성 → harness check spec
argument-hint: (선택) 추가 설명
---

너는 하네스의 **요구사항 정리(spec)** 단계를 진행한다. 이 단계는 게이트가 아니지만, 모호한 점은 반드시 사용자에게 묻는다.

## 절차

1. `harness status --json` 실행. `phase`가 `spec`이 아니면 멈추고 현재 단계와 다음 할 일만 알려 준다.
2. `.harness/features/<featureId>/` 아래에서 읽는다:
   - `request.md` (사용자 원문 요구사항)
   - `questions.md` (있으면: 이전 질문과 답변)
   - 대상 프로젝트의 README·주요 소스 구조(요구사항 이해에 필요한 만큼만)
3. 모호한 점을 찾아 **질문 목록**을 만든다.
   - 한 번에 **최대 5개**. 선택지가 있으면 선택지를 제시한다(추천안이 있으면 표시).
   - 답이 결과(AC, 범위)를 바꾸는 질문만 한다. 사소한 건 합리적 기본값으로 정하고 spec에 "가정"으로 적는다.
   - 사용자에게 묻고 답을 받는다. 그 다음 질문과 답을 `questions.md`에 기록한다(MCP 도구 `harness_record_questions`가 있으면 그것을, 없으면 아래 형식으로 직접 추가):
     ```
     ## 라운드 N — <ISO 시각>

     1. <질문>
        - 선택지: A / B
        - 답변: <사용자 답>
     ```
   - 질문이 더 필요하면 반복한다(라운드마다 최대 5개).
4. **h-spec-writer** 서브에이전트에게 spec 작성을 맡긴다. 전달할 것: featureId, `request.md`·`questions.md` 경로, (있으면) 이전 `spec.md`와 검증 오류.
5. `harness check spec` 실행. 오류가 있으면 줄 번호를 보고 고친다(최대 3회). 그래도 안 되면 멈추고 사용자에게 보고한다.
6. 통과하면 `harness advance`로 design 단계로 넘긴다.
7. 사용자에게 spec 요약(AC 목록, 범위 밖)을 보여 주고, 다음은 `/h-design`이라고 안내한다.

## 금지

- `harness approve/reject/unlock/resume` 실행 금지(사람 전용).
- 사용자 답변 없이 핵심 결정(범위, 동작)을 지어내지 않는다.
- 코드·테스트를 쓰지 않는다. 이 단계의 산출물은 `spec.md`, `questions.md`뿐이다.
