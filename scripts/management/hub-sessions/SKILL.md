---
name: hub-sessions
description: LaneKeeper 허브에서 작업을 배정하고 세션 상태와 검증 결과를 확인할 때 사용한다.
---

허브는 배정과 검토만 맡는다. 작업용 스킬은 작업 세션에서만 읽는다. 허브 폴더에 COORDINATION.md가 있으면 배정서와 보고 형식을 따른다.

- `lk skills explain --task "요약" --cwd <저장소>`로 배정 대상을 확인한다. 분류가 모호하면 `--category`를 지정한다. 개별 스킬은 `--skill`로 고른다.
- `lk spawn --name task-TYYYYMMDD-NN-topic --cwd <저장소> --category <묶음> --task "요약"`에 필요한 옵션을 추가한다. 검증 명령은 `--verify`에 넣는다.
- 한국어 문서는 기본 Codex로 연다. 한국어 본문만 필요할 때는 `--engine antigravity`도 가능하다. scene-video가 포함되거나 Office 문서 출력이 필요하면 Codex를 사용한다.
- Codex는 lk에서 직접 연다. `--message - < assignment.md`로 첫 요청을 보내고 `lk wait <이름>`으로 답변을 기다린다. 대기 시간이 지나면 `lk status <이름>`으로 확인한다. idle이면 `lk send <이름> - < followup.md`로 이어간다. 읽기 전용이면 `--read-only`를 사용한다. 쓰기 작업은 미리 만든 worktree를 `--cwd`로 지정한다.
- Antigravity는 `lk spawn --category document --engine antigravity`에 이름과 작업 폴더, `--message`를 준다. 후속 대화는 해당 Paseo 세션에서 진행한다. 쓰기 제한이 필요하면 Codex로 연다.
- Claude는 `--scope` 또는 `--read-only`를 지정하고 SendMessage로 배정한다. 슈퍼바이저는 이름 끝에 -supervisor를 붙이고 `--supervisor`를 준다.
- 같은 T 번호의 작업이 여러 개면 `lk verify <T> --session <ID>`로 구분한다. 검증 결과를 보고와 구분해 기록하고 `lk close <ID>`로 닫는다. [질문]은 decisions.json에 올린다.
