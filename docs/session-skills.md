# 세션마다 스킬 선택하기

`lk hub`로 시작한 Claude 허브는 배정과 확인에 필요한 관리 지침만 받는다. 작업자는 배정한 카테고리 안에서만 사용할 지침의 경로를 받는다. 사용자 폴더의 원본, 심볼릭 링크, 플러그인 설정은 바꾸지 않는다.

## 시작

허브 폴더에서 아래 명령을 실행한다. 처음 한 번만 설정을 만든다. 이미 있는 설정은 덮어쓰지 않는다.

```sh
lk skills init
lk skills route --management
lk skills route --category scene-video
lk skills route --skill officecli
lk hub
```

Skills Hub를 함께 쓰려면 첫 명령을 `lk skills init --catalog ~/projects/skills-hub`로 바꾼다. 신뢰하는 로컬 저장소의 routes.json, dependencies.json과 bundles/hub-*/SKILL.md를 사용한다. 공용 묶음의 경로와 후보 목록을 가져오고 프로젝트 전용 NIPA 묶음은 제외한다. 설정은 `~/.lanekeeper/skill-profiles.json`에 저장한다. 저장소 위치나 후보가 바뀌면 설정을 백업하고 다시 생성한다.

관리 스킬 이름은 management에 지정한다. 기본값은 허브의 `.claude/skills/hub-sessions/SKILL.md`다. 없으면 안내할 관리 지침이 없는 상태로 시작한다. 작업 스킬은 표준 Claude, Agents, Codex 사용자 폴더와 Claude 사용자 플러그인에서 찾는다. Addy 플러그인과 humanizer는 제외한다.

## 배정

```sh
lk spawn --name task-T20261215-01-scene --cwd /path/to/project --category scene-video
lk spawn --name task-T20261215-02-report --cwd /path/to/project --skill officecli
lk skills route --task "장면별 발표자료와 PPSX 제작"
```

- `--category`는 묶음 하나를 선택한다. `--skill`은 개별 스킬을 선택하고 여러 번 쓸 수 있다. 두 방식을 섞지 않는다. 특정 카테고리가 이미 정해졌으면 모델 호출을 생략한다.
- `--task`로 짧은 요약을 주면 로컬 임베딩과 키워드로 카테고리를 고른다. 신뢰도가 낮거나 서버가 응답하지 않으면 배정을 멈춘다. `--category`로 직접 지정할 수 있다. 요약은 명령행에 보이므로 민감한 내용을 넣지 않는다.
- 배정문은 기존처럼 별도로 보낸다. `--task`는 검색에만 쓴다. 기존 검증과 쓰기 범위는 그대로 적용된다. 격리 모드의 모델은 `--model`로 지정한다. `--` 뒤 인자는 받지 않는다.
- 작업 세션에 전달할 경로는 선행 관계를 포함해 최대 6개다. 명시한 개별 스킬이나 필수 선행 스킬이 없으면 거부한다. 설치되지 않은 카테고리 후보는 경고하고 제외한다. T 기록에는 선택한 이름과 경로가 남고 검색 문장은 남기지 않는다.
- `lk hub`에서 실행한 상주 세션은 관리 지침을 받는다. 이 모드에서 일반 작업은 카테고리, 개별 스킬 또는 작업 요약이 필요하다. 기존 허브에서 선택 인자 없이 시작한 세션은 원래 방식대로 실행한다.

## 모델과 범위

임베딩은 기본적으로 127.0.0.1의 8765 포트에 있는 bge-m3-ko의 1,024차원 응답을 사용한다. 서버 설정은 embedding에서 바꿀 수 있다. 요청마다 요약과 카테고리 설명을 묶어 /v1/embeddings로 보낸다. 스킬 본문은 보내지 않는다. 프록시와 리다이렉트를 사용하지 않는다.

NumPy가 있으면 [Graph of Skills](https://github.com/davidliuk/graph-of-skills)의 전이 행렬과 Personalized PageRank를 사용해 카테고리 내부의 묶음과 선행 관계를 반영한다. 없으면 선언 순서로 처리하고 동일한 선행 조건을 확인한다. 결과의 ranking 필드는 각각 gos, declared다. 전체 GoS 서버나 자동 그래프 추출기는 설치할 필요가 없다.

Claude의 기본 스킬과 명령을 해당 세션에서 끄고 추가 시스템 지침으로 허용 목록의 경로를 전달한다. 에이전트가 파일을 필요할 때 읽는 방식이다. 슬래시 명령으로 개별 스킬을 등록하지 않는다. 파일 접근 권한, MCP 도구, CLAUDE.md와 훅은 별도다. 기존 세션의 컨텍스트는 유지된다. Paseo를 통한 Codex와 Antigravity는 같은 격리 옵션을 확인할 수 없어 이 모드로 시작하지 않는다. 평소의 Paseo 배정 명령은 유지된다.
