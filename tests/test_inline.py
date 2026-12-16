import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk_inline  # noqa: E402


def skill(root, name, data):
    path = root / name / 'SKILL.md'
    path.parent.mkdir(parents=True)
    path.write_bytes(data)
    return str(path)


def test_selected_bundle_only(tmp_path):
    body = '  # 개발\r\n원문 그대로  \r\n'
    data = body.encode()
    path = skill(tmp_path, 'hub-dev', data)
    skill(tmp_path, 'hub-other', b'unselected')
    skills = {'hub-dev': path, 'dev': skill(tmp_path, 'dev', b'individual'),
              'hub-sessions': skill(tmp_path, 'hub-sessions', b'management')}
    digest = hashlib.sha256(data).hexdigest()
    meta = lk_inline.describe(skills)
    assert meta == {'hub-dev': {'path': path, 'sha256': digest, 'bytes': len(data)}}
    prompt = lk_inline.render(skills, json.loads(json.dumps(meta)))
    assert prompt.index('BEGIN') < prompt.index(path) < prompt.index(body) < prompt.index('END')
    assert digest in prompt and 'SHA256' in prompt
    assert 'already read' in prompt and 'shub show' in prompt and 'discovery' in prompt
    assert all(word not in prompt for word in ('unselected', 'individual', 'management'))


def test_byte_limits_in_selection_order(tmp_path):
    skills = {name: skill(tmp_path, name, content) for name, content in [
        ('hub-big', b'x' * 4097), ('hub-z', '한'.encode() * 1365 + b'!'),
        ('hub-y', b'y' * 4096), ('hub-a', b'overflow')]}
    meta = lk_inline.describe(skills)
    assert list(meta) == ['hub-z', 'hub-y']
    assert sum(row['bytes'] for row in meta.values()) == 8192
    prompt = lk_inline.render(skills, meta)
    assert prompt.index('한') < prompt.index('y' * 4096)
    assert 'overflow' not in prompt and 'hub-big' not in prompt


def test_abnormal_files_keep_path_fallback(tmp_path):
    skills = {name: skill(tmp_path, name, content) for name, content in [
        ('hub-empty', b''), ('hub-space', b'  \n'), ('hub-invalid', b'\xff'),
        ('hub-binary', b'abc\0def'), ('hub-long', '한'.encode() * 1366)]}
    for name in ('hub-missing', 'hub-dir'):
        path = tmp_path / name / 'SKILL.md'
        path.parent.mkdir()
        skills[name] = str(path)
    Path(skills['hub-dir']).mkdir()
    skills['hub-wrong'] = skill(tmp_path, 'regular', b'not a bundle')
    skills['hub-bad'] = 'bad\0path'
    skills['hub-up'] = str(tmp_path / 'hub-dir' / '..' / 'hub-up' / 'SKILL.md')
    skill(tmp_path, 'hub-up', b'traversal')
    assert lk_inline.describe(skills) == {}
    assert lk_inline.render(skills, {}) == ''


@pytest.mark.skipif(os.name != 'posix', reason='POSIX FIFO and symlinks')
def test_posix_special_files(tmp_path):
    target = Path(skill(tmp_path, 'private', b'secret'))
    (tmp_path / 'hub-alias').symlink_to(target.parent, target_is_directory=True)
    link = tmp_path / 'hub-link' / 'SKILL.md'
    link.parent.mkdir()
    link.symlink_to(target)
    pipe = tmp_path / 'hub-pipe' / 'SKILL.md'
    pipe.parent.mkdir()
    os.mkfifo(pipe)
    assert lk_inline.describe({'hub-alias': str(tmp_path / 'hub-alias' / 'SKILL.md'),
                               'hub-link': str(link), 'hub-pipe': str(pipe)}) == {}


@pytest.mark.parametrize('source', [
    r'C:relative', r'\rooted', r'\\server\share', r'\\?\C:\folder', r'\\.\C:\folder',
    r'C:\folder\..', r'C:\folder.', 'C:\\folder ', r'C:\folder:stream', r'C:\NUL.txt',
])
def test_windows_unsafe_paths(source):
    path = PureWindowsPath(source) / 'hub-dev' / 'SKILL.md'
    assert not lk_inline._safe_windows_path(path)


@pytest.mark.skipif(os.name != 'nt', reason='Windows native file handles')
def test_windows_inline_and_reject_junction_swap(tmp_path):
    import _winapi

    root = tmp_path / '작업 폴더'
    body = 'Windows 원문\r\n'
    source = skill(root, 'hub-dev', body.encode())
    skills = {'hub-dev': source}
    meta = lk_inline.describe(skills)
    assert meta['hub-dev']['bytes'] == len(body.encode())
    assert body in lk_inline.render(skills, meta)

    # Point to exactly the same bytes. A digest check alone cannot detect this.
    moved = root.rename(tmp_path / 'moved')
    _winapi.CreateJunction(str(moved), str(root))
    try:
        assert lk_inline.describe(skills) == {}
        with pytest.raises(ValueError):
            lk_inline.render(skills, meta)
    finally:
        root.rmdir()


@pytest.mark.skipif(os.name != 'nt', reason='Windows file reparse point')
def test_windows_reject_file_symlink(tmp_path):
    target = skill(tmp_path, 'private', b'private')
    link = tmp_path / 'hub-link' / 'SKILL.md'
    link.parent.mkdir()
    try:
        link.symlink_to(target)
    except OSError as exc:
        if exc.winerror == 1314:
            pytest.skip('Creating a file symlink requires Windows developer mode or privilege')
        raise
    assert lk_inline.describe({'hub-link': str(link)}) == {}


def test_never_open_regular_skills_or_metadata_paths(tmp_path, monkeypatch):
    regular = skill(tmp_path, 'regular', b'private')
    foreign = skill(tmp_path, 'hub-foreign', b'private')
    skills = {'regular': regular}
    forged = lk_inline.describe({'hub-foreign': foreign})
    monkeypatch.setattr(lk_inline, '_read', lambda *_: pytest.fail('unexpected file access'))
    assert lk_inline.describe(skills) == {}
    with pytest.raises(ValueError):
        lk_inline.render(skills, forged)


@pytest.mark.parametrize('change', ['content', 'removed', 'replaced', 'added', 'missing',
                                    'path', 'sha256', 'bytes', 'extra', 'foreign', 'type'])
def test_reject_stale_or_forged_metadata(tmp_path, change):
    path = skill(tmp_path, 'hub-dev', b'a')
    skills = {'hub-dev': path}
    meta = lk_inline.describe(skills)
    if change == 'content':
        Path(path).write_bytes(b'b')
    elif change == 'removed':
        skills.clear()
    elif change == 'replaced':
        skills['hub-dev'] = skill(tmp_path / 'other', 'hub-dev', b'a')
    elif change == 'added':
        skills['hub-new'] = skill(tmp_path, 'hub-new', b'new')
    elif change == 'missing':
        meta.clear()
    elif change == 'foreign':
        meta['hub-new'] = dict(meta['hub-dev'], path=skill(tmp_path, 'hub-new', b'a'))
    elif change == 'type':
        meta = None
    else:
        meta['hub-dev'][change] = True if change == 'bytes' else 'forged'
    with pytest.raises(ValueError):
        lk_inline.render(skills, meta)
