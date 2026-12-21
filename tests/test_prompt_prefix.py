"""Stable session instructions and selection-specific prompt details."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk_skills as sk  # noqa: E402


@pytest.fixture
def worker(tmp_path, monkeypatch):
    monkeypatch.setattr(sk, 'location', lambda: tmp_path / 'profiles.json')
    sk.location().write_text(json.dumps({'requires': {'app': ['lib'], 'lib': ['z-base']}}))
    return dict(category='development', engine='codex', execution_mode='focused',
                mode_reason='local input', instructions='그룹 지침', inline_bundles={},
                skills={name: str(tmp_path / name / 'SKILL.md')
                        for name in ('hub-z', 'hub-a', 'z-base', 'lib', 'app', 'tool')},
                required=['tool', 'app'], missing=['y', 'b'])


def test_worker_prefix_precedes_selection_details(worker):
    other = dict(worker, engine='claude', category='web-design', execution_mode='standard',
                 mode_reason='other reason', instructions='other group', required=[], missing=[],
                 skills={'officecli': '/office/SKILL.md'})
    first, second = map(sk.prompt, (worker, other))
    common = first.splitlines()[0]
    assert second.splitlines()[0] == common
    assert 'Use only the listed skills' in common and 'Respect scope and permissions' in common
    assert 'Always read explicitly requested and required skills and their prerequisites' in common
    assert 'summary' in common and 'failing sections' in common
    assert 'Execution mode' not in common and 'local input' not in common
    assert first.index('code graph first') < first.index('local input')
    assert 'Wait for the hub assignment' in second
    assert 'Use OfficeCLI' in second and 'Use Claude Design' in second
    assert 'The path list overrides' in second


def test_permutations_preserve_dependencies_and_inputs(worker):
    before = deepcopy(worker)
    other = dict(worker, skills=dict(reversed(worker['skills'].items())),
                 missing=['b', 'y'], required=['app', 'tool'])
    prompt = sk.prompt(worker)
    assert prompt == sk.prompt(other)
    assert worker == before
    assert 'Required skills: app, tool.' in prompt
    assert 'Missing or excluded skills: b, y.' in prompt
    assert 'Read the matching bundle first from its listed path (hub-a, hub-z)' in prompt
    paths = json.loads(prompt.splitlines()[-1])
    assert paths == worker['skills']
    names = list(paths)
    assert names.index('z-base') < names.index('lib') < names.index('app')


def test_inline_order_and_separation(worker):
    for name in ('hub-z', 'hub-a'):
        path = Path(worker['skills'][name])
        path.parent.mkdir()
        path.write_text('private ' + name, encoding='utf-8')
    worker['inline_bundles'] = sk.lk_inline.describe(worker['skills'])
    reverse = dict(worker, skills=dict(reversed(worker['skills'].items())),
                   inline_bundles=dict(reversed(worker['inline_bundles'].items())))
    durable, inline = sk.prompt_parts(worker)
    assert (durable, inline) == sk.prompt_parts(reverse)
    assert sk.prompt(worker) == durable + '\n' + inline
    assert 'private' not in durable and 'Read the matching bundle first' not in durable
    assert inline.index('private hub-a') < inline.index('private hub-z')
    path.write_text('changed', encoding='utf-8')
    with pytest.raises(ValueError, match='metadata'):
        sk.prompt(worker)


def test_inline_budget_keeps_original_selection(worker, tmp_path):
    skills = {}
    for name in ('hub-z', 'hub-b', 'hub-a'):
        path = tmp_path / name / 'SKILL.md'
        path.parent.mkdir()
        path.write_bytes(b'x' * 4096)
        skills[name] = str(path)
    metadata = sk.lk_inline.describe(skills)
    durable, inline = sk.prompt_parts(dict(worker, skills=skills, inline_bundles=metadata, required=[]))
    assert 'from its listed path (hub-a)' in durable
    assert 'hub-a' not in inline
    assert inline.index('BEGIN LK BUNDLE hub-b') < inline.index('BEGIN LK BUNDLE hub-z')


def test_hub_session_guidance():
    hub = dict(category='management', skills={'hub-sessions': '/hub/SKILL.md'}, instructions='관리 지침')
    prompt = sk.prompt(hub)
    assert 'Read hub-sessions first' in prompt and 'Execution mode' not in prompt
    assert 'same session' in prompt and 'same file' in prompt and 'same scope' in prompt
    assert 'separate sessions' in prompt and 'permissions or verification scope' in prompt
    assert 'summary' in prompt and 'failing sections' in prompt
    assert '--task alone is refused' in prompt and '--category NAME --task' in prompt
    assert 'kind=compound' not in prompt and 'hub.deliveries' not in prompt
    assert prompt.index('Only the hub may deliver') < prompt.index('관리 지침') < prompt.index('/hub/SKILL.md')
