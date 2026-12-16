"""Execution modes use local evidence, without changing routing or engine permissions."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk  # noqa: E402
import lk_skills as sk  # noqa: E402


CODE = ('아래 Python 코드에서 첫 값이 남는 원인을 찾아줘.\n'
        'rows = {}\nfor r in data:\n    rows.setdefault(r["id"], r["v"])\n'
        '제공된 코드만으로 판단해. 최종 답은 JSON 객체 하나로만 줘.')
LOG = '현재 폴더의 runs.csv를 읽고 batch별 마지막 attempt의 rows를 집계해 줘.'
DOC = 'chan-humanizer 스킬을 읽고 다음 문장을 자연스러운 한국어로 교정해 줘. “완료하였습니다.”'
BODY = 'PRIVATE BUNDLE CONTENT'


@pytest.fixture
def hub(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    monkeypatch.delenv('LANEKEEPER_ROUTED_HUB', raising=False)
    monkeypatch.setattr(sk, 'embed', lambda *args: pytest.fail('Unexpected embedding request'))
    for name in ['hub-development', 'hub-document', 'codebase-memory', 'git-message',
                 'chan-humanizer', 'officecli', 'prerequisite']:
        path = tmp_path / '.claude/skills' / name / 'SKILL.md'
        path.parent.mkdir(parents=True)
        path.write_text(BODY if name.startswith('hub-') else 'INDIVIDUAL BODY', encoding='utf-8')
    return tmp_path


def plan(hub, category='development', task=None, message=None, engine=None):
    args = SimpleNamespace(category=category, skill=[], task=task, message=message, engine=engine)
    return sk.plan(args, hub, preview=True)


@pytest.mark.parametrize('category,text,mode', [
    ('development', CODE, 'direct'),
    ('development', '아래 코드 보고 정답만 출력해.\nprint(1 + 2)', 'direct'),
    ('development', 'Use only this code. What is the output?\nconsole.log(2+3)', 'direct'),
    ('development', LOG, 'focused'),
    ('document', DOC, 'focused'),
    ('document', '문장 교정', 'focused'),
    ('development', '제공한 코드만 보고 오류 원인을 설명해 줘', 'standard'),
    ('development', '오류 원인을 찾아줘.\nrows = {}', 'standard'),
    ('development', CODE + ' 저장소의 호출자도 확인해.', 'standard'),
    ('development', CODE + ' app.py에 수정해 줘.', 'standard'),
    ('development', CODE + ' 테스트도 실행해 줘.', 'standard'),
    ('development', CODE + ' 커밋 메시지도 작성해 줘.', 'standard'),
    ('development', LOG + ' 집계 코드 수정도 부탁해.', 'standard'),
    ('development', 'a.csv와 b.csv를 집계해 줘.', 'standard'),
    ('document', '문장 교정 후 제안서 작성', 'standard'),
    ('development', None, 'standard'),
])
def test_local_mode(hub, category, text, mode):
    profile = plan(hub, category, task=text)
    assert profile['execution_mode'] == mode and profile['mode_reason']
    assert 'Execution mode: ' + mode in sk.prompt(profile)


def test_assignment_is_local_and_summary_cannot_supply_missing_code(hub, monkeypatch):
    seen = []
    monkeypatch.setattr(sk, 'classify', lambda cfg, task, cwd: seen.append(task) or 'development')
    profile = plan(hub, None, '파이썬 질문', CODE)
    assert seen == ['파이썬 질문'] and profile['execution_mode'] == 'direct'
    assert plan(hub, task=CODE, message='오류 원인 확인')['execution_mode'] == 'standard'
    assert plan(hub, task='저장소 수정', message=CODE)['execution_mode'] == 'standard'


def test_direct_inline_and_fallback(hub, capsys):
    assert lk.main(['skills', 'explain', '--hub', str(hub), '--category', 'development', '--task', CODE]) == 0
    output = capsys.readouterr().out
    profile = json.loads(output)
    assert BODY not in output and CODE not in output
    meta = profile['inline_bundles']['hub-development']
    prompt = sk.prompt(profile)
    assert prompt.count(BODY) == 1 and meta['sha256'] in prompt
    assert 'Read the matching bundle first' not in prompt and 'INDIVIDUAL BODY' not in prompt
    assert 'Skip tools' in prompt and 'code graph first' in prompt
    assert '코드 그래프에서 변경 지점과 호출자를 확인한다.' not in prompt
    Path(meta['path']).write_text(BODY * 300, encoding='utf-8')
    profile = plan(hub, task=CODE)
    assert profile['inline_bundles'] == {}
    prompt = sk.prompt(profile)
    assert BODY not in prompt and 'Read the matching bundle first' in prompt and json.dumps(meta['path'], ensure_ascii=False) in prompt


def test_inline_group_workflow_is_given_once_and_scoped(hub):
    path = hub / '.claude/skills/hub-development/SKILL.md'
    workflow = sk.group_defaults('development')['instructions']
    path.write_text(BODY + '\n' + workflow + '\n', encoding='utf-8')
    profile = plan(hub, message=CODE)
    prompt = sk.prompt(profile)
    assert prompt.count(workflow) == 1 and profile['mode_reason'] in prompt
    assert 'only to actual codebase investigation or changes' in prompt
    assert 'code graph first' in prompt
    assert 'git-message' in plan(hub, message=CODE + ' 커밋 메시지도 작성해 줘.')['required']


def test_required_skills_prerequisites_and_engine(hub):
    cfg = sk.load(Path(sk.__file__).with_name('skill-profiles.json'))
    cfg['requires']['chan-humanizer'] = ['prerequisite']
    sk.location().parent.mkdir()
    sk.location().write_text(json.dumps(cfg), encoding='utf-8')
    profile = plan(hub, 'document', message=DOC, engine='antigravity')
    assert profile['execution_mode'] == 'focused'
    assert profile['required'] == ['chan-humanizer'] and 'prerequisite' in profile['skills']
    assert 'Required skills: chan-humanizer' in sk.prompt(profile)
    assert 'Wait for the hub assignment' not in sk.prompt(profile)
    with pytest.raises(ValueError, match='codex'):
        plan(hub, 'document', message=DOC + ' PPTX', engine='antigravity')
    Path(profile['skills']['prerequisite']).unlink()
    with pytest.raises(ValueError, match='prerequisite'):
        plan(hub, 'document', message=DOC)


def test_individual_management_and_compound(hub):
    args = SimpleNamespace(category=None, skill=['codebase-memory'], task=None)
    profile = sk.plan(args, hub)
    assert list(profile['skills']) == args.skill and profile['execution_mode'] == 'standard'
    management = sk.plan(None, hub, management=True)
    assert 'execution_mode' not in management and 'inline_bundles' not in management
    assert 'Execution mode' not in sk.prompt(management) and 'hub-sessions' in sk.prompt(management)
    args.skill, args.task = [], '인증 서비스 수정 후 결제 모듈 조사'
    result = sk.plan(args, hub, preview=True)
    assert result['execution_mode'] == 'orchestrated' and BODY not in json.dumps(result)
    first, second = result['tasks']
    assert first['execution_mode'] == second['execution_mode'] == 'standard'
    assert second['depends_on'] == [first['id']] and second['read_only']
    with pytest.raises(ValueError, match='복합 요청'):
        sk.plan(args, hub)


@pytest.mark.parametrize('engine', ['claude', 'codex'])
def test_spawn_records_mode_without_bundle_body(hub, monkeypatch, engine):
    prompts = []

    def claude(args, cwd=None):
        if args[0] == 'agents':
            return 0, '[]', ''
        prompts.append(args[-1])
        return 0, 'backgrounded · abcd1234 · test', ''

    def start(path, first):
        state = lk.lk_codex.load(path)
        assert BODY not in json.dumps(state)
        prompts.append(state['instructions'] + '\n\n' + first)

    monkeypatch.setattr(lk.lk_codex, 'start', start)
    monkeypatch.setattr(lk.shutil, 'which', lambda name: name)
    monkeypatch.setattr(lk, 'paseo_rows', lambda *args, **kwargs: [])
    argv = ['spawn', '--name', 'task-T20261216-24-mode', '--engine', engine, '--category', 'development',
            '--hub', str(hub), '--cwd', str(hub), '--read-only']
    argv += ['--message' if engine == 'codex' else '--task', CODE]
    assert lk.main(argv, claude=claude) == 0
    [prompt] = prompts
    assert prompt.count(BODY) == 1 and 'Execution mode: direct' in prompt
    record = (hub / '.lanekeeper/tasks/T-20261216-24.json').read_text(encoding='utf-8')
    assert BODY not in record
    session = json.loads(record)['sessions'][0]
    assert session['read_only'] and session['skill_profile']['execution_mode'] == 'direct'


def catalog_group(hub, *, category='sample', defaults='없음', optional='없음', installed=(),
                  layout='preferences', policy=None, dependencies=None):
    root = hub / 'catalog'
    bundle = root / layout / ('hub-' + category) / 'SKILL.md'
    bundle.parent.mkdir(parents=True)
    bundle.write_text(f'{BODY}\n기본 후보 — {defaults}\n선택 후보 — {optional}\n', encoding='utf-8')
    for name in installed:
        path = root / 'capabilities' / name / 'SKILL.md'
        path.parent.mkdir(parents=True)
        path.write_text(name, encoding='utf-8')
    (root / 'routes.json').write_text('{}')
    (root / 'dependencies.json').write_text(json.dumps(dependencies or {}))
    if policy:
        (root / 'groups').mkdir()
        (root / 'groups' / (category + '.json')).write_text(json.dumps(policy))
    sk.init(root)
    return bundle


def test_preferences_match_before_filling_available_slots(hub):
    tools = ['tool-%d' % i for i in range(8)]
    catalog_group(hub, optional=' '.join(tools + ['absent']), installed=tools,
                  dependencies={'tool-7': {'requires': ['prerequisite']}})
    matched = plan(hub, 'sample', message='TOOL-7 사용')
    assert set(matched['skills']) == {'hub-sample', 'tool-7', 'prerequisite'}
    assert matched['matched'] == ['tool-7'] and not matched['missing']
    unavailable = plan(hub, 'sample', task='absent 사용')
    assert list(unavailable['skills']) == ['hub-sample'] and unavailable['missing'] == ['absent']
    profile = plan(hub, 'sample')
    assert len(profile['skills']) == 6 and 'hub-sample' in profile['skills']
    assert profile['missing'] == ['absent'] and not profile['matched']
    if 'tool-7' in profile['skills']:
        assert 'prerequisite' in profile['skills']


@pytest.mark.parametrize('defaults,optional,missing', [
    ('없음', '없음', []),
    ('없음', 'external-cli plugin-x', ['external-cli', 'plugin-x']),
    ('external-cli', '없음', ['external-cli']),
])
def test_registered_preferences_can_supply_only_instructions(hub, capsys, defaults, optional, missing):
    bundle = catalog_group(hub, defaults=defaults, optional=optional)
    capsys.readouterr()
    assert lk.main(['skills', 'explain', '--hub', str(hub), '--category', 'sample']) == 0
    profile = json.loads(capsys.readouterr().out)
    assert profile['skills'] == {'hub-sample': str(bundle)}
    assert profile['missing'] == missing and BODY not in json.dumps(profile)
    prompt = sk.prompt(profile)
    assert prompt.count(BODY) == 1 and 'Verify access before using' in prompt
    assert all(name in prompt.split('--- BEGIN')[0] for name in missing)


@pytest.mark.parametrize('case', ['bundles', 'installed', 'unregistered', 'mismatched', 'missing', 'individual'])
def test_bundle_only_exception_is_bound_to_registration(hub, case):
    bundle = catalog_group(hub, layout='bundles' if case == 'bundles' else 'preferences', defaults='missing-tool')
    cfg = sk.load(sk.location())
    if case == 'installed':
        del cfg['categories']['sample']['bundle']
        del cfg['catalog']
        local = hub / '.claude/skills/hub-sample/SKILL.md'
        local.parent.mkdir()
        local.write_text('installed')
    elif case == 'unregistered':
        del cfg['categories']['sample']['bundle']
    elif case == 'mismatched':
        other = bundle.parent.with_name('hub-other') / 'SKILL.md'
        other.parent.mkdir()
        other.write_text('wrong group')
        cfg['categories']['sample']['bundle'] = str(other)
    elif case == 'missing':
        bundle.unlink()
    sk.location().write_text(json.dumps(cfg))
    with pytest.raises(ValueError, match='사용할 수 있는 작업 스킬이 없다'):
        if case == 'individual':
            sk.plan(SimpleNamespace(category=None, task=None, skill=['hub-sample']), hub)
        else:
            plan(hub, 'sample')


@pytest.mark.parametrize('policy,optional,dependencies,reason', [
    ({'required': ['required-tool']}, '없음', {}, 'required-tool'),
    ({'conditional': {'format-tool': ['format']}}, 'format-tool', {}, 'format-tool'),
    ({}, 'tool', {'tool': {'requires': ['missing-base']}}, 'missing-base'),
    ({}, 'hub-sessions', {}, '관리 스킬'),
])
def test_preferences_do_not_bypass_guards(hub, policy, optional, dependencies, reason):
    catalog_group(hub, policy=policy, optional=optional, installed=['tool'], dependencies=dependencies)
    with pytest.raises(ValueError, match=reason):
        plan(hub, 'sample', task='format')


def test_large_development_group_selects_requested_stages(hub, monkeypatch):
    stages = ['brainstorming', 'writing-plans', 'using-git-worktrees', 'executing-plans',
              'test-driven-development', 'finishing-a-development-branch']
    catalog_group(hub, category='development', defaults=' '.join(['codebase-memory', *stages]),
                  installed=stages)
    profile = plan(hub, task='코드 구조 분석')
    assert set(profile['skills']) == {'hub-development', 'codebase-memory'}
    profile = plan(hub, task='격리 작업 계획과 테스트, 커밋')
    assert set(profile['skills']) == {'hub-development', 'codebase-memory', 'writing-plans',
                                     'using-git-worktrees', 'test-driven-development', 'git-message'}
    assert profile['required'] == ['git-message']
    monkeypatch.setattr(sk, 'graph_order', lambda names, *_: names[::-1])
    profile = plan(hub, task='기획 계획 격리 구현 테스트 병합 커밋')
    assert len(profile['skills']) == 6
    assert {'git-message', 'hub-development', 'codebase-memory'} <= profile['skills'].keys()
