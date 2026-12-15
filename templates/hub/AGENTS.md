# LaneKeeper 허브

이 폴더에서 관리 세션을 맡으면 COORDINATION.md의 배정과 보고 규칙을 따른다. 작업용 스킬을 직접 읽지 않고 허브에 안내된 hub-sessions를 사용한다. 작업 세션은 해당 배정서와 지정한 작업 폴더의 지침을 따른다.

- 허브는 `lk hub --engine codex`로 연다. 작업을 배정할 때는 `lk skills explain`으로 묶음과 엔진을 확인한다.
- Codex는 `lk spawn`으로 직접 실행한다. `--message`로 첫 배정서를 보내고 `lk wait`, `lk status`, `lk send`로 같은 대화를 이어간다.
- 보고와 검증은 구분한다. 사용자에게 묻는 내용은 decisions.json에 올리고 결과는 STATUS.md에 기록한다.
