"""Check real LaneKeeper routing without launching a worker.

Use a temporary HOME with a catalog already initialized by lk skills init.
Keep that HOME set when running this script. Automatic cases use the same
loopback embedding service as lk skills explain. No catalog is installed here.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
DEFAULT_CASES = HERE / 'fixtures' / 'skill_routing_100.json'
sys.path.insert(0, str(HERE.parent / 'scripts'))
import lk_skills


def load_cases(path):
    rows = lk_skills.load(path)
    if not isinstance(rows, list) or not rows:
        raise ValueError('expected a nonempty JSON array')
    ids = set()
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f'row {index} must be an object')
        number = row.get('id')
        if type(number) is not int or not 1 <= number <= 100 or number in ids:
            raise ValueError(f'row {index} needs a unique integer id from 1 to 100')
        ids.add(number)
        for key in ('task', 'category', 'engine'):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f'case {number} needs {key}')
        for key in ('skills', 'exclude'):
            if not isinstance(row.get(key), list) or not all(
                    isinstance(s, str) and lk_skills.NAME.fullmatch(s) for s in row[key]):
                raise ValueError(f'case {number} needs a list of skill names in {key}')
    if path.resolve() == DEFAULT_CASES.resolve() and len(ids) != 100:
        raise ValueError('default fixture must contain all 100 cases')
    return rows


def catalog_roots():
    profile = lk_skills.load(lk_skills.location())
    if not profile.get('catalog'):
        raise ValueError('initialize a catalog in a temporary HOME first')
    catalog = Path(profile['catalog']).resolve(strict=True)
    roots = {key: catalog / key for key in ('preferences', 'bundles', 'capabilities')}
    if profile.get('capabilities'):
        roots['cache'] = Path(profile['capabilities'])
    return roots


def declared_name(body):
    # Only the top-level name in the opening YAML header identifies a skill.
    lines = body.lstrip('\ufeff').splitlines()
    if not lines or lines[0].rstrip() != '---':
        return None
    names = []
    for line in lines[1:]:
        if line.rstrip() == '---':
            return names[0] if len(names) == 1 else None
        match = re.fullmatch(r'''name\s*:\s*(['"]?)([\w.-]+)\1(?:\s+#.*)?\s*''', line)
        if match:
            names.append(match[2])
    return None


def check_file(name, source, roots, paths, metadata, inline, prompt):
    path = Path(source)
    errors = []
    item = dict(path=source, errors=errors, path_in_prompt=paths.get(name) == source)
    if not item['path_in_prompt']:
        errors.append('missing or wrong prompt path')
    if not lk_skills.NAME.fullmatch(name) or not path.is_file():
        errors.append('invalid name or missing SKILL.md')
        return item
    origin = next((key for key, root in roots.items()
                   if path == root / name / 'SKILL.md'), None)
    if not origin or path.resolve(strict=True) != path:
        errors.append('unexpected catalog/cache path or symlink')
        return item
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    body = data.decode('utf-8')
    item.update(origin=origin, bytes=len(data), sha256=digest, declared_name=declared_name(body))
    if not body.strip() or '\0' in body or item['declared_name'] != name:
        errors.append('invalid content or mismatched SKILL.md name')
    if name.startswith('hub-'):
        expected = dict(path=source, sha256=digest, bytes=len(data))
        item['metadata_matches'] = metadata.get(name) == expected
        if not item['metadata_matches']:
            errors.append('inline path, SHA256 or byte count mismatch')
        marker = f'LK BUNDLE {name} {digest}'
        block = (f'--- BEGIN {marker} ---\nPath: {source}\nSHA256: {digest}\n'
                 f'{body}\n--- END {marker} ---')
        item['body_in_inline'] = block in inline
        item['body_in_prompt'] = block in prompt
        if not item['body_in_inline'] or not item['body_in_prompt']:
            errors.append('missing or incorrect inline bundle content')
    return item


def check_case(row, hub, roots):
    auto = row['id'] <= 80
    args = SimpleNamespace(task=row['task'], skill=[], category=None if auto else row['category'])
    errors = []
    result = dict(id=row['id'], mode='auto' if auto else 'explicit', expected=row,
                  errors=errors, files={})
    try:
        plan = lk_skills.plan(args, hub, preview=True)
        if plan.get('kind') == 'compound':
            raise ValueError('expected a single group, got a compound plan')
        skills = plan['skills']
        result['actual'] = {key: plan[key] for key in
                            ('category', 'engine', 'selection', 'skills', 'missing', 'inline_bundles')}
        for key, expected in [('category', row['category']), ('engine', row['engine']),
                              ('selection', 'task' if auto else 'category')]:
            if plan[key] != expected:
                errors.append(f'{key} expected {expected}, got {plan[key]}')
        required = set(row['skills']) | {'hub-' + row['category']}
        for name in sorted(required - skills.keys()):
            errors.append(f'missing {name}')
        for name in sorted(set(row['exclude']) & skills.keys()):
            errors.append(f'excluded {name} selected')

        metadata = plan['inline_bundles']
        if metadata.keys() - skills.keys():
            errors.append('unselected inline bundle')
        paths, inline, prompt = {}, '', ''
        try:
            instructions, inline = lk_skills.prompt_parts(plan)
            prompt = lk_skills.prompt(plan)
            if prompt != instructions + ('\n' + inline if inline else ''):
                errors.append('prompt differs from rendered instructions and inline text')
            mapping = json.loads(instructions.rsplit('\n', 1)[-1])
            if isinstance(mapping, dict):
                paths = mapping
            if paths != skills:
                errors.append('prompt skill map differs from selection')
        except (OSError, ValueError, TypeError, KeyError) as exc:
            errors.append(f'prompt: {exc}')

        for name, source in skills.items():
            try:
                item = check_file(name, source, roots, paths, metadata, inline, prompt)
            except (OSError, ValueError, RuntimeError) as exc:
                item = dict(path=source, errors=[str(exc)])
            result['files'][name] = item
            errors.extend(f'{name}: {error}' for error in item['errors'])
    except Exception as exc:
        # A failed classification must not suppress diagnostics for later cases.
        errors.append(f'{type(exc).__name__}: {exc}')
    result['ok'] = not errors
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hub', required=True, type=Path, help='temporary hub directory')
    parser.add_argument('--output', required=True, type=Path, help='JSON report')
    parser.add_argument('--cases', type=Path, default=DEFAULT_CASES,
                        help='alternative JSON array, including subsets of IDs 1–100')
    args = parser.parse_args()
    report = dict(cases=str(args.cases), hub=str(args.hub), results=[])
    try:
        if not args.hub.is_dir():
            raise ValueError(f'hub directory not found: {args.hub}')
        rows = load_cases(args.cases)
        roots = catalog_roots()
        report['roots'] = {key: str(path) for key, path in roots.items()}
        report['results'] = [check_case(row, args.hub, roots) for row in rows]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report['error'] = str(exc)
        print(exc, file=sys.stderr)

    results = report['results']
    failed = [r['id'] for r in results if not r['ok']]
    report.update(total=len(results), passed=len(results) - len(failed), failed=len(failed),
                  failed_ids=failed, ok=bool(results) and not failed)
    try:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    except OSError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(f"{report['passed']}/{len(results)} passed, failed IDs {failed} | {args.output}")
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
