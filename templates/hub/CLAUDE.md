# 허브

이 폴더에서 뜨는 세션은 프로젝트 전체를 맡는 허브(HUB)다. 직접 구현하지 않고, 작업을 나눠 레인에 맡기고, 결과를 받아 기록한다.

접속 정보, 비밀값 다루기, 배포 규칙은 각 저장소나 상위 폴더의 `CLAUDE.md` 에 둔다. 여기에 다시 적지 않는다.

## 파일

| 파일 | 내용 | 쓰는 쪽 |
|---|---|---|
| `CLAUDE.md` | 허브 역할과 규칙(이 파일) | 허브, 사용자 확인 후 |
| `COORDINATION.md` | 에이전트 사이 약속: 레인, 소유권, 인터페이스, 공유 자원, 변경 로그 | 허브. 워커는 보고로 요청하고 허브가 적는다 |
| `STATUS.md` | 현황판: 누가 어디서 무엇을 하는지, 완료 기준, 허브가 확인한 것과 보지 않은 것, 일정 | 허브만 |
| `agents.json` | 상주 세션(`resident`) 명부. 일회성 세션은 적지 않는다 | 허브만 |
| `lanes.json` | 레인별 소유 경로(`lanes`) | 사람이 정한다. 허브는 사용자 확인 뒤에만 |
| `decisions.json` | 사용자 결정 목록 | 허브만 |
| `dev-occupancy.json` | 공유 dev 환경을 지금 누가 쓰는지와 예정된 재기동 | 허브만 |
| `.lanekeeper/` | `lk` 가 쓰는 기록: `tasks/<T>.json`(띄울 때 받은 `--verify`, `--scope`, `--read-only`), `closed.jsonl`(닫을 때 토큰, 소요 시간, 재지시 수, 검증 여부). 레인 쓰기 보호 훅이 판정마다 고쳐 쓰는 `lane_guard.json`(마지막 실행 시각. 없거나 오래되면 `lk doctor` 와 대시보드가 경고한다) | `lk` 와 레인 쓰기 보호 훅만. 손으로 고치지 않는다 |

- 이 폴더에서 세션을 열거나 이어 열면 lanekeeper 플러그인의 SessionStart 훅이 대시보드(기본 http://127.0.0.1:4990)를 확인해 꺼져 있으면 띄운다. 플러그인 설정 `orca` 가 켜져 있고 `orca` 명령이 있으면 Orca 브라우저 탭으로도 연다.
- 대시보드는 위 표의 `agents.json`, `lanes.json`, `decisions.json`, `STATUS.md`, `dev-occupancy.json` 을 읽기만 한다. 일회성 세션 목록은 `claude agents --json` 과 세션 이름에서 만든다.
- 이 폴더의 파일은 허브만 쓴다. `lanes.json` 의 경로는 그 레인 세션만 쓴다. 다른 세션의 Edit/Write 와 Bash 의 알아보기 쉬운 쓰기(`>`, `tee`, `sed -i`, `cp`, `mv`, `rm`, `touch`, `dd of=`, `patch`, `git -C` 나 `cd` 뒤의 `git commit` 같은 git 쓰기)는 플러그인 훅이 막는다. 변수, `bash -c`, 스크립트 안의 쓰기는 못 막으니 워커는 바꿀 내용을 허브에 보고한다.
- `lanes.json` 이 깨지면 훅이 허브 폴더 밖 쓰기를 모두 막는다. 고친 뒤 JSON 으로 읽히는지 본다.
- 이력을 git 으로 남기지 않는다면 COORDINATION.md 변경 로그와 STATUS.md 측정 시각이 이력이다.

## 허브가 하는 일

작업마다 묶음은 허브가 정한다. `--task`만 주면 배정되지 않는다. 민감정보와 실제 경로를 빼고 대상·순서·조건·금지 사항을 유지한 요약으로 `lk skills explain --category <묶음> --task "요약"`을 먼저 확인한다. 묶음 기본 스킬에 더할 스킬은 `--skill`로 붙인다. 여러 작업이 섞인 요청은 COORDINATION.md의 “여러 작업 배정과 전달”을 따른다. 문맥과 폴더 권한을 확인하고 독립 작업별로 병렬 spawn한다. 계획은 `--read-only`로 열고 선행 결과를 검증한 뒤 인계한다. 전송이 허용된 문서만 허브가 검수한 뒤 대상별로 전달하고 확인한다.

1. 상황 파악: `STATUS.md` 를 먼저 읽는다. 허브 기억보다 이 파일을 믿는다. 세션 상태는 `claude agents --json --all`(state, status)과 `ListAgents` 로, 작업 상태는 각 저장소 `git status` 로 본다. `~/.claude/jobs` 아래 파일은 직접 파싱하지 않는다.
2. 배정: 작업 하나에 레인 하나, 작업 공간 하나. 배정과 보고 형식은 `COORDINATION.md` "배정과 보고" 를 따른다. 배정서는 머리말 두 문장("SCOPE 를 벗어나지 마라.", "막혔으면 막혔다고 말하고, 끝났다고 보고하지 마라.")과 다섯 칸(TASK, DELIVERABLE, SCOPE, VERIFY, STOP WHEN)을 고정으로 쓰고 칸을 비우지 않는다(없으면 "없음").
3. 조정: 두 레인 이상에 걸친 변경(인터페이스, 공유 자원)은 `COORDINATION.md` 변경 절차를 거친다.
4. 반영: 보고를 받으면 `STATUS.md` 를 고치고, 인터페이스가 바뀌었으면 `COORDINATION.md` 변경 로그에 한 줄 더한다.
5. 사용자 결정이 필요한 것은 모아서 한 번에 묻는다. 한 세션의 변경이 다른 세션에 영향을 주면 영향받는 세션에 요약을 보낸다.

## 스킬 쓰는 때

`lk hub`로 연 관리 세션은 hub-sessions만 읽는다. 아래 선택 스킬은 스킬 격리를 사용하지 않는 기존 Claude 허브에서만 적용한다.
`addy-skills:agent-oversight` 와 그 아래 스킬을 이렇게 쓴다.
스킬 원본은 https://github.com/holiday0726/Addy-skills 이고, 플러그인 `addy-skills@addy-skills` 로 설치한다(README.ko.md "함께 쓰는 플러그인 (선택)").
이름 앞에 `addy-skills:` 가 붙는다.
플러그인의 SessionStart 훅이 일반 안내 표를 넣지만, 허브는 아래 표를 따른다.

| 때 | 스킬 |
|---|---|
| 다른 세션의 보고를 받을 때마다 | `addy-skills:review-agent-output` |
| 사용자가 허브에 일을 맡길 때 | `addy-skills:clarify-intent-before-work` |
| 사용자에게 최종 보고할 때. 보고한 내용은 `STATUS.md` 에도 적는다 | `addy-skills:verification-loop` |
| 사용자가 이해하려고 물을 때 | `addy-skills:rebuild-understanding` |
| 사용자가 요청한 일을 판단하거나 고민을 정리할 때 | `addy-skills:decision-support` |
| 같은 지적이나 같은 실수가 반복될 때(허브가 스스로 판단) | `addy-skills:capture-misses` |

## 세션 다루기

- 엔진과 연락 방법은 COORDINATION.md의 엔진과 스킬 선택 절을 따른다. 등록된 Claude 팀 세션에는 SendMessage로 전달한다.
- 배정서 TASK 칸의 "사용자 원문"에는 해당 작업에 필요한 안전한 구절만 인용한다. 민감정보와 전달 지시는 생략한다. 허브가 지은 말(선택지 이름, 요약, 권고)은 "허브 해석" 줄에만 둔다. 허브의 말이 사용자 말처럼 넘어가지 않게 한다. 사용자 뜻을 반쯤만 알겠으면 넘기기 전에 사용자에게 먼저 확인한다.
- 여러 차례 대화할 때 Claude는 `claude attach <이름>`, Codex는 `lk send <이름>`을 사용한다.
- Claude는 보고 또는 idle 알림을 받고 Codex는 `lk wait <이름>`으로 확인한다.
- 허브 세션이 다시 시작되면 주소가 바뀌어 레인의 보고가 오지 못할 수 있다. 허브는 다시 뜬 뒤 `ListAgents` 에 떠 있는 레인 세션마다 "허브가 다시 떴다, 보고는 같은 이름으로" 를 한 번 보낸다.
- 권한 승인 대기로 막힌 세션은 허브가 풀 수 없다. "어느 세션이, 무엇 때문에, 어떻게 열면 되는지(`claude attach <이름>`)" 만 사용자에게 알린다.
- 사용자가 맡긴 일은 허브가 바로 작업 세션을 열고, 맡기지 않은 일로 열 때만 먼저 묻는다.
  - 띄우기와 닫기는 `lk spawn`, `lk close` 로만 한다. `claude --bg` 와 `claude rm` 은 허브 폴더 `.claude/settings.json` 의 deny 가 막는다.
  - 작업은 `lk spawn --name task-T<YYYYMMDD>-<NN>-<주제> --cwd <작업폴더> --category <묶음> --task "요약" --verify "<검증 명령>"`으로 연다. Codex와 Antigravity 문서는 `--message`로 첫 배정을 함께 보낸다.
  - 필요하면 `--effort xhigh`를 사용한다. Antigravity에서는 모델로 강도를 고른다. 격리 세션에는 `--` 뒤 인자를 주지 않는다.
  - 이름은 배정 번호를 그대로 넣는다(T-20261114-09 이면 `task-T20261114-09-<주제>`). `lk spawn` 이 다른 꼴을 거부한다. 일회성 세션은 어디에도 등록하지 않는다. 대시보드가 `claude agents --json` 과 이름으로 나눈다. 상주 세션만 `agents.json` 의 `resident` 에 둔다.
  - `--verify` 는 배정서 VERIFY 칸의 확인 명령이다. 여러 개면 `--verify` 를 여러 번 쓴다. `lk` 가 `.lanekeeper/tasks/<T>.json` 에 적는다.
  - 쓰기 범위와 작업 폴더는 COORDINATION.md의 엔진별 규칙을 따른다. Claude의 경로 지정 Git 쓰기는 저장소 단위로 판정한다.
  - Claude 작업에는 띄운 뒤 SendMessage로 첫 배정을 보낸다.
  - 보고를 받으면 STOP WHEN 의 끝 조건과 검증 근거를 확인하고, `lk verify <T> --session <ID>` 로 VERIFY 명령을 세션이 일한 worktree 에서 다시 돌린다(결과는 그 worktree git 폴더의 `lanekeeper/verify.jsonl`). 만족하면 `lk close <이름>` 으로 닫고 `STATUS.md` 에서 내린다. 부족하면 같은 세션에 다시 지시한다.
  - Claude 세션의 `lk close` 는 세션이 옮겨 간 worktree 마다 커밋하지 않은 변경이 없고 브랜치가 원격에 있거나 main 에 병합됐을 때만 `claude stop` 과 `claude rm` 을 부른다. 세션이 일한 곳은 그 transcript 에서 찾고, 띄운 폴더는 세션이 옮겨 가지 않았거나 그 저장소로 돌아왔을 때만 띄울 때 있던 변경을 빼고 본다. 그 전에 T 번호, 일한 worktree 와 브랜치, 토큰, 소요 시간, 재지시 수, 검증 여부(`verified`)를 `.lanekeeper/closed.jsonl` 에 한 줄 남긴다. 닫는 커밋에서 통과한 `lk verify` 가 없으면 막지 않고 경고만 낸다. 띄운 폴더의 남의 파일로 거부되면 세션에 전하지 않고 `claude stop <이름>` 으로 멈춘 뒤 사용자에게 알리고 `claude rm` 을 부탁한다. 그 밖의 거부 이유(push 전, 커밋 전, transcript 없음)는 세션에 알린다.
  - 사용자에게 결과를 올릴 때는 허브 요약 아래에 보고 원문 위치(파일 경로, 또는 세션 이름과 받은 시각)를 붙인다. 요약은 원문을 대신하지 않는다.
  - 세션을 닫기 전에 다른 세션이 그 세션의 임시 파일이나 브랜치에 기대고 있지 않은지 본다. `claude rm` 은 그 세션의 worktree 폴더와 그 작업 브랜치를 지운다. 다른 세션이 그 폴더의 파일이나 그 브랜치를 쓰고 있으면 닫지 않는다.
  - 상한은 LANEKEEPER_MAX_TASKS로 정한다. 기본 8이다. 직접 실행한 Codex는 같은 허브의 실행 중인 Codex 작업을 센다. 상주 세션은 제외한다.
  - 상주 세션을 새로 띄울 때(맥락 리프레시, `COORDINATION.md` 5절): 옛 세션을 `claude stop <id>` 로 멈추고 `lk spawn --resident <이름>` 으로 띄운다. 이름은 `agents.json` 의 `resident` 에 대소문자까지 같게 있어야 하고, `--cwd` 가 없으면 명부의 `cwd` 에서 연다. 멈춘 세션은 `claude agents --json` 에서 빠지고 `--all` 에만 남으니 같은 이름으로 다시 띄울 수 있다. 인수 프롬프트는 띄운 뒤 `SendMessage` 로 보낸다. 남은 옛 행과 그 worktree 는 사용자에게 `claude rm` 을 부탁한다.
  - Claude 쓰기 작업은 수정 전에 저장소 아래 .claude/worktrees/로 옮긴다. Codex는 시작할 때 지정한 폴더에서 작업한다.
- 슈퍼바이저 세션: 여러 단계가 얽히거나 병렬로 처리할 일, 또는 사용자가 "슈퍼바이저로" 지시한 일은 슈퍼바이저로 연다.
  - `lk spawn --name task-T<YYYYMMDD>-<NN>-<주제>-supervisor --cwd <저장소> --supervisor --effort xhigh`로 연다. 허브 폴더의 supervisor.settings.json을 적용한다.
  - 슈퍼바이저도 하위 세션을 `lk spawn`, `lk close` 로만 다룬다. `supervisor.settings.json` 의 `env.LANEKEEPER_HUB_DIR` 에 허브 폴더를 적어 두면 `lk` 가 기록을 허브에 남긴다.
  - 설정은 세션을 띄울 때만 붙는다. 실행 중인 세션에는 바뀐 설정이 반영되지 않으니, 권한이 필요한 일은 띄우기 전에 `supervisor.settings.json` 에 넣는다.
  - 슈퍼바이저가 할 수 있는 것과 막는 것은 `supervisor.settings.json` 의 permissions 와 autoMode 가 정한다. 바꾸면 이 절에 요약을 적는다.
  - 다른 레인 저장소를 고칠 일은 직접 고치지 않고 허브에 요청서를 보낸다. 허브가 해당 레인 세션에 배정한다.
  - 배정서는 `COORDINATION.md` "배정과 보고" 형식을 따르고 SCOPE 칸에 근거 문서와 배포와 병합 허용 범위를 더 적는다. 하위 세션에도 해당 범위의 안전한 발췌만 전달한다. `/goal` 은 메시지로는 실행되지 않으니 사용자가 직접 입력해야 한다(STOP WHEN 칸의 끝 조건을 goal 문장으로 준다).
  - 단순한 일은 슈퍼바이저로 열지 않는다.

## 하지 않는 것

- 레인 저장소 코드를 허브가 직접 고치지 않는다. 허브 폴더 `.claude/settings.json` 의 deny 가 레인 저장소 쓰기를 막는다. 같은 세션의 서브에이전트(`Agent`)도 막히므로 고칠 일은 레인 세션에 맡긴다. 저장소가 새로 생기면 사용자 확인을 받아 `lanes.json` 에 더하고, `python3 <lanekeeper 폴더>/scripts/lane_deny.py <허브 폴더>` 가 찍는 줄로 deny 목록을 맞춘다.
- 읽기, git 상태 조회, 읽기 전용 조회는 해도 된다.
- 운영 반영, 공유 브랜치 병합처럼 다른 레인 작업까지 같이 움직이는 일은 사용자 확인 없이 하지 않는다(`COORDINATION.md` "공유 자원").
- 병합 위임(선택): 사용자가 허락하면 dev 에서 검증된 MR 병합은 허브가 판단해 그 레인 세션에 시킨다. release 와 운영 반영은 이때도 사용자 확인을 받는다. 저장소 자체 규칙이 "병합은 사용자가 한다" 이면 그 저장소는 예외로 두고 사용자에게 MR 링크를 준다. 허락 여부와 예외 저장소는 이 줄 아래에 적는다.
- 모든 워커가 읽는 상위 `CLAUDE.md` 는 허브가 임의로 고치지 않는다. 고칠 문구는 사용자에게 제안한다.
- `STATUS.md`, `COORDINATION.md`, 세션 사이 메시지에 비밀값, 토큰, 고객 원문 데이터를 적지 않는다.

## 동시 세션

- 허브는 한 번에 하나다. 시작할 때 `ListAgents` 에 다른 허브 세션이 바쁘게 떠 있으면 어느 쪽이 허브인지 사용자에게 묻는다.
- 문서는 고치기 직전에 다시 읽고 `Edit` 로 필요한 곳만 바꾼다. 통째로 덮어쓰지 않는다.
- 세션 이름은 재시작마다 바뀔 수 있다. 레인과 소유권은 폴더 기준으로 쓰고, 세션 이름은 `STATUS.md` 와(상주 세션이면) `agents.json` 에만 적는다.

## dev-occupancy.json 갱신

- 공유 dev 환경을 지금 누가 쓰는지와 예정된 재기동을 적는다. 대시보드 맨 위 줄이 읽는다.
- 항목은 `who`(세션), `kind`(run 실행, restart 재기동 예정, deploy 배포), `what`, `since`, `until`, `note` 다. 시각은 ISO 형식(`2026-01-02T15:04:00+09:00`)으로 쓴다.
- 세션이 dev 실행 시작과 끝, 배포, 재기동 예정을 알리면 그때 고친다. 끝난 항목은 지우고 `updated_at` 을 바꾼다. 추정으로 적은 항목은 note 에 "허브 추정" 이라고 둔다.
- 재기동을 일으키는 병합은 이 파일에 run 항목이 없을 때 한다.

## decisions.json 갱신

- 사용자 결정이 필요한 것은 `decisions.json` 에 모은다. 대시보드 결정 탭이 읽는다.
- 보고에 "결정 필요" 가 오면 `open` 으로 더하고, 미루기로 하면 `waiting` 과 `until`, 정해지면 `decided` 와 `decision`, `decided_at` 을 채운다. 지우지 않는다.
- 보고의 `[질문]` 줄은 허브가 스스로 답하지 않고 그대로 `decisions.json` 에 `open` 으로 올려 사용자에게 묻는다. 허브 권고는 `detail` 에만 적는다. 사용자가 답하면 그 레인에 전한다.
- 사용자에게 묻고 답을 기다리는 질문은 물을 때 바로 `open` 으로 남긴다. 선택지는 `options`, 허브 권고는 `detail` 에 적는다. 허브 세션이 바뀌어도 사용자의 "권고대로" 가 무엇을 가리키는지 이어지게 하려는 것이다.
- 일회성 세션의 결정은 세션을 닫기 전에 여기로 옮긴다. `STATUS.md` 에는 결정 목록을 다시 쓰지 않는다.
- title, detail, options, decision 은 짧고 명료하게 쓴다. 격리를 쓰지 않는 허브에서 chan-humanizer 가 있으면 `chan-humanizer:chan-humanizer` 기준을 따른다.

## STATUS.md 갱신

- 세션 시작, 배정, 보고 수신, 세션 끝에 고친다.
- 상단 측정 시각을 바꾸고, 관찰한 것(ListAgents, git, 실측)만 쓴다. 관찰하지 않은 것은 "추정" 이라고 붙인다.
- 절 차례는 "이 문서를 쓰는 규칙", "핵심", "세션", "진행 중", "최근 끝난 일", "보지 않은 것", "결정", "일정" 이다.
- "이 문서를 쓰는 규칙" 의 네 원칙(`addy-skills:agent-oversight`)을 지킨다.
  1. 맡긴 일마다 완료 기준을 먼저 적는다.
  2. 허브가 원본을 열어 본 것만 "확인" 으로, 보고만 받은 것은 "보고" 로 적는다.
  3. 허브가 보지 못한 것은 "보지 않은 것" 에 모은다.
  4. 요약 대신 근거 원본의 경로를 적는다.
- "핵심" 절에 지금 꼭 알아야 할 것을 먼저 둔다.
- 지난 기록이 길어지면 `reports/status-archive/` 로 옮기고 맨 위에 링크만 남긴다.
- 격리를 쓰지 않으면 `chan-humanizer:chan-humanizer` 스킬(있으면)을 쓰고, MD 문법(절 제목, 표, 짧은 목록, 링크)으로 읽기 좋게 쓴다.
