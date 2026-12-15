"""A simulated Codex executable exercises detached start, resume and close without a model."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest


@pytest.mark.skipif(os.name == 'nt', reason='POSIX executable fixture')
def test_detached_cli(tmp_path):
    cli = Path(__file__).resolve().parents[1] / 'scripts/lk.py'
    hub, repo = tmp_path / 'hub', tmp_path / 'work'
    hub.mkdir()
    repo.mkdir()
    for name in ['officecli', 'chan-humanizer', 'scene-video']:
        folder = tmp_path / '.agents/skills' / name
        folder.mkdir(parents=True)
        (folder / 'SKILL.md').write_text('not automatically included')
    fake = tmp_path / 'codex'
    fake.write_text('''#!/usr/bin/env python3
import json, sys, os
from pathlib import Path
assert 'PASEO_AGENT_ID' not in os.environ
with (Path.home() / 'calls').open('a') as f:
    f.write(json.dumps([sys.argv, sys.stdin.read()]) + '\\n')
print(json.dumps(dict(type='thread.started',thread_id='ca761232-ed42-11ce-bacd-00aa0057b223')))
print(json.dumps(dict(type='item.completed',item=dict(type='agent_message',text='done'))))
print(json.dumps(dict(type='turn.completed',usage=dict(input_tokens=10))))
''')
    fake.chmod(0o700)
    for program in ['paseo', 'claude']:
        trap = tmp_path / program
        trap.write_text('#!/bin/sh\ntouch "$HOME/unexpected"\nexit 1\n')
        trap.chmod(0o700)
    env = dict(os.environ, HOME=str(tmp_path), PASEO_AGENT_ID='parent',
               PATH=str(tmp_path) + os.pathsep + os.environ['PATH'])
    name = 'task-T20261215-11-report'

    def run(*args):
        return subprocess.check_output([sys.executable, str(cli), *args, '--hub', str(hub)],
                                       env=env, cwd=repo, text=True, timeout=10)

    def idle():
        for _ in range(40):
            status = json.loads(run('status', name))
            if status['status'] != 'running':
                assert status['reply'] == 'done' and status['status'] == 'idle', status
                return status
            time.sleep(.1)
        pytest.fail('no Codex result')

    run('spawn', '--name', name, '--cwd', str(repo), '--category', 'document', '--task', 'PPTX', '--message', 'first')
    initial = idle()
    run('send', name, 'second')
    assert idle()['thread_id'] == initial['thread_id']
    run('close', name)
    calls = [json.loads(line) for line in (tmp_path / 'calls').read_text().splitlines()]
    assert len(calls) == 2 and not (tmp_path / 'unexpected').exists()
    for (cmd, prompt), message in zip(calls, ['first', 'second']):
        assert 'skills.include_instructions=false' in cmd and 'gpt-6.3-astra' in cmd
        assert 'officecli' in prompt and 'scene-video' not in prompt and prompt.endswith(message)
        assert 'not automatically included' not in prompt
    assert calls[1][0][-3:] == ['resume', initial['thread_id'], '-']
    assert json.loads((hub / '.lanekeeper/closed.jsonl').read_text())['via'] == 'codex'
