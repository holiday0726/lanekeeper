"""Drive the worker with simulated exec JSON and a separate, local Codex rollout."""
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import uuid

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk_codex as cx  # noqa: E402
import lk_inline  # noqa: E402
import lk_skills  # noqa: E402


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    home = tmp_path / 'custom'
    monkeypatch.setenv('CODEX_HOME', str(home))
    thread = str(uuid.uuid4())
    log = home / 'sessions/2026/12/16' / f'rollout-2026-12-16T09-59-11-{thread}.jsonl'
    log.parent.mkdir(parents=True)
    skills = {}
    for name in ('hub-development', 'codebase-memory', 'prerequisite'):
        path = tmp_path / name / 'SKILL.md'
        path.parent.mkdir()
        path.write_text('private ' + name, encoding='utf-8')
        skills[name] = str(path)
    profile = dict(category='development', engine='codex', skills=skills, required=['codebase-memory'],
                   instructions='group policy', missing=[], execution_mode='standard', mode_reason='test',
                   inline_bundles=lk_inline.describe(skills))
    instructions, inline = lk_skills.prompt_parts(profile)
    path = tmp_path / 'state.json'
    row = dict(id='cx-fixture', cwd=str(tmp_path), read_only=True, model='m', effort='high',
               instructions=instructions, status='ready', error='', _first_chars=len('first'))
    cx.save(path, row)
    test = SimpleNamespace(path=path, log=log, thread=thread, profile=profile, inline=inline, calls=[],
                           result='ok', instructions=instructions)

    def append(kind, **payload):
        with log.open('a', encoding='utf-8') as out:
            print(json.dumps(dict(type=kind, payload=payload)), file=out)

    class Codex:
        def __init__(self, cmd, **kwargs):
            self.cmd = cmd
            self.pid = 123
            self.stdin = io.BytesIO()
            self.returncode = int(test.result == 'exit')
            self.stdin.close = lambda: None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        @property
        def stdout(self):
            prompt = self.stdin.getvalue().decode()
            test.calls.append((self.cmd, prompt))
            if not log.exists():
                append('session_meta', id=str(uuid.uuid4()) if test.result == 'wrong-meta' else thread)
            else:
                append('event_msg', type='thread_settings_applied', thread_id=thread)
            turn = str(uuid.uuid4())
            append('event_msg', type='task_started', turn_id=turn)
            append('response_item', type='message', role='user',
                   content=[dict(type='input_text', text='<environment_context>')])
            append('turn_context', turn_id=turn)
            append('response_item', type='message', role='user' if test.result != 'echo' else 'assistant',
                   content=[dict(type='input_text', text=prompt)])
            append('event_msg', type='item_completed', item=dict(type='UserMessage'))
            # Reduced from the 2026-12-16 exec rollout. One record per model call,
            # including the call before the tool output, not just one per turn.
            usage = dict(thread_id=thread, turn_id=turn, session_id=thread, root_turn_id=turn,
                         usage=dict(input_tokens=5), turn_token_usage=dict(input_tokens=5))
            if test.result == 'wrong-usage-turn':
                usage['turn_id'] = str(uuid.uuid4())
            if test.result == 'missing-usage-thread':
                del usage['thread_id']
            if test.result == 'tool':
                append('response_item', type='custom_tool_call')
                append('token_usage_record', **usage)
                append('event_msg', type='item_completed', item=dict(type='CommandExecution'))
                append('response_item', type='custom_tool_call_output')
                append('event_msg', type='token_count')
                append('response_item', type='message', role='developer')
                append('world_state', full=False)
            append('event_msg', type='item_completed', item=dict(type='AgentMessage'))
            append('response_item', type='message', role='assistant')
            append('token_usage_record', **usage)
            append('event_msg', type='token_count')
            if test.result == 'compact':
                append('compacted', message='summary')
            if test.result == 'rewrite':
                log.write_bytes(log.read_bytes().replace(b'group policy', b'other policy'))
            if test.result != 'incomplete':
                append('event_msg', type='task_complete', turn_id=turn)
            if test.result != 'no-start':
                yield json.dumps(dict(type='thread.started', thread_id=thread))
            if test.result == 'failed':
                yield json.dumps(dict(type='turn.failed', error='stop'))
            yield json.dumps(dict(type='turn.completed', usage=dict(input_tokens=5)))

    monkeypatch.setattr(cx.subprocess, 'Popen', Codex)

    def send(message='next'):
        state = cx.load(path)
        state.update(status='running', error='')
        cx.save(path, state)
        monkeypatch.setattr(sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(message.encode())))
        cx.worker(path)
        return test.calls[-1][1]

    test.append, test.send = append, send
    return test


def test_first_full_then_repeated_short_resume(session, monkeypatch, capsys):
    s = session
    assert s.send(s.inline + '\n\nfirst') == s.instructions + '\n\n' + s.inline + '\n\nfirst'
    assert 'resume' not in s.calls[0][0]
    for msg in ['second', '세 번째']:
        prompt = s.send(msg)
        cmd = s.calls[-1][0]
        assert cmd[-3:] == ['resume', s.thread, '-']
        assert cmd[cmd.index('--sandbox') + 1] == 'read-only'
        assert 'skills.include_instructions=false' in cmd and 'skill_search' in cmd
        assert len(prompt) < len(s.instructions) and prompt.endswith('\n\n' + msg)
        assert 'group rules' in prompt and 'permissions' in prompt and 'required' in prompt
        assert 'SKILL.md' not in prompt and 'private' not in prompt
    assert 'private' not in s.path.read_text() and 'second' not in s.path.read_text()
    monkeypatch.setattr(cx, 'lookup', lambda *args: s.path)
    cx.command(SimpleNamespace(cmd='status', key='cx-fixture'), None)
    status = json.loads(capsys.readouterr().out)
    assert '_resume' not in status and 'instructions' not in status
    assert status['total_usage']['input_tokens'] == 15


def test_exec_resume_with_interleaved_usage_records(session):
    s = session
    s.send(s.inline + '\n\nfirst')
    s.result = 'tool'
    for message in ('second', 'third'):
        prompt = s.send(message)
        assert prompt.startswith('Continue') and prompt.endswith(message)
        assert 'Discard earlier inline' not in prompt and 'SKILL.md' not in prompt
        assert cx.load(s.path)['_resume']['size'] == s.log.stat().st_size
    records = [json.loads(line) for line in s.log.read_bytes().splitlines()]
    assert sum(event['type'] == 'token_usage_record' for event in records) == 5


@pytest.mark.parametrize('result', ['wrong-usage-turn', 'missing-usage-thread'])
def test_unattributed_usage_cannot_confirm_context(session, result):
    s = session
    s.result = result
    s.send(s.inline + '\n\nfirst')
    assert '_resume' not in cx.load(s.path)
    s.result = 'ok'
    assert s.send().startswith(s.instructions)
    assert s.send().startswith('Continue')


@pytest.mark.parametrize('change', ['bundle', 'skill', 'missing', 'permission', 'instruction', 'thread',
                                    'lost', 'duplicate', 'corrupt', 'compact', 'rollback', 'outside'])
def test_invalidation(session, change):
    s = session
    s.send(s.inline + '\n\nfirst')
    state = cx.load(s.path)
    assert '_resume' in state
    if change in ('bundle', 'skill', 'missing'):
        path = Path(s.profile['skills']['hub-development' if change == 'bundle' else 'prerequisite'])
        if change == 'missing':
            path.unlink()
        else:
            path.write_text('updated', encoding='utf-8')
    elif change == 'permission':
        state['read_only'] = False
    elif change == 'instruction':
        state['instructions'] = state['instructions'].replace('group policy', 'new policy')
    elif change == 'thread':
        state['thread_id'] = str(uuid.uuid4())
    elif change == 'lost':
        s.log.unlink()
    elif change == 'duplicate':
        s.log.with_name('rollout-duplicate-' + s.thread + '.jsonl').write_bytes(s.log.read_bytes())
    elif change == 'corrupt':
        s.log.write_bytes(b'{"broken"')
    elif change == 'compact':
        s.append('event_msg', type='context_compacted')
    elif change == 'rollback':
        s.append('event_msg', type='thread_rolled_back')
    elif change == 'outside':
        s.append('event_msg', type='task_started')
    cx.save(s.path, state)
    prompt = s.send()
    assert prompt.startswith(state['instructions']) and 'required' in prompt
    assert 'private hub-development' not in prompt and 'current matching bundle' in prompt
    if change == 'bundle':
        assert s.send().startswith('Continue')


@pytest.mark.parametrize('result', ['failed', 'exit', 'compact', 'echo', 'incomplete', 'no-start', 'rewrite'])
def test_unverified_turn_breaks_chain(session, result):
    s = session
    s.send(s.inline + '\n\nfirst')
    s.result = result
    assert s.send().startswith('Continue')
    state = cx.load(s.path)
    assert '_resume' not in state
    assert (state['status'] == 'error') == (result in ('failed', 'exit'))
    s.result = 'ok'
    assert s.send().startswith(s.instructions)
    assert s.send().startswith('Continue')


def test_direct_to_repository_work(session):
    s = session
    s.profile.update(execution_mode='direct')
    state = cx.load(s.path)
    state['instructions'], inline = lk_skills.prompt_parts(s.profile)
    cx.save(s.path, state)
    assert 'Skip tools' in s.send(inline + '\n\nprint(2)')
    assert 'SKILL.md' not in s.send('Using only the provided code, what is the output?\nprint(3)')
    prompt = s.send('저장소에서 호출자를 조사하고 파일 수정해')
    assert 'Skip tools' not in prompt and 'Execution mode: standard' in prompt
    assert 'code graph first' in prompt and 'group policy' in prompt
    assert 'Required skills: codebase-memory' in prompt and 'prerequisite' in prompt
    assert 'read-only' in s.calls[-1][0]


def test_changed_before_first_turn_keeps_multiline_assignment(session):
    s = session
    message = '첫 요청\n\n내용은 그대로.'
    state = cx.load(s.path)
    state['_first_chars'] = len(message)
    cx.save(s.path, state)
    Path(s.profile['skills']['hub-development']).write_text('new policy', encoding='utf-8')
    prompt = s.send(s.inline + '\n\n' + message)
    assert prompt.startswith(s.instructions) and prompt.endswith(message)
    assert 'private hub-development' not in prompt and 'current matching bundle' in prompt


def test_old_state_and_corrupt_proof_fail_closed(session):
    s = session
    s.send(s.inline + '\n\nfirst')
    for proof in (None, {}, {'thread': s.thread}, 'invalid'):
        state = cx.load(s.path)
        state['_resume'] = proof
        cx.save(s.path, state)
        assert s.send().startswith(s.instructions)
    state = cx.load(s.path)
    state['instructions'] = 'unknown format'
    cx.save(s.path, state)
    for _ in range(2):
        assert s.send().startswith('unknown format')


def test_same_filename_does_not_prove_thread_identity(session):
    s = session
    s.result = 'wrong-meta'
    s.send(s.inline + '\n\nfirst')
    assert s.send().startswith(s.instructions)


def test_same_size_edit_before_resume(session):
    s = session
    s.send(s.inline + '\n\nfirst')
    s.log.write_bytes(s.log.read_bytes().replace(b'group policy', b'other policy'))
    assert s.send().startswith(s.instructions)


@pytest.mark.parametrize('instructions', ['Work only within the assigned scope.', 'policy\n{}', 'policy\n[]'])
def test_no_verified_path_map_keeps_full_prompt(session, instructions):
    s = session
    state = cx.load(s.path)
    state['instructions'] = instructions
    cx.save(s.path, state)
    for message in ('first', 'next'):
        assert s.send(message) == instructions + '\n\n' + message
