"""Session-local skill plans. No mutation of agent roots, settings or plugin caches."""
import http.client
import json
import math
import os
from pathlib import Path
import re
import subprocess
import shutil
import lk_codex
import lk_compound
import lk_execution
import lk_inline
from types import SimpleNamespace

NAME = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*')
FLAG = '--disable-slash-commands'


def parser(sub, spawn):
    spawn.add_argument('--category', help='작업 세션 전용 스킬 묶음')
    spawn.add_argument('--skill', action='append', default=[], help='개별 작업 스킬 (여러 번)')
    spawn.add_argument('--task', help='로컬 임베딩으로 분류할 짧은 작업 요약')
    hub = sub.add_parser('hub', help='관리 스킬만 안내하는 Claude 또는 Codex 허브 시작')
    hub.add_argument('--hub', default='')
    hub.add_argument('--engine', choices=['claude', 'codex'], default='claude')
    lk_codex.parser(sub, spawn)
    skills = sub.add_parser('skills', help='세션별 스킬 설정과 배정 미리보기')
    actions = skills.add_subparsers(dest='action', required=True)
    for action in ('init', 'sync'):
        init = actions.add_parser(action)
        init.add_argument('--catalog', help='신뢰하는 로컬 카탈로그 경로 또는 GitHub HTTPS 저장소 URL')
    route = actions.add_parser('route', aliases=['explain'])
    route.add_argument('--hub', default='')
    route.add_argument('--category')
    route.add_argument('--engine', choices=['claude', 'codex', 'antigravity'])
    route.add_argument('--model')
    route.add_argument('--effort')
    route.add_argument('--skill', action='append', default=[])
    route.add_argument('--task')
    route.add_argument('--cwd', help='프로젝트 단서 확인용 폴더')
    route.add_argument('--management', action='store_true')


def location():
    return Path.home() / '.lanekeeper' / 'skill-profiles.json'


def load(file):
    return json.loads(file.read_text(encoding='utf-8'))


def init(catalog, sync=False):
    import lk_catalog
    path = location()
    if not sync and path.exists():
        raise FileExistsError(str(path))
    current = load(path) if sync and path.exists() else {}
    if catalog is None:
        catalog = current.get('catalog_url') or current.get('catalog')
    cfg = load(Path(__file__).with_name('skill-profiles.json'))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lk_catalog.prepare(catalog, path.parent, cfg, current) as root:
        if root:
            lk_catalog.import_bundles(root, cfg, NAME.fullmatch)
        if sync:
            lk_catalog.preserve(cfg, current)
        groups = path.parent / 'groups'
        if groups.is_symlink():
            raise ValueError('그룹 디렉터리 링크 금지')
        groups.mkdir(exist_ok=True)
        missing = {}
        for name in cfg['categories']:
            settings = group_defaults(name, cfg)
            dest = groups / (name + '.json')
            if not dest.exists():
                # Keep catalog defaults live. Only user overrides belong in this file.
                missing[dest] = {} if root and (root / 'groups' / dest.name).is_file() else settings
        if root:
            installed = lk_catalog.install(root, path.parent / 'capabilities', cfg.get('catalog_exclude'))
            if installed:
                cfg['capabilities'] = str(installed)
        lk_catalog.publish(path, cfg, missing, sync)
    print(path)


def group_defaults(name, profile=None):
    import lk_catalog
    if not NAME.fullmatch(name):
        raise ValueError('잘못된 묶음 이름')
    path = location()
    if profile is None:
        profile = load(path) if path.exists() else {}
    catalog = profile.get('catalog')
    cfg = {'engine': 'claude', 'model': '', 'effort': 'high', 'instructions': ''}
    relative = Path('groups') / (name + '.json')
    default = Path(__file__).parent / relative
    if default.is_file():
        cfg.update(lk_catalog.group_settings(default, excluded=()))
    excluded = profile.get('catalog_exclude')
    if catalog and lk_catalog.public(name, excluded):
        file = Path(catalog) / relative
        if file.is_file():
            cfg.update(lk_catalog.group_settings(file, excluded))
    user = path.parent / relative
    if user.is_file():
        cfg.update(lk_catalog.group_settings(user, excluded=()))
    return lk_catalog.expand(cfg, catalog) if catalog else cfg


def defaults(a, category, members):
    cfg = group_defaults(category)
    scene = category == 'scene-video' or bool({'scene-video', 'hub-scene-video'} & set(members))
    document = category == 'document' or 'hub-document' in members
    office = 'officecli' in members and (document or category == 'individual')
    preferred = 'codex' if scene or office else cfg['engine']
    allowed = {'codex'} if scene or office else (
        {'codex', 'antigravity'} if document else {'claude', 'codex'})
    allowed.intersection_update(cfg.get('allowed_engines', allowed))
    engine = getattr(a, 'engine', None) or preferred
    if engine not in allowed:
        raise ValueError('%s 허용 엔진: %s' % (category, ', '.join(sorted(allowed)) or '설정 충돌'))
    if engine == 'antigravity':
        if getattr(a, 'effort', None):
            raise ValueError('antigravity는 --effort 대신 --model을 사용한다')
        return dict(engine=engine, model=getattr(a, 'model', '') or cfg.get('antigravity_model', ''),
                    effort=None, instructions=cfg.get('instructions', '') + ' 한국어 본문만 작성한다. Office 출력은 Codex에 맡긴다.')
    model = getattr(a, 'model', '') or (cfg.get('model') if engine == cfg['engine'] else '')
    return dict(engine=engine, model=model or ('gpt-6.3-astra' if engine == 'codex' else ''),
                effort=getattr(a, 'effort', None) or cfg.get('effort') or 'high',
                instructions=cfg.get('instructions', ''))


def embed(options, texts):
    # Fixed loopback, no proxies or redirects. Only summaries and category labels.
    client = http.client.HTTPConnection('127.0.0.1', int(options['port']), timeout=4)
    try:
        data = json.dumps({'model': options['model'], 'input': texts})
        client.request('POST', '/v1/embeddings', data, {'Content-Type': 'application/json'})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError('embedding HTTP %d' % response.status)
        rows = sorted(json.loads(response.read(4_000_000))['data'], key=lambda r: r['index'])
    finally:
        client.close()
    if [r['index'] for r in rows] != list(range(len(texts))):
        raise ValueError('임베딩 응답 개수 오류')
    vectors = []
    for row in rows:
        v = row['embedding']
        length = math.sqrt(sum(x*x for x in v))
        if not length or not math.isfinite(length) or len(v) != options['dimension']:
            raise ValueError('임베딩 벡터 또는 차원 오류')
        vectors.append([x/length for x in v])
    return vectors


def classify(cfg, task, cwd=None):
    # Only inspect filenames in the assigned directory. Explicit categories always win.
    if cwd and (Path(cwd) / 'storyboard.md').is_file() and (
            (Path(cwd) / 'tools/scene.py').is_file() or (Path(cwd) / 'scene.py').is_file()):
        if re.search(r'장면|효과음|입수음|\bS[0-9]+|렌더', task, re.I) and not re.search(
                r'hyperframes|html 영상', task, re.I) and 'scene-video' in cfg['categories']:
            return 'scene-video'

    # An explicit request to write a plan document is a single deliverable.
    if 'document' in cfg['categories'] and re.search(
            r'계획서(?:를)?\s*작성(?:해\s*(?:줘|주세요)?|해줘요|하세요|해라|부탁해)?[.!?\s]*$', task):
        return 'document'

    keys = list(cfg['categories'])
    opt = cfg['embedding']
    try:
        q, *vectors = embed(opt, [task] + [cfg['categories'][k]['description'] for k in keys])
    except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException) as e:
        raise ValueError('로컬 임베딩 실패. --category 를 직접 지정한다: %s' % e)
    def score(key, vector):
        similarity = sum(x*y for x, y in zip(q, vector))
        text = task.lower()

        def matches(word):
            if word.lower() in text:
                return True
            # Allow spacing and object particles only between Korean keyword words.
            if not re.fullmatch(r'[가-힣]+(?:\s+[가-힣]+)+', word):
                return False
            pattern = r'\s*(?:[을를]\s*)?'.join(word.split())
            return re.search(pattern, text) is not None

        lengths = [len(word) for word in cfg.get('keywords', {}).get(key, []) if matches(word)]
        return similarity + (min(0.35, 0.17 + max(lengths) * 0.025) if lengths else 0)
    ranked = sorted(((score(k, v), k) for k, v in zip(keys, vectors)), reverse=True)
    if not ranked or ranked[0][0] < opt['threshold'] or (
            len(ranked) > 1 and ranked[0][0] - ranked[1][0] < opt['margin']):
        raise ValueError('분류 불확실. --category 를 직접 지정한다: ' +
                         ', '.join('%s %.3f' % (k, s) for s, k in ranked[:3]))
    return ranked[0][1]


def skill_files(cfg, hub, management):
    home = Path.home()
    roots = [home / p / 'skills' for p in ('.claude', '.agents', '.codex')]
    if management:
        roots.insert(0, Path(hub) / '.claude' / 'skills')
    files = {}
    for root in roots:
        for doc in sorted(root.glob('*/SKILL.md')):
            if doc.is_file() and NAME.fullmatch(doc.parent.name):
                files.setdefault(doc.parent.name, doc.resolve())
    if management:
        files.setdefault('hub-sessions', Path(__file__).parent / 'management/hub-sessions/SKILL.md')
    registry = home / '.claude/plugins/installed_plugins.json'
    if registry.is_file() and not management:
        for plugin, rows in load(registry)['plugins'].items():
            if plugin.split('@')[0] == 'addy-skills':
                continue
            for row in rows:
                if row['scope'] == 'user':
                    for doc in sorted((Path(row['installPath']) / 'skills').glob('*/SKILL.md')):
                        if doc.is_file() and NAME.fullmatch(doc.parent.name):
                            files.setdefault(doc.parent.name, doc.resolve())
    if not management and cfg.get('catalog'):
        import lk_catalog
        catalog = Path(cfg['catalog'])
        excluded = cfg.get('catalog_exclude')
        fallback = [catalog / 'preferences', catalog / 'capabilities']
        if cfg.get('capabilities'):
            fallback.append(Path(cfg['capabilities']))
        for root in fallback:
            for doc in sorted(root.glob('*/SKILL.md')):
                name = doc.parent.name
                if (NAME.fullmatch(name) and lk_catalog.public(name, excluded) and doc.is_file()
                        and not (root.is_symlink() or doc.parent.is_symlink() or doc.is_symlink())):
                    files.setdefault(name, doc.resolve())
    return files


def graph_order(names, requires, weights):
    """GoS ranks only in-category candidates. Missing numpy never broadens the selection."""
    from vendor.graph_of_skills import retrieval as gos
    nodes = [SimpleNamespace(name=n) for n in names]
    edges = [SimpleNamespace(source=n, target=d, weight=1.0, type='dependency')
             for n in names for d in requires.get(n, []) if d in names]
    if names[0].startswith('hub-'):
        edges.extend(SimpleNamespace(source=names[0], target=n, weight=1.0, type='workflow')
                     for n in names[1:])
    transition, _ = gos.build_transition_matrix(nodes, edges)
    scores = gos.personalized_pagerank(transition, gos.build_personalization(
        len(nodes), list(range(len(nodes))), [weights.get(n, 1.) for n in names]))
    return [names[i] for i in sorted(range(len(names)), key=lambda i: -scores[i])]


def plan(a, hub, management=False, *, preview=False):
    path = location()
    cfg = load(path if path.exists() else Path(__file__).with_name('skill-profiles.json'))
    summary = getattr(a, 'task', None)
    if summary is not None and (not summary.strip() or len(summary) > 1000):
        raise ValueError('작업 요약은 1~1000자로 준다')
    if summary and not (management or a.category or a.skill):
        parts = lk_compound.decompose(summary)
        if parts:
            if not preview:
                raise ValueError('복합 요청은 한 세션에 배정할 수 없다. lk skills explain --task "민감정보를 뺀 분류용 요약" 확인 후 '
                                 '작업별 lk spawn --category <category> --task "개별 요약" 실행. 계획은 --read-only')

            files = skill_files(cfg, hub, False)

            def select(category, task):
                child = SimpleNamespace(**vars(a))
                child.category, child.task = category, task
                return _profile(child, cfg, files.copy(), False)

            conditional = group_defaults('document').get('conditional', {}) if parts[1] else {}
            return lk_compound.build(summary, parts, select, conditional)
    return _profile(a, cfg, skill_files(cfg, hub, management), management)


def _profile(a, cfg, files, management):
    summary = getattr(a, 'task', None)
    required, weights = set(), {}
    fallback = []
    preference = None
    selection = 'management'
    if management and any(getattr(a, k, None) for k in ('skill', 'category', 'task')):
        raise ValueError('관리 세션에 작업 스킬을 지정할 수 없다')
    deny = set(cfg.get('deny', [])) | {'humanizer'}
    if management:
        category, names = 'management', cfg['management']
        if not names:
            raise ValueError('관리 스킬을 하나 이상 지정한다')
        required.update(names)
    elif a.skill:
        if a.category or a.task:
            raise ValueError('--skill 은 --category, --task 와 함께 쓰지 않는다')
        category, names = 'individual', a.skill
        selection = 'skill'
    else:
        category = a.category or (classify(cfg, a.task, getattr(a, 'cwd', None)) if a.task else None)
        if category and category.startswith('@'):
            category = category[1:]
        if category not in cfg['categories']:
            raise ValueError('--category, --skill 또는 --task 필요. 카테고리: ' + ', '.join(cfg['categories']))
        item = cfg['categories'][category]
        selection = 'category' if a.category else 'task'
        bundle = 'hub-' + category
        if item.get('bundle'):
            path = files[bundle] = Path(item['bundle'])
            # Only a registered preferences bundle can stand on its own.
            if (cfg.get('catalog') and path == Path(cfg['catalog']) / 'preferences' / bundle / 'SKILL.md'
                    and path.is_file() and path.resolve() == path):
                preference = bundle
        policy = group_defaults(category)
        required.update(policy.get('required', []))
        conditional = policy.get('conditional', {})
        triggers = policy.get('optional_triggers', {})
        hint = (summary or getattr(a, 'message', None) or '').casefold()
        names = [n for n in item['skills'] if n != '없음' and n not in conditional]
        optional = [n for n in item.get('optional', []) if n != '없음' and n not in conditional]
        no_defaults = not names
        if preference:
            import lk_candidates
            if category in lk_candidates.ROUTES:
                names = lk_candidates.select(category, hint, names, optional, files, deny)
                no_defaults = False
        if preference and category == 'development' and len(names) > 5:
            # Select the requested stages before resolving their prerequisites.
            stages = {
                'brainstorming': r'기획|아이디어|브레인스토밍',
                'writing-plans': r'계획|설계|planning',
                'using-git-worktrees': r'격리|워크트리|worktree',
                'executing-plans': r'계획\s*(?:을\s*)?실행|구현',
                'test-driven-development': r'테스트|\btdd\b|버그\s*수정',
                'finishing-a-development-branch': r'브랜치\s*(?:정리|마무리)|병합|merge',
            }
            names = [n for n in names if n not in stages or n.casefold() in hint or re.search(stages[n], hint)]
        names.extend(sorted(required - set(names)))
        from lk_intent import requested
        for rules, mandatory in ((conditional, True), (triggers, False)):
            for n, words in rules.items():
                hits = [w for w in words if requested(hint, w)]
                if hits:
                    if n not in names:
                        names.append(n)
                    if mandatory:
                        required.add(n)
                    weights[n] = max(weights.get(n, 0), 2. + max(map(len, hits)))
        for n in [*optional, *triggers]:
            if n not in names and requested(hint, n):
                names.append(n)
                weights[n] = 3.
        if preference and no_defaults and not weights:
            # Legacy groups use the entire unmatched list as their defaults.
            # Keep prerequisite checks for these implicit defaults.
            fallback = [n for n in optional if n not in names and n not in triggers]
            names.extend(fallback)
        if not names and not preference:
            raise ValueError('작업 스킬이 없는 묶음: ' + category)
        if bundle in files:
            names.insert(0, bundle)
    if not management and set(names).intersection(cfg['management']):
        raise ValueError('관리 스킬은 작업 세션에 배정할 수 없다')
    if any(not NAME.fullmatch(n) for n in names):
        raise ValueError('잘못된 스킬 이름')
    chosen, missing_reasons = [], {}
    requires = cfg['requires'] if not management else {}

    def visit(name, stack):
        if name in stack:
            raise ValueError('순환 의존성: ' + name)
        if name in chosen:
            return
        if not management and name in cfg['management']:
            raise ValueError('관리 스킬 의존성: ' + name)
        for dep in requires.get(name, []):
            visit(dep, stack | {name})
        chosen.append(name)

    for n in names:
        # Validate the whole branch before accepting any of its prerequisites.
        start = len(chosen)
        visit(n, set())
        for dep in reversed(chosen[start:]):
            if dep not in deny and dep in files and files[dep].is_file():
                continue
            if n in required or (not management and a.skill) or (n in fallback and dep != n):
                raise ValueError('미설치 또는 제외된 스킬: ' + dep)
            reason = '제외' if dep in deny else '미설치'
            missing_reasons[n] = reason if dep == n else f'선행 스킬 {dep} {reason}'
            del chosen[start:]
            break
    if not management and any(k in chosen for k in ('scene-video', 'hub-scene-video')) and any(
            k in chosen for k in ('hyperframes', 'hub-hyperframes')):
        raise ValueError('scene-video 와 HyperFrames 는 별도 세션으로 배정한다')
    if not management and preference not in chosen and all(n.startswith('hub-') for n in chosen):
        raise ValueError('사용할 수 있는 작업 스킬이 없다: ' + category)
    members = list(names) + chosen
    if not management and not a.skill:
        members += [n for n in item['skills'] + item.get('optional', []) if n in ('scene-video', 'hub-scene-video')]
    profile = defaults(a, category, members)
    ranking = 'declared'
    if not management and not a.skill and len(chosen) > 1:
        try:
            ordered = graph_order(chosen, requires, weights)
            chosen.clear()
            for n in ordered:
                visit(n, set())
            ranking = 'gos'
        except ImportError:
            pass
    if not management and len(chosen) > 6:
        ranked = chosen.copy()
        chosen.clear()
        for n in ranked:
            if n in required or n.startswith('hub-'):
                visit(n, set())
        if preference and category == 'development':
            ranked.sort(key=lambda n: n != 'codebase-memory')
        for n in ranked:
            size = len(chosen)
            visit(n, set())
            if len(chosen) > 6:
                del chosen[size:]
        if len(chosen) > 6 or not chosen or a.skill:
            raise ValueError('한 세션의 스킬은 선행 스킬 포함 6개까지 지정한다')
    skills = {n: str(files[n]) for n in chosen}
    if not management:
        mode, reason = lk_execution.choose(category, summary, getattr(a, 'message', None))
        profile.update(execution_mode=mode, mode_reason=reason, inline_bundles=lk_inline.describe(skills))
    return dict(category=category, skills=skills, missing=list(missing_reasons),
                missing_reasons=missing_reasons, ranking=ranking,
                selection=selection, required=sorted(required), matched=sorted(weights), **profile)


def _prompt_skills(selection):
    """Order independent paths consistently, keeping prerequisites before their users."""
    skills = selection['skills']
    if len(skills) < 2:
        return skills
    requires = {}
    if selection['category'] != 'management':
        # The plan contains paths, but not the dependency edges used by _profile.
        path = location()
        cfg = load(path if path.exists() else Path(__file__).with_name('skill-profiles.json'))
        requires = cfg.get('requires', {})
    remaining = sorted(skills, key=lambda n: (not n.startswith('hub-'), n))
    ordered = {}
    while remaining:
        for name in remaining:
            if not any(dep in remaining for dep in requires.get(name, ())):
                ordered[name] = skills[name]
                remaining.remove(name)
                break
        else:
            raise ValueError('순환 의존성: ' + ', '.join(remaining))
    return ordered


def prompt_parts(selection):
    """Keep bundle bodies out of durable instructions, including Codex resumes."""
    inline = ''
    instructions = selection['instructions']
    skills = _prompt_skills(selection)
    output_rule = 'For large command or test outputs, review the summary and failing sections first.'
    rules, details = [], []
    if selection['category'] == 'management':
        role = ('You are the management hub. Delegate execution via lk spawn --category NAME or --task SUMMARY. '
                'Use only management skills. Never load worker skill instructions here. '
                'Pass --model before any separator. Do not use passthrough flags. '
                'Use lk skills explain --task with a sanitized routing summary preserving targets, order, '
                'conditions and prohibitions. Omit secrets, personal data and private paths. '
                'Give workers only their own task and verified inputs. Keep delivery details in the hub. '
                'Prefer the same session for consecutive small edits to the same file within the same scope. '
                'Use separate sessions when permissions or verification scope differ. '
                'For kind=compound, check hub.checks (prior context, targets, folders and permissions). '
                'Spawn each ready task separately using its category, task, engine and scope. '
                'Parallelize independent tasks in isolated workspaces. Pass --read-only for plans. '
                'Verify each depends_on result before handing it to the dependent worker. '
                'Only the hub may perform hub.deliveries after verifying each document and authorization. '
                'Never deliver if prohibited or hub.deliveries is empty. '
                'Confirm each destination and report links or blockers. '
                'Read hub-sessions first. For Codex use lk spawn --message, lk wait and lk send directly. '
                'Never use Paseo for Codex. Korean document prose may use --engine antigravity.')
    else:
        metadata = selection['inline_bundles']
        # A partial snapshot depends on the original selection order at the byte limit.
        original = selection['skills']
        inline = lk_inline.render(original, metadata)
        selected = {n: path for n, path in skills.items() if n in metadata}
        if list(selected) != [n for n in original if n in metadata]:
            inline = lk_inline.render(selected, metadata)
        mode = selection['execution_mode']
        role = ('Use only the listed skills for this session. '
                'Do not use global discovery, shub show, or additional unlisted skills. '
                'Respect scope and permissions. Report a missing prerequisite to the hub. '
                'Always read explicitly requested and required skills and their prerequisites.')
        if selection['engine'] == 'claude':
            rules.append('Wait for the hub assignment.')
        details.append(f"Execution mode: {mode} ({selection['mode_reason']}).")
        pending = [n for n in skills if n.startswith('hub-') and n not in metadata]
        if pending:
            details.append('Read the matching bundle first from its listed path (' + ', '.join(pending) + ').')
        if inline and instructions in inline.splitlines():
            instructions = ''
        if mode == 'direct':
            rules.append('For self-contained questions, return only the requested answer from the supplied code. '
                         'Skip tools and optional skill files after any mandatory reads. '
                         'This overrides default bundle workflows.')
        elif mode == 'focused':
            rules.append('Limit work to the requested input and output. Use only necessary files and tools.')
        if mode != 'direct' and not inline:
            rules.append('Read only relevant SKILL.md files and prerequisites.')
        if selection['required']:
            details.append('Required skills: ' + ', '.join(sorted(set(selection['required']))) + '.')
        if selection['missing']:
            details.append('Missing or excluded skills: ' + ', '.join(sorted(set(selection['missing']))) + '.')
        if selection['missing'] or all(n.startswith('hub-') for n in skills):
            rules.append('Bundle instructions do not establish tool availability. Verify access before using '
                         'a tool. Report blocked steps to the hub and never claim unavailable tools or results.')
        if selection['category'] == 'development' and mode != 'standard':
            rules.append('Apply group and bundle graph rules only to actual codebase investigation or changes. '
                         'For those, always use the code graph first.')
            instructions = instructions.replace('코드 그래프에서 변경 지점과 호출자를 확인한다. ', '', 1)
        if not inline:
            rules.append('The path list overrides bundle discovery instructions and optional candidates.')
    if 'officecli' in skills:
        rules.append('Use OfficeCLI for Office files. Check tables, page breaks and editability.')
    if selection['category'] == 'web-design':
        rules.append('Use Claude Design or an existing Claude Design export. Report unavailable access.')
    lines = [role + ' ' + output_rule, *rules, *details, instructions, json.dumps(skills, ensure_ascii=False)]
    return '\n'.join(lines), inline


def prompt(selection):
    instructions, inline = prompt_parts(selection)
    return instructions + ('\n' + inline if inline else '')


def launch_hub(hub, a):
    selection = plan(a, hub, management=True)
    local_bin = str(Path(__file__).resolve().parents[1] / 'bin')
    env = dict(os.environ, LANEKEEPER_ROUTED_HUB='1', LANEKEEPER_HUB_DIR=str(hub),
               PATH=local_bin + os.pathsep + os.environ.get('PATH', ''))
    if a.engine == 'codex':
        args = [shutil.which('codex') or 'codex', *lk_codex.ISOLATE, prompt(selection)]
    else:
        args = [shutil.which('claude') or 'claude', FLAG, '--append-system-prompt', prompt(selection)]
    return subprocess.call(args, cwd=hub, env=env)


def doctor(hub):
    cfg = load(location() if location().exists() else Path(__file__).with_name('skill-profiles.json'))
    files = skill_files(cfg, hub, False)
    checks = {'cli': {k: shutil.which(k) for k in ('codex', 'claude', 'paseo', 'agy', 'officecli')},
              'groups': {}, 'management': plan(None, hub, True)['skills']}
    for name, item in cfg['categories'].items():
        policy = group_defaults(name)
        checks['groups'][name] = {
            'missing_required': sorted(set(policy.get('required', [])) - files.keys()),
            'missing_conditional': sorted(set(policy.get('conditional', {})) - files.keys())}
    if checks['cli']['codex']:
        try:
            checks['codex_login'] = subprocess.run(['codex', 'login', 'status'], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            checks['codex_login'] = None
    try:
        embed(cfg['embedding'], ['lanekeeper'])
        checks['embedding'] = True
    except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException):
        checks['embedding'] = False
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    return 0
