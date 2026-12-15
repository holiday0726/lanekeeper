"""쓰기 범위 가드 시험(lk spawn --scope, --read-only): python3 -m pytest tests/test_scope_guard.py

lane_guard 는 훅 입력의 session_id 로 허브 <허브>/.lanekeeper/tasks/*.json 에서 그 세션 항목을 찾는다. 경로 판정은 Windows 꼴
(nt=True)도 문자열로 시험하고, 세션 항목은 check(session=...) 으로 바로 준다. 찾기와 훅 실행은 진짜 폴더로 시험한다.
"""
import json
import os
import subprocess
import sys

import pytest

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hooks')
sys.path.insert(0, HOOKS)
from lane_guard import check, find_session  # noqa: E402

HUBN = r'C:\Users\Me\hub'
WEB = r'C:\p\web'
WT = r'C:\p\web\.claude\worktrees\feat'
NO_LANES = ({}, 'lanes.json', '')


def W(f, cwd, tool='Write', key='file_path'):
    return {'tool_name': tool, 'tool_input': {key: f}, 'cwd': cwd}


def B(cmd, cwd):
    return {'tool_name': 'Bash', 'tool_input': {'command': cmd}, 'cwd': cwd}


SCOPED = {'name': 'task-T20261215-02-x', 'id': 'abcd1234', 'scope': [r'C:\p\web\src', r'C:\p\web\README.md']}
READ_ONLY = {'name': 'task-T20261215-02-r', 'id': 'abcd1234', 'read_only': True}

# (이름, 막아야 하나, 훅 입력, 세션 항목)
NT_CASES = [
    ('범위 안 Edit', False, W(r'C:\p\web\src\a.py', WEB, 'Edit'), SCOPED),
    ('범위 안 파일 하나', False, W(r'C:\p\web\README.md', WEB), SCOPED),
    ('범위 밖 Edit', True, W(r'C:\p\web\docs\a.md', WEB, 'Edit'), SCOPED),
    ('범위 밖 NotebookEdit', True, W(r'C:\p\web\n.ipynb', WEB, 'NotebookEdit', 'notebook_path'), SCOPED),
    ('이름만 비슷한 폴더', True, W(r'C:\p\web\src2\a.py', WEB), SCOPED),
    ('범위 밖 리다이렉트', True, B('echo x > docs/a.md', WEB), SCOPED),
    ('범위 안 리다이렉트', False, B('echo x > src/a.py', WEB), SCOPED),
    ('범위 밖 sed -i', True, B('sed -i s/a/b/ setup.cfg', WEB), SCOPED),
    ('범위 밖 cp 대상', True, B('cp src/a.py ../api/a.py', WEB), SCOPED),
    ('범위를 품은 폴더 지우기', True, B('rm -rf /c/p/web', WEB), SCOPED),
    ('cd 뒤 범위 안', False, B('cd src && touch b.py', WEB), SCOPED),
    ('읽기 명령', False, B('cat docs/a.md; ls; git status; git log -3', WEB), SCOPED),
    ('/dev/null', False, B('ls 2>/dev/null >/dev/null', WEB), SCOPED),
    ('변수로 시작하는 대상은 모름', False, B('echo x > $OUT/a', WEB), SCOPED),
    ('worktree 로 옮긴 세션의 범위 안', False, W(WT + r'\src\a.py', WT), SCOPED),
    ('worktree 로 옮긴 세션의 범위 밖', True, W(WT + r'\docs\a.md', WT), SCOPED),
    ('worktree 의 상대 경로 범위 안', False, B('echo x > src/b.py', WT), SCOPED),
    ('worktree 의 상대 경로 범위 밖', True, B('echo x > docs/b.md', WT), SCOPED),
    ('worktree 에서 git commit', False, B('git add -A && git commit -m x && git push -u origin feat', WT), SCOPED),
    ('저장소 루트에서 git commit', False, B('git commit -am x', WEB), SCOPED),
    ('범위 밖 저장소 git commit', True, B('git -C /c/p/api commit -am x', WEB), SCOPED),
    ('범위 밖 폴더로 git clone', True, B('git clone https://x/y.git docs/y', WEB), SCOPED),
    ('범위 안 폴더로 git clone', False, B('git clone https://x/y.git src/y', WEB), SCOPED),
    ('범위 밖에 git init', True, B('git init /c/p/new', WEB), SCOPED),
    ('읽기 전용 Write', True, W(r'C:\p\web\src\a.py', WEB), READ_ONLY),
    ('읽기 전용 Bash 쓰기', True, B('touch x', WEB), READ_ONLY),
    ('읽기 전용 git commit', True, B('git commit -am x', WEB), READ_ONLY),
    ('읽기 전용 읽기', False, B('cat a; git status; git diff; ls >/dev/null', WEB), READ_ONLY),
    ('읽기 전용 /tmp 도 막힘', True, W('/tmp/x.txt', WEB), READ_ONLY),
    ('범위 없는 기록', False, W(r'C:\p\web\docs\a.md', WEB), {'name': 'task-T20261215-02-x', 'id': 'abcd1234'}),
    ('빈 범위 목록', False, W(r'C:\p\web\docs\a.md', WEB), dict(SCOPED, scope=[])),
    ('기록 없는 세션', False, W(r'C:\p\web\docs\a.md', WEB), {}),
]


@pytest.mark.parametrize('name,want,inp,sess', NT_CASES, ids=[c[0] for c in NT_CASES])
def test_scope_nt(name, want, inp, sess):
    assert bool(check(inp, HUBN, nt=True, roster={}, lanes=NO_LANES, session=sess)) == want


def test_scope_message():
    why = check(W(r'C:\p\web\docs\a.md', WEB), HUBN, nt=True, roster={}, lanes=NO_LANES, session=SCOPED)
    assert '범위 밖' in why and r'C:\p\web\src' in why and '허브' in why
    why = check(B('touch x', WEB), HUBN, nt=True, roster={}, lanes=NO_LANES, session=READ_ONLY)
    assert '읽기 전용' in why and '--read-only' in why


def test_lane_rules_still_apply_in_scope():
    """범위가 허브 폴더나 남의 레인을 품어도 레인 규칙이 먼저다."""
    sess = dict(SCOPED, scope=[HUBN, r'C:\p\api'])
    assert '허브' in check(W(HUBN + r'\STATUS.md', WEB), HUBN, nt=True, roster={}, lanes=NO_LANES, session=sess)
    lanes = ({'API': [r'C:\p\api'], 'WEB': [WEB]}, 'lanes.json', '')
    assert 'API' in check(W(r'C:\p\api\a.py', WEB), HUBN, WEB, nt=True, roster={}, lanes=lanes, session=sess)


def test_scope_does_not_touch_messages():
    inp = {'tool_name': 'SendMessage', 'tool_input': {'to': 'web', 'message': 'x'}, 'cwd': WEB}
    assert not check(inp, HUBN, nt=True, roster={}, lanes=NO_LANES, session=READ_ONLY)


# 기록 찾기: 훅 입력 session_id 는 sessionId 전체이고, lk spawn 기록의 id 는 claude --bg 가 찍은 그 앞 8자리다
def write_record(hub, t, sessions):
    d = hub / '.lanekeeper' / 'tasks'
    d.mkdir(parents=True, exist_ok=True)
    (d / (t + '.json')).write_text(json.dumps({'task': t, 'verify': [], 'sessions': sessions}), encoding='utf-8')


SID = 'abcd1234-50de-4c2a-8080-be1b1cd82be0'


def test_find_session(tmp_path):
    hub = tmp_path / 'hub'
    assert find_session(str(hub), SID) is None, '기록 폴더가 없음'
    write_record(hub, 'T-20261215-01', [
        {'name': 'task-T20261215-01-a', 'id': '', 'read_only': True},          # claude 출력에서 id 를 못 읽은 기록
        {'name': 'task-T20261215-01-p', 'id': 'abcd1234-0000-4000-8000-000000000000', 'engine': 'codex',
         'read_only': True}])
    write_record(hub, 'T-20261215-02', [
        {'name': 'task-T20261215-02-x', 'id': 'abcd1234', 'scope': ['/r/src'], 'spawned_at': '2026-12-15T10:00:00+09:00'},
        {'name': 'task-T20261215-02-y', 'id': 'ffff0000', 'read_only': True}])
    (hub / '.lanekeeper' / 'tasks' / 'T-20261215-03.json').write_text('{"sessions": [abcd1234', encoding='utf-8')
    got = find_session(str(hub), SID)
    assert got['name'] == 'task-T20261215-02-x' and got['scope'] == ['/r/src'], got
    assert find_session(str(hub), 'abcd1234') == got, '짧은 id 그대로도 맞는다'
    assert find_session(str(hub), '12345678-0000') is None, '빈 id 기록이 아무 세션에나 걸리지 않는다'
    assert find_session(str(hub), 'abcd123') is None and find_session(str(hub), '') is None
    assert find_session('', SID) is None


def test_find_session_latest_wins(tmp_path):
    hub = tmp_path / 'hub'
    write_record(hub, 'T-20261215-01', [{'name': 'old', 'id': 'abcd1234', 'spawned_at': '2026-12-01T10:00:00+09:00'}])
    write_record(hub, 'T-20261215-02', [{'name': 'new', 'id': 'abcd1234', 'read_only': True,
                                         'spawned_at': '2026-12-15T10:00:00+09:00'}])
    assert find_session(str(hub), SID)['name'] == 'new'


@pytest.mark.skipif(os.name == 'nt', reason='POSIX 는 realpath 를 거친다')
def test_scope_posix_git_and_worktree(tmp_path):
    """진짜 폴더: worktree 로 옮긴 세션이 저장소 기준 범위로 판정되고, git 쓰기는 범위를 품은 저장소에서만 된다."""
    repo, other = tmp_path / 'repo', tmp_path / 'other'
    wt = repo / '.claude' / 'worktrees' / 'w'
    for d in (repo / 'src', repo / 'docs', wt / 'src', wt / 'docs', other):
        d.mkdir(parents=True)
    (repo / '.git').mkdir()
    (wt / '.git').write_text('gitdir: %s\n' % (repo / '.git' / 'worktrees' / 'w'))
    (other / '.git').mkdir()
    hub = str(tmp_path / 'hub')
    sess = {'id': 'abcd1234', 'scope': [str(repo / 'src')]}
    ok = lambda inp: not check(inp, hub, nt=False, roster={}, lanes=NO_LANES, session=sess)  # noqa: E731
    assert ok(W(str(wt / 'src' / 'a.py'), str(wt)))
    assert not ok(W(str(wt / 'docs' / 'a.md'), str(wt)))
    assert ok(B('git commit -am x', str(repo / 'docs'))), '같은 저장소 하위 폴더에서 부른 git 은 저장소 전체 대상'
    assert ok(B('git commit -am x', str(wt / 'docs')))
    assert not ok(B('git commit -am x', str(other)))
    assert not ok(B('git -C %s commit -am x' % other, str(repo)))
    assert not ok(B('git clone https://x/y.git docs/y', str(repo))), 'clone 은 저장소가 아니라 새 폴더에 쓴다'
    assert ok(B('git clone https://x/y.git src/y', str(repo)))
    assert not ok(B('git init docs/new', str(repo)))
    os.symlink(repo, tmp_path / 'link')
    assert ok(W(str(tmp_path / 'link' / 'src' / 'a.py'), str(repo))), '심볼릭 링크를 풀어 비교한다'


def run_hook(hub, inp):
    env = dict(os.environ, CLAUDE_PLUGIN_OPTION_HUB_DIR=str(hub))
    env.pop('CLAUDE_PROJECT_DIR', None)
    return subprocess.run([sys.executable, os.path.join(HOOKS, 'lane_guard.py')], input=json.dumps(inp),
                          capture_output=True, text=True, encoding='utf-8', env=env)


def test_hook_reads_session_record(tmp_path):
    """훅 실행: 입력의 session_id 로 허브 기록을 찾아 막는다. 기록이 없는 세션은 지금처럼 지나간다."""
    hub, repo = tmp_path / 'hub', tmp_path / 'repo'
    (repo / 'src').mkdir(parents=True)
    hub.mkdir()
    write_record(hub, 'T-20261215-02', [{'name': 'task-T20261215-02-x', 'id': 'abcd1234', 'scope': [str(repo / 'src')]},
                                        {'name': 'task-T20261215-02-r', 'id': 'eeee0000', 'read_only': True}])
    inp = lambda f, sid: dict(W(str(f), str(repo)), session_id=sid)  # noqa: E731
    r = run_hook(hub, inp(repo / 'docs' / 'a.md', SID))
    assert r.returncode == 2 and '범위 밖' in r.stderr, r
    assert run_hook(hub, inp(repo / 'src' / 'a.py', SID)).returncode == 0
    assert run_hook(hub, inp(repo / 'docs' / 'a.md', '99999999-0000')).returncode == 0, '기록 없는 세션'
    assert run_hook(hub, inp(repo / 'docs' / 'a.md', '')).returncode == 0
    r = run_hook(hub, inp(repo / 'src' / 'a.py', 'eeee0000-1111'))
    assert r.returncode == 2 and '읽기 전용' in r.stderr, r


def test_find_session_skips_undecodable_file(tmp_path):
    """손으로 고쳐 UTF-8 이 아닌 기록(cp949 저장 등)이 있어도 훅이 죽지 않는다(리뷰 1)."""
    hub = tmp_path / 'hub'
    write_record(hub, 'T-20261215-02', [{'name': 'task-T20261215-02-x', 'id': 'abcd1234', 'read_only': True}])
    (hub / '.lanekeeper' / 'tasks' / 'T-20261215-01.json').write_bytes('{"메모": "abcd1234"}'.encode('cp949'))
    assert find_session(str(hub), SID)['name'] == 'task-T20261215-02-x'
    r = run_hook(hub, dict(B('echo x > /tmp/zz', str(tmp_path)), session_id='11112222-0000'))
    assert r.returncode == 0 and not r.stderr, r


def test_git_clone_option_values_are_not_the_folder():
    """git clone -b main URL 은 지금 폴더 아래에 만든다. -b 값을 위치 인자로 세지 않는다(리뷰 4)."""
    from lane_guard import bash_targets
    assert bash_targets('git clone -b main https://x/y.git') == [('.', '', False)]
    assert bash_targets('git clone --depth 1 -b main https://x/y.git out') == [('out', '', False)]
    assert bash_targets('git init -b main new') == [('new', '', False)]
    ok = lambda cmd: not check(B(cmd, WEB), HUBN, nt=True, roster={}, lanes=NO_LANES, session=SCOPED)  # noqa: E731
    assert ok('cd src && git clone -b main https://x/y.git')
    assert not ok('git clone -b main https://x/y.git docs/y')
