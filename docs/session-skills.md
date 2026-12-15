# 세션별 스킬과 모델 설정

`lk hub --engine codex` 또는 `lk hub`로 허브를 연다. 관리 세션은 기본적으로 허브의 `.claude/skills/hub-sessions/SKILL.md`만 안내받는다. Claude와 Codex 모두 각 세션의 스킬 자동 목록을 생략하고 허용된 경로를 안내받는다. 다른 세션의 설정과 설치된 파일은 그대로 유지된다.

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
- scene-video가 후보나 선행 스킬에 포함된 묶음과 document는 Codex 전용이다. 다른 엔진을 지정하면 시작 전에 거부한다. 개별 scene-video와 officecli도 Codex로 연다. HyperFrames는 독립된 묶음이다.
- 다른 그룹은 기본 Claude Sonnet과 high를 사용한다. 허용된 엔진을 바꾸면 기존 엔진의 모델 이름은 전달하지 않는다. `allowed_engines`를 생략하면 Claude와 Codex 중에서 고를 수 있다.
- 작업 스킬은 Claude, Agents, Codex 사용자 폴더와 Claude 사용자 플러그인에서 찾는다. Addy 플러그인과 humanizer는 제외한다. 스킬 경로 안내는 파일 접근 제어와 별개이며 MCP, 프로젝트 규칙, 훅은 기존 설정을 따른다.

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

`--task`는 카테고리 설명과 요약을 127.0.0.1 포트 8765의 bge-m3-ko 모델에 보내며 1,024차원 응답을 사용한다. 본문은 보내지 않는다. 명령행에 보이는 요약에 민감한 내용을 넣지 않는다. 신뢰도가 낮거나 서버가 응답하지 않으면 명시적으로 카테고리를 지정한다.

NumPy가 있으면 [Graph of Skills](https://github.com/davidliuk/graph-of-skills)의 전이 행렬과 Personalized PageRank로 그룹 내부의 묶음과 선행 관계를 반영한다. 없으면 선언 순서로 처리한다. 결과의 ranking 필드는 각각 gos, declared다. 필수 의존성을 포함해 최대 6개 경로를 전달한다. 미설치 후보를 경고하고, 명시한 개별 스킬이나 필수 선행 스킬이 없으면 거부한다.
