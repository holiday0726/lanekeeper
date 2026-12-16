---
name: hub-sessions
description: LaneKeeper 허브에서 작업을 배정하고 세션 상태와 검증 결과를 확인할 때 사용한다.
---

허브는 배정과 검토만 맡는다. 작업용 스킬은 작업 세션에서만 읽는다. 허브 폴더에 COORDINATION.md가 있으면 배정서와 보고 형식을 따른다.

### 복합 요청 배정과 전달

1. 그룹을 정하기 전에 민감정보와 실제 경로를 빼고 대상·순서·조건·금지 사항을 유지한 `lk skills explain --task "분류용 요약"`으로 확인한다. `kind=compound`이면 허브가 `hub.checks`에 따라 어제 대화의 대상, 저장소, 대상별 폴더와 업로드 권한을 확인한다. 불명확한 항목은 사용자에게 확인하고 관련 작업을 보류한다.
2. `tasks`에서 `depends_on`이 비어 있고 작업 공간이 겹치지 않는 항목은 병렬로 연다. 각 항목의 `category`, `engine`, `task`로 별도 `lk spawn`을 실행한다. 배정서에는 해당 항목에 필요한 내용만 담고 전송 요청과 목적지는 허브에만 둔다. 수정은 격리된 작업 공간에서, 계획은 `--read-only`로 조사와 계획 보고까지만 맡긴다.
3. 허브가 보고와 `lk verify <T> --session <ID>` 결과를 대조한다. 선행 항목이 모두 검증되면 해당 결과와 근거만 후속 세션에 넘긴다. 문서 세션은 지정 산출물만 작성한다. 실패한 항목의 후속 작업은 보류한다.
4. 전송 금지 요청이 있거나 `hub.deliveries`가 비어 있으면 전달하지 않는다. 그 외에는 허브가 문서별 내용과 파일을 검수하고 `hub.deliveries`의 의존 항목과 목적지, 권한을 다시 대조한 뒤 직접 대상별로 업로드한다. 전달된 파일을 확인하고 링크 또는 차단 사유를 대상별로 보고한다.

- `lk skills explain --task "요약" --cwd <저장소>`로 배정 대상을 확인한다. 분류가 모호하면 `--category`를 지정한다. 개별 스킬은 `--skill`로 고른다.
- `lk spawn --name task-TYYYYMMDD-NN-topic --cwd <저장소> --category <묶음> --task "요약"`에 필요한 옵션을 추가한다. 검증 명령은 `--verify`에 넣는다.
- 한국어 문서는 기본 Codex로 연다. 한국어 본문만 필요할 때는 `--engine antigravity`도 가능하다. scene-video가 포함되거나 Office 문서 출력이 필요하면 Codex를 사용한다.
- Codex는 lk에서 직접 연다. `--message - < assignment.md`로 첫 요청을 보내고 `lk wait <이름>`으로 답변을 기다린다. 대기 시간이 지나면 `lk status <이름>`으로 확인한다. idle이면 `lk send <이름> - < followup.md`로 이어간다. 읽기 전용이면 `--read-only`를 사용한다. 쓰기 작업은 미리 만든 worktree를 `--cwd`로 지정한다.
- Antigravity는 `lk spawn --category document --engine antigravity`에 이름과 작업 폴더, `--message`를 준다. 후속 대화는 해당 Paseo 세션에서 진행한다. 쓰기 제한이 필요하면 Codex로 연다.
- Claude는 `--scope` 또는 `--read-only`를 지정하고 SendMessage로 배정한다. 슈퍼바이저는 이름 끝에 -supervisor를 붙이고 `--supervisor`를 준다.
- 같은 T 번호의 작업이 여러 개면 `lk verify <T> --session <ID>`로 구분한다. 검증 결과를 보고와 구분해 기록하고 `lk close <ID>`로 닫는다. [질문]은 decisions.json에 올린다.
