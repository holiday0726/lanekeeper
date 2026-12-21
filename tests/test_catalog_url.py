"""Offline catalog integration tests. Never contact GitHub or the user's skill roots."""
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
from types import SimpleNamespace
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk  # noqa: E402
import lk_catalog  # noqa: E402
import lk_skills as sk  # noqa: E402

URL = 'https://github.com/example/sample-hub.git'


def catalog(version='first'):
    files = {
        'preferences/hub-development/SKILL.md': '# 개발\n기본 후보 — local tool\n선택 후보 — git-message',
        'preferences/local/SKILL.md': version,
        'preferences/git-message/SKILL.md': 'commit',
        'capabilities/base/SKILL.md': 'prerequisite',
        'references/routes.json': json.dumps({'@development': [version]}),
        'references/dependencies.json': json.dumps({'tool': {'requires': ['base']}}),
        'groups/development.json': json.dumps(dict(engine='codex', model=version,
                                                   instructions='read {catalog}/references')),
        'external.json': json.dumps({'skills': [dict(name='tool', repo='https://github.com/org/repo.git',
                                                     subpath='.', ref='a' * 40)]}),
        'preferences/hub-nipa/SKILL.md': '기본 후보 — nipa',
        'preferences/nipa/SKILL.md': 'private',
        'capabilities/nipa/SKILL.md': 'private',
        'groups/nipa.json': '{}',
        'lk_capabilities.py': 'raise AssertionError("catalog code ran")',
    }
    return files


def archive(files, extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr('repo-HEAD/' + name, data)
        if extra:
            z.writestr(extra, 'outside')
    return buf.getvalue()


@pytest.fixture
def remote(tmp_path, monkeypatch):
    home = tmp_path / 'clean'
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.delenv('LANEKEEPER_ROUTED_HUB', raising=False)
    state = SimpleNamespace(body=archive(catalog()), status=200, calls=[], installs=[], caches=[])

    class Connection:
        def __init__(self, host, timeout):
            assert host == 'codeload.github.com' and timeout > 0

        def request(self, method, path, **kwargs):
            assert method == 'GET' and kwargs['headers'] == {'User-Agent': 'LaneKeeper'}
            state.calls.append(path)

        def getresponse(self):
            response = io.BytesIO(state.body)
            response.status = state.status
            return response

        def close(self):
            pass

    def install(root, cache):
        state.installs.append(root)
        state.caches.append(cache)
        rows = json.loads((root / 'external.json').read_text())['skills']
        assert [row['name'] for row in rows] == ['tool']
        output = cache / 'installed'
        if output.exists():
            return output
        (output / 'tool').mkdir(parents=True)
        (output / 'tool/SKILL.md').write_text('external')
        return output

    monkeypatch.setattr(lk_catalog.http.client, 'HTTPSConnection', Connection)
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **kw: pytest.fail('unexpected subprocess'))
    monkeypatch.setitem(sys.modules, 'lk_capabilities', SimpleNamespace(install=install))
    return state


def test_new_device_sync_and_user_settings(remote, tmp_path):
    assert lk.main(['skills', 'init', '--catalog', URL]) == 0
    path = sk.location()
    cfg = sk.load(path)
    old = Path(cfg['catalog'])
    assert remote.installs == [old]
    assert 'nipa' not in cfg['categories']
    assert not (path.parent / 'groups/nipa.json').exists()
    assert '기능 구현' in cfg['keywords']['development']
    assert 'first' in cfg['keywords']['development']
    args = SimpleNamespace(category='development', skill=[], task=None)
    plan = sk.plan(args, tmp_path)
    assert set(plan['skills']) == {'hub-development', 'local', 'base', 'tool'}
    assert plan['engine'] == 'codex' and plan['model'] == 'first'
    assert plan['instructions'] == 'read %s/references' % old
    assert Path(plan['skills']['local']).read_text() == 'first'
    assert Path(plan['skills']['tool']).read_text() == 'external'
    files = sk.skill_files(cfg, tmp_path, False)
    assert 'git-message' in files and not {'nipa', 'hub-nipa'} & files.keys()
    assert 'local' not in sk.skill_files(cfg, tmp_path, True)
    assert len(remote.calls) == 1
    assert lk.main(['skills', 'init', '--catalog', URL]) == 2
    assert len(remote.calls) == 1

    group = path.parent / 'groups/development.json'
    group.write_text('{"model":"mine","instructions":"{catalog}/custom"}')
    cfg['categories']['mine'] = dict(description='my group', skills=['local'])
    cfg['keywords']['development'].append('my keyword')
    cfg['embedding']['threshold'] = 0.9
    path.write_text(json.dumps(cfg))
    user = Path.home() / '.agents/skills/tool/SKILL.md'
    user.parent.mkdir(parents=True)
    user.write_text('user')
    remote.body = archive(catalog('second'))
    assert lk.main(['skills', 'sync']) == 0
    assert remote.calls == ['/example/sample-hub/zip/HEAD'] * 2
    assert remote.caches == [path.parent / 'capabilities'] * 2
    cfg = sk.load(path)
    assert Path(cfg['catalog']) != old and (old / 'preferences/local/SKILL.md').read_text() == 'first'
    assert 'mine' in cfg['categories'] and cfg['embedding']['threshold'] == 0.9
    assert {'my keyword', 'second', '기능 구현'} <= set(cfg['keywords']['development'])
    assert group.read_text() == '{"model":"mine","instructions":"{catalog}/custom"}'
    plan = sk.plan(args, tmp_path)
    assert plan['model'] == 'mine' and plan['instructions'] == cfg['catalog'] + '/custom'
    assert Path(plan['skills']['local']).read_text() == 'second'
    assert Path(plan['skills']['tool']) == user


def test_local_new_layout_and_legacy_metadata(remote, tmp_path):
    root = tmp_path / 'trusted'
    for name, data in catalog().items():
        file = root / (Path(name).name if name.startswith('references/') else name)
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(data, encoding='utf-8')
    sk.init(root)
    sk.init(None, sync=True)
    assert remote.calls == [] and remote.installs == [root, root]
    assert sk.group_defaults('development')['instructions'] == 'read %s/references' % root
    files = sk.skill_files(sk.load(sk.location()), tmp_path, False)
    assert files['local'] == root / 'preferences/local/SKILL.md'
    assert files['base'] == root / 'capabilities/base/SKILL.md'
    assert 'hub-nipa' not in files


@pytest.mark.parametrize('url', [
    'http://github.com/x/y', 'ssh://git@github.com/x/y', 'git@github.com:x/y.git',
    'https://github.com.evil/x/y', 'https://secret@github.com/x/y', 'https://github.com:443/x/y',
    'https://github.com/x/y?token=secret', 'https://github.com/x/y#secret',
    'https://github.com/x/..', 'https://github.com/x/%2e%2e', 'https://github.com/x/y/tree/main',
    'https://github.com/x/y\n', 'file:///tmp/secret', '//secret@github.com/x/y',
])
def test_reject_non_github_or_credentials(remote, url, capsys):
    assert lk.main(['skills', 'init', '--catalog', url]) == 2
    assert not remote.calls and not sk.location().exists()
    assert 'secret' not in capsys.readouterr().err


@pytest.mark.parametrize('bad', ['../escaped', 'repo-HEAD/../../escaped', 'repo-HEAD/..\\escaped',
                                 '/absolute', 'repo-HEAD/C:/escaped', 'other/root', 'link', 'fifo'])
def test_unsafe_zip_rejected(remote, bad):
    if bad in ('link', 'fifo'):
        member = zipfile.ZipInfo('repo-HEAD/alias')
        member.external_attr = (stat.S_IFLNK if bad == 'link' else stat.S_IFIFO) << 16
        bad = member
    remote.body = archive(catalog(), bad)
    assert lk.main(['skills', 'init', '--catalog', URL]) == 2
    assert not sk.location().exists() and not remote.installs


def test_failed_updates_keep_last_good_profile(remote, tmp_path, monkeypatch):
    sk.init(URL[:-4])
    profile = sk.location()
    before = {p: p.read_bytes() for p in profile.parent.rglob('*') if p.is_file()}
    for failure in ('redirect', 'broken zip', 'metadata', 'empty', 'policy', 'manifest', 'group', 'install'):
        files = catalog('bad')
        remote.status = 302 if failure == 'redirect' else 200
        if failure == 'metadata':
            files['references/routes.json'] = '[]'
        if failure == 'empty':
            del files['preferences/hub-development/SKILL.md']
        if failure == 'policy':
            files['global.json'] = '{"exclude":"private"}'
        if failure == 'manifest':
            files['global.json'] = '{"exclude":["private"]}'
            files['external.json'] = '{"skills":[{"name":null}]}'
        if failure == 'group':
            files['groups/development.json'] = '{"required":42}'
        if failure == 'install':
            def fail(root, cache):
                assert (cache / 'installed/tool/SKILL.md').read_text() == 'external'
                raise ValueError('failed install')
            monkeypatch.setattr(sys.modules['lk_capabilities'], 'install', fail)
        remote.body = b'broken' if failure == 'broken zip' else archive(files)
        assert lk.main(['skills', 'sync']) == 2, failure
        assert before == {p: p.read_bytes() for p in profile.parent.rglob('*') if p.is_file()}
        assert sk.skill_files(sk.load(profile), tmp_path, False)['local'].read_text() == 'first'


def test_no_automatic_nipa_or_remote_code(remote, tmp_path):
    data = catalog()
    manifest = json.loads(data['external.json'])
    manifest['skills'].append(dict(manifest['skills'][0], name='nipa-local'))
    data['external.json'] = json.dumps(manifest)
    data['preferences/hub-development/SKILL.md'] += '\n기본 후보 — nipa-local hub-nipa'
    remote.body = archive(data)
    sk.init(URL)
    cfg = sk.load(sk.location())
    assert len(remote.installs) == 1
    assert cfg['categories']['development']['skills'] == ['local', 'tool']
    assert not (Path(cfg['catalog']) / 'preferences/hub-nipa').exists()
    # Explicit local configuration remains available.
    cfg['categories']['nipa'] = dict(description='local', skills=['nipa-local'])
    sk.location().write_text(json.dumps(cfg))
    local = Path.home() / '.claude/skills/nipa-local/SKILL.md'
    local.parent.mkdir(parents=True)
    local.write_text('local only')
    sk.init(None, sync=True)
    plan = sk.plan(SimpleNamespace(category='nipa', task=None, skill=[]), tmp_path)
    assert plan['skills'] == {'nipa-local': str(local)}


def test_switch_back_to_local_preserves_custom_and_drops_remote(remote, tmp_path):
    files = catalog()
    files['preferences/hub-sample/SKILL.md'] = '기본 후보 — local'
    remote.body = archive(files)
    sk.init(URL)
    cfg = sk.load(sk.location())
    assert 'sample' in cfg['categories']
    cfg['requires']['tool'].append('custom')
    sk.location().write_text(json.dumps(cfg))
    root = tmp_path / 'local@host'
    folder = root / 'bundles/hub-local'
    folder.mkdir(parents=True)
    (folder / 'SKILL.md').write_text('기본 후보 — manual', encoding='utf-8')
    for key in ('routes', 'dependencies'):
        (root / (key + '.json')).write_text('{}')
    sk.init(root, sync=True)
    sk.init(None, sync=True)
    profile = sk.load(sk.location())
    assert len(remote.calls) == 1
    assert 'catalog_url' not in profile and 'capabilities' not in profile
    assert 'sample' not in profile['categories']
    assert 'local' in profile['categories']
    assert profile['requires']['tool'] == ['custom']


@pytest.mark.parametrize('limit', ['_MAX_ZIP', '_MAX_CONTENT', '_MAX_ENTRIES'])
def test_archive_limits(remote, monkeypatch, limit):
    import lk_catalog
    monkeypatch.setattr(lk_catalog, limit, 1)
    assert lk.main(['skills', 'init', '--catalog', URL]) == 2
    assert not sk.location().exists() and not remote.installs


def test_publish_failure_removes_new_groups(remote, monkeypatch):
    import lk_catalog
    sk.init(URL)
    path = sk.location()
    cfg = sk.load(path)
    files = catalog('updated')
    files['preferences/hub-added/SKILL.md'] = '기본 후보 — local'
    remote.body = archive(files)

    def fail(src, dest):
        raise OSError('profile write failed')

    monkeypatch.setattr(lk_catalog.os, 'replace', fail)
    assert lk.main(['skills', 'sync']) == 2
    assert sk.load(path) == cfg
    assert not (path.parent / 'groups/added.json').exists()
    assert list(path.parent.glob('catalog-*')) == [Path(cfg['catalog'])]


def test_single_bundle_without_external_skills(remote, tmp_path):
    remote.body = archive({
        'preferences/hub-proofread/SKILL.md': '# Proofread\n기본 후보 — spelling',
        'capabilities/spelling/SKILL.md': 'spelling',
        'references/routes.json': '{}',
        'references/dependencies.json': '{}',
    })
    sk.init('https://github.com/someone/proofreading')
    plan = sk.plan(SimpleNamespace(category='proofread', task=None, skill=[]), tmp_path)
    assert set(plan['skills']) == {'hub-proofread', 'spelling'}
    assert not remote.installs


@pytest.mark.parametrize('local', [False, True])
def test_global_exclusions_apply_to_catalog_only(remote, tmp_path, local):
    files = catalog()
    files.update({
        'global.json': json.dumps({'exclude': ['hub-nipa', 'Private', 'hidden', 'internal']}),
        'preferences/hub-private/SKILL.md': '기본 후보 — hidden',
        'groups/private.json': '{"engine":"codex"}',
        'preferences/hidden/SKILL.md': 'hidden',
        'capabilities/internal/SKILL.md': 'internal',
        'groups/development.json': json.dumps({'required': ['hidden'], 'conditional': {'internal': ['x']}}),
        'references/dependencies.json': json.dumps({'tool': {'requires': ['base', 'hidden']}}),
    })
    files['preferences/hub-development/SKILL.md'] += ' internal\n기본 후보 — hidden'
    manifest = json.loads(files['external.json'])
    manifest['skills'].append(dict(manifest['skills'][0], name='internal'))
    files['external.json'] = json.dumps(manifest)
    if local:
        source = tmp_path / 'local'
        for name, data in files.items():
            file = source / name
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_text(data, encoding='utf-8')
    else:
        source = URL
        remote.body = archive(files)
    sk.init(source)
    cfg = sk.load(sk.location())
    assert not {'nipa', 'private'} & cfg['categories'].keys()
    group = cfg['categories']['development']
    assert group['skills'] == ['local', 'tool'] and group['optional'] == ['git-message']
    assert cfg['requires']['tool'] == ['base']
    assert sk.group_defaults('development')['required'] == []
    assert sk.group_defaults('development')['conditional'] == {}
    assert sk.group_defaults('private')['engine'] == 'claude'
    assert not {'hidden', 'hub-private', 'internal', 'nipa', 'hub-nipa'} & sk.skill_files(cfg, tmp_path, False).keys()
    if local:
        assert (source / 'preferences/hidden/SKILL.md').is_file()
        assert (source / 'external.json').read_text() == files['external.json']
    user = Path.home() / '.agents/skills/hidden/SKILL.md'
    user.parent.mkdir(parents=True)
    user.write_text('my skill')
    assert sk.skill_files(cfg, tmp_path, False)['hidden'] == user


def test_unchanged_zip_reuses_snapshot_and_shared_cache_on_failure(remote, monkeypatch):
    sk.init(URL)
    profile = sk.location()
    first = sk.load(profile)
    root = Path(first['catalog'])
    cache = profile.parent / 'capabilities'
    marker = cache / 'previous-install'
    marker.write_text('keep')
    sk.init(None, sync=True)
    assert remote.installs == [root, root]
    assert remote.caches == [cache, cache]
    assert len(remote.calls) == 2
    assert list(profile.parent.glob('catalog-*')) == [root]
    assert sk.load(profile)['capabilities'] == first['capabilities']
    before = profile.read_bytes()

    def fail(source, cache_root):
        assert source == root and cache_root == cache
        raise ValueError('install failed')

    monkeypatch.setattr(sys.modules['lk_capabilities'], 'install', fail)
    assert lk.main(['skills', 'sync']) == 2
    assert profile.read_bytes() == before
    assert marker.read_text() == 'keep'
    assert (Path(first['capabilities']) / 'tool/SKILL.md').is_file()
    assert (root / 'preferences/local/SKILL.md').read_text() == 'first'


def test_unchanged_zip_repairs_modified_snapshot_without_overwriting_it(remote):
    sk.init(URL)
    path = sk.location()
    old = Path(sk.load(path)['catalog'])
    (old / 'preferences/local/SKILL.md').write_text('modified')
    sk.init(None, sync=True)
    new = Path(sk.load(path)['catalog'])
    assert (new / 'preferences/local/SKILL.md').read_text() == 'first'
    assert (old / 'preferences/local/SKILL.md').read_text() == 'modified'
