"""Skills Hub data import. A profile points only at a fully prepared catalog."""
from contextlib import contextmanager
import hashlib
import http.client
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
import zipfile
import zlib


_GITHUB = re.compile(r'https://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?)/([A-Za-z0-9_.-]+)')
_MAX_ZIP = 32 * 1024 * 1024
_MAX_CONTENT = 128 * 1024 * 1024
_MAX_ENTRIES = 10000


def _key(name):
    name = name.casefold()
    return name[4:] if name.startswith('hub-') else name


def public(name, excluded=None):
    if excluded is None:
        # Legacy catalogs predate global.json and had one project-only group.
        return not re.match(r'^(?:hub-)?nipa(?:$|[-_.])', name, re.I)
    return _key(name) not in excluded


def _exclusions(root):
    policy = root / 'global.json'
    if policy.is_symlink():
        raise ValueError('global.json 링크 금지')
    settings = read_object(policy) if policy.exists() else {}
    if 'exclude' not in settings:
        return None
    names = settings['exclude']
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError('global.json exclude에는 이름 목록이 필요합니다')
    return sorted({_key(name) for name in names})


def repository(url):
    match = _GITHUB.fullmatch(url)
    if match:
        owner, repo = match.groups()
        if repo.endswith('.git'):
            repo = repo[:-4]
        if repo.strip('.') and len(repo) <= 100 and not repo.endswith('.git'):
            return owner, repo
    # Never echo an invalid URL, even when it looks like a local path.
    raise ValueError('카탈로그 URL은 자격증명 없는 https://github.com/owner/repo[.git] 형식이어야 합니다')


def _download(url):
    owner, repo = repository(url)
    # Fixed TLS endpoint. No Git config, credentials, proxies or redirects.
    connection = http.client.HTTPSConnection('codeload.github.com', timeout=30)
    try:
        connection.request('GET', '/%s/%s/zip/HEAD' % (owner, repo), headers={'User-Agent': 'LaneKeeper'})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError('GitHub 카탈로그 HTTP %d' % response.status)
        data = response.read(_MAX_ZIP + 1)
        if len(data) > _MAX_ZIP:
            raise ValueError('카탈로그 다운로드 크기 초과')
        return data
    except http.client.HTTPException as exc:
        raise ValueError('GitHub 카탈로그 다운로드 실패') from exc
    finally:
        connection.close()


def _parts(name):
    parts = name.split('/')
    if (re.search(r'[\\:<>|"?*\x00-\x1f]', name) or len(parts) > 64 or
            any(not p or p.casefold() == '.git' or p.endswith(('.', ' ')) or PureWindowsPath(p).is_reserved()
                for p in parts)):
        raise ValueError('잘못된 카탈로그 경로')
    return parts


def _unpack(data, root):
    # Write regular files ourselves. Never apply archive modes or follow links.
    prefix = None
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if len(archive.infolist()) > _MAX_ENTRIES:
                raise ValueError('카탈로그 파일 개수 초과')
            for member in archive.infolist():
                directory = member.is_dir()
                kind = stat.S_IFMT(member.external_attr >> 16)
                if (kind not in (0, stat.S_IFDIR if directory else stat.S_IFREG)
                        or member.orig_filename != member.filename or member.flag_bits & 1
                        or member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise ValueError('카탈로그 링크 또는 특수 파일 금지')
                name = member.filename
                top, *parts = _parts(name[:-1] if directory else name)
                if prefix is None:
                    prefix = top
                if top != prefix or (not parts and not directory):
                    raise ValueError('잘못된 카탈로그 루트')
                total += member.file_size
                if total > _MAX_CONTENT:
                    raise ValueError('카탈로그 압축 해제 크기 초과')
                if directory:
                    continue
                dest = root.joinpath(*parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, dest.open('xb') as target:
                    shutil.copyfileobj(source, target)
                    if target.tell() != member.file_size:
                        raise ValueError('손상된 카탈로그 파일')
    except (zipfile.BadZipFile, RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        raise ValueError('잘못된 카탈로그 ZIP') from exc


def read_object(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('카탈로그 JSON 객체 필요: ' + path.name)
    return data


def reference(root, name):
    path = root / 'references' / name
    return read_object(path if path.exists() else root / name)


def install(root, cache, excluded=None):
    """Use the installer's immutable batches so unchanged pins survive a sync."""
    manifest = root / 'external.json'
    if not manifest.exists():
        return None
    if manifest.is_symlink():
        raise ValueError('external.json 링크 금지')
    rows = read_object(manifest)['skills']
    if not isinstance(rows, list) or not all(
            isinstance(row, dict) and isinstance(row.get('name'), str) for row in rows):
        raise ValueError('잘못된 external.json')
    selected = [row for row in rows if public(row['name'], excluded)]
    if not selected:
        return None
    try:
        import lk_capabilities
    except ImportError as exc:
        raise ValueError('외부 스킬 설치에 lk_capabilities 모듈이 필요합니다') from exc
    if cache.is_symlink():
        raise ValueError('외부 스킬 캐시 링크 금지')
    cache.mkdir(mode=0o700, exist_ok=True)
    if len(rows) == len(selected):
        installed = lk_capabilities.install(root, cache)
    else:
        # Pass a filtered manifest without modifying a trusted local checkout.
        with tempfile.TemporaryDirectory(dir=str(cache)) as folder:
            filtered = Path(folder)
            (filtered / 'external.json').write_text(json.dumps({'skills': selected}), encoding='utf-8')
            for name in ('global.json', 'overlays'):
                src = root / name
                if src.is_symlink():
                    raise ValueError('외부 스킬 설정 링크 금지')
                if src.is_dir():
                    shutil.copytree(src, filtered / name, symlinks=True)
                elif src.is_file():
                    shutil.copyfile(src, filtered / name)
            installed = lk_capabilities.install(filtered, cache)
    installed.resolve(strict=True).relative_to(cache.resolve())
    if not installed.is_dir():
        raise ValueError('외부 스킬 설치 경로 오류')
    return installed


def _snapshot_digest(root):
    """Verify all cached data, including side files, before reusing a snapshot."""
    digest = hashlib.sha256()
    for path in sorted(root.iterdir()):
        info = path.lstat()
        if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('카탈로그 링크 금지')
        digest.update(path.name.encode('utf-8') + b'\0')
        if stat.S_ISDIR(info.st_mode):
            digest.update(b'd' + _snapshot_digest(path))
        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= _MAX_CONTENT:
            digest.update(b'f' + hashlib.sha256(path.read_bytes()).digest())
        else:
            raise ValueError('카탈로그 링크 또는 특수 파일 금지')
    return digest.digest()


def _reuse(current, parent, archive_hash):
    if current.get('catalog_zip_sha256') != archive_hash:
        return None
    root = Path(current['catalog'])
    if root.parent != parent or not root.name.startswith('catalog-'):
        return None
    try:
        if root.resolve(strict=True) == root and _snapshot_digest(root).hex() == current.get('catalog_tree_sha256'):
            return root
    except (OSError, ValueError, RuntimeError):
        pass  # Missing or modified snapshots are replaced by a fresh private copy.
    return None


@contextmanager
def prepare(source, parent, cfg, current):
    """Keep previous snapshots usable by running sessions. Discard incomplete ones."""
    if source is None:
        yield None
        return
    source = str(source)
    if not source or source.startswith(('//', '\\\\')):
        raise ValueError('로컬 카탈로그 경로 또는 GitHub HTTPS URL 필요')
    if ':' not in source or Path(source).is_absolute():
        root = Path(source).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError('카탈로그 디렉터리 필요')
        cfg.update(catalog=str(root), catalog_exclude=_exclusions(root))
        yield root
        return
    data = _download(source)
    archive_hash = hashlib.sha256(data).hexdigest()
    cfg.update(catalog_url=source, catalog_zip_sha256=archive_hash)
    root = _reuse(current, parent, archive_hash)
    if root:
        cfg.update(catalog=str(root), catalog_exclude=_exclusions(root),
                   catalog_tree_sha256=current['catalog_tree_sha256'])
        yield root
        return
    root = Path(tempfile.mkdtemp(prefix='catalog-', dir=str(parent)))
    try:
        _unpack(data, root)
        excluded = _exclusions(root)
        # Prune only this unpublished download, never a checkout or shared cache.
        for folder in ('preferences', 'capabilities', 'bundles', 'groups'):
            for entry in (root / folder).glob('*'):
                name = entry.stem if folder == 'groups' else entry.name
                if not public(name, excluded):
                    if entry.is_dir():
                        shutil.rmtree(entry)
                    else:
                        entry.unlink()
        cfg.update(catalog=str(root), catalog_exclude=excluded,
                   catalog_tree_sha256=_snapshot_digest(root).hex())
        yield root
    except BaseException:
        shutil.rmtree(root, ignore_errors=True)
        raise


def import_bundles(root, cfg, valid_name):
    routes = reference(root, 'routes.json')
    excluded = cfg.get('catalog_exclude')
    bundles = {}
    for folder in ('bundles', 'preferences'):
        for file in sorted((root / folder).glob('hub-*/SKILL.md')):
            key = file.parent.name[4:]
            if valid_name(key) and public(key, excluded):
                bundles[key] = file
    remote = 'catalog_url' in cfg
    if remote and not bundles:
        raise ValueError('원격 카탈로그에 공용 묶음이 없습니다')

    def candidates(rows):
        return [s for row in rows for s in row.split() if valid_name(s) and public(s, excluded)]

    cfg['catalog_keywords'] = {}
    for key, file in bundles.items():
        text = file.read_text(encoding='utf-8')
        title = re.search(r'^# (.+)$', text, re.M)
        rows = re.findall(r'^기본 후보 — (.+)$', text, re.M)
        optional = re.findall(r'^선택 후보 — (.+)$', text, re.M)
        if remote and not rows:
            raise ValueError('카탈로그 기본 후보 누락: ' + key)
        words = routes.get('@' + key, [])
        if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
            raise ValueError('잘못된 카탈로그 키워드 목록')
        words = list(dict.fromkeys(words))
        item = cfg['categories'].setdefault(key, {'description': title[1] if title else key})
        item['description'] += ' ' + ' '.join(words)
        defaults = cfg['keywords'].get(key, [])
        added = [word for word in words if word not in defaults]
        cfg['catalog_keywords'][key] = added
        cfg['keywords'][key] = defaults + added
        item.update(skills=candidates(rows), optional=candidates(optional), bundle=str(file))
    for name, row in reference(root, 'dependencies.json').items():
        if not isinstance(row, dict) or not isinstance(row.get('requires', []), list):
            raise ValueError('잘못된 카탈로그 의존성')
        if row.get('requires') and public(name, excluded):
            if not all(valid_name(n) for n in row['requires']):
                raise ValueError('잘못된 카탈로그 선행 스킬 이름')
            deps = [n for n in row['requires'] if public(n, excluded)]
            cfg.setdefault('catalog_requires', {})[name] = deps
            cfg['requires'][name] = deps


def _legacy_keywords(description, words):
    # Older imports appended route words to the description. The local checkout
    # may already have changed, so its routes.json cannot identify the old words.
    # Prefer the longest contiguous match over a shorter personal keyword.
    matched, length = [], 0
    for end, word in enumerate(words, 1):
        if not description.endswith(' ' + word):
            continue
        start, stop = end, len(description)
        while start and description.endswith(' ' + words[start - 1], 0, stop):
            start -= 1
            stop -= len(words[start]) + 1
        if len(description) - stop > length:
            matched, length = words[start:end], len(description) - stop
    return matched


def preserve(cfg, current):
    """Replace catalog entries while retaining user groups and routing hints."""
    previous_keywords = current.get('catalog_keywords', {})
    for name, value in current.get('categories', {}).items():
        if current.get('catalog') and value.get('bundle'):
            old = Path(current['catalog'])
            if any(Path(value['bundle']) == old / folder / ('hub-' + name) / 'SKILL.md'
                   for folder in ('bundles', 'preferences')):
                if 'catalog_keywords' not in current:
                    previous_keywords[name] = _legacy_keywords(
                        value.get('description', ''), current.get('keywords', {}).get(name, []))
                continue
        if not cfg['categories'].get(name, {}).get('bundle'):
            cfg['categories'][name] = value
    for key, previous in (('requires', current.get('catalog_requires', {})),
                          ('keywords', previous_keywords)):
        imported = cfg.get('catalog_' + key, {})
        for name, values in current.get(key, {}).items():
            old = set(previous.get(name, []))
            retained = [v for v in values if v not in old]
            if not retained:
                continue
            # A new catalog may also declare a pre-existing personal entry.
            if name in imported:
                imported[name] = [v for v in imported[name] if v not in retained]
            cfg[key][name] = list(dict.fromkeys(retained + cfg[key].get(name, [])))
    for key, value in current.items():
        if key not in ('categories', 'requires', 'keywords', 'catalog', 'catalog_url',
                       'catalog_requires', 'catalog_keywords', 'catalog_exclude', 'catalog_zip_sha256',
                       'catalog_tree_sha256', 'capabilities'):
            cfg[key] = value


def group_settings(path, excluded=None):
    data = read_object(path)
    for key in ('engine', 'model', 'effort', 'instructions', 'antigravity_model'):
        if key in data and not isinstance(data[key], str):
            raise ValueError('잘못된 그룹 설정: ' + key)
    for values in [data.get('allowed_engines', []), data.get('required', [])]:
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise ValueError('잘못된 그룹 목록')

    def allowed(name):
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', name):
            raise ValueError('잘못된 그룹 스킬 이름: ' + name)
        return public(name, excluded)

    if 'required' in data:
        data['required'] = [name for name in data['required'] if allowed(name)]
    for key in ('conditional', 'optional_triggers'):
        if key not in data:
            continue
        rules = data[key]
        if not isinstance(rules, dict):
            raise ValueError('잘못된 그룹 조건: ' + key)
        for name, words in rules.items():
            if (not isinstance(words, list) or not words
                    or not all(isinstance(w, str) and w.strip() for w in words)):
                raise ValueError(f'잘못된 그룹 조건: {key}.{name}')
        data[key] = {name: words for name, words in rules.items() if allowed(name)}
    return data


def expand(value, root):
    if isinstance(value, str):
        return value.replace('{catalog}', root)
    if isinstance(value, dict):
        return {k: expand(v, root) for k, v in value.items()}
    if isinstance(value, list):
        return [expand(v, root) for v in value]
    return value


def publish(path, cfg, groups, sync):
    """Create missing user files exclusively, then publish the profile last."""
    created = []
    try:
        with tempfile.TemporaryDirectory(dir=str(path.parent)) as temp:
            pending = Path(temp) / path.name
            pending.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
            for dest, settings in groups.items():
                with dest.open('x', encoding='utf-8') as fp:
                    created.append(dest)
                    json.dump(settings, fp, ensure_ascii=False, indent=2)
            if sync:
                os.replace(pending, path)
            else:
                os.link(pending, path)
    except BaseException:
        for dest in created:
            dest.unlink(missing_ok=True)
        raise
