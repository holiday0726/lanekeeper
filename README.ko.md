# lanekeeper

[English](README.md) | 한국어

LaneKeeper는 한 허브에서 Claude Code와 Codex에 일을 나눠 맡기는 도구입니다. 예를 들어 허브에 “제안서 DOCX의 문장을 다듬고 표도 확인해 줘”라고 요청하면, 허브가 `document` 묶음으로 Codex를 엽니다. 이때 문서 작업에 필요한 `chan-humanizer`와 `officecli`는 작업 세션에만 안내합니다.

[0.12.0 업데이트](#업데이트) | [Codex로 시작하기](#codex로-시작하기) | [스킬 고르기](#세션별-스킬-배정) | [Claude Code 플러그인 설치](#빠른-시작) | [대시보드](#대시보드)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ko/architecture-dark.png">
  <img alt="허브가 lk spawn으로 묶음 설정을 읽어 Claude나 Codex를 실행하고 작업 기록을 남깁니다." src="docs/images/ko/architecture-light.png" width="800">
</picture>

## Codex로 시작하기

Git, Python 3.8 이상, 로그인한 Codex CLI가 필요합니다. 아래 명령은 Bash에서 실행합니다. `lk`가 Codex CLI를 직접 실행하므로 Claude Code나 Paseo를 설치할 필요가 없습니다.

```sh
git clone https://github.com/holiday0726/lanekeeper.git
cd lanekeeper
export PATH="$PWD/bin:$PATH"
export LANEKEEPER_HUB_DIR="$HOME/lanekeeper-hub"
mkdir -p "$LANEKEEPER_HUB_DIR"
```

먼저 방금 받은 저장소의 README를 읽기 전용으로 검토해 봅니다. 이 예시는 별도 스킬 없이 실행할 수 있습니다.

```sh
name=task-T20261215-01-readme
lk spawn --name "$name" --cwd "$PWD" --engine codex --read-only \
  --message "README에서 처음 설치할 때 빠뜨리기 쉬운 단계를 찾아 줘."
lk status "$name"
```

`lk status`에서 `status`가 `idle`이면 `reply`에 최근 답변이 나옵니다. 같은 검토를 이어가려면 다음과 같이 질문합니다.

```sh
lk send "$name" "그중 첫 번째 단계를 한 문장으로 다시 써 줘."
lk status "$name"
```

### 세션을 이어 쓸 때와 나눌 때

같은 오류를 추적하거나 앞선 답변을 고칠 때는 `lk send`로 이어갑니다. 결과를 따로 검증하거나 한쪽만 재개할 일이 있으면 세션을 나누세요. 읽기 전용 검토에서 파일 수정으로 넘어갈 때도 쓰기 권한이 있는 새 세션을 엽니다.

Codex를 직접 실행했다면 `lk list`에서 이름이나 ID를 찾고 `lk status NAME`으로 해당 세션의 보고를 읽습니다. 다음 요청을 보내면 `reply`가 비워지므로 보관할 보고는 먼저 저장하세요. 검토를 마치고 다시 `idle`이 되면 `lk close "$name"`으로 닫습니다. Codex 대화 기록은 남지만 닫은 세션의 후속 작업에는 새 이름을 씁니다.

LaneKeeper는 로컬 기록에서 같은 스레드의 직전 요청이 끝났음을 확인하고 설정과 스킬이 그대로일 때만 반복 지침을 줄입니다. 캐시 적중은 보장되지 않습니다. [세션 재개 예시와 실측 결과](docs/session-strategy.ko.md)에서 입력 토큰 수와 응답 시간을 비교할 수 있습니다.

## 세션별 스킬 배정

LaneKeeper의 [기본 설정](scripts/skill-profiles.json)에는 그룹 7개가 있습니다. 별도 카탈로그 없이 사용자 설정을 만들려면 `lk skills init`을 실행하세요. 그룹에 필요한 스킬 파일은 따로 준비해야 합니다.

### chan-skills 카탈로그 설치 (선택)

[chan-skills](https://github.com/holiday0726/chan-skills)를 쓰면 기본 그룹을 포함해 총 16개 그룹을 쓸 수 있습니다. Git을 설치하고 신뢰하는 공개 GitHub 저장소의 HTTPS 주소만 사용하세요. 주소에 인증 정보를 넣지 마세요.

기존 사용자 설정이 있으면 아래 명령으로 카탈로그를 등록합니다. 그룹별 JSON 파일은 유지됩니다.

```sh
lk skills sync --catalog https://github.com/holiday0726/chan-skills.git
```

새 환경에서 처음부터 카탈로그를 쓰려면 다음 명령 하나로 설정과 설치를 마칩니다.

```sh
lk skills init --catalog https://github.com/holiday0726/chan-skills.git
```

두 경우 모두 허브 폴더에서 `lk skills explain --category document --task "문장 교정"`을 실행해 `skills`에 표시된 `chan-humanizer` 경로를 확인하세요. 이후에는 `lk skills sync`로 같은 카탈로그를 갱신합니다. 같은 이름의 스킬을 이미 설치했다면 그 파일을 먼저 씁니다. 필요한 플러그인과 실행 도구는 별도로 설치하세요.

### 작업에 맞는 스킬 고르기

허브에 자연어로 일을 맡기려면 위 터미널에서 `lk hub --engine codex`를 실행합니다. Claude 허브는 `lk hub`로 엽니다. 두 허브 모두 관리 스킬만 안내받습니다. 작업 세션을 열 때는 묶음(`--category`)이나 개별 스킬(`--skill`)을 지정하거나 둘을 함께 지정합니다. 세션을 열기 전에 `lk skills explain`으로 실행 모드와 모델, 스킬 경로를 확인하세요.

```sh
lk skills explain --category document --engine antigravity
lk skills explain --category document --task "PPTX"
lk skills explain --category web-design --skill chan-humanizer
lk skills route --skill officecli
```

`--task`에는 민감정보를 뺀 짧은 요약을 `--category`나 `--skill`과 함께 씁니다. lk는 이 요약으로 조건부 스킬과 `execution_mode`를 정합니다. `--task`만으로는 묶음을 고르지 않습니다. `--category`나 `--skill` 없이 주면 묶음 목록과 함께 거부합니다. 여러 작업이 섞인 요청은 허브가 나눠서 작업마다 따로 배정합니다. 미리 보기는 작업 세션을 열지 않습니다. Codex에 보낼 실제 배정문은 `--message`에 씁니다.

`--category`와 `--skill`을 함께 주면 묶음 기본 스킬에 지정한 스킬을 더합니다. 엔진, 모델과 effort는 묶음 설정을 따르고 `--model`이나 `--effort`를 주면 그 값을 씁니다. `--category` 없이 `--skill`만 주면 지정한 스킬만 씁니다. 배정에는 임베딩 서버가 필요 없습니다. `skill-profiles.json`에 `embedding` 항목이 남아 있어도 읽지 않습니다.

| 묶음 | 기본 실행 환경 | 작업에 쓰는 스킬과 지침 |
|---|---|---|
| [document](scripts/groups/document.json) | Codex 기본, 한국어 본문은 Antigravity도 가능 | `chan-humanizer`로 문장을 다듬고 `officecli`로 Office 파일을 검수합니다. |
| [scene-video](scripts/groups/scene-video.json) | Codex 전용 | `scene-video`로 장면을 만들고 발표 자료가 필요하면 `officecli`로 PPTX와 PPSX를 만듭니다. |
| [hyperframes](scripts/groups/hyperframes.json) | Claude | HTML 영상을 만듭니다. `scene-video`와 별도 세션에서 실행합니다. |
| [web-design](scripts/groups/web-design.json) | Claude | Claude Design에서 시안을 만들거나 기존 시안을 불러옵니다. |

`scene-video`가 선행 스킬인 묶음과 `officecli` 단독 작업도 Codex로 엽니다. 아래 예시는 설치한 문서 스킬로 README를 검토합니다.

```sh
lk spawn --name task-T20261215-02-doc --cwd "$PWD" --category document \
  --read-only --message "README.ko.md에서 어색한 문장 세 곳과 수정안을 보여 줘."
```

한국어 본문만 다듬을 때는 아래처럼 Antigravity를 선택할 수 있습니다. 이 경로는 기존 Paseo 연동의 전체 접근 권한을 사용합니다. 읽기 전용 작업과 Office 파일 제작에는 Codex를 사용하세요.

```sh
lk spawn --name task-T20261215-04-prose --cwd "$PWD" --category document \
  --engine antigravity --message "README.ko.md의 첫 문단을 다듬어 답변으로 보여 줘."
```

그룹 설정과 카탈로그 갱신은 새 배정부터 적용됩니다. 스킬을 교체하려면 배정안을 확인하고 새 세션을 여세요. 배정한 스킬 파일이 원래 경로에서 사라지면 선택 스킬이라도 `lk send`가 재개를 거부합니다. 누락을 허브에 알리고 필수 파일을 복구한 뒤 `lk skills explain`으로 경로를 확인하고 새 세션에 배정하세요.

[그룹 설정과 스킬 변경 절차](docs/session-skills.md#카탈로그를-바꾼-뒤)에서 기존 세션이 참조하는 파일을 확인하세요. 쓰기 권한은 [쓰기 범위](#쓰기-범위)에서 별도로 정합니다.

## 무엇이 들어 있나

| 구성 | 위치 | 하는 일 |
|---|---|---|
| 허브 규칙 틀 | `templates/hub/` | 허브의 역할과 스킬 쓰는 때(`CLAUDE.md`), 세션 사이 약속과 보고 형식(`COORDINATION.md`), 현황판(`STATUS.md`)과 빈 데이터 파일 넷 |
| 대시보드 | `dashboard/` | 떠 있는 세션, 사용자 결정, 현황, 세션 사이 메시지를 보여 주는 읽기 전용 웹 화면. Python 표준 라이브러리만 씁니다 |
| 훅 | `hooks/` | 허브 폴더에서 세션을 열면 대시보드를 띄우고, 세션이 허브 폴더나 다른 레인 경로, 띄울 때 정한 범위(`lk spawn --scope`, `--read-only`) 밖에 쓰지 못하게 막습니다 |
| 세션 명령 | `bin/lk` | `lk spawn`, `lk verify`, `lk close`: 이름 규칙과 동시 세션 상한 안에서 작업 세션(Claude, Codex 직접 실행 또는 Paseo 로 Antigravity)을 띄우고, 세션이 일한 곳에서 확인 명령을 돌리고, 브랜치가 안전할 때만 토큰, 소요 시간, 검증 여부 기록을 남기고 닫습니다 |
| 스킬 | `skills/` | 설치 마무리 `setup`, 새 판 받기와 허브 폴더 맞추기 `update` |
| 설치 스크립트 | `scripts/` | `setup` 스킬이 부르는 `setup_hub.py`(허브 폴더 복사와 설정 합치기), `update` 스킬이 부르는 `update_hub.py`(허브 폴더를 새 틀에 맞추기) |
| 설정 예시 | `examples/` | 허브와 슈퍼바이저 세션의 권한, 기본 모델 같은 설정 견본 |

## 배정에서 보고까지

허브는 작업 세션을 열고 `[배정]` 메시지를 보냅니다. 배정서는 “SCOPE 를 벗어나지 마라.”와 “막혔으면 막혔다고 말하고, 끝났다고 보고하지 마라.”로 시작합니다. `TASK`에 사용자 원문과 허브의 해석을 한 줄씩 쓰고 `DELIVERABLE`, `SCOPE`, `VERIFY`, `STOP WHEN`을 채웁니다.

작업 세션이 `[보고]`를 보내면 허브가 결과를 `STATUS.md`에 기록합니다. 보고에 `[질문]`이 있으면 허브는 사용자가 답할 수 있도록 `decisions.json`에 옮깁니다. 결과와 질문은 대시보드에서 확인할 수 있습니다.

아래 그림처럼 Claude 세션에서 시안을 다듬을 때는 `claude logs NAME`으로 최근 출력을 확인합니다. `claude attach NAME`으로 참여하면 작업 세션이 합의한 내용을 보고에 담습니다. Codex에서는 `lk send`로 대화를 이어갑니다.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ko/flow-dark.png">
  <img alt="배정에서 보고까지의 순서도: 사용자가 허브에 일을 맡기고, 허브가 lk spawn 으로 작업 세션을 띄운 뒤 배정을 보냅니다. 작업 세션은 worktree 에서 커밋하고, 레인 쓰기 보호 훅이 다른 레인 경로 쓰기를 막습니다. 시안처럼 여러 번 주고받을 일은 사용자가 claude attach 로 작업 세션에 들어가 직접 이야기합니다. 작업 세션이 보고하면 허브가 lk close 로 닫고 STATUS.md 에 반영하고, 대시보드가 허브 폴더를 읽어 사용자에게 보여 줍니다." src="docs/images/ko/flow-light.png" width="800">
</picture>

## 빠른 시작

### Claude Code 플러그인 설치

Claude Code 와 Python 3.8 이상이 있으면 됩니다.
Windows, Linux, macOS 모두 같은 방법입니다.

터미널(Windows 는 PowerShell)에서 GitHub 마켓플레이스로 플러그인을 설치합니다.

```sh
claude plugin install lanekeeper --marketplace holiday0726/lanekeeper
```

설치가 끝나면 설정값 `python` 과 `hub_dir` 가 비어 있다는 안내가 나옵니다.
다음 단계에서 채웁니다.

아무 폴더에서 `claude` 를 열고 설치 스킬을 부릅니다.

```
/lanekeeper:setup
```

스킬은 이 순서로 진행합니다.
다시 불러도 결과가 같습니다.

1. Python 3.8 이상을 찾습니다.
   Windows 는 `py -3` 을 먼저 보고, 없으면 `python` 을 봅니다.
   훅이 셸 없이 실행하므로 Windows 에서는 `python.exe` 절대 경로를 설정값으로 씁니다.
2. 허브 폴더를 묻습니다.
   기본값은 홈 폴더 아래 `hub` 입니다.
   `/lanekeeper:setup C:/Users/<나>/hub` 처럼 바로 줘도 됩니다.
3. 허브 폴더를 만들고 규칙 틀과 설정 예시를 복사합니다.
   이미 있는 파일은 덮지 않습니다.
4. 사용자 설정(`~/.claude/settings.json`)에 `crossSessionInbound: "accept"` 가 없으면 더합니다(`examples/user.settings.json`).
   모델 같은 다른 설정은 건드리지 않습니다.
   있는 값은 그대로 두고, 쓰기 전에 `settings.json.bak-<시각>` 으로 백업합니다.
5. `agents.json` 에 허브 폴더 경로를 넣고, 플러그인 설정값 `python` 과 `hub_dir` 를 넣습니다.
6. [Addy-skills](https://github.com/holiday0726/Addy-skills) 플러그인이 없으면 설치할지 묻습니다. 기본은 설치하지 않습니다.

스킬이 끝나면 세션을 닫고 허브 폴더에서 새로 엽니다.
설정값은 Claude Code 를 다시 열어야 적용됩니다.

```sh
cd ~/hub
claude
```

세션이 열리면서 `대시보드 http://127.0.0.1:4990 떠 있음` 으로 시작하는 줄이 보이면 브라우저로 그 주소를 엽니다.
다른 PC 의 브라우저로 볼 때는 [다른 PC 에서 보기](#다른-pc-에서-보기)를 따릅니다.
허브 세션 안에서 `/rename hub` 를 입력합니다.
그다음 [허브 폴더 만들기](#허브-폴더-만들기) 의 1, 2, 4, 5, 6 번대로 `<...>` 자리를 채웁니다.

새 판을 받는 법은 [업데이트](#업데이트)에 있습니다.

## 업데이트

Codex용 `bin/lk`를 복제한 저장소에서 직접 쓴다면 그 폴더에서 `git pull`을 실행하세요. Claude Code 플러그인을 쓴다면 터미널에서 아래 두 명령을 차례로 실행합니다. 로컬 복제본을 마켓플레이스로 등록했다면 먼저 그 폴더에서 `git pull`을 실행하세요.

```sh
claude plugin marketplace update lanekeeper
claude plugin update lanekeeper@lanekeeper
```

열어 둔 Claude Code 세션에서 `/reload-plugins`를 입력하거나 Claude Code를 다시 시작합니다. 선택 카탈로그는 [스킬 배정](#세션별-스킬-배정) 절차에 따라 따로 갱신하세요.

### 허브 폴더에 새 템플릿 반영하기

허브 세션에서 다음 스킬을 호출합니다. 0.6.0에는 이 스킬이 없으므로 먼저 위 명령으로 플러그인을 업데이트하세요.

```
/lanekeeper:update
```

1. 스킬이 플러그인 업데이트를 확인하고 이전 버전과 새 버전을 알려 줍니다. 로컬 복제본에서는 `git pull`을 실행할지 먼저 묻습니다.
2. 허브 폴더를 새 판의 틀과 비교해 미리 보여 주고, CHANGELOG 에서 그사이 바뀐 것을 요약합니다. 이 단계는 아무것도 바꾸지 않습니다.
3. 반영하겠다고 답하면 `<허브 폴더>/.lanekeeper/backup-<시각>/` 에 백업한 뒤 바꿉니다.
   - 규칙 문서(`CLAUDE.md`, `COORDINATION.md`)와 설정(`.claude/settings.json`, `supervisor.settings.json`): 사용자가 고친 줄은 두고 틀이 바뀐 곳만 넣습니다. 같은 곳을 둘 다 고쳤으면 손대지 않고 무엇을 넣을지 제안합니다. 설정 JSON 은 새로 생긴 최상위 키만 더하고 권한 줄 같은 안쪽 값은 보여 주기만 합니다.
   - 현황판, 명단, 레인, 결정, dev 점유(`STATUS.md`, `agents.json`, `lanes.json`, `decisions.json`, `dev-occupancy.json`): 없을 때만 만들고 있는 파일은 건드리지 않습니다. `lanes.json` 이 없는 허브는 `agents.json` 의 `lanes` 로 만듭니다(`migrate`).
   - 사용자 설정(`~/.claude/settings.json`): `/lanekeeper:setup` 처럼 없는 키만 더합니다.
4. 되돌리는 명령을 알려 줍니다. `update_hub.py <허브 폴더> --restore <백업 폴더>` 가 허브 폴더를 반영 전으로 돌립니다.

비교 기준은 `/lanekeeper:setup` 이나 지난 업데이트가 `<허브 폴더>/.lanekeeper/base/` 에 남긴 틀 사본입니다.
0.6.0 까지 만든 허브에는 이 사본이 없어서 첫 업데이트는 허브 파일과 새 틀의 차이를 통째로 보여 주고, 무엇을 넣을지 사용자가 고릅니다. 그다음부터는 틀이 바뀐 곳만 보입니다.

### 자동 업데이트와 대시보드

GitHub 마켓플레이스의 자동 업데이트는 기본으로 꺼져 있습니다. 켜려면 `/plugin`의 **Marketplaces**에서 `lanekeeper`를 선택하고 **Enable auto-update**를 누르세요. 세션에서 첫 메시지를 보낸 뒤 10분 안에 새 버전을 확인합니다. 업데이트 알림이 뜨면 `/reload-plugins`로 적용하세요.

이미 떠 있는 대시보드는 옛 판 화면을 계속 보여 줍니다. 훅은 서버가 없을 때만 띄우기 때문입니다. 로그 첫 줄의 pid 로 서버를 끄고([대시보드](#대시보드) 참고) 허브 세션을 다시 엽니다. 0.5.0 부터는 떠 있는 서버가 다른 판이면 세션 시작 메시지가 그렇게 알려 줍니다.

위 두 명령과 자동 업데이트는 `~/.claude/plugins/cache/` 아래 플러그인 사본만 바꿉니다. 아래는 그대로 남습니다.

- 허브 폴더: `/lanekeeper:setup` 이 복사한 규칙 문서와 데이터 파일, `.claude/settings.json`, `supervisor.settings.json`. 새 판의 틀 변경은 `/lanekeeper:update` 에서 반영하겠다고 답할 때만 들어갑니다.
- 사용자 설정(`~/.claude/settings.json`)과 플러그인 이름 아래 저장된 플러그인 설정값(`python`, `hub_dir` 등).
- `~/.claude/plugins/data/lanekeeper-lanekeeper/` 의 대시보드 로그.

## 옛 이름에서 옮기기

0.3.0 까지 플러그인 이름은 `agent-hub` 였습니다. `claude plugin uninstall agent-hub@agent-hub` 와 `claude plugin marketplace remove agent-hub` 로 지우고, [빠른 시작](#빠른-시작) 대로 설치한 뒤 `/lanekeeper:setup <허브 폴더>` 로 설정값을 다시 넣습니다. 허브 폴더는 그대로 씁니다. 자세한 것은 [CHANGELOG](CHANGELOG.md) 0.4.0 에 있습니다.

## 손으로 설치하기

코드를 고쳐 쓰려면 저장소를 받아 그 폴더를 로컬 마켓플레이스로 붙입니다. 그다음 [빠른 시작](#빠른-시작) 처럼 `/lanekeeper:setup` 을 부르면 `python` 과 `hub_dir` 를 채웁니다.

```sh
git clone https://github.com/holiday0726/lanekeeper.git ~/lanekeeper
claude plugin marketplace add ~/lanekeeper      # Windows: C:/Users/<나>/lanekeeper
claude plugin install lanekeeper@lanekeeper
claude plugin details lanekeeper@lanekeeper     # Skills (2), Hooks (2) 가 보이면 설치된 것
```

마켓플레이스가 복제한 폴더를 가리키므로 그 폴더를 옮기지 마세요. Claude Code는 `~/.claude/plugins/cache/`에 복사한 플러그인을 실행합니다. 새 버전을 받으려면 [로컬 복제본 업데이트 절차](#업데이트)를 따르세요. 인터넷이 없는 PC 에는 `git bundle create ../lanekeeper.bundle HEAD main` 으로 만든 묶음을 옮겨 clone 합니다.

## Addy-skills (선택)

허브 규칙 틀 `CLAUDE.md` 의 "스킬 쓰는 때" 절은 [Addy-skills](https://github.com/holiday0726/Addy-skills) 플러그인의 스킬을 부릅니다. 배정과 보고를 감독하는 스킬 일곱 개(`addy-skills:agent-oversight` 와 그 아래 스킬)와 커밋 문구 규칙 `git-message`(선택으로 켜는 git 문구 검사 훅 포함)입니다. `git-message` 는 0.5.1 까지 lanekeeper 에 있었습니다. 설치하지 않으면 허브가 그 절을 건너뜁니다.

```sh
claude plugin install addy-skills --marketplace holiday0726/Addy-skills
```

## chan-humanizer (선택)

허브 규칙 틀 `CLAUDE.md` 는 결정 문구와 `STATUS.md` 를 쓸 때 [chan-humanizer](https://github.com/holiday0726/chan-humanizer) 플러그인의 `chan-humanizer:chan-humanizer` 스킬을 씁니다. 이 자리의 스킬은 0.5.1 까지 lanekeeper 의 `humanizer`, 0.9.1 까지 Addy-skills 의 `humanizer` 였습니다. chan-humanizer 는 blader/humanizer 를 바탕으로 한국어 번역체 규칙을 더한 스킬입니다. 설치하지 않으면 허브가 이 스킬 없이 씁니다.

```sh
claude plugin install chan-humanizer --marketplace holiday0726/chan-humanizer
```

## 설정값

앞의 둘은 `/lanekeeper:setup` 이 채웁니다. 바꿀 때는 `claude plugin configure lanekeeper@lanekeeper` 나 세션 안 `/plugin configure lanekeeper@lanekeeper` 를 씁니다.

| 키 | 필수 | 뜻 | 기본값 |
|---|---|---|---|
| `python` | 예 | 훅을 돌릴 Python 3 명령. Linux 와 macOS 는 `python3`, Windows 는 `/` 로 쓴 `python.exe` 절대 경로(훅이 셸 없이 실행) | 없음 |
| `hub_dir` | 예 | 허브 폴더의 절대 경로. Windows 는 `C:/Users/<나>/hub` 처럼 `/` 로 씁니다 | 없음 |
| `dashboard_port` | 아니오 | 대시보드 포트. 주소는 늘 `127.0.0.1` 입니다 | `4990` |
| `orca` | 아니오 | 허브 세션을 열 때 Orca 브라우저 탭으로 대시보드를 열지 | 켬(`orca` 명령이 있을 때만) |
| `lane_message_hub_only` | 아니오 | 워커가 허브에게만 `SendMessage` 하게 할지([훅](#훅)) | 꺼짐 |

## 허브 폴더 만들기

허브 폴더는 허브 세션을 여는 폴더이고, 설정값 `hub_dir` 와 같은 경로여야 합니다. 규칙 틀과 설정 예시를 복사합니다.
`/lanekeeper:setup` 을 썼다면 아래 복사와 3, 4 번은 이미 되어 있습니다.

Linux, macOS:

```sh
mkdir -p ~/hub/.claude
cp ~/lanekeeper/templates/hub/* ~/hub/
cp ~/lanekeeper/examples/hub.settings.json ~/hub/.claude/settings.json
cp ~/lanekeeper/examples/supervisor.settings.json ~/hub/supervisor.settings.json
```

Windows PowerShell:

```powershell
$hub = "C:\Users\<나>\hub"; $src = "C:\Users\<나>\lanekeeper"
New-Item -ItemType Directory -Force "$hub\.claude" | Out-Null
Copy-Item "$src\templates\hub\*" $hub
Copy-Item "$src\examples\hub.settings.json" "$hub\.claude\settings.json"
Copy-Item "$src\examples\supervisor.settings.json" "$hub\supervisor.settings.json"
```

복사한 뒤 프로젝트에 맞게 채웁니다. 권한과 기본 모델은 플러그인이 넣어 줄 수 없어서 이렇게 예시 파일로 둡니다.

1. `.claude/settings.json`: 허브 세션의 모델과 권한입니다. `deny` 의 `<레인 저장소>` 자리에 허브가 직접 고치면 안 되는 저장소를, `additionalDirectories` 에 그 저장소들의 상위 폴더를 넣습니다.
2. `supervisor.settings.json`: 허브가 슈퍼바이저 세션을 띄울 때 `--settings` 로 붙이는 파일입니다. 슈퍼바이저에게 허락할 일을 `autoMode.allow` 에 문장으로 적습니다.
3. 사용자 설정(`~/.claude/settings.json`, Windows 는 `%USERPROFILE%\.claude\settings.json`)에 `examples/user.settings.json` 의 키를 손으로 합칩니다. `crossSessionInbound: "accept"` 가 있어야 세션 사이 메시지가 승인 대기 없이 바로 전달됩니다.
4. `agents.json` 의 `resident.hub.cwd` 에 허브 폴더 경로를 넣고, 허브 세션 안에서 `/rename hub` 로 이름을 맞춥니다. 대시보드는 이 파일에서 `lane` 이 `HUB`(대소문자 무시)인 세션을 허브로 봅니다. `lanes.json` 의 `lanes` 에 레인마다 소유 경로를 적습니다(예: `"WEB": ["~/projects/web"]`). `*` 와 `?` 는 폴더 이름 한 칸 안에서 맞춥니다(`"~/projects/worktrees/web-*"`). `[` 는 글자 그대로입니다. 레인 쓰기 보호 훅과 대시보드가 이것을 읽습니다. `lanes.json` 이 JSON 으로 읽히지 않으면 훅이 고칠 때까지 허브 폴더 밖 쓰기를 모두 막습니다. 일회성 세션은 어디에도 적지 않습니다. 대시보드가 `claude agents --json` 과 `task-T<YYYYMMDD>-<NN>-<주제>` 이름에서 읽습니다. `python3 ~/lanekeeper/scripts/lane_deny.py ~/hub` 가 1단계 `deny` 에 넣을 줄을 찍어 줍니다.
5. `CLAUDE.md` 와 `COORDINATION.md` 의 `<...>` 자리에 레인, 저장소, 인터페이스를 적습니다.
6. 두 가지를 정합니다. 동시 작업 세션 상한(기본 8개)은 사용하는 PC 와 요금제에 맞게 `.claude/settings.json` 과 `supervisor.settings.json` 의 `env.LANEKEEPER_MAX_TASKS` 에서 바꿉니다. `lk spawn` 이 이 값으로 막습니다. 두 파일의 `env.LANEKEEPER_HUB_DIR` 에는 허브 폴더를 넣습니다. 저장소 폴더에서 `lk` 를 불러도 허브를 찾습니다. `CLAUDE.md` "하지 않는 것" 의 병합 위임은 선택입니다. 쓰지 않으면 그 줄을 지우고, 쓰면 허락 여부와 예외 저장소를 그 아래에 적습니다.

## 대시보드

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img alt="대시보드 에이전트 탭: 왼쪽에 탭과 사용량 링이 있는 사이드바, 위에 3D 오피스를 켰을 때 나오는 아이소메트릭 오피스(세션마다 책상, 허브는 제자리), 아래에 허브를 가운데 둔 세션 흐름도" src="docs/images/dashboard-light.png" width="800">
</picture>

허브 폴더의 `agents.json`, `lanes.json`, `decisions.json`, `STATUS.md`, `dev-occupancy.json` 과 `~/.claude` 아래 세션 기록을 몇 초마다 읽어 보여 줍니다. 읽기만 하고, 세션에 입력을 보내거나 멈추지 않습니다.

<img alt="대시보드 오피스 장면: 허브가 배정을 보내면 허브 자리에서 세션 책상으로 오렌지 서류가 날아가고, 작업 중인 세션은 켜진 모니터 앞에서 일하고 쉬는 세션은 라운지에 앉아 있습니다" src="docs/images/demo.gif" width="800">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-flow-dark.png">
  <img alt="대시보드 흐름 탭: 허브를 가운데 두고 세션 사이에 오간 배정과 보고를 호로 그린 기울어진 3D 그래프와 그 아래 메시지 목록" src="docs/images/dashboard-flow-light.png" width="800">
</picture>

화면의 세션과 데이터는 설명용 견본입니다.

| 탭 | 보여 주는 것 |
|---|---|
| 에이전트 | 허브를 가운데 둔 흐름도나 카드 목록이고, 세션을 누르면 대화 기록과 `claude logs` 화면이 나옵니다. `3D 오피스` 단추로 켜면(선택, 그때 three.js 를 불러옴) 위에 아이소메트릭 오피스가 나옵니다. 세션마다 책상이 있고, 작업 중이면 앉아서 일하고, 사용자를 기다리면 오렌지 `!` 를 띄우고, 쉬면 라운지로 걸어갑니다. 배정과 보고 서류가 허브와 책상 사이를 날아갑니다. 오피스 아래 구분선을 끌거나 화살표 키로 오피스 높이를 바꾸고, 끝까지 올리면 접힙니다. WebGL 이 없으면 오피스와 구분선은 숨습니다. 다른 세션이 `lk spawn` 이나 `claude --bg` 로 띄운 세션(예: 슈퍼바이저가 띄운 세션)은 흐름도에서 띄운 세션 아래에 들어가고, 목록 카드에는 상위 세션이 붙습니다. 띄운 세션의 기록에 남은 `claude --bg` 결과로 정하고 추정하지 않습니다 |
| 결정 | `decisions.json` 의 결정 항목과 지금 사용자 입력을 기다리는 세션 |
| 현황 | `STATUS.md` |
| 흐름 | 세션 사이 `SendMessage` 를 그래프와 목록으로. 그래프는 기본이 기울어진 입체이고(끌거나 화살표 키로 돌림) 평면으로 바꿀 수 있습니다. `[배정]`, `[보고]`, `[알림]` 머리말로 종류를 나눕니다 |
| 할 일 | 세션별 할 일 목록 |

창 폭이 1000px 이상이면 탭이 왼쪽 사이드바로 가고 남은 사용량 링은 그 아래 칸에 놓입니다.

허브 폴더에서 세션을 열면 훅이 대시보드를 띄워 주므로 따로 실행할 일은 없습니다. 손으로 띄울 때는 허브 폴더와 포트를 환경변수로 줍니다.

```sh
HUB_DIR=~/hub PORT=4990 python3 ~/lanekeeper/dashboard/server.py
```

```powershell
$env:HUB_DIR = "C:\Users\<나>\hub"; $env:PORT = "4990"; py -3 C:\Users\<나>\lanekeeper\dashboard\server.py
```

훅이 띄운 서버의 로그는 `~/.claude/plugins/data/lanekeeper-lanekeeper/dashboard-<포트>.log` 에 남고, 첫 줄에 서버 pid 가 있습니다. 끌 때는 그 pid 로 `kill <pid>`(Windows 는 `Stop-Process -Id <pid>`)를 실행합니다. 화면 하나하나의 설명은 [dashboard/README.md](dashboard/README.md) 에 있습니다.

### 다른 PC 에서 보기

대시보드는 `127.0.0.1` 에만 묶여 있어 Claude Code 가 도는 컴퓨터에서만 열립니다. 다른 PC 의 브라우저로 볼 때는 쓰는 클라이언트에 따라 다릅니다.

- 같은 PC: 그대로 `http://127.0.0.1:<포트>` 를 엽니다.
- 포트를 전달해 주는 클라이언트(VS Code 나 Cursor 의 Remote, Orca): 전달된 `http://127.0.0.1:<포트>` 를 엽니다. 대시보드는 `127.0.0.1:<포트>`, `localhost:<포트>` 로 온 요청만 받으므로 PC 쪽 포트도 같은 번호여야 합니다. 다른 번호로 전달되면 `bad host` 가 나옵니다.
- Paseo 처럼 포트를 전달하지 않는 클라이언트: PC 에서 아래 명령을 띄워 둔 채 `http://127.0.0.1:<포트>` 를 엽니다. Windows PowerShell 에서도 같은 명령이고, 포트를 바꿨다면 두 4990 을 그 번호로 바꿉니다. PC 에서 그 호스트로 SSH 접속이 되어야 하고, 창을 닫으면 끊깁니다.

  ```sh
  ssh -N -L 4990:127.0.0.1:4990 <사용자>@<호스트>
  ```

`0.0.0.0` 으로 열거나 공개 터널 서비스에 올리지 않습니다. 주소에 닿는 누구나 세션 대화 기록과 로그를 읽을 수 있습니다. 같은 PC 에 다른 계정이 들어온다면 허브 세션을 열기 전에 환경 변수 `LANEKEEPER_TOKEN` 에 긴 임의 값을 넣습니다. 그러면 서버는 `http://127.0.0.1:<포트>/?token=<값>` 을 한 번 연 브라우저(쿠키로 기억)에만 답하고, 세션 시작 메시지가 그 주소를 알려 줍니다.

## 훅

`hooks/hooks.json` 은 셸을 거치지 않는 형식이라 Windows 에서 Git Bash 를 쓰든 PowerShell 을 쓰든 똑같이 돕니다. 훅 스크립트는 모두 Python 입니다.

| 훅 | 언제 | 하는 일 |
|---|---|---|
| 대시보드 열기 (`open_dashboard.py`) | 세션 시작(SessionStart) | 프로젝트 폴더가 `hub_dir` 이거나 그 아래일 때만 동작합니다. 대시보드가 꺼져 있으면 띄우고, `orca` 가 켜져 있으면 Orca 탭으로 엽니다. 떠 있는 서버가 다른 판이면 끄라고 알립니다([업데이트](#업데이트)) |
| 레인 쓰기 보호 (`lane_guard.py`) | Edit, Write, NotebookEdit, Bash, SendMessage 직전 | Claude 세션이 허브 폴더나 다른 레인에 쓰려고 하면 막습니다. |

<details>
<summary>레인 판정과 Bash 검사 범위</summary>

허브 폴더는 허브, 허브 `lanes.json`(0.7.1 까지는 `agents.json`)의 `lanes` 에 적은 경로는 그 레인의 것입니다.
`lanes.json` 이 읽히지 않거나, 그것이 없을 때 `lanes` 가 든 `agents.json` 이 읽히지 않으면 고칠 때까지 이 PC 의 모든 세션에서 허브 폴더 밖 쓰기를 막습니다.
`lanes` 가 없는 `agents.json` 이 깨지면 예전처럼 허브 폴더만 지킵니다. 세션은 연 폴더로 레인이 정해지고(`<저장소>/.claude/worktrees/` 아래 worktree 는 그 저장소 레인) 자기 레인에만 씁니다. 다른 곳에 쓰려 하면 막고 허브에 요청하라고 알립니다. Windows 경로는 대소문자와 역슬래시, `/c/` 꼴을 같은 경로로 봅니다. Bash 는 리다이렉트(`>`, `>>`), `tee`, `sed -i`, `cp`, `mv`, `rm`, `touch`, `mkdir`, `ln`, `dd of=`, `patch`, `find -delete`, 쓰는 git 명령(`git -C <경로>` 나 `cd` 뒤. `status`, `log`, `diff`, `fetch`, `credential` 같은 읽기는 지나감)만 최선으로 봅니다. 변수나 명령 치환이 든 대상(`$X/out`, `$(pwd)/x`)은 그 앞에 적힌 폴더로만 판정하고, 앞에 적힌 폴더가 없으면 지나갑니다. `cd $X` 뒤 상대 경로도 지나갑니다. `bash -c`, 스크립트, 다른 명령은 지나가니 실수를 막는 장치이지 보안 경계가 아닙니다. 설정 `lane_message_hub_only` 를 켜면 워커는 허브(`agents.json` 에서 `lane` 이 대소문자 상관없이 `HUB` 인 세션)에게만 `SendMessage` 합니다. `lk spawn --scope` 나 `--read-only` 로 띄운 세션은 그 범위도 지키게 합니다([쓰기 범위](#쓰기-범위))

</details>

lanekeeper 가 거는 훅은 3개까지입니다. 지금은 SessionStart 하나, PreToolUse 하나로 둘이고, 새 검사는 훅을 더하기 전에 이 둘에 넣습니다.

레인 쓰기 보호 훅은 판정을 마칠 때마다(막든 지나가든) 허브 폴더의 `.lanekeeper/lane_guard.json` 에 시각, 세션 id 앞 8자리, 도구 이름을 남깁니다. Claude Code 가 훅을 아예 건너뛰면 아무것도 막히지 않고 명령이 그대로 돌기 때문에, `lk doctor` 와 대시보드는 이 파일을 봅니다. 차례 중인 Claude 작업 세션(`claude agents --json` 에서 `status` 가 `busy`)이 있는데 기록이 없거나 30분보다 오래됐으면 경고합니다. 기준은 `LANEKEEPER_GUARD_STALE_MINUTES` 로 바꿉니다. 긴 명령 하나만 돌거나 훅이 보지 않는 도구(Read, Grep, MCP 도구)만 쓰는 세션은 그동안 훅을 부르지 않으니, 경고는 세션 기록의 PreToolUse 훅 오류와 플러그인 설정을 확인하라고 안내합니다.

### 쓰기 범위

`lk spawn --scope <경로>`(여러 번)와 `--read-only` 는 T 번호 기록의 그 세션 항목에 남습니다. 레인 쓰기 보호 훅은 훅 입력의 `session_id` 로 그 항목을 찾습니다. 항목의 `id` 는 `claude --bg` 가 찍는 짧은 id 로, `sessionId` 앞 8자리입니다. 워커가 쓸 수 없는 허브 쪽 기록(`<허브>/.lanekeeper/tasks/*.json`)만 읽습니다.

- `--scope`: 레인 규칙을 지난 쓰기 대상이 그 경로 중 하나이거나 그 아래여야 합니다. 상대 경로는 `--cwd` 기준입니다. `<저장소>/.claude/worktrees/<이름>/` 안의 대상은 `<저장소>` 아래 같은 경로로도 보니, 저장소 기준으로 준 범위가 세션이 worktree 로 옮겨 가도 맞습니다. git 쓰기는 저장소 전체가 대상이라, 그 명령이 도는 저장소(위로 `.git` 이 있는 폴더)가 범위를 품거나 범위 안이면 지나갑니다. 범위가 하위 폴더여도 커밋과 push 를 할 수 있습니다. `git clone`, `git init` 은 새 폴더에 쓰니 그 폴더를 범위와 견줍니다. 경로를 받는 git 쓰기는 그 경로를 범위와 견줍니다. `git checkout -- <경로>` 의 `--` 뒤 경로, `git rm`, `git restore` 의 경로 인자(`-C`, `cd` 기준), `git apply` 를 부른 폴더입니다(git 은 하위 폴더에서 부른 `apply` 의 그 밖 경로를 건너뜁니다). `--` 없는 `git checkout`, 변수로 시작하는 경로, `:/` 같은 pathspec magic, `--pathspec-from-file` 은 경로를 알 수 없어 예전처럼 저장소 단위로 봅니다. 저장소 기준 범위는 본 checkout 과 다른 worktree 의 같은 경로도 받습니다. worktree 하나로 묶으려면 그 worktree 경로를 줍니다.
- `--scope` 세션은 범위 밖이어도 자기 작업 자리에 씁니다. Claude 메모리(`~/.claude/projects/*/memory/`), 계획 파일(`~/.claude/plans/`), `claude --bg` 작업 임시 폴더(`~/.claude/jobs/<sessionId 앞 8자리>/tmp/`), Claude Code 가 세션마다 만드는 임시 폴더(`<CLAUDE_CODE_TMPDIR 또는 시스템 임시 폴더>/claude-<uid>/<프로젝트>/<sessionId>/`, scratchpad 가 있는 곳)입니다. `~/.claude` 는 `CLAUDE_CONFIG_DIR` 가 있으면 그 폴더입니다. `/tmp` 전체, 다른 세션의 임시 폴더, 그 밖의 `~/.claude` 는 범위 밖이면 막습니다. 다른 임시 폴더가 필요하면 그 경로도 `--scope` 로 줍니다.
- `--read-only`: 쓰기 대상을 모두 막습니다(`/tmp` 와 위 작업 자리도).
- `/dev/` 와 변수로 시작하는 대상은 레인 판정처럼 지나갑니다. 항목이 없거나, 항목에 이 둘이 없거나, `sessionId` 가 기록의 id 로 시작하지 않는 세션(바뀌는 일이 있다면)은 예전과 같습니다.
- Codex CLI는 기본적으로 `workspace-write`로 실행합니다. `--read-only`를 주면 Codex가 쓰기를 제한합니다. `--scope`는 지원하지 않습니다. 작업 폴더를 분리하려면 별도 worktree를 만들어 `--cwd`로 지정하세요.
- Paseo로 연 세션에는 Claude 훅이 적용되지 않습니다. 범위를 주면 경고와 기록만 남습니다.

## 세션 명령 (`lk`)

플러그인을 켜면 Bash 도구의 `PATH`에 `bin/lk`가 들어갑니다. `lk`는 `--hub`, `LANEKEEPER_HUB_DIR`, 현재 폴더와 상위 폴더 순으로 허브를 찾습니다.

| 명령 | 쓰는 때 |
|---|---|
| `lk spawn --name task-T20261215-03-fix --cwd "$PWD" --verify "python3 -m pytest -q"` | 일반 셸에서 Claude 작업 세션을 열고 검증 명령을 등록합니다. `lk hub` 안에서는 묶음, 스킬 또는 작업 요약도 지정합니다. |
| `lk spawn --resident NAME` | `agents.json`에 등록한 상주 세션을 엽니다. |
| `lk status NAME` | Codex의 진행 상태와 최근 답변을 확인합니다. `usage`는 최근 요청의 사용량, `total_usage`는 세션 누적 사용량입니다. |
| `lk send NAME - < followup.md` | 대기 중인 Codex에 파일로 작성한 요청을 보냅니다. 첫 요청은 `spawn`에 `--message - < assignment.md`로 전달합니다. |
| `lk verify T-20261215-03` | 작업 폴더에서 등록한 명령을 실행하고 종료 코드와 HEAD를 기록합니다. |
| `lk close NAME` | Git 상태를 확인하고 `.lanekeeper/closed.jsonl`에 결과를 남깁니다. 현재 커밋의 검증이 빠졌으면 경고합니다. |

`lk verify`는 결과 요약과 실패한 명령의 출력 일부, 원본 로그 경로를 표시합니다. 검증을 다시 돌리지 않고 전체 출력을 보려면 원본 로그를 여세요. `lk verify T-20261215-03 --verbose`로 실행하면 각 명령이 끝날 때마다 전체 출력이 나옵니다.

`lk doctor`로 설치와 인증 상태를 점검합니다. 레인 쓰기 보호 훅의 기록이 끊겼으면 stderr 로 경고합니다([훅](#훅)). 직접 실행한 Codex에서 `lk wait NAME --timeout 300`은 응답을 최대 300초 기다립니다. 시간이 지나도 작업은 계속됩니다. 프로세스가 사라졌는데 `running`으로 남으면 `lk recover NAME`으로 상태를 `error`로 바꾼 뒤 남은 변경을 확인하세요. `lk usage`는 닫은 세션의 토큰 사용량과 검증 여부를 보여 줍니다.

동시 작업 상한은 `LANEKEEPER_MAX_TASKS`로 정합니다. 기본값은 8입니다. Codex 직접 실행 시 같은 허브의 직접 실행 세션만 셉니다. Paseo가 필요한 경우에만 `--engine paseo-codex` 또는 `--engine antigravity`를 지정합니다. [Claude와 Paseo 명령 상세](docs/session-commands.ko.md)

## 스킬

| 스킬 | 부르는 법 | 쓰임 |
|---|---|---|
| setup | `/lanekeeper:setup [허브 폴더]` | 설치를 마무리합니다. 허브 폴더를 만들고 사용자 설정과 플러그인 설정값을 채웁니다. [빠른 시작](#빠른-시작) 참고 |
| update | `/lanekeeper:update [허브 폴더]` | 새 판을 받고 허브 폴더를 새 틀에 맞춥니다. 미리 보기가 기본이고 확인 뒤 백업하고 반영합니다. [업데이트](#업데이트) 참고 |

## 저장소 구조

```
.claude-plugin/   plugin.json, marketplace.json
dashboard/        server.py, index.html, app.css, js/, test_server.py, vendor/
docs/             README 그림(images/en, images/ko)과 그림 원본(diagrams/en, diagrams/ko)
examples/         hub.settings.json, supervisor.settings.json, user.settings.json
bin/              lk
hooks/            hooks.json, open_dashboard.py, lane_guard.py, hubpath.py
scripts/          lk.py, lk_codex.py, lk_skills.py, groups/, skill-profiles.json, setup_hub.py, update_hub.py, lane_deny.py
skills/           setup/, update/
templates/hub/    AGENTS.md, CLAUDE.md, COORDINATION.md, STATUS.md, agents.json, lanes.json, decisions.json, dev-occupancy.json
tests/            훅과 설치, 업데이트 스크립트 시험
```

## 시험 돌리기

```sh
python3 -m pip install pytest
python3 -m pytest -q                    # 훅, 설치와 업데이트 스크립트, 대시보드 서버(tests/, dashboard/)
claude plugin validate --strict .       # 매니페스트 검사
```

Windows 에서는 `python3` 자리에 `py -3` 을 씁니다. 훅 시험은 Windows 한국어 로캘과 같은 조건(표준 입출력 기본값 cp949)으로 돌아갑니다. GitHub Actions 가 push 마다 Linux 와 Windows 에서 같은 시험을 돌립니다([.github/workflows/test.yml](.github/workflows/test.yml)).

GitHub 카탈로그의 16개 그룹에 속한 요청 100건은 `tests/check_skill_catalog.py`로 점검합니다. [임시 HOME에서 점검하는 방법](docs/session-skills.md#카탈로그-점검)을 따르세요. 스크립트는 작업 세션을 열거나 외부 스킬 도구를 실행하지 않습니다.

## 라이선스와 출처

MIT 라이선스입니다([LICENSE](LICENSE)). 함께 넣은 것은 각자의 라이선스를 따릅니다.

- `dashboard/vendor/three.min.js`, `OrbitControls.js`: [three.js](https://github.com/mrdoob/three.js) r128(npm 0.128.0, 고치지 않음), MIT, `dashboard/vendor/three-LICENSE`
- `dashboard/vendor/xterm.js`, `xterm.css`: [xterm.js](https://github.com/xtermjs/xterm.js) 5.5.0, MIT, `dashboard/vendor/xterm-LICENSE`
- `dashboard/vendor/WantedSansVariable.woff2`: [Wanted Sans](https://github.com/wanteddev/wanted-sans) 1.0.3, SIL OFL 1.1, `dashboard/vendor/WantedSans-OFL.txt`

[Graph of Skills](scripts/vendor/graph_of_skills/README.md)의 코드를 묶음 내 스킬 순위 계산에 사용합니다. 라이선스는 MIT입니다.

구성도는 Archify로, 순서도는 diagram-design으로 그렸습니다. [구성도 원본](docs/diagrams/ko/architecture.json)과 [순서도 원본](docs/diagrams/ko/flow.html)을 함께 제공합니다.
