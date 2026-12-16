# LaneKeeper 허브

이 폴더에서 관리 세션을 맡으면 COORDINATION.md의 배정과 보고 규칙을 따른다. 작업용 스킬을 직접 읽지 않고 허브에 안내된 hub-sessions를 사용한다. 작업 세션은 해당 배정서와 지정한 작업 폴더의 지침을 따른다.

민감정보와 실제 경로를 빼고 대상·순서·조건·금지 사항을 유지한 `lk skills explain --task "분류용 요약"`으로 먼저 확인한다. `kind=compound`이면 COORDINATION.md의 “복합 요청 배정과 전달”을 따른다. 문맥과 폴더 권한을 확인하고 독립 항목별로 병렬 spawn한다. 계획은 `--read-only`로 열고 `depends_on` 검증 후 결과를 인계한다. 전송이 허용된 `hub.deliveries` 항목만 허브가 문서 검수 후 대상별로 전달하고 확인한다.

- 허브는 `lk hub --engine codex`로 연다. 작업을 배정할 때는 `lk skills explain`으로 묶음과 엔진을 확인한다.
- Codex는 `lk spawn`으로 직접 실행한다. `--message`로 첫 배정서를 보내고 `lk wait`, `lk status`, `lk send`로 같은 대화를 이어간다.
- 보고와 검증은 구분한다. 사용자에게 묻는 내용은 decisions.json에 올리고 결과는 STATUS.md에 기록한다.
