"""lk verify 출력과 원본 로그. 임시 저장소와 가짜 세션만 사용한다."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk  # noqa: E402
import lk_verify  # noqa: E402

TASK = 'T-20261216-52'


@pytest.fixture
def verify(tmp_path):
    repo = tmp_path / '작업 폴더'
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    tasks = tmp_path / '.lanekeeper' / 'tasks'
    tasks.mkdir(parents=True)

    def run(programs, *args):
        commands = []
        for i, source in enumerate(programs):
            script = repo / ('check%d.py' % i)
            script.write_text(source, encoding='utf-8')
            commands.append(subprocess.list2cmdline([sys.executable, script.name]))
        session = dict(id='worker', engine='codex', cwd=str(repo), verify=commands)
        (tasks / (TASK + '.json')).write_text(json.dumps({'sessions': [session]}), encoding='utf-8')
        return lk.main(['verify', TASK, '--hub', str(tmp_path), *args])

    return run, repo / '.git' / 'lanekeeper'


def test_quiet_success_keeps_unique_private_binary_logs(verify, capsys):
    run, root = verify
    program = ("import os\nassert not os.read(0, 1)\n"
               "os.write(1, b'secret' + b'x' * 4000000)\nos.write(2, b'\\xff\\x00\\r\\n')")
    for _ in range(2):
        assert run([program]) == 0
        out, err = capsys.readouterr()
        assert not err and 'secret' not in out and 'check0.py' not in out
        assert '1개 중 1개 통과' in out and '초' in out and 'verify.jsonl' in out
        assert len(out) < 1024
    logs = list(root.rglob('*.log'))
    assert len(logs) == 2 and logs[0].parent != logs[1].parent
    assert any(str(log.parent) in out for log in logs)
    for log in logs:
        assert log.read_bytes() == b'secret' + b'x' * 4000000 + b'\xff\x00\r\n'
        if os.name != 'nt':
            assert stat.S_IMODE(log.stat().st_mode) == 0o600
            assert stat.S_IMODE(log.parent.stat().st_mode) == 0o700


def test_failure_context_and_total_budget(verify, capsys):
    run, root = verify
    fail = ("import os\nos.write(1, b'x' * 1000000 + b'\\n')\n"
            "os.write(2, '앞줄\\r\\nAssertionError: 원인\\n다음줄\\n'.encode() + b'\\xff\\x1b[2J')\n"
            "os.write(1, b'noise\\n' * 20000)\nraise SystemExit(7)")
    assert run([fail] * 6 + ['print("passed silently")']) == 1
    out, err = capsys.readouterr()
    assert '앞줄' in out and 'AssertionError: 원인' in out and '다음줄' in out
    assert 'exit 7' in out and '7개 중 1개 통과' in out and '초' in out
    assert 'passed silently' not in out and '\x1b' not in out and len(out + err) < 6000
    logs = sorted(root.rglob('*.log'))
    assert len(logs) == 7 and str(logs[0]) in out
    assert logs[0].read_bytes().endswith(b'noise\n' * 20000)
    rows = [json.loads(line) for line in (root / 'verify.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [row['exit'] for row in rows] == [7] * 6 + [0]


def test_no_marker_keeps_end_of_long_line(verify, capsys):
    run, _ = verify
    assert run(["import os; os.write(1, b'x' * 2000000 + '끝'.encode()); raise SystemExit(4)"]) == 1
    out = capsys.readouterr().out
    assert '끝' in out and len(out) < 2500


def test_verbose_shows_both_streams_and_still_logs(verify, capsys):
    run, root = verify
    assert run(["import os; os.write(1, b'a' * 65535 + '전체'.encode()); os.write(2, b'END\\xff')"],
               '--verbose') == 0
    out = capsys.readouterr().out
    assert 'a' * 65535 + '전체END\ufffd' in out
    assert next(root.rglob('*.log')).read_bytes() == b'a' * 65535 + '전체END'.encode() + b'\xff'


@pytest.mark.parametrize('code', [124, 127])
def test_timeout_or_launch_error(verify, monkeypatch, capsys, code):
    run, root = verify
    original = subprocess.run

    def fake(cmd, **kwargs):
        if not kwargs.get('shell'):
            return original(cmd, **kwargs)
        assert kwargs['timeout'] == lk.VERIFY_TIMEOUT
        if code == 124:
            kwargs['stdout'].write(b'partial')
            raise subprocess.TimeoutExpired(cmd, kwargs['timeout'])
        raise OSError('launch failed')

    monkeypatch.setattr(subprocess, 'run', fake)
    assert run(['pass']) == 1
    out, err = capsys.readouterr()
    assert 'exit %d' % code in out and err
    assert json.loads((root / 'verify.jsonl').read_text(encoding='utf-8'))['exit'] == code
    if code == 124:
        assert next(root.rglob('*.log')).read_bytes() == b'partial'


def test_unavailable_log_fails_before_command(verify, capsys):
    run, root = verify
    root.write_text('occupied', encoding='utf-8')
    assert run(["open('ran', 'w').close()"]) == 1
    assert not (root.parents[1] / 'ran').exists()
    assert capsys.readouterr().err


@pytest.mark.skipif(os.name == 'nt', reason='Windows 링크 생성은 별도 권한이 필요하다')
def test_log_directory_cannot_redirect_to_worktree(verify):
    run, root = verify
    root.symlink_to(root.parents[1], target_is_directory=True)
    assert run(["open('ran', 'w').close()"]) == 1
    assert not (root.parents[1] / 'ran').exists()


def test_marker_crosses_block_boundary(tmp_path):
    log = tmp_path / 'failure.log'
    log.write_bytes(b'x' * (lk_verify.BLOCK - 2) + b'ERROR: cause\n' + b'frame\n' * 1000 + b'last')
    excerpt = lk_verify.excerpt(log)
    assert 'ERROR: cause' in excerpt and 'last' in excerpt and len(excerpt) < 1500


def test_windows_acl_uses_sid_and_rejects_failure(tmp_path, monkeypatch):
    monkeypatch.setenv('SystemRoot', str(tmp_path))

    def fake(cmd, **kwargs):
        if cmd[0].endswith('whoami.exe'):
            return subprocess.CompletedProcess(cmd, 0, b'"domain\\user","S-1-5-21-1234"\r\n')
        assert cmd[0].endswith('icacls.exe')
        assert cmd[1:] == [str(tmp_path), '/inheritance:r', '/grant:r', '*S-1-5-21-1234:(OI)(CI)F']
        return subprocess.CompletedProcess(cmd, 1)

    monkeypatch.setattr(subprocess, 'run', fake)
    with pytest.raises(OSError, match='권한'):
        lk_verify._restrict_windows(tmp_path)
