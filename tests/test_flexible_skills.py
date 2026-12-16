"""Exercise live group settings and the real skill inventory in an isolated HOME."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk_skills as sk


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding='utf-8')
    return path


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    return tmp_path


def install(home, name):
    return write(home / '.agents/skills' / name / 'SKILL.md', '# ' + name)


def group(home, category='sample', *, defaults='base', optional='없음', requires=None, **policy):
    root = home / 'catalog'
    write(root / 'preferences' / ('hub-' + category) / 'SKILL.md',
          f'# Sample\n기본 후보 — {defaults}\n선택 후보 — {optional}\n')
    write(root / 'routes.json', {})
    write(root / 'dependencies.json', {k: {'requires': v} for k, v in (requires or {}).items()})
    settings = write(root / 'groups' / (category + '.json'), policy)
    install(home, 'base')
    sk.init(root)
    return settings


def plan(home, task=None, *, category='sample', message=None, skill=None):
    args = SimpleNamespace(category=None if skill else category, task=task, message=message,
                           skill=[skill] if skill else [])
    return sk.plan(args, home, preview=True)


def test_install_remove_and_replace_trigger_only_skill(home):
    settings = group(home, optional_triggers={'new.tool': ['용어 정리']})
    install(home, 'unlisted')
    assert set(plan(home, 'unlisted 용어 정리는 하지 마')['skills']) == {'base', 'hub-sample'}
    path = install(home, 'new.tool')
    result = plan(home, message='용어 정리를 해 줘')
    assert result['skills']['new.tool'] == str(path)
    assert result['matched'] == ['new.tool'] and not result['required']
    path.unlink()
    result = plan(home, '용어 정리')
    assert result['missing'] == ['new.tool'] and '미설치' in result['missing_reasons']['new.tool']
    assert set(result['skills']) == {'base', 'hub-sample'}
    replacement = install(home, 'replacement')
    write(settings, {'optional_triggers': {'replacement': ['용어 정리']}})
    result = plan(home, '용어 정리')
    assert result['skills']['replacement'] == str(replacement)
    assert result['matched'] == ['replacement'] and not result['missing']


@pytest.mark.parametrize('category', ['visualization', 'skill-tools', 'hyperframes', 'web-design'])
def test_new_defaults_and_options_survive_builtin_filters(home, category):
    group(home, category, defaults='base new-default', optional='named extra',
          optional_triggers={'extra': ['polish']})
    for name in ['new-default', 'named', 'extra', 'hyperframes', 'unlisted']:
        install(home, name)
    result = plan(home, 'named polish unlisted', category=category)
    assert {'base', 'new-default', 'named', 'extra'} <= result['skills'].keys()
    assert 'unlisted' not in result['skills']
    assert 'extra' not in plan(home, 'do not polish', category=category)['skills']


def test_no_implicit_fallback_for_trigger_and_user_override(home):
    group(home, defaults='없음', optional='extra')
    install(home, 'extra')
    write(home / '.lanekeeper/groups/sample.json', {'optional_triggers': {'extra': ['glossary']}})
    assert 'extra' not in plan(home, 'glossary-free')['skills']
    assert 'extra' in plan(home, 'GLOSSARY')['skills']


def test_unavailable_branch_is_atomic_and_keeps_shared_dependencies(home):
    group(home, optional_triggers={'broken': ['review'], 'working': ['review']},
          requires={'broken': ['shared', 'partial'], 'partial': ['absent'], 'working': ['shared']})
    for name in ['shared', 'partial', 'broken', 'working']:
        install(home, name)
    result = plan(home, 'review')
    assert set(result['skills']) == {'hub-sample', 'base', 'shared', 'working'}
    assert result['missing'] == ['broken'] and 'absent' in result['missing_reasons']['broken']
    with pytest.raises(ValueError, match='absent'):
        plan(home, skill='broken')
    install(home, 'absent')
    assert 'broken' in plan(home, 'review')['skills']


@pytest.mark.parametrize('policy', [{'required': ['tool']}, {'conditional': {'tool': ['review']}}])
def test_trigger_cannot_downgrade_mandatory_skill(home, policy):
    group(home, requires={'tool': ['absent']}, optional_triggers={'tool': ['review']}, **policy)
    install(home, 'tool')
    with pytest.raises(ValueError, match='absent'):
        plan(home, 'review')


@pytest.mark.parametrize('requires,error', [
    ({'extra': ['hub-sessions']}, '관리 스킬'),
    ({'extra': ['base'], 'base': ['extra']}, '순환'),
])
def test_optional_branches_keep_guards(home, requires, error):
    group(home, optional_triggers={'extra': ['review']}, requires=requires)
    install(home, 'extra')
    with pytest.raises(ValueError, match=error):
        plan(home, 'review')


def test_exclusions_apply_to_new_rules(home):
    write(home / 'catalog/global.json', {'exclude': ['hidden']})
    group(home, optional_triggers={'hidden': ['review'], 'humanizer': ['review']})
    install(home, 'hidden')
    install(home, 'humanizer')
    result = plan(home, 'review')
    assert set(result['skills']) == {'hub-sample', 'base'}
    assert result['matched'] == result['missing'] == ['humanizer']
    assert '제외' in result['missing_reasons']['humanizer']


@pytest.mark.parametrize('bad', [[], {'../escape': ['x']}, {'tool': 'x'}, {'tool': []},
                                 {'tool': [None]}, {'tool': ['  ']}])
@pytest.mark.parametrize('local', [True, False])
def test_invalid_group_rules_fail_before_selection(home, bad, local):
    settings = group(home)
    if local:
        settings = home / '.lanekeeper/groups/sample.json'
    write(settings, {'optional_triggers': bad})
    with pytest.raises(ValueError, match='잘못된 그룹'):
        plan(home, 'x')
