"""Exercise skills sync against an editable checkout and offline GitHub archives."""
import io
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk  # noqa: E402
import lk_catalog  # noqa: E402
import lk_skills as sk  # noqa: E402


def write(root, name, content):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')


@pytest.fixture(params=['local', 'github'])
def catalog(request, tmp_path, monkeypatch):
    home = tmp_path / 'home'
    for key in ('HOME', 'USERPROFILE'):
        monkeypatch.setenv(key, str(home))
    for key in ('LANEKEEPER_HUB_DIR', 'LANEKEEPER_ROUTED_HUB'):
        monkeypatch.delenv(key, raising=False)
    root = tmp_path / 'repo'
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    write(root, 'preferences/hub-development/SKILL.md', '기본 후보 — tool')
    write(root, 'preferences/hub-before/SKILL.md', '기본 후보 — old')
    write(root, 'preferences/hub-removed/SKILL.md', '기본 후보 — obsolete')
    write(root, 'groups/before.json', '{"model":"original"}')
    for skill in ('tool', 'old', 'obsolete', 'base'):
        write(root, f'capabilities/{skill}/SKILL.md', skill)
    write(root, 'references/routes.json', json.dumps({
        '@development': ['old route'], '@before': ['before'], '@removed': ['obsolete'],
    }))
    write(root, 'references/dependencies.json', json.dumps({
        'tool': {'requires': ['base']}, 'old': {'requires': ['base']},
    }))

    source = str(root)
    if request.param == 'github':
        source = 'https://github.com/example/catalog'

        def download(url):
            assert url == source
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as archive:
                for file in sorted(root.rglob('*')):
                    relative = file.relative_to(root)
                    if relative.parts[0] != '.git' and file.is_file():
                        archive.writestr('repo-HEAD/' + relative.as_posix(), file.read_bytes())
            return buf.getvalue()

        monkeypatch.setattr(lk_catalog, '_download', download)
    assert lk.main(['skills', 'init', '--catalog', source]) == 0
    return root


def test_sync_replaces_catalog_entries_and_preserves_user_settings(catalog, tmp_path):
    path = sk.location()
    cfg = sk.load(path)
    previous = Path(cfg['catalog'])
    cfg['categories']['mine'] = dict(description='mine', skills=['tool'])
    cfg['keywords']['development'].append('personal')
    cfg['requires']['tool'].append('personal-base')
    cfg['embedding']['threshold'] = 0.8
    path.write_text(json.dumps(cfg), encoding='utf-8')
    write(path.parent, 'groups/before.json', '{"model":"mine"}')
    write(Path.home(), '.agents/skills/personal-base/SKILL.md', 'user')

    (catalog / 'preferences/hub-before').rename(catalog / 'preferences/hub-after')
    (catalog / 'groups/before.json').rename(catalog / 'groups/after.json')
    (catalog / 'capabilities/old').rename(catalog / 'capabilities/new')
    write(catalog, 'preferences/hub-after/SKILL.md', '기본 후보 — new')
    write(catalog, 'preferences/hub-added/SKILL.md', '기본 후보 — added')
    write(catalog, 'capabilities/added/SKILL.md', 'added')
    for folder in ('preferences/hub-removed', 'capabilities/obsolete', 'capabilities/base'):
        (catalog / folder / 'SKILL.md').unlink()
    write(catalog, 'references/routes.json', json.dumps({
        '@development': ['new route'], '@after': ['after'], '@added': ['added'],
    }))
    write(catalog, 'references/dependencies.json', '{"new":{"requires":["added"]}}')
    assert lk.main(['skills', 'sync']) == 0
    cfg = sk.load(path)
    for key in ('categories', 'keywords'):
        assert not {'before', 'removed'} & cfg[key].keys()
        assert {'after', 'added'} <= cfg[key].keys()
    assert cfg['categories']['mine']['skills'] == ['tool']
    assert cfg['embedding']['threshold'] == 0.8
    assert (path.parent / 'groups/before.json').read_bytes() == b'{"model":"mine"}'
    assert 'old route' not in cfg['keywords']['development']
    assert {'personal', 'new route', '기능 구현'} <= set(cfg['keywords']['development'])
    assert 'old' not in cfg['requires']
    assert cfg['requires']['tool'] == ['personal-base']
    files = sk.skill_files(cfg, tmp_path, False)
    assert not {'old', 'obsolete', 'base', 'hub-before', 'hub-removed'} & files.keys()
    plan = sk.plan(SimpleNamespace(category='after', skill=[], task=None), tmp_path)
    assert set(plan['skills']) == {'hub-after', 'new', 'added'}
    assert plan['model'] == 'original'
    if 'catalog_url' in cfg:
        assert previous != Path(cfg['catalog'])
        assert (previous / 'capabilities/old/SKILL.md').read_bytes() == b'old'
    assert lk.main(['skills', 'sync']) == 0
    assert sk.load(path) == cfg


def test_legacy_profile_and_personal_entries_also_listed_by_catalog(catalog):
    path = sk.location()
    cfg = sk.load(path)
    cfg.pop('catalog_keywords', None)
    cfg['keywords']['development'].append('route')
    cfg['requires']['tool'].append('personal-base')
    path.write_text(json.dumps(cfg), encoding='utf-8')

    write(catalog, 'references/routes.json', '{"@development":["route","route","temporary"]}')
    write(catalog, 'references/dependencies.json', '{"tool":{"requires":["personal-base"]}}')
    assert lk.main(['skills', 'sync']) == 0
    words = sk.load(path)['keywords']['development']
    assert words.count('route') == 1 and 'old route' not in words

    write(catalog, 'references/routes.json', '{}')
    write(catalog, 'references/dependencies.json', '{}')
    assert lk.main(['skills', 'sync']) == 0
    cfg = sk.load(path)
    assert 'route' in cfg['keywords']['development']
    assert 'temporary' not in cfg['keywords']['development']
    assert cfg['requires']['tool'] == ['personal-base']


def test_invalid_update_keeps_published_profile(catalog):
    path = sk.location()
    before = path.read_bytes()
    snapshots = set(path.parent.glob('catalog-*'))
    write(catalog, 'preferences/hub-added/SKILL.md', '기본 후보 — tool')
    write(catalog, 'references/dependencies.json', '{"tool":{"requires":"invalid"}}')
    assert lk.main(['skills', 'sync']) == 2
    assert path.read_bytes() == before
    assert set(path.parent.glob('catalog-*')) == snapshots
    assert not (path.parent / 'groups/added.json').exists()
