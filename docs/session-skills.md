# 세션별 스킬과 모델 설정

`lk hub --engine codex` 또는 `lk hub`로 허브를 연다. 관리 세션은 허브의 `.claude/skills/hub-sessions/SKILL.md`를 우선 사용하며 없으면 내장 관리 스킬을 사용한다. Claude와 Codex 모두 각 세션의 스킬 자동 목록을 생략하고 허용된 경로를 안내받는다. 다른 세션의 설정과 설치된 파일은 그대로 유지된다.

## 그룹 설정

기본 그룹은 저장소의 [scripts/groups](../scripts/groups)에 있다. 기본 7개 카테고리는 별도 설치 없이 사용할 수 있다. Skills Hub에서 공용 묶음 전체와 선행 관계를 가져오려면 아래 명령을 허브 폴더에서 한 번 실행한다.

```sh
lk skills init --catalog ~/projects/skills-hub
lk skills route --management --engine codex
lk skills route --category scene-video
lk skills route --category document
lk skills route --task "장면별 발표자료와 PPSX 제작"
```

이미 있는 설정은 덮어쓰지 않는다. 사용자 기본값은 `~/.lanekeeper/groups/<그룹명>.json`에 둔다. 이 파일이 없으면 저장소의 같은 이름을 참조한다. 공통 설정과 스킬 목록은 `~/.lanekeeper/skill-profiles.json`에 있다. 프로젝트 전용 NIPA 묶음은 공용 카탈로그에서 제외한다.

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
- 다른 그룹은 기본 Claude Sonnet과 high를 사용한다. 허용된 엔진을 바꾸면 기존 엔진의 모델 이름은 전달하지 않는다. `allowed_engines`를 생략하면 Claude와 Codex 중에서 고를 수 있다.
- 작업 스킬은 Claude, Agents, Codex 사용자 폴더와 Claude 사용자 플러그인에서 찾는다. Addy 플러그인과 humanizer는 제외한다. 스킬 경로 안내는 파일 접근 제어와 별개이며 MCP, 프로젝트 규칙, 훅은 기존 설정을 따른다.

## 요청별 선택

한국어 문서 본문은 기본 Codex로 작성한다. `--engine antigravity`를 선택하면 lk가 기존 Paseo 연동으로 첫 요청과 스킬 경로를 보낸다. 이 경로는 전체 접근 권한으로 실행되며 스킬 목록은 지침으로만 전달한다. `--scope`, `--read-only`, `--effort`는 지원하지 않는다. Office 파일은 Codex를 쓴다.

```sh
lk skills explain --category document --engine antigravity --task "문장 교정"
lk skills explain --category document --task "구성도가 있는 PPTX"
lk skills explain --category scene-video --task "입수음 교체"
lk skills explain --category scene-video --task "발표용 PPSX도 제작"
lk skills sync --catalog /path/to/skills-hub
```

그룹 JSON의 `required`는 항상 필요하다. `conditional`은 요청에 지정한 단어가 있으면 필수로 추가한다. 묶음을 직접 지정하면 `--task` 또는 요약이 없을 때 첫 배정문으로 이 조건을 확인한다. `matched`는 조건에 맞은 스킬, `missing`은 누락된 후보를 보여 준다. 필수 스킬과 선행 스킬이 없으면 시작하지 않는다. 카탈로그를 동기화하면 가져온 묶음의 구성은 다시 읽고 개별 그룹 JSON은 유지한다.

## 복합 요청

`--task`에는 민감정보와 실제 폴더 경로를 제외하고 대상, 순서, 산출물 조건과 전송 금지 여부를 보존한 분류용 요약을 넣는다. 전송 요청과 목적지는 허브에서만 다룬다. “업로드하지 마”, “공유하지 말고”처럼 전송을 금지하면 문서 배정은 유지하고 `hub.deliveries`는 비운다.

```sh
lk skills explain --task "어제 말한 WF1 워크플로 오류 수정하고 WF2 적재 파이프라인 고도화 계획 세워줘 완료되면 gdrive에 지정된 폴더에 각각 문서 작성해서 올려줘"
```

`route`와 `explain`은 배정안을 JSON으로 출력한다. 세션을 열거나 파일을 올리지 않는다. 위 요청의 `kind`는 `compound`다. 허브는 먼저 어제 대화의 대상과 저장소, 폴더와 권한을 확인한다.

| tasks.id | category | 범위 | depends_on |
|---|---|---|---|
| task-1 | development | 오류 수정 | 없음 |
| task-2 | development | 적재 코드 조사와 개선 계획만 | 없음 |
| task-3 | document | 수정 결과 문서 | task-1 |
| task-4 | document | 개선 계획 문서 | task-2 |

허브는 각 항목의 엔진과 스킬을 확인하고 독립 작업부터 별도 세션으로 연다. 예를 들어 계획은 `lk spawn --name task-T20261215-02-plan --cwd "$REPO" --category development --task "적재 파이프라인 고도화 계획" --read-only`로 연다. 모든 선행 결과를 검증하고 문서별로 인계한다. 문서 검수 후 허브가 `hub.deliveries`에 따라 각각 업로드하고 링크를 확인한다.

한국어 개발 작업의 연결 표현과 후속 문서 요청을 규칙으로 구분한다. “각각” 등의 표시가 없으면 통합 문서 한 건으로 본다. 자동 분해된 요약은 단일 `spawn --task`에 사용할 수 없다. 명시적 `--category`는 기존처럼 단일 그룹을 지정하므로 개별 작업에만 사용한다. 분해되지 않은 요청은 기존 분류기를 사용한다.

## 직접 실행하는 Codex 작업

```sh
lk spawn --name task-T20261215-01-scene --cwd /path/to/project --category scene-video --message "기존 S11의 변경 범위를 검토해 줘"
lk status task-T20261215-01-scene
lk send task-T20261215-01-scene "검토 결과에 따라 S11만 수정해 줘"
lk close task-T20261215-01-scene
```

- `--engine codex`와 Codex 전용 그룹은 Codex CLI를 직접 실행한다. Paseo와 Claude 실행 파일이 없어도 된다. 사용자 계정에 Codex CLI와 인증이 필요하다. 0.167.1에서 확인했다.
- 실제 배정문은 `--message`로 보낸다. 생략하면 한 번의 대기 요청을 실행한다. 긴 배정문은 `--message - < assignment.md`로 전달한다. `--task`는 분류용 요약이다. `--category`는 묶음, `--skill`은 개별 스킬이다.
- `lk status`에서 상태, 최근 답변, 사용량과 스레드 ID를 확인한다. idle이면 같은 스레드에 `lk send 이름 - < followup.md`로 이어서 요청한다. 실행 중에는 중복 전송과 종료를 거부한다. 오류는 status 및 해당 세션의 stderr.log로 확인한다.
- Codex는 기본 workspace-write, `--read-only`는 읽기 전용이다. Claude 전용 `--scope`는 거부한다. 필요하면 별도 worktree에서 실행한다. Git 상태 검사와 검증 기록은 `lk close`에서 확인한다. 종료는 로컬 세션을 닫고 Codex 이력을 보존한다.
- 상태와 최근 답변은 사용자 홈의 `.lanekeeper/codex/` 아래 허브별로 분리한다. 직접 실행 경로의 동시 작업 상한과 중복 이름 검사는 해당 허브의 직접 실행 세션을 대상으로 한다. 기존 Paseo 방식은 `--engine paseo-codex`로만 명시할 수 있고 스킬 그룹과 함께 사용할 수 없다.

## 자동 선택

묶음을 지정하지 않고 복합 작업으로도 분해되지 않으면 `--task`는 카테고리 설명과 요약을 127.0.0.1 포트 8765의 bge-m3-ko 모델에 보내며 1,024차원 응답을 사용한다. 본문은 보내지 않는다. 명령행에 보이는 요약에 민감한 내용을 넣지 않는다. 신뢰도가 낮거나 서버가 응답하지 않으면 명시적으로 카테고리를 지정한다.

`--cwd`에 storyboard.md와 tools/scene.py 또는 scene.py가 함께 있으면 장면 번호나 효과음 요청에 scene-video를 우선한다.

NumPy가 있으면 [Graph of Skills](https://github.com/davidliuk/graph-of-skills)의 전이 행렬과 Personalized PageRank로 요청에 맞은 스킬에 가중치를 주고 선행 관계를 반영한다. 없으면 선언 순서로 처리한다. 결과의 ranking 필드는 각각 gos, declared다. 필수 의존성을 포함해 최대 6개 경로를 전달한다. 미설치 후보를 경고하고, 명시한 개별 스킬이나 필수 선행 스킬이 없으면 거부한다.


## 세션 확인과 종료

- `lk doctor`는 CLI 설치 경로, Codex 로그인, 임베딩 응답과 스킬 누락을 JSON으로 출력한다. `lk list`는 사용 가능한 엔진의 세션을 모아 보여 준다.
- `lk wait NAME --timeout 300`은 Codex 응답을 기다린다. 종료 코드는 idle 0, 실패 1, 시간 초과 124다. 시간 초과로 작업이 중지되지는 않는다.
- `lk recover NAME`은 실행 프로세스가 사라진 세션을 error로 바꾼다. 다시 보낼 때는 `lk send`, 닫을 때는 `lk close`를 사용한다.
- `lk verify NAME`은 그 세션의 명령과 작업 폴더를 사용한다. 이름이 같으면 `lk verify T-20261215-01 --session ID`로 구분한다. 작업 번호만 지정하면 쓰기 가능한 마지막 세션을 우선한다.
- `lk usage`는 종료 기록의 세션별 스킬, 토큰 사용량, 검증 여부를 보여 준다. 수집하지 못한 값은 null이다.
