"""Install pinned external skills into an isolated, content-addressed cache."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile


_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*')
_REPO = re.compile(r'https://github\.com/[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/'
                   r'[A-Za-z0-9_.-]{0,99}[A-Za-z0-9_-]')
_SHA = re.compile(r'[0-9a-fA-F]{40}')
_RESERVED = re.compile(r'(?:\.git|con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[1-9¹²³]) *(?:\.|$)', re.I)
_LOCAL = ('local_only', 'localOnly', 'local-only')
_CHUNK = 1024 * 1024


def _safe(path):
    if not isinstance(path, str) or any(
            not part or part.endswith(('.', ' ')) or _RESERVED.match(part)
            or re.search(r'[\\:\x00-\x1f<>|"?*]', part) for part in path.split('/')):
        raise ValueError(f'Unsafe skill path: {path!r}')
    return path


def _kind(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        if stat.S_ISREG(info.st_mode):
            return 'file'
        if stat.S_ISDIR(info.st_mode):
            return 'dir'
    raise ValueError(f'Link or special file: {path}')


def _directory(path):
    for part in (*reversed(path.parents), path):
        if _kind(part) not in (None, 'dir'):
            raise ValueError(f'Expected directory: {part}')


def _optional(path):
    kind = _kind(path)
    if kind is None:
        return None
    if kind != 'file':
        raise ValueError(f'Expected regular file: {path}')
    return path.read_bytes()


def _catalog(root):
    _directory(root)
    manifest = _optional(root / 'external.json')
    policy = _optional(root / 'global.json')
    config = json.loads(manifest) if manifest is not None else {'skills': []}
    settings = json.loads(policy) if policy is not None else {}
    if not isinstance(config, dict) or not isinstance(config.get('skills'), list):
        raise ValueError('Expected a skills array in external.json')
    if not isinstance(settings, dict):
        raise ValueError('Expected an object in global.json')
    excluded = set()
    for key in ('exclude', *_LOCAL):
        names = settings.get(key, [])
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ValueError(f'Expected a list of names in global.json {key}')
        excluded.update(n.casefold() for n in names)

    digest = hashlib.sha256(b'lk-capabilities-v1')
    for data in (manifest, policy):
        digest.update(hashlib.sha256(data or b'').digest())
    groups = {}
    overlays = {}
    seen = set()
    _directory(root / 'overlays')
    for row in config['skills']:
        name = row.get('name') if isinstance(row, dict) else None
        if not isinstance(name, str) or not _NAME.fullmatch(_safe(name)) or name.casefold() in seen:
            raise ValueError(f'Invalid or duplicate skill name: {name!r}')
        seen.add(name.casefold())
        if name.casefold() in excluded or any(row.get(key) for key in _LOCAL):
            continue
        repo, ref, subpath = (row.get(k) for k in ('repo', 'ref', 'subpath'))
        url = repo[:-4] if isinstance(repo, str) and repo.endswith('.git') else repo
        if not isinstance(url, str) or not _REPO.fullmatch(url):
            raise ValueError(f'Expected a GitHub HTTPS repository for {name}')
        if not isinstance(ref, str) or not _SHA.fullmatch(ref):
            raise ValueError(f'Expected a 40-digit commit SHA for {name}')
        if subpath != '.':
            _safe(subpath)
        groups.setdefault((repo, ref.lower()), []).append((name, subpath))
        overlay = _optional(root / 'overlays' / (name + '.md'))
        if overlay is not None:
            overlays[name] = overlay
            digest.update(name.encode() + b'\0' + hashlib.sha256(overlay).digest())
    return digest.hexdigest(), groups, overlays


def _git(cwd, *args, data=b'', output=subprocess.PIPE):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.pop('SSH_ASKPASS', None)
    env.update(HOME=str(cwd.absolute()), GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_ALLOW_PROTOCOL='https', GIT_LITERAL_PATHSPECS='1', GIT_TERMINAL_PROMPT='0')
    try:
        return subprocess.run(
            ['git', '-c', 'http.followRedirects=false', *args], cwd=cwd, env=env,
            input=data, stdout=output, stderr=subprocess.PIPE, timeout=120, check=True,
        ).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        detail = (exc.stderr or b'').decode('utf-8', 'replace').strip()
        raise ValueError(f'git {args[0]} failed: {detail or exc}') from exc


def _entries(cwd, ref, subpath):
    prefix = '' if subpath == '.' else subpath + '/'
    paths = [subpath] if prefix else []
    tree = _git(cwd, 'ls-tree', '-rz', ref, '--', *paths)
    entries = {}
    seen = set()
    for row in tree.split(b'\0'):
        if not row:
            continue
        header, raw = row.split(b'\t', 1)
        mode, kind, oid = header.decode('ascii').split()
        path = raw.decode('utf-8')
        if (not path.startswith(prefix) or mode not in ('100644', '100755')
                or kind != 'blob' or not _SHA.fullmatch(oid)):
            raise ValueError(f'Invalid Git entry: {path!r}')
        relative = _safe(path[len(prefix):])
        if relative.casefold() in seen:
            raise ValueError(f'Duplicate Git path: {path!r}')
        seen.add(relative.casefold())
        entries[relative] = oid
    if 'SKILL.md' not in entries:
        raise ValueError(f'Missing SKILL.md in {subpath}')
    return entries


def _download(cwd, target, repo, ref, skills, overlays):
    cwd.mkdir()
    _git(cwd, 'init', '--bare', '--quiet', '--template=')
    _git(cwd, 'config', 'remote.origin.url', repo)
    _git(cwd, 'config', 'remote.origin.promisor', 'true')
    fetch = ('fetch', '--quiet', '--no-tags', '--no-write-fetch-head', '--no-recurse-submodules')
    _git(cwd, *fetch, '--depth=1', '--filter=blob:none', 'origin', ref)
    if _git(cwd, 'cat-file', '-t', ref).strip() != b'commit':
        raise ValueError(f'Expected a commit: {ref}')

    # Validate all selected trees before requesting any of their file contents.
    destinations = {}
    for name, subpath in skills:
        entries = _entries(cwd, ref, subpath)
        if name in overlays and any(path.casefold() == 'local.md' for path in entries):
            raise ValueError(f'Overlay conflicts with LOCAL.md in {name}')
        for relative, oid in entries.items():
            destinations.setdefault(oid, []).append(target / name / relative)
    ids = ''.join(oid + '\n' for oid in destinations).encode('ascii')
    _git(cwd, *fetch, '--stdin', 'origin', data=ids)

    # Spool the batch to avoid holding the entire selection in memory.
    with tempfile.TemporaryFile(dir=cwd) as batch:
        _git(cwd, 'cat-file', '--batch', data=ids, output=batch)
        batch.seek(0)
        _write_blobs(batch, destinations)


def _write_blobs(batch, destinations):
    for expected, files in destinations.items():
        oid, kind, size = batch.readline().decode('ascii').split()
        if oid != expected or kind != 'blob' or not size.isdigit():
            raise ValueError(f'Unexpected Git blob header for {expected}')
        offset = batch.tell()
        for file in files:
            file.parent.mkdir(parents=True, exist_ok=True)
            batch.seek(offset)
            remaining = int(size)
            with file.open('xb') as stream:
                while remaining:
                    chunk = batch.read(min(remaining, _CHUNK))
                    if not chunk:
                        raise ValueError(f'Truncated Git blob: {expected}')
                    stream.write(chunk)
                    remaining -= len(chunk)
        if batch.read(1) != b'\n':
            raise ValueError(f'Truncated Git blob: {expected}')


def _checksum(folder):
    """Include side files, so a surviving SKILL.md alone cannot mask a partial copy."""
    digest = hashlib.sha256()
    for path in sorted(folder.iterdir()):
        kind = _kind(path)
        digest.update(path.name.encode() + b'\0')
        if kind == 'dir':
            digest.update(b'd' + _checksum(path))
        else:
            contents = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(_CHUNK), b''):
                    contents.update(chunk)
            digest.update(b'f' + contents.digest())
    return digest.digest()


def _complete(batch):
    kind = _kind(batch)
    if kind is None:
        return False
    if kind != 'dir':
        raise ValueError(f'Expected a cache directory: {batch}')
    return (_kind(batch / 'skills') == 'dir' and
            _optional(batch / 'checksum') == _checksum(batch / 'skills'))


def install(catalog_path, cache_root) -> Path:
    """Return the skills directory of a complete batch. Never edit a published copy."""
    key, groups, overlays = _catalog(Path(catalog_path))
    root = Path(cache_root)
    _directory(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    batch = root / key
    if _complete(batch):
        return batch / 'skills'

    with tempfile.TemporaryDirectory(prefix='.install-', dir=root) as tmp:
        work = Path(tmp)
        stage = work / 'batch'
        target = stage / 'skills'
        target.mkdir(parents=True)
        for i, ((repo, ref), skills) in enumerate(groups.items()):
            _download(work / str(i), target, repo, ref, skills, overlays)
        for name, data in overlays.items():
            with (target / name / 'LOCAL.md').open('xb') as stream:
                stream.write(data)
        (stage / 'checksum').write_bytes(_checksum(target))

        # A concurrent installer may already have published this batch.
        if not _complete(batch):
            previous = work / 'previous'
            if _kind(batch) is not None:
                batch.rename(previous)
            try:
                stage.rename(batch)
            except OSError:
                if not _complete(batch):
                    if previous.exists():
                        previous.rename(batch)
                    raise
    return batch / 'skills'
