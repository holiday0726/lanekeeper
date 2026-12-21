"""lane_guard 실행 기록과 그 경고 시험: python3 -m pytest tests/test_guard_mark.py

훅이 돌 때마다 <허브>/.lanekeeper/lane_guard.json 에 마지막 실행 시각을 남기고, lk doctor 와 대시보드는 일하는 Claude
작업 세션이 있는데 그 기록이 없거나 오래됐으면 경고한다. 훅이 아예 돌지 않는 고장(T-20261221-03)은 차단도 오류도 남기지
않아 이 기록으로만 알 수 있다.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from types import SimpleNamespace

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
HOOKS = os.path.join(ROOT, 'hooks')
sys.path.insert(0, HOOKS)
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import hubpath  # noqa: E402
import lk  # noqa: E402

NOW = 1797817455.0
BUSY = {'name': 'task-T20261221-03-lane-guard-ro', 'status': 'busy', 'state': 'working', 'kind': 'background'}
IDLE = dict(BUSY, name='task-T20261221-02-lk-remove-classify', status='idle', state='blocked')


def hook(hub, inp, project, hub_dir=None):
    env = dict(os.environ, CLAUDE_PLUGIN_OPTION_HUB_DIR=str(hub) if hub_dir is None else hub_dir,
               CLAUDE_PROJECT_DIR=str(project))
    env.pop('CLAUDE_PLUGIN_OPTION_LANE_MESSAGE_HUB_ONLY', None)
    r = subprocess.run([sys.executable, os.path.join(HOOKS, 'lane_guard.py')], input=json.dumps(inp).encode('utf-8'),
                       env=env, capture_output=True)
    return r.returncode, r.stderr.decode('utf-8')


def mark_of(hub):
    with open(os.path.join(str(hub), '.lanekeeper', 'lane_guard.json'), encoding='utf-8') as f:
        return json.load(f)


def iso(ts):
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec='seconds')


def write_mark(hub, at):
    at = iso(at) if isinstance(at, float) else at
    os.makedirs(os.path.join(str(hub), '.lanekeeper'), exist_ok=True)
    with open(os.path.join(str(hub), '.lanekeeper', 'lane_guard.json'), 'w', encoding='utf-8') as f:
        json.dump({'at': at}, f)


@pytest.fixture
def place(tmp_path):
    hub, work = tmp_path / 'hub', tmp_path / 'work'
    hub.mkdir()
    work.mkdir()
    return hub, work


def test_hook_marks_every_run(place):
    hub, work = place
    sid = '288358c1-db89-4861-9937-a8f43889cbad'
    before = time.time()
    assert hook(hub, {'tool_name': 'Bash', 'tool_input': {'command': 'ls'}, 'session_id': sid, 'cwd': str(work)},
                work) == (0, '')
    m = mark_of(hub)
    assert m['session'] == '288358c1' and m['tool'] == 'Bash', m
    assert before - 1 <= hubpath.guard_last(str(hub)) <= time.time() + 1, m
    code, err = hook(hub, {'tool_name': 'Write', 'tool_input': {'file_path': str(hub / 'STATUS.md')}, 'session_id': 'x',
                           'cwd': str(work)}, work)
    assert code == 2 and '허브만' in err, '기록을 남겨도 차단 판단은 그대로다'
    assert mark_of(hub)['tool'] == 'Write', '막은 호출도 훅이 돈 것이다'
    assert hook(hub, {'tool_name': 'SendMessage', 'tool_input': {'to': 'hub'}, 'cwd': str(work)}, work) == (0, '')
    assert mark_of(hub) == dict(mark_of(hub), session='', tool='SendMessage')
    assert not [n for n in os.listdir(hub / '.lanekeeper') if n != 'lane_guard.json'], '임시 파일이 남지 않는다'


def test_mark_failure_does_not_change_decision(place):
    hub, work = place
    (hub / '.lanekeeper').write_text('not a folder', encoding='utf-8')   # 기록 자리를 쓸 수 없다
    ok = {'tool_name': 'Bash', 'tool_input': {'command': 'echo x > %s' % (work / 'a').as_posix()}, 'cwd': str(work)}
    bad = {'tool_name': 'Write', 'tool_input': {'file_path': str(hub / 'STATUS.md')}, 'cwd': str(work)}
    assert hook(hub, ok, work) == (0, '')
    code, err = hook(hub, bad, work)
    assert code == 2 and '허브만' in err and 'Traceback' not in err
    (hub / '.lanekeeper').unlink()
    (hub / '.lanekeeper' / 'lane_guard.json').mkdir(parents=True)   # 기록 파일 자리에 폴더
    assert hook(hub, ok, work) == (0, '')
    assert hook(hub, bad, work)[0] == 2
    assert os.listdir(hub / '.lanekeeper') == ['lane_guard.json'], '바꾸지 못한 임시 파일은 지운다'


def test_mark_needs_hub(place, tmp_path):
    hub, work = place
    assert hook(hub, {'tool_name': 'Bash', 'tool_input': {'command': 'ls'}, 'cwd': str(work)}, work, hub_dir='') == (0, '')
    assert not (hub / '.lanekeeper').exists(), 'hub_dir 가 비면 기록하지 않는다'
    gone = tmp_path / 'no-such-hub'
    assert hook(gone, {'tool_name': 'Bash', 'tool_input': {'command': 'ls'}, 'cwd': str(work)}, work) == (0, '')
    assert not gone.exists(), '없는 허브 폴더를 만들지 않는다'
    assert hook(hub, {'tool_name': 'Bash', 'tool_input': {'command': 'ls'}, 'cwd': str(work)}, work) == (0, '')
    assert mark_of(hub)['tool'] == 'Bash', '허브의 .lanekeeper 가 없으면 만든다'


def test_guard_last(place):
    hub, _ = place
    assert hubpath.guard_last(str(hub)) is None
    write_mark(hub, '2026-12-21T10:44:15+09:00')
    assert hubpath.guard_last(str(hub)) == NOW
    write_mark(hub, NOW)
    assert hubpath.guard_last(str(hub)) == NOW, '이 PC 의 시간대로 적어도 같은 시각'
    path = hub / '.lanekeeper' / 'lane_guard.json'
    path.write_text('{"at": "깨짐', encoding='utf-8')
    os.utime(path, (NOW - 5, NOW - 5))
    assert hubpath.guard_last(str(hub)) == NOW - 5, '내용을 읽지 못하면 파일 수정 시각'


def test_busy_tasks():
    rows = [BUSY, IDLE, dict(BUSY, name='hub', kind='interactive'), dict(BUSY, name='task-T20261221-09-cx', engine='codex'),
            dict(BUSY, name='task-T20261221-04-x', engine='claude'), 'broken', {'status': 'busy'},
            dict(BUSY, name='task-T20261218-04-y', status='idle', state='working')]
    assert hubpath.busy_tasks(rows) == ['task-T20261221-03-lane-guard-ro', 'task-T20261221-04-x'], \
        '이름이 작업 세션 꼴이고 차례 중(status busy)인 Claude 세션만. Codex 는 훅이 돌지 않고, 차례를 기다리는 세션은 도구를 부르지 않는다'


def test_guard_warning(place):
    hub, _ = place
    h = str(hub)
    assert hubpath.guard_warning(h, [IDLE], now=NOW) is None, '일하는 작업 세션이 없으면 기록이 없어도 조용하다'
    why = hubpath.guard_warning(h, [BUSY, IDLE], now=NOW)
    assert why and '기록' in why and 'lane_guard.json' in why and BUSY['name'] in why and IDLE['name'] not in why, why
    write_mark(hub, '2026-12-21T10:44:15+09:00')
    assert hubpath.guard_warning(h, [BUSY], now=NOW + 30 * 60) is None, '기준(30분) 안'
    why = hubpath.guard_warning(h, [BUSY], now=NOW + 31 * 60)
    assert why and '31분' in why and '30분' in why and time.strftime('%H:%M:%S', time.localtime(NOW)) in why, why
    assert hubpath.guard_warning(h, [BUSY], now=NOW + 6 * 60, stale=5 * 60), '기준은 바꿀 수 있다'
    assert hubpath.guard_warning('', [BUSY], now=NOW) is None, '허브가 없으면 볼 것이 없다'
    many = [dict(BUSY, name='task-T20261221-%02d-x' % i) for i in range(1, 6)]
    assert '5개' in hubpath.guard_warning(h, many, now=NOW + 3600)


def test_guard_stale_env(monkeypatch):
    monkeypatch.delenv('LANEKEEPER_GUARD_STALE_MINUTES', raising=False)
    assert hubpath.guard_stale() == 30 * 60
    for val, want in (('5', 300), ('0.5', 30), ('0', 1800), ('-3', 1800), ('x', 1800), ('', 1800)):
        monkeypatch.setenv('LANEKEEPER_GUARD_STALE_MINUTES', val)
        assert hubpath.guard_stale() == want, val


class Agents:
    def __init__(self, rows, code=0):
        self.rows, self.code = rows, code

    def __call__(self, args, cwd=None):
        assert args[:2] == ['agents', '--json'], args
        return self.code, json.dumps(self.rows), 'boom' if self.code else ''


def doctor(hub, claude, monkeypatch, capsys):
    monkeypatch.setattr(lk.lk_skills, 'doctor', lambda h: print('{}') or 0)   # 스킬 점검은 lk_skills 시험이 본다
    code = lk.main(['doctor', '--hub', str(hub)], claude=claude)
    out = capsys.readouterr()
    assert out.out.strip() == '{}', '경고는 stdout 의 JSON 을 건드리지 않는다'
    return code, out.err


def test_doctor_warns_without_record(place, monkeypatch, capsys):
    hub, _ = place
    code, err = doctor(hub, Agents([BUSY]), monkeypatch, capsys)
    assert code == 0 and '경고' in err and 'lane_guard' in err and '없다' in err and BUSY['name'] in err, err


def test_doctor_warns_on_stale_record(place, monkeypatch, capsys):
    hub, _ = place
    write_mark(hub, time.time() - 45 * 60 - 5)
    code, err = doctor(hub, Agents([BUSY, IDLE]), monkeypatch, capsys)
    assert code == 0 and '45분' in err and BUSY['name'] in err, err


def test_doctor_quiet_when_fresh_or_idle(place, monkeypatch, capsys):
    hub, _ = place
    write_mark(hub, time.time() - 60)
    assert doctor(hub, Agents([BUSY]), monkeypatch, capsys) == (0, '')
    write_mark(hub, time.time() - 24 * 3600)
    assert doctor(hub, Agents([IDLE]), monkeypatch, capsys) == (0, ''), '일하는 작업 세션이 없으면 오래돼도 조용하다'


def test_doctor_survives_claude_failure(place, monkeypatch, capsys):
    hub, _ = place
    monkeypatch.setattr(lk.shutil, 'which', lambda n: '/usr/bin/' + n)
    code, err = doctor(hub, Agents([], code=1), monkeypatch, capsys)
    assert code == 0 and 'lane_guard' in err and 'claude agents' in err, err
    monkeypatch.setattr(lk.shutil, 'which', lambda n: None)
    assert doctor(hub, Agents([], code=127), monkeypatch, capsys) == (0, ''), 'claude 가 없는 PC 는 조용하다'


def test_doctor_catches_hook_that_never_ran(place, monkeypatch, capsys):
    """훅이 아예 실행되지 않는 고장의 재현. 옵션 값이 settings.json 에 없어 Claude Code 가 훅을 건너뛰면(선택 옵션 치환,
    또는 required 옵션인데 값이 비는 경우) 차단도 오류 출력도 없고 남는 흔적은 기록이 없다는 것뿐이다."""
    hub, work = place
    claude = Agents([BUSY])
    code, err = doctor(hub, claude, monkeypatch, capsys)
    assert code == 0 and '없다' in err and BUSY['name'] in err, '작업 세션이 일하는데 훅이 한 번도 돌지 않았다: ' + err
    assert hook(hub, {'tool_name': 'Bash', 'tool_input': {'command': 'ls'}, 'session_id': '288358c1-x', 'cwd': str(work)},
                work) == (0, '')
    assert doctor(hub, claude, monkeypatch, capsys) == (0, ''), '훅이 돌면 조용하다'

    later = time.time() + 45 * 60                     # 그 뒤로 훅이 멈추고 45분이 지났다
    monkeypatch.setattr(hubpath, 'time', SimpleNamespace(time=lambda: later, strftime=time.strftime,
                                                         localtime=time.localtime))
    code, err = doctor(hub, claude, monkeypatch, capsys)
    assert code == 0 and ('45분' in err or '44분' in err) and '기준 30분' in err, err
