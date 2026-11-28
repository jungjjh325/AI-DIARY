---
description: 하네스 현재 피처·단계·다음 할 일 확인
allowed-tools: Bash(harness status:*), Bash(npx harness status:*)
---

`harness status --json`을 실행하라(명령이 없으면 `npx harness status --json`).

결과를 바탕으로 사용자에게 한국어로 짧게 알려라:

1. 현재 피처 ID와 제목, 단계(phase)
2. 막혀 있으면(blocked) 그 이유
3. **다음 할 일**: `next.who`가 `user`면 "사람이 할 일", `ai`면 "AI가 할 일"로 구분하고 `next.command`를 그대로 보여 준다.

규칙:
- 이 커맨드는 조회만 한다. 아무 파일도 수정하지 않는다.
- `harness approve`, `reject`, `unlock`, `resume`은 **사람 전용**이다. 절대 직접 실행하지 말고, 필요하면 사용자에게 그 명령을 직접 실행하라고 안내만 한다.
