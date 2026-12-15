# Claude와 Paseo 세션 명령 상세

## `lk spawn --name task-T<YYYYMMDD>-<NN>-<주제> --cwd <저장소> [--model <id>] [--effort high] [--verify "<명령>"]... [--scope <경로>]... [--read-only] [-- <claude 인자>]`

다른 꼴의 이름을 거부하고, `claude agents --json` 과 `paseo ls --global --json` 을 합쳐 이름이 `task-` 인 세션이 `LANEKEEPER_MAX_TASKS`(기본 8)개 떠 있거나 같은 이름이 어느 한쪽에 있으면 거부합니다. 끝난 세션은 세지 않고 같은 이름으로도 보지 않습니다. Claude 는 `done`, Paseo 는 보관한 세션과 `status` 가 `idle`(차례를 마치고 기다림)이나 `closed`(데몬에 올라 있지 않음)인 세션입니다. 그래서 대기 한 줄을 마친 Paseo 세션은 첫 배정을 받기 전까지 세지 않습니다. `claude --bg` 를 돌리고 그 출력을 그대로 보입니다. `--verify` 와 띄운 폴더의 그때 git 상태는 `<허브>/.lanekeeper/tasks/<T>.json` 과 저장소의 `git rev-parse --git-common-dir` 아래에 남깁니다. `--scope`(상대 경로는 `--cwd` 기준)와 `--read-only` 는 이 세션 항목에만 남고, 레인 쓰기 보호 훅이 세션을 그 안에 묶습니다([쓰기 범위](../README.ko.md#쓰기-범위)). 둘을 함께 주면 거부합니다

## `lk spawn --name task-T<YYYYMMDD>-<NN>-<주제> --cwd <저장소> --engine paseo-codex|antigravity [--model <id>] [--effort <단계>] [--verify "<명령>"]... [-- <paseo run 인자>]`

Codex 나 Antigravity 세션을 Paseo CLI 로 띄웁니다: `paseo run --no-wait --json --title <이름> --provider <엔진> [--model <id>] [--thinking <단계>] --mode full-access --cwd <저장소>`. 그 폴더의 local Paseo workspace 가 이미 있으면 `--workspace` 로 그것을 써서, 작업마다 workspace 가 새로 쌓이지 않게 합니다. `--` 뒤로 세션 자리나 제목을 바꾸는 옵션(`--title`, `--cwd`, `--workspace`, `--new-workspace`, `--worktree`)은 거부합니다. worktree 에서 일할 세션은 worktree 를 만들어 `--cwd` 로 줍니다. 첫 배정은 허브가 `paseo send` 로 보내니 프롬프트는 기다리라는 한 줄뿐입니다. 이름 규칙, 상한, 같은 이름 거부, T 번호 기록(`engine`, `model` 포함)은 위와 같습니다. Codex 는 `--effort` 를 `--thinking` 으로 넘깁니다. Antigravity 에는 thinking 단계가 없어 `--effort` 를 거부하니 `gemini-4-neon-xhigh` 처럼 모델 id 로 고릅니다. `paseo` 가 없으면 기본 `claude` 엔진은 그대로이고 이 두 엔진만 거부합니다. `paseo ls` 가 실패하면 Claude 세션은 Paseo 세션을 세지 못했다고 알리고 띄우며, Paseo 세션은 멈춥니다

## `lk spawn --resident <이름> [--cwd <폴더>] [--effort high] [-- <claude 인자>]`

`agents.json` 의 `resident` 에 있는 상주 세션을 띄웁니다(대소문자까지 같은 이름, `task-` 이름과 허브는 안 됨). 이름 규칙과 상한을 보지 않고 T 번호 기록을 남기지 않습니다. `--cwd` 가 없으면 명부의 `cwd` 입니다. 같은 이름이 목록에 남아 있으면 거부합니다

## `lk verify <T-YYYYMMDD-NN 또는 작업 세션 이름> [--session <이름 또는 id>]`

T 번호 기록의 `--verify` 명령을 세션이 일한 폴더에서 셸로 돌립니다. 폴더는 `lk close` 처럼 transcript 에서 찾고, Paseo 세션은 띄운 폴더입니다. `claude agents --json --all` 에 없는 세션은 transcript 파일 이름에서 짧은 id 로 찾습니다. 기록에 세션이 여럿이면 `--read-only` 가 아닌 마지막 세션이나 `--session` 으로 고른 것입니다. 명령은 이 OS 의 기본 셸로 돌고, Windows 에서는 Git Bash 가 아니라 `cmd.exe` 입니다. 명령마다 그 폴더 `git rev-parse --git-dir` 아래 `lanekeeper/verify.jsonl` 에 `{"task", "cmd", "exit", "head", "at"}` 한 줄을 남깁니다(작업 트리 밖). 하나라도 실패하면 1, 기록이나 명령이나 git 폴더가 없으면 돌리지 않고 2 로 끝납니다

## `lk close <이름 또는 id>`

`claude agents --json` 의 cwd 는 믿을 수 없어(멈춘 세션은 띄운 폴더), 세션이 일한 곳을 transcript 에서 찾습니다. 옮겨 간 worktree 마다 커밋하지 않은 변경이 없고(다른 세션의 `.claude/worktrees` 는 뺌) 브랜치가 원격에 있거나 main 에 병합됐을 때만 닫습니다. 띄운 폴더는 세션이 옮겨 가지 않았거나 그 저장소로 돌아왔을 때만, `lk spawn` 이 띄울 때 본 상태를 빼고 봅니다. 셸이 마지막에 머문 남의 저장소는 보지 않습니다. 다만 `lk spawn` 기록이 없거나 띄운 뒤 생긴 사용자 파일은 띄운 폴더 검사에서 닫기를 막을 수 있습니다. transcript 가 없거나 git 이 없거나 실패하면 거부합니다. `claude stop`, 같은 검사 한 번 더, `<허브>/.lanekeeper/closed.jsonl` 에 한 줄(T 번호, 일한 worktree 와 브랜치와 HEAD, 캐시 읽기를 뗀 토큰, 소요 시간, 재지시 수, verify 기록과 `verified`), `claude rm` 순입니다. `verified` 는 확인 명령마다 이 T 의 마지막 `lk verify` 가 닫는 커밋에서 0 으로 끝났을 때 참입니다. 아니면 막지 않고 경고만 내고 이유를 `verify_note` 에 둡니다. Paseo 세션도 같습니다. `claude rm` 뒤에도 목록에 남으면 알리고 1 로 끝납니다. `paseo ls --global` 에 있는 세션은 Paseo 로 닫습니다. 띄운 폴더(`paseo inspect` 의 `Cwd`)를 `lk spawn` 이 띄울 때 본 상태를 빼고 같은 git 검사로 보고, `paseo stop`, 검사 한 번 더, `closed.jsonl` 에 한 줄, `paseo archive --force` 순이며 `paseo inspect` 에 보관으로 나와야 끝납니다. `paseo stop` 은 cancel 이 실패해도 0 을 돌려주므로, 세션이 멈출 때까지 30초 기다리고 그래도 돌면 기록 없이 1 로 끝납니다. 그 줄에는 `via: "paseo"`, `engine`, `provider` 가 있고 `tokens` 와 메시지 수는 `null` 이며, `paseo_last_usage` 에 Paseo 의 `LastUsage` 를 그대로 둡니다. 보관해도 폴더는 남습니다. Paseo 세션이 스스로 만든 worktree 는 `lk close` 가 보지 못하니, 그 worktree 에서 일할 세션은 worktree 를 `--cwd` 로 주어 띄웁니다. 두 목록에 같은 이름이 있으면 거부하니 id 로 닫습니다

`lk` 는 허브 폴더를 `--hub`, `LANEKEEPER_HUB_DIR`, 지금 폴더와 그 위 폴더 순으로 찾습니다.

`lk` 는 `paseo` 를 부를 때 `PASEO_AGENT_ID` 와 `PASEO_WORKSPACE_ID` 를 뺍니다. Paseo 안에서 도는 허브는 여는 셸마다 이 둘을 물려주는데, 이것이 있으면 `paseo run` 이 `--cwd` 를 버리고 허브 폴더에 허브의 자식으로 세션을 띄우고, Paseo 는 그 세션을 허브와 함께 보관합니다.
