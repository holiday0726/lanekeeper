"""Exercise saved Codex skill selections without launching a worker or a model."""
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk_codex as cx  # noqa: E402
import lk_resume  # noqa: E402


def install(root, name):
    path = root / name / 'SKILL.md'
    path.parent.mkdir(parents=True)
    path.write_text('original', encoding='utf-8')
    return str(path)


@pytest.fixture
def session(tmp_path, monkeypatch):
    skills = {'hub-development': install(tmp_path / 'snapshot-1', 'hub-development'),
              'prerequisite': install(tmp_path, 'prerequisite')}
    path = tmp_path / 'state.json'
    cx.save(path, dict(id='cx-test', name='test', thread_id='thread', status='idle', reply='last',
                       cwd=str(tmp_path), model='', effort='', read_only=True,
                       instructions='policy\n' + json.dumps(skills)))
    calls = []

    def launch(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(pid=123, stdin=io.BytesIO())

    monkeypatch.setattr(cx.subprocess, 'Popen', launch)
    return path, skills, calls


@pytest.mark.parametrize('status', ['idle', 'error'])
def test_missing_skills_refuse_send_without_changing_state(session, status, tmp_path):
    path, skills, calls = session
    row = cx.load(path)
    row.update(status=status, _resume={'thread': 'thread'})
    cx.save(path, row)
    for source in skills.values():
        Path(source).unlink()
    install(tmp_path / 'snapshot-2', 'hub-development')
    with pytest.raises(ValueError) as error:
        cx.start(path, 'next')
    message = str(error.value)
    assert all(name in message for name in skills) and '새로 배정' in message
    assert str(tmp_path) not in message
    assert not calls and cx.load(path) == row


def test_no_resume_proof_still_checks_the_original_file(session, tmp_path):
    path, skills, calls = session
    source = Path(skills['prerequisite'])
    source.unlink()
    install(tmp_path / 'other-install', 'prerequisite')
    with pytest.raises(ValueError, match='prerequisite') as error:
        cx.start(path, 'next')
    assert 'hub-development' not in str(error.value)
    assert not calls


def test_disappears_after_start_before_codex(session, monkeypatch):
    path, skills, calls = session
    cx.start(path, 'next')
    assert len(calls) == 1
    Path(skills['prerequisite']).unlink()
    monkeypatch.setattr(sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(b'next')))
    cx.worker(path)
    row = cx.load(path)
    assert len(calls) == 1 and row['status'] == 'error'
    assert 'prerequisite' in row['error'] and '새로 배정' in row['error']


def test_sync_and_additions_keep_selection_but_edits_reload(session, tmp_path, monkeypatch):
    path, skills, calls = session
    row = cx.load(path)
    _, (fingerprint, _) = lk_resume.prompt(row, 'previous')
    assert fingerprint
    row['_resume'] = dict(thread=row['thread_id'], fingerprint=fingerprint)
    cx.save(path, row)
    monkeypatch.setattr(lk_resume, '_retained', lambda *_: True)
    install(tmp_path / 'snapshot-2', 'hub-development')
    install(tmp_path, 'new-skill')
    cx.start(path, 'next')
    running = cx.load(path)
    assert lk_resume.prompt(running.copy(), 'next')[0].startswith('Continue')
    Path(skills['prerequisite']).write_text('modified', encoding='utf-8')
    prompt, (updated, previous) = lk_resume.prompt(running, 'next')
    assert updated and updated != fingerprint and previous is None
    assert prompt.startswith(row['instructions']) and 'current matching bundle' in prompt
    assert 'new-skill' not in prompt and 'snapshot-2' not in prompt


@pytest.mark.parametrize('instructions', ['Work only within the assigned scope.', 'old\n{}',
                                          'old\n[]', 'old\n{"version": 1}'])
def test_legacy_or_unrouted_send(session, instructions):
    path, _, calls = session
    cx.save(path, dict(cx.load(path), instructions=instructions))
    cx.start(path, 'next')
    assert len(calls) == 1
    assert lk_resume.prompt(cx.load(path), 'next')[0] == instructions + '\n\nnext'
