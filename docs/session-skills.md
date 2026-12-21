# 세션별 스킬과 모델 설정

`lk hub --engine codex` 또는 `lk hub`로 허브를 연다. 관리 세션은 허브의 `.claude/skills/hub-sessions/SKILL.md`를 우선 사용하며 없으면 내장 관리 스킬을 사용한다. Claude와 Codex 모두 각 세션의 스킬 자동 목록을 생략하고 허용된 경로를 안내받는다. 다른 세션의 설정과 설치된 파일은 그대로 유지된다.

## 카탈로그 설치와 갱신

LaneKeeper의 [기본 설정](../scripts/skill-profiles.json)에는 그룹 7개가 있다. 카탈로그 없이 사용자 설정만 만들려면 `lk skills init`을 실행한다. 그룹에 필요한 스킬 파일까지 설치하는 명령은 아니다.

선택 사항인 [chan-skills](https://github.com/holiday0726/chan-skills) 카탈로그에는 기본 그룹을 포함해 총 16개 그룹이 있다. Git을 설치하고 신뢰하는 공개 GitHub 저장소의 HTTPS 주소만 사용한다. 주소에 인증 정보를 넣지 않는다.

| 현재 설정 | 실행할 명령 |
|---|---|
| `~/.lanekeeper/skill-profiles.json`이 이미 있음 | `lk skills sync --catalog https://github.com/holiday0726/chan-skills.git` |
| 새 환경에서 처음 설정함 | `lk skills init --catalog https://github.com/holiday0726/chan-skills.git` |
| 등록한 카탈로그를 갱신함 | `lk skills sync` |

로컬 카탈로그를 쓰려면 `--catalog`에 저장소 폴더 경로를 넣는다. 카탈로그에 `external.json`이 있으면 LaneKeeper가 거기에 지정한 외부 스킬 자료를 Git으로 가져온다. 같은 이름의 스킬을 이미 설치했다면 그 파일을 우선한다. 필요한 플러그인과 실행 도구는 별도로 설치한다.

허브를 지정한 터미널에서 다음 명령으로 `skills`에 나온 `chan-humanizer` 경로를 확인한다. `LANEKEEPER_HUB_DIR`를 설정하지 않았고 현재 폴더나 상위 폴더에 허브 설정이 없다면 `--hub`로 허브 폴더를 지정한다.

```sh
lk skills explain --category document --task "문장 교정"
```

## 카탈로그 점검

저장소 루트에서 Bash로 아래 명령을 실행한다. 괄호 안에서만 임시 `HOME`을 써서 GitHub 카탈로그를 설치하고 점검한다.

```sh
(
  set -e
  unset LANEKEEPER_HUB_DIR
  HOME=$(mktemp -d)
  export HOME
  mkdir "$HOME/hub"
  bin/lk skills init --catalog https://github.com/holiday0726/chan-skills.git
  python3 tests/check_skill_catalog.py --hub "$HOME/hub" --output "$HOME/report.json"
)
```

16개 그룹의 요청 100건 모두 예상 그룹을 `--category`로, 요청을 `--task`로 준다. 스크립트는 그룹과 엔진, 선택하거나 제외할 스킬을 예상값과 비교하고 실제 `SKILL.md` 경로와 묶음 원문이 프롬프트에 들어갔는지 확인한다. 작업 세션을 열거나 외부 스킬 도구를 실행하지 않는다. 출력한 경로의 JSON 파일에서 `failed_ids`와 요청별 `errors`를 확인한다.

## 그룹 설정

기본 그룹은 `agent-team`, `development`, `document`, `hyperframes`, `scene-video`, `visualization`, `web-design`이다. `--category`로 그룹을 지정해 배정을 미리 확인한다. `--task`만 주면 그룹을 고르지 않고 그룹 목록과 함께 거부한다.

```sh
lk skills route --management --engine codex
lk skills route --category scene-video
lk skills route --category document
lk skills route --category web-design --skill chan-humanizer
```

LaneKeeper는 [저장소 기본값](../scripts/groups)에 카탈로그 설정을 반영한 뒤 `~/.lanekeeper/groups/<그룹명>.json`의 사용자 설정을 적용한다. 같은 키가 있으면 사용자 설정을 우선한다. 예를 들어 `scene-video.json`에서 모델과 지시문을 다음과 같이 정할 수 있다.

```json
{
  "engine": "codex",
  "model": "gpt-6.3-astra",
  "effort": "high",
  "allowed_engines": ["codex"],
  "instructions": "장면 순서와 길이를 유지한다. HyperFrames는 사용하지 않는다."
}
```

- 각 세션은 시작 시점의 모델, 추론 강도, 지시문과 경로를 유지한다. 명시적으로 지정한 `--model`, `--effort`를 우선한다.
- scene-video가 후보나 선행 스킬에 포함된 묶음은 Codex 전용이다. 다른 엔진을 지정하면 시작 전에 거부한다. 개별 scene-video와 officecli도 Codex로 연다. HyperFrames는 독립된 묶음이다.
- 기본 그룹 중 `document`와 `scene-video`는 Codex를 쓰고 나머지는 Claude Sonnet을 쓴다. 기본 추론 강도는 `high`다. `allowed_engines`로 엔진을 제한할 수 있다. 엔진을 바꾸면 기존 엔진의 모델 이름은 전달하지 않는다.
- 작업 스킬은 Claude, Agents, Codex 사용자 폴더와 Claude 사용자 플러그인에서 찾는다. Addy 플러그인과 humanizer는 제외한다. 스킬 경로 안내는 파일 접근 제어와 별개이며 MCP, 프로젝트 규칙, 훅은 기존 설정을 따른다.

## 요청별 선택

한국어 문서 본문은 기본 Codex로 작성한다. `--engine antigravity`를 선택하면 lk가 기존 Paseo 연동으로 첫 요청과 스킬 경로를 보낸다. 이 경로는 전체 접근 권한으로 실행되며 스킬 목록은 지침으로만 전달한다. `--scope`, `--read-only`, `--effort`는 지원하지 않는다. Office 파일은 Codex를 쓴다.

```sh
lk skills explain --category document --engine antigravity --task "문장 교정"
lk skills explain --category document --task "구성도가 있는 PPTX"
lk skills explain --category scene-video --task "입수음 교체"
lk skills explain --category scene-video --task "발표용 PPSX도 제작"
```

그룹 JSON의 `required`에 넣은 스킬은 항상 필요하다. `conditional`에 넣은 스킬은 요청이 조건에 맞을 때만 필수다. `--task`로 조건을 확인하고 요약이 없으면 첫 배정문을 쓴다. 필수 스킬이나 그 선행 스킬이 하나라도 없으면 배정을 거부한다.

`--category`와 `--skill`을 함께 주면 그룹이 고른 스킬에 지정한 스킬을 필수로 더한다. 지정한 스킬은 그룹의 후보 선택에 영향을 주지 않는다. 지정한 스킬이나 그 선행 스킬이 없으면 배정을 거부한다. 엔진, 모델, effort와 지시문은 그룹 설정을 따르고 `--model`, `--effort`를 주면 그 값이 우선한다. `--category` 없이 `--skill`만 주면 지정한 스킬만 쓴다.

### 선택 스킬과 누락 확인

스킬 이름을 직접 쓰지 않아도 요청에 맞는 선택 스킬을 추가하려면 `optional_triggers`에 스킬 이름과 키워드 목록을 넣는다. 예를 들어 `glossary`라는 스킬을 설치했다면 `~/.lanekeeper/groups/document.json`에 다음 항목을 추가한다.

```json
{
  "optional_triggers": {
    "glossary": ["용어 풀이", "용어집"]
  }
}
```

```sh
lk skills explain --category document --task "용어집 작성"
```

요청에 “용어집”이 들어 있어 `matched`에 `glossary`가 나온다. 실제 배정 경로는 `skills`에서 확인한다. `glossary`나 그 선행 스킬을 지우고 같은 명령을 실행하면 `missing`에 `glossary`가, `missing_reasons`에 누락 사유가 나온다. 새 세션은 나머지 스킬로 진행한다. `optional_triggers`에 필수 스킬을 넣어도 필수 조건은 그대로다.

### 카탈로그를 바꾼 뒤

`lk skills sync`는 그룹별 사용자 JSON을 유지하면서 카탈로그에서 사라진 키워드와 의존성을 정리한다. 새 배정에는 갱신한 설정을 쓴다. 기존 세션은 처음 배정한 경로를 유지하므로 GitHub 카탈로그를 갱신해도 이전에 내려받은 사본을 계속 참조한다.

| 변경 사항 | 직접 실행한 Codex 세션에서 할 일 |
|---|---|
| 같은 경로에서 스킬 파일의 내용만 바뀜 | `lk send`로 이어갈 수 있다. LaneKeeper가 반복 지침을 생략하지 않고 묶음 원문을 경로에서 다시 읽도록 안내한다. |
| 스킬을 추가하거나 다른 스킬로 교체함 | `lk skills explain`의 `skills`에서 새 경로를 확인하고 `lk spawn`으로 새 세션에 배정한다. |
| 배정한 `SKILL.md`를 삭제하거나 옮김 | 선택 스킬이라도 원래 경로에 파일이 없으면 `lk send`가 모델을 호출하기 전에 재개를 거부한다. 허브에 누락을 알리고 필수 스킬과 선행 스킬을 복구한다. 선택 스킬을 빼도 되는지 확인한 뒤 배정을 다시 미리 보고 새 세션을 연다. |

## 실행 모드와 묶음 원문

`--task`에 민감정보와 실제 경로를 뺀 짧은 요약을 쓰면 lk가 `execution_mode`를 정한다. CLI에서 모드를 직접 지정하는 옵션은 없다.

```sh
lk skills explain --category development --task "제공한 코드만 보고 오류 원인을 설명해 줘"
lk skills explain --category document --task "문장 교정"
```

| execution_mode | 적용 대상 |
|---|---|
| `direct` | 제공한 코드만으로 오류를 진단하는 등 주어진 정보로 답할 수 있는 개발 질문 |
| `focused` | 문장 교정이나 파일 하나에서 항목별 건수 집계처럼 범위가 좁은 작업 |
| `standard` | 다른 모드에 해당하지 않는 기본 작업 |

lk는 선택한 `hub-*` 묶음의 원문을 경로와 SHA256 해시와 함께 작업 프롬프트에 넣는다. 원문은 묶음당 4096바이트, 전체 8192바이트까지 포함한다. 한도를 넘는 묶음은 작업 세션이 기존처럼 경로에서 읽는다. `explain`의 `inline_bundles`에는 메타데이터만 표시하며 원문은 출력하지 않는다. 실행 모드와 원문 포함 여부에 관계없이 `chan-humanizer` 등 필수 스킬과 기존 권한은 그대로 유지한다.

## 여러 작업이 섞인 요청

lk는 요청을 나누지 않는다. 허브가 대상, 순서, 조건과 금지 사항을 확인해 작업별로 나누고 각 작업의 그룹을 정해 따로 연다. 독립 작업은 격리된 작업 공간에서 병렬로 열고, 계획과 조사는 `--read-only`로 연다. 예를 들어 계획은 `lk spawn --name task-T20261215-02-plan --cwd "$REPO" --category development --task "적재 파이프라인 고도화 계획" --read-only --message "적재 코드를 조사하고 수정 없이 개선 계획만 작성해 줘"`로 연다. 선행 결과를 검증한 뒤 후속 세션에 인계한다. 전송 요청과 목적지는 허브에서만 다루고, 전송을 금지하지 않았다면 허브가 문서를 검수한 뒤 직접 전달하고 링크를 확인한다.

## 직접 실행하는 Codex 작업

```sh
lk spawn --name task-T20261215-01-scene --cwd /path/to/project --category scene-video --message "기존 S11의 변경 범위를 검토해 줘"
lk wait task-T20261215-01-scene --timeout 300
# idle 상태와 reply를 확인한 뒤 다음 요청을 보낸다.
lk send task-T20261215-01-scene "검토 결과에 따라 S11만 수정해 줘"
lk wait task-T20261215-01-scene --timeout 300
# 다시 idle이 되면 결과와 Git 상태를 확인하고 닫는다.
lk close task-T20261215-01-scene
```

- `--engine codex`와 Codex 전용 그룹은 Codex CLI를 직접 실행한다. Paseo와 Claude 실행 파일이 없어도 된다. 사용자 계정에 Codex CLI와 인증이 필요하다. 0.167.1에서 확인했다.
- 실제 배정문은 `--message`로 보낸다. 생략하면 한 번의 대기 요청을 실행한다. 긴 배정문은 `--message - < assignment.md`로 전달한다. `--category`는 묶음, `--skill`은 개별 스킬이다. `--task`는 둘 중 하나와 함께 주는 요약으로 조건부 스킬과 실행 모드를 정할 때만 쓴다.
- `lk list`에서 세션 이름이나 ID를 찾고 `lk status NAME`으로 그 세션의 상태와 스레드 ID를 확인한다. `idle`이면 `reply`에서 최근 보고를 읽는다. 다음 요청을 보내면 `reply`가 비워지고 닫은 세션은 `lk status`로 조회할 수 없으므로 필요한 보고는 미리 저장한다.
- `usage`는 최근 요청의 사용량, `total_usage`는 세션 누적 사용량이다. Codex CLI가 보고한 수치가 누적값인지 로컬 기록으로 확인할 수 없으면 요청별 값으로 보고 더한다.
- 같은 작업을 같은 권한으로 이어갈 때는 `idle` 상태에서 `lk send 이름 - < followup.md`로 이어서 요청한다. 권한이나 검증 범위가 달라지면 [세션을 나누는 기준과 WF1 재개 예시](session-strategy.ko.md)를 참고해 새 세션을 연다. 실행 중에는 중복 전송과 종료를 거부한다. 오류는 `lk status`와 해당 세션의 `stderr.log`에서 확인한다.
- Codex는 기본 workspace-write, `--read-only`는 읽기 전용이다. Claude 전용 `--scope`는 거부한다. 필요하면 별도 worktree에서 실행한다. Git 상태 검사와 검증 기록은 `lk close`에서 확인한다. 종료는 로컬 세션을 닫고 Codex 이력을 보존한다.
- 상태와 최근 답변은 사용자 홈의 `.lanekeeper/codex/` 아래 허브별로 분리한다. 직접 실행 경로의 동시 작업 상한과 중복 이름 검사는 해당 허브의 직접 실행 세션을 대상으로 한다. 기존 Paseo 방식은 `--engine paseo-codex`로만 명시할 수 있고 스킬 그룹과 함께 사용할 수 없다.

lk는 공통 지침을 프롬프트 앞에 같은 순서로 배치한다. 이 순서가 캐시 적중을 보장하지는 않는다. `lk send`는 Codex의 로컬 기록에서 같은 스레드의 직전 입력과 완료 여부를 확인한 뒤에만 반복 지침을 줄인다. 기록이 없거나 대화가 압축됐거나 지침, 스킬 파일, 실행 설정이 달라지면 지침을 모두 다시 보내고 지정한 경로에서 묶음 원문을 다시 읽도록 안내한다.

## 스킬 순서와 한도

NumPy가 있으면 [Graph of Skills](https://github.com/davidliuk/graph-of-skills)의 전이 행렬과 Personalized PageRank로 요청에 맞은 스킬에 가중치를 주고 선행 관계를 반영한다. 없으면 선언 순서로 처리한다. 결과의 ranking 필드는 각각 gos, declared다. 필수 의존성을 포함해 최대 6개 경로를 전달한다. `--skill`로 직접 지정한 스킬과 그 선행 스킬도 필수다. 그룹과 함께 지정한 스킬은 한도를 넘을 때 필수 스킬과 함께 먼저 남고, 그래도 6개를 넘으면 배정을 거부한다.

## 세션 확인과 종료

- `lk doctor`는 CLI 설치 경로, Codex 로그인과 스킬 누락을 JSON으로 출력한다. `lk list`는 사용 가능한 엔진의 세션을 모아 보여 준다.
- `lk wait NAME --timeout 300`은 Codex 응답을 기다린다. 종료 코드는 idle 0, 실패 1, 시간 초과 124다. 시간 초과로 작업이 중지되지는 않는다.
- `lk recover NAME`은 실행 프로세스가 사라진 세션을 error로 바꾼다. 다시 보낼 때는 `lk send`, 닫을 때는 `lk close`를 사용한다.
- `lk verify NAME`은 그 세션의 명령과 작업 폴더를 사용한다. 이름이 같으면 `lk verify T-20261215-01 --session ID`로 구분한다. 작업 번호만 지정하면 쓰기 가능한 마지막 세션을 우선한다.
- 기본 출력에는 결과 요약과 처음 실패한 명령 최대 3개의 로그 일부가 나온다. 실행마다 `<git-dir>/lanekeeper/` 아래 새 폴더에 명령별 표준 출력과 표준 오류를 한 파일로 저장한다. 전체 출력은 요약에 나온 원본 경로에서 확인한다. `lk verify NAME --verbose`는 검증을 다시 실행하고 각 명령이 끝나면 전체 출력을 보여 준다.
- `lk usage`는 종료 기록의 세션별 스킬, 토큰 사용량, 검증 여부를 보여 준다. 수집하지 못한 값은 null이다.
