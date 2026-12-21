#!/usr/bin/env python3
"""PreToolUse 훅: 레인 소유 경로는 그 레인 세션만 쓴다.

소유 경로는 허브 폴더(플러그인 설정 hub_dir, 훅에는 CLAUDE_PLUGIN_OPTION_HUB_DIR)의 lanes.json 에서 읽는다.
  {"lanes": {"WEB": ["~/projects/web"], "API": ["~/projects/api", "~/projects/shared/api"]}}
lanes.json 이 없으면 agents.json 의 "lanes"(0.7 까지의 자리)를 읽는다. 둘 다 없으면 레인이 없다.
허브 폴더 자체는 늘 HUB 레인 소유다. hub_dir 가 비어 있으면 아무것도 막지 않는다. 레인 이름 hub 는 대소문자를 가리지 않고 HUB 다.
상대 경로는 허브 폴더 기준이다. 경로가 겹치면 가장 깊은 쪽이 주인이고, 깊이가 같으면 와일드카드 없는 경로가 앞선다.
경로의 * 와 ? 는 폴더 이름 한 칸 안에서 맞춘다(~/n/worktrees/w3-* 는 w3-foo 와 그 아래, * 는 / 를 넘지 않음). [ 는 글자 그대로다.
레인 파일을 읽지 못하면(JSON 이 깨짐, 모양이 틀림) 레인을 모르니 허브 폴더 밖 쓰기를 모두 막는다. 허브는 허브 폴더를 고칠 수 있다.
lanes.json 이 없을 때 깨진 agents.json 은 원문에 "lanes": 가 보일 때만 그렇게 하고, 안 보이면 잃을 레인이 없으니 허브 폴더만 지킨다.
훅은 hub_dir 를 설정한 PC 의 모든 세션에서 도니, 막는 동안에는 허브와 무관한 세션도 막힌다.

세션의 레인은 CLAUDE_PROJECT_DIR(없으면 입력의 cwd)이 든 경로의 레인이다. worktree 는 <저장소>/.claude/worktrees/ 아래라
저장소 레인으로 잡힌다. 어느 레인에도 들지 않는 세션은 모든 소유 경로에 못 쓴다.

막는 것:
- Edit, Write, MultiEdit, NotebookEdit 의 대상이 다른 레인 경로일 때.
- Bash 는 최선으로만 본다: 리다이렉트(>, >>), tee, sed -i, cp, mv(원본도), install, rm, rmdir, unlink, touch, mkdir,
  truncate, ln, chmod, chown, dd of=, patch(-d, 대상 파일, 없으면 그 폴더), find -delete, git(-C, --work-tree, --git-dir,
  없으면 그 폴더. status, log, diff, fetch 같은 읽기는 뺀다)의 대상. cd, pushd 는 따라가고 괄호 안 cd 는 괄호 밖으로 잇지 않는다.
  rm, rmdir, mv 원본, find -delete 는 대상 아래에 다른 레인이 있어도 막는다.
  변수($X, ${X})와 명령 치환($(...), `...`)은 풀지 않는다. 대상의 그 앞까지 고정된 폴더만 판정하고, 앞부분이 없으면
  (대상이 $ 로 시작) 어디인지 모르니 지나간다. cd $X, cd - 뒤의 상대 경로 대상도 지나간다. 훅의 환경 변수로 풀지 않는 것은
  같은 명령 안의 S=... 대입을 볼 수 없어서다.
  ponytail: 변수, 명령 치환, 스크립트 안의 쓰기, bash -c, python -c, PowerShell 은 보지 못하고 우회도 쉽다.
  실수를 막는 장치이고 보안 경계가 아니다. 경계가 필요하면 permissions.deny 를 같이 쓴다(scripts/lane_deny.py).
- 설정 lane_message_hub_only 를 켜면 허브가 아닌 세션의 SendMessage 는 허브(agents.json 에서 lane 이 HUB 인 이름, 대소문자
  무시)와 main 에게만 간다. 받는 이름도 대소문자를 가리지 않는다. uds: 주소는 누구인지 알 수 없어 그대로 둔다(허브 메시지에
  답할 때 쓰는 주소다).

쓰기 범위(lk spawn --scope, --read-only): 레인 규칙을 지난 쓰기를 한 번 더 본다. 훅 입력의 session_id(sessionId 전체)로
<허브>/.lanekeeper/tasks/*.json 의 sessions[] 에서 그 세션 항목을 찾는다. 항목의 id 는 claude --bg 가 찍은 sessionId 앞
8자리다. 허브 쪽 기록만 본다(허브 폴더는 워커가 못 쓰고, 저장소 쪽 사본은 워커의 .git 안이다). Paseo 항목(engine 있음)과
id 가 빈 항목은 맞추지 않는다. 같은 id 가 여럿이면 spawned_at 이 늦은 것이다.
- read_only 가 true 면 위 판정이 찾은 쓰기 대상을 모두 막는다(/tmp 같은 임시 폴더, 아래 예외 경로도). /dev/ 와 앞부분을
  모르는 대상($X/...)은 레인 판정처럼 지나간다.
- scope 가 있으면 대상이 그 경로 중 하나이거나 그 아래여야 한다. 대상이 <저장소>/.claude/worktrees/<이름>/X 면 <저장소>/X
  로도 본다(저장소 기준 범위가 세션이 옮겨 간 worktree 에도 맞게). git 쓰기의 대상은 저장소 전체라 위로 .git 이 있는 폴더를
  찾아, 그 저장소가 범위를 품거나 범위 안이면 지나간다(범위가 하위 폴더여도 커밋과 push 를 하게). git clone, init 은 새
  폴더에 쓰니 그 폴더를 범위와 견준다. 경로를 받는 git 쓰기는 그 경로를 범위와 견준다(D-20261215-03): git checkout -- 뒤,
  git rm, git restore 의 경로 인자(-C, cd 기준)와 git apply 를 부른 폴더(하위 폴더에서 부르면 그 밖은 건너뛴다)다.
  -- 없는 checkout, 변수나 명령 치환으로 시작하는 경로, pathspec magic(:/), --pathspec-from-file 은 경로를 몰라 예전처럼
  저장소 단위로 본다. 저장소 기준 범위는 본 checkout 과 다른 worktree 의 같은 경로도 받는다.
  범위 밖이어도 이 세션 작업 자리에는 쓴다(D-20261215-02): Claude 메모리(~/.claude/projects/*/memory), 계획 파일
  (~/.claude/plans), claude --bg 작업 임시 폴더(~/.claude/jobs/<sessionId 앞 8자리>/tmp), Claude Code 세션 임시 폴더
  (<CLAUDE_CODE_TMPDIR 또는 시스템 임시 폴더>/claude-<uid>/<프로젝트>/<sessionId>, scratchpad 가 든 곳). ~/.claude 는
  CLAUDE_CONFIG_DIR 가 있으면 그 폴더다. /tmp 전체, 다른 세션 임시 폴더, 그 밖의 ~/.claude 는 범위 밖이면 막는다.
- 기록이 없거나, 읽지 못하거나, 범위와 read_only 가 없는 세션은 예전과 같다. sessionId 가 기록의 id 로 시작하지 않는 세션
  (sessionId 가 바뀌었다면)도 기록을 못 찾아 예전과 같다.

실행 기록: 판정을 마칠 때마다(막든 지나가든) <허브>/.lanekeeper/lane_guard.json 에 시각, 세션 id 앞 8자리, 도구 이름을
남긴다(hubpath.mark_guard). 훅이 아예 돌지 않으면 차단도 오류도 없으니 lk doctor 와 대시보드가 이 기록의 나이로 알아챈다.
쓰지 못해도 판정은 그대로다.
옵션 lane_message_hub_only 는 CLAUDE_PLUGIN_OPTION_LANE_MESSAGE_HUB_ONLY 로 읽는다. hooks.json 이 설정하지 않은 선택 옵션을
${user_config.X} 로 치환하면 Claude Code 가 default 를 쓰지 않고 훅을 건너뛰어(2.1.353 실측) 인자로 받지 않는다.
"""
import fnmatch
import json
import os
import posixpath
import re
import shlex
import sys
import tempfile

from hubpath import NT, inside, mark_guard, native, norm

HUB = 'HUB'
LANES = 'lanes.json'
WRITE_TOOLS = ('Edit', 'Write', 'MultiEdit', 'NotebookEdit')
SPLIT = {';', ';;', '&&', '||', '|', '&', '|&', '(', ')'}
REDIRECT = {'>', '>>', '>|', '&>', '&>>', '>&'}
WRAPPERS = ('sudo', 'command', 'builtin', 'env', 'nohup', 'time', 'exec', 'timeout', 'nice', 'stdbuf')
KEYWORDS = ('if', 'then', 'else', 'elif', 'while', 'until', 'do', '{', '!')
WRAPPER_ARGS = {'sudo': ('-u', '-g', '-C', '-D', '-h', '-p', '-r', '-t', '-U'), 'env': ('-u', '-C', '-S'),
                'nice': ('-n',), 'timeout': ('-s', '-k', '--signal', '--kill-after'), 'stdbuf': ('-i', '-o', '-e')}
SEP_CHARS = set(';&|()\n')
# 히어독 본문은 명령이 아니다. 여는 줄의 나머지는 두고 본문과 끝 줄만 걷어낸다
HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1([^\n]*)\n(?:.*?\n)?[ \t]*\2[ \t]*(?=\n|$)", re.S)
WILD = re.compile(r'[*?]')     # lanes.json 경로의 와일드카드
UNKNOWN = re.compile(r'[$`]')   # 셸이 풀어야 아는 부분(변수, 명령 치환)
WORKTREE = re.compile(r'/\.claude/worktrees/[^/]+(?=/|$)')   # norm() 을 거친 경로의 <저장소>/.claude/worktrees/<이름>
TASKS = ('.lanekeeper', 'tasks')   # lk spawn 기록 자리(허브 폴더 아래)


def read_json(path):
    """(값, 이유). 파일이 없으면 (None, ''), 읽지 못하면 (None, 이유)."""
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f), ''
    except FileNotFoundError:
        return None, ''
    except (OSError, ValueError) as e:
        return None, str(e)[:200] or type(e).__name__


def read_roster(hub):
    """허브 폴더 agents.json. 없거나 깨졌으면 {}."""
    d, _ = read_json(os.path.join(native(hub), 'agents.json'))
    return d if isinstance(d, dict) else {}


def lanes_problem(lanes):
    """lanes 값의 모양이 틀렸으면 이유, 맞으면 ''. 레인마다 경로 문자열 하나나 문자열 목록이다."""
    if not isinstance(lanes, dict):
        return '"lanes" 가 객체가 아님'
    for lane, paths in lanes.items():
        if isinstance(paths, list) and all(isinstance(p, str) for p in paths) or isinstance(paths, str):
            continue
        return '레인 %s 의 경로가 문자열이나 문자열 목록이 아님' % lane
    return ''


def read_lanes(hub):
    """(lanes, 읽은 파일, 이유). lanes.json 이 있으면 그것만, 없으면 agents.json 의 "lanes"(0.7 까지의 자리)를 읽는다.

    둘 다 없거나 agents.json 에 "lanes" 가 없으면 ({}, 파일 또는 '', ''). 읽지 못하면 (None, 그 파일, 이유).
    agents.json 은 허브가 자주 고치는 명부라 깨지기 쉽다. lanes.json 으로 옮기면 명부가 깨져도 레인 보호가 남는다.
    """
    path = os.path.normpath(os.path.join(native(hub), LANES))   # 알림에 쓰는 경로라 이 OS 꼴로
    d, why = read_json(path)
    if d is not None or why:
        if why:
            return None, path, why
        if not isinstance(d, dict) or 'lanes' not in d:
            return None, path, '"lanes" 키가 있는 JSON 객체가 아님'
        why = lanes_problem(d['lanes'])
        return (None, path, why) if why else (d['lanes'], path, '')
    path = os.path.normpath(os.path.join(native(hub), 'agents.json'))
    d, why = read_json(path)
    if d is None and not why:
        return {}, '', ''
    if why or not isinstance(d, dict):
        # 깨진 명부에 lanes 가 보이면 잃는 레인이 있으니 읽지 못함이다. 안 보이면(nipa 처럼 처음부터 없음) 잃을 것이 없다
        try:
            with open(path, encoding='utf-8-sig', errors='replace') as f:
                had = re.search(r'"lanes"\s*:', f.read())
        except OSError:
            had = True
        return (None, path, why or 'JSON 객체가 아님') if had else ({}, path, '')
    why = 'lanes' in d and lanes_problem(d['lanes'])
    return (None, path, why) if why else (d.get('lanes') or {}, path, '')


def lane_name(lane):
    """레인 이름. hub 는 대소문자를 가리지 않고 HUB 로 맞춘다(nipa agents.json 은 "lane": "hub")."""
    lane = str(lane or '')
    return HUB if lane.upper() == HUB else lane


def lane_roots(hub, lanes, nt=NT):
    """[(정규화된 경로, 레인)]. 깊은 경로가 앞이고, 깊이가 같으면 와일드카드 없는 경로가 앞. 허브 폴더는 HUB."""
    out = [(norm(hub, nt), HUB)]
    for lane, paths in (lanes.items() if isinstance(lanes, dict) else ()):
        for p in ([paths] if isinstance(paths, str) else paths if isinstance(paths, list) else []):
            if isinstance(p, str) and p.strip():
                out.append((norm(p, nt, hub), lane_name(lane)))
    return sorted(out, key=lambda x: (-x[0].rstrip('/').count('/'), bool(WILD.search(x[0])), -len(x[0])))


def parts_match(parts, pat):
    """폴더 이름마다 fnmatch. [ 는 글자 그대로 본다."""
    return all(fnmatch.fnmatchcase(a, b.replace('[', '[[]')) for a, b in zip(parts, pat))


def under_root(path, root):
    """path 가 root 이거나 그 아래인지. root 에 * 나 ? 가 있으면 폴더 이름 한 칸씩 맞춘다."""
    if not WILD.search(root):
        return inside(path, root)
    pat, parts = root.rstrip('/').split('/'), path.split('/')
    return len(parts) >= len(pat) and parts_match(parts, pat)


def holds(path, root):
    """path 를 지우면 root 도 지워지는지(root 가 path 이거나 그 아래일 수 있는지)."""
    if not WILD.search(root):
        return inside(root, path)
    pat, parts = root.rstrip('/').split('/'), path.rstrip('/').split('/')
    return len(parts) <= len(pat) and parts_match(parts, pat)


def owner(path, roots):
    for root, lane in roots:
        if under_root(path, root):
            return lane
    return None


def hub_names(roster):
    return {n for g in ('resident', 'task') for n, v in (roster.get(g) or {}).items()
            if isinstance(v, dict) and lane_name(v.get('lane')) == HUB}


def nonopts(args):
    return [a for a in args if not a.startswith('-')]


def positional(args, takes=()):
    """옵션이 아닌 인자. takes 는 값을 하나 받는 옵션이고 그 값은 뺀다. -- 뒤는 모두 위치 인자다."""
    out, it = [], iter(args)
    for a in it:
        if a == '--':
            out += list(it)
        elif a in takes:
            next(it, None)
        elif not a.startswith('-'):
            out.append(a)
    return out


def opt_values(args, short=(), long=()):
    """-d DIR, -dDIR, --directory DIR, --directory=DIR 꼴 옵션 값들."""
    out, it = [], iter(args)
    for a in it:
        if a == '--':
            break
        if a in short or a in long:
            v = next(it, None)
            out += [v] if v is not None else []
        elif a.startswith(tuple(x + '=' for x in long)):
            out.append(a.split('=', 1)[1])
        elif not a.startswith('--') and a[:2] in short and len(a) > 2:
            out.append(a[2:])
    return out


def is_abs(p):
    return p.startswith(('/', '~')) or ':' in p


def join(base, p):
    """base 기준 p. p 가 $ 나 ` 로 시작하면 절대 경로일 수도 있으니 base 를 붙이지 않는다(어디인지 모름)."""
    return p if not base or is_abs(p) or p[:1] in ('$', '`') else posixpath.join(base, p)


def fixed_part(p):
    """셸이 풀어야 아는 부분($, `) 앞까지 고정된 폴더. 없으면 p 그대로, 앞에 고정된 폴더가 없으면 None."""
    m = UNKNOWN.search(p)
    if not m:
        return p
    pre = p[:m.start()]
    k = max(pre.rfind('/'), pre.rfind('\\'))
    return None if k < 0 else pre[:k] or pre[:k + 1]


def sed_files(args):
    files, script_given, skip = [], False, False
    for a in args:
        if skip:
            skip = False
        elif a in ('-e', '-f', '--expression', '--file'):
            script_given = skip = True
        elif a.startswith(('--expression=', '--file=')):
            script_given = True
        elif not a.startswith('-'):
            files.append(a)
    return files if script_given else files[1:]


# git 하위 명령 중 저장소를 바꾸지 않는 것. fetch 는 원격 추적 ref 만 바꾸고 작업 트리와 로컬 브랜치를 건드리지 않아 읽기로 본다
GIT_READ = {'status', 'log', 'diff', 'show', 'blame', 'annotate', 'grep', 'describe', 'shortlog', 'rev-parse', 'rev-list',
            'ls-files', 'ls-tree', 'ls-remote', 'cat-file', 'merge-base', 'name-rev', 'for-each-ref', 'show-ref',
            'show-branch', 'whatchanged', 'var', 'help', 'version', 'count-objects', 'check-ignore', 'check-attr',
            'fetch', 'cherry', 'range-diff', 'archive', 'difftool', 'verify-commit', 'verify-tag', 'fsck', 'merge-tree',
            'diff-tree', 'diff-index', 'diff-files', 'check-ref-format', 'check-mailmap',
            'credential'}   # credential 은 저장소가 아니라 자격 증명 저장소를 읽고 쓴다
GIT_OPT_ARG = {'-C', '-c', '--git-dir', '--work-tree', '--namespace', '--config-env', '--super-prefix'}
BRANCH_WRITE = {'-d', '-D', '--delete', '-m', '-M', '--move', '-c', '-C', '--copy', '-f', '--force', '-u',
                '--set-upstream-to', '--unset-upstream', '--edit-description', '-t', '--track', '--no-track',
                '--create-reflog'}
BRANCH_LIST = {'-l', '--list', '--contains', '--no-contains', '--merged', '--no-merged', '--points-at', '-a', '--all',
               '-r', '--remotes', '--show-current', '-v', '-vv', '--verbose', '--format', '--sort'}
TAG_WRITE = {'-a', '--annotate', '-s', '--sign', '-u', '--local-user', '-d', '--delete', '-f', '--force', '-m',
             '--message', '-F', '--file', '-e', '--edit'}
TAG_LIST = {'-l', '--list', '-n', '--contains', '--no-contains', '--merged', '--no-merged', '--points-at', '--sort',
            '--format'}
CONFIG_READ = {'--get', '--get-all', '--get-regexp', '--get-urlmatch', '--get-color', '--get-colorbool', '-l', '--list'}
CONFIG_WRITE = {'--unset', '--unset-all', '--add', '--replace-all', '--rename-section', '--remove-section', '-e', '--edit'}
# git clone, init 에서 값을 하나 받는 옵션. 그 값을 위치 인자(저장소 주소, 폴더)로 세지 않는다
CLONE_ARGS = ('-b', '--branch', '-o', '--origin', '-c', '--config', '--depth', '--reference', '--reference-if-able',
              '-u', '--upload-pack', '--template', '--separate-git-dir', '-j', '--jobs', '--filter', '--shallow-since',
              '--shallow-exclude', '--server-option', '--bundle-uri', '--ref-format', '--object-format',
              '--initial-branch', '--revision')
PATCH_ARGS = ('-p', '-d', '--directory', '-i', '--input', '-o', '--output', '-r', '--reject-file', '-F', '--fuzz', '-B',
              '--prefix', '-z', '--suffix', '-V', '--version-control', '-Y', '--basename-prefix', '-D', '--ifdef', '-g',
              '--get')


def git_reads(sub, rest):
    """이 git 하위 명령이 읽기만 하는지. 모르는 하위 명령은 쓰기로 본다."""
    if sub in GIT_READ:
        return True
    pos = positional(rest)
    opts = {a.split('=', 1)[0] for a in rest if a.startswith('-')}
    first = pos[0] if pos else ''
    if sub == 'branch':
        return not opts & BRANCH_WRITE and (not pos or bool(opts & BRANCH_LIST))
    if sub == 'tag':
        return not opts & TAG_WRITE and (not pos or bool(opts & TAG_LIST))
    if sub == 'config':
        return bool(opts & CONFIG_READ) or first in ('get', 'list') or len(pos) == 1 and not opts & CONFIG_WRITE
    if sub == 'format-patch':
        return '--stdout' in opts
    if sub == 'apply':
        return bool(opts & {'--check', '--stat', '--numstat', '--summary'})
    return {'remote': not pos or first in ('show', 'get-url', 'update', 'prune'), 'stash': first in ('list', 'show'),
            'worktree': first == 'list', 'reflog': not pos or first in ('show', 'exists'),
            'notes': not pos or first in ('list', 'show'), 'submodule': not pos or first in ('status', 'summary')
            }.get(sub, False)


def git_prefix(args):
    """git 다음 인자들의 앞 옵션. (-C 폴더, --work-tree, --git-dir, 하위 명령 자리). -C 는 앞의 -C 에 이어 붙는다."""
    c, tree, gitdir, i = '', '', '', 0
    while i < len(args) and args[i].startswith('-'):
        k, _, v = args[i].partition('=')
        if args[i] in GIT_OPT_ARG:
            k, v = args[i], args[i + 1] if i + 1 < len(args) else ''
            i += 1
        if k == '-C' and v:
            c = join(c, v)
        elif k == '--work-tree':
            tree = v
        elif k == '--git-dir':
            gitdir = v
        i += 1
    return c, tree, gitdir, i


def git_target(args):
    """git 다음 인자들의 쓰기 대상 폴더. 읽기 명령이면 None. --work-tree 가 --git-dir 보다 앞선다."""
    c, tree, gitdir, i = git_prefix(args)
    if i >= len(args) or git_reads(args[i], args[i + 1:]):
        return None
    sub = args[i]
    pos = positional(args[i + 1:], CLONE_ARGS if sub in ('clone', 'init') else ())
    where = tree or gitdir
    if sub == 'clone':
        where = pos[-1] if len(pos) >= 2 else ''
    elif sub == 'init' and pos:
        where = pos[-1]
    return join(c, where) if where else c or '.'


def git_paths(args):
    """경로를 받는 git 쓰기(checkout --, rm, restore, apply)가 쓰는 경로들(-C 를 붙임). 경로를 알 수 없으면 None.

    checkout 은 -- 뒤만 경로다(-- 가 없으면 브랜치와 가를 수 없다). apply 의 인자는 읽는 패치 파일이고, 저장소 하위 폴더에서
    부르면 그 폴더 밖 경로는 건너뛰니 부른 폴더가 대상이다. 변수나 명령 치환으로 시작하는 경로, pathspec magic(:/, :(top)),
    --pathspec-from-file 은 어디인지 모르니 None 이고, 그때는 예전처럼 저장소 단위로 본다. --work-tree, --git-dir 를 주면 경로가
    다른 작업 트리 기준이라 None 이다(저장소 단위로 그 작업 트리를 본다).
    """
    c, tree, gitdir, i = git_prefix(args)
    if tree or gitdir or i >= len(args) or git_reads(args[i], args[i + 1:]):
        return None
    sub, rest = args[i], args[i + 1:]
    if sub == 'apply':
        return [c or '.']
    if sub == 'checkout':
        ps = rest[rest.index('--') + 1:] if '--' in rest else []
    elif sub in ('rm', 'restore'):
        ps = positional(rest, ('-s', '--source') if sub == 'restore' else ())
    else:
        return None
    if not ps or any(a.startswith('--pathspec-from-file') for a in rest) or any(p[:1] in '$`:' for p in ps):
        return None
    return [join(c, p) for p in ps]


def git_sub(args):
    """git 다음 인자들의 하위 명령(앞 옵션과 그 값은 건너뜀). 없으면 ''."""
    i = 0
    while i < len(args) and args[i].startswith('-'):
        i += 2 if args[i] in GIT_OPT_ARG else 1
    return args[i] if i < len(args) else ''


def strip_wrappers(args):
    """FOO=1 cmd, sudo -u x cmd, timeout 30 cmd, nice -n 5 cmd 에서 cmd 부터."""
    while args:
        a = args[0]
        if '=' in a and not a.startswith('-'):
            args.pop(0)
        elif a in KEYWORDS:
            args.pop(0)                               # if, then, do, {, ! 뒤가 명령이다
        elif a in WRAPPERS:
            args.pop(0)
            while args and args[0].startswith('-'):
                if args.pop(0) in WRAPPER_ARGS.get(a, ()) and args:
                    args.pop(0)
            if a == 'timeout' and args:
                args.pop(0)                           # 시간
        else:
            break
    return args


def find_deletes(rest):
    """find 가 지우는(-delete, -exec rm) 시작 경로들. 지우지 않으면 []."""
    dele = '-delete' in rest or any(a in ('-exec', '-execdir', '-ok', '-okdir') and posixpath.basename(b) in
                                    ('rm', 'rmdir', 'unlink') for a, b in zip(rest, rest[1:]))
    if not dele:
        return []
    i = 0
    while i < len(rest) and (rest[i] in ('-H', '-L', '-P', '-D') or rest[i].startswith('-O')):
        i += 2 if rest[i] == '-D' else 1
    starts = []
    for a in rest[i:]:
        if a.startswith('-') or a in ('!', '(', ')'):
            break
        starts.append(a)
    return starts or ['.']


def command_targets(name, rest):
    """명령 하나의 [(대상, 지우기인지)]."""
    if name == 'tee':
        return [(p, False) for p in nonopts(rest)]
    if name == 'sed' and any(a.startswith(('-i', '--in-place')) for a in rest):
        return [(p, False) for p in sed_files(rest)]
    if name in ('cp', 'mv', 'install', 'ln'):
        dest = opt_values(rest, ('-t',), ('--target-directory',))
        pos = positional(rest, ('-t', '-S', '--suffix', '-m', '--mode', '-o', '--owner', '-g', '--group'))
        if not dest:
            dest = pos[-1:] if len(pos) >= 2 else ['.'] if name == 'ln' and pos else []
            pos = pos[:-1]
        return [(p, False) for p in dest] + [(p, True) for p in pos if name == 'mv']
    if name in ('rm', 'rmdir', 'unlink'):
        return [(p, True) for p in positional(rest)]
    if name in ('touch', 'mkdir', 'truncate'):
        return [(p, False) for p in positional(rest, ('-r', '-d', '-t', '-m', '-s', '--reference', '--date', '--mode',
                                                       '--size'))]
    if name in ('chmod', 'chown', 'chgrp'):
        pos = positional(rest)
        return [(p, False) for p in (pos if any(a.startswith('--reference') for a in rest) else pos[1:])]
    if name == 'dd':
        return [(a[3:], False) for a in rest if a.startswith('of=')]
    if name == 'patch':
        d = opt_values(rest, ('-d',), ('--directory',))
        p = (opt_values(rest, ('-o',), ('--output',)) or positional(rest, PATCH_ARGS) or [''])[0]
        return [(join(d[-1], p) if d and p else d[-1] if d else p or '.', False)]
    if name == 'find':
        return [(p, True) for p in find_deletes(rest)]
    if name == 'git':
        t = git_target(rest)
        return [(t, False)] if t else []
    return []


def split_ops(t):
    """shlex 가 붙여 읽은 연산자 묶음(');', '&&(')을 하나씩 나눈다."""
    out, i = [], 0
    while i < len(t):
        n = 2 if t[i:i + 2] in SPLIT else 1
        out.append(t[i:i + n])
        i += n
    return out


def bash_targets(cmd, names=False):
    """명령 문자열의 쓰기 대상 [(경로, 그때까지 cd 한 폴더 또는 '', 지우기인지)]. 따옴표가 깨져 못 읽으면 [].

    names 면 끝에 명령 이름(리다이렉트는 '>')을 붙인 네 칸이다. 쓰기 범위 판정이 git 대상을 가른다. 경로를 받는 git 쓰기는
    저장소 단위 항목('git paths')에 이어 경로마다 'git path' 항목이 붙는다. 'git path' 는 names 일 때만 나온다(레인 판정은
    예전처럼 저장소 단위).
    """
    out = bash_named_targets(cmd)
    return out if names else [t[:3] for t in out if t[3] != 'git path']


def bash_named_targets(cmd):
    try:
        cmd = HEREDOC.sub(lambda m: '<< ' + m.group(2) + m.group(3), cmd)
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=';&|()<>\n')
        lex.whitespace_split = True
        lex.whitespace = ' \t\r'   # 따옴표 밖 줄바꿈은 명령을 나눈다
        lex.commenters = ''
        toks = list(lex)
    except ValueError:
        return []
    toks = [p for t in toks for p in (split_ops(t) if set(t) <= SEP_CHARS and t not in SPLIT else [t])]
    out, base, stack, cur = [], '', [], []
    for t in toks + [';']:
        if t not in SPLIT and not (set(t) <= SEP_CHARS and '\n' in t):
            cur.append(t)
            continue
        args, it = [], iter(cur)
        for w in it:
            if w in REDIRECT:
                if args and re.fullmatch(r'\d{1,2}', args[-1]):
                    args.pop()                        # 2>/dev/null 의 2 는 fd 다. shlex 가 2 와 > 로 나눈다
                nxt = next(it, '')
                if nxt and not nxt.isdigit() and nxt != '-':
                    out.append((nxt, base, False, '>'))
            elif w in ('<', '<<', '<<<', '<>', '<&'):
                next(it, '')
            else:
                args.append(w)
        cur = []
        args = strip_wrappers(args)
        if args:
            name, rest = posixpath.basename(args[0]), args[1:]
            dest = nonopts(rest)
            if name in ('cd', 'pushd') and ('-' in rest or not dest):
                base = '~' if name == 'cd' and not rest else '$OLDPWD'   # cd 만은 집, cd - 와 pushd 만은 모름
            elif name in ('cd', 'pushd') and len(dest) == 1:
                base = join(base, dest[0])
            else:
                # git clone, init 은 저장소가 아니라 새 폴더에 쓴다. 쓰기 범위 판정이 저장소 전체로 보지 않게 이름을 가른다
                kind = 'git ' + git_sub(rest) if name == 'git' and git_sub(rest) in ('clone', 'init') else name
                paths = git_paths(rest) if kind == 'git' else None
                out += [(p, base, d, 'git paths' if paths else kind) for p, d in command_targets(name, rest)]
                out += [(p, base, False, 'git path') for p in paths or ()]
        if t == '(':
            stack.append(base)                        # 괄호(서브셸) 안 cd 는 괄호 밖으로 잇지 않는다
        elif t == ')' and stack:
            base = stack.pop()
    return out


def targets(inp, names=False):
    """[(경로, cd 한 폴더, 지우기인지)]. names 면 끝에 명령 이름(Edit 류는 도구 이름)을 붙인다."""
    ti = inp.get('tool_input') or {}
    tool = inp.get('tool_name') or ''
    if tool in WRITE_TOOLS:
        f = ti.get('file_path') or ti.get('notebook_path')
        return [(f, '', False, tool)[:4 if names else 3]] if f else []
    if tool == 'Bash':
        return bash_targets(ti.get('command') or '', names)
    return []


def find_session(hub, sid):
    """lk spawn 기록(<허브>/.lanekeeper/tasks/*.json)의 sessions[] 에서 이 세션 항목. 없거나 읽지 못하면 None.

    sid 는 훅 입력의 session_id(sessionId 전체)다. 항목의 id 는 claude --bg 출력의 앞 8자리라 앞자리로 맞춘다. 훅은 모든 세션의
    도구 호출마다 도니, 파일마다 원문에 앞 8자리가 있을 때만 JSON 으로 읽는다.
    """
    sid = str(sid or '')
    if not hub or len(sid) < 8:
        return None
    folder = os.path.join(native(hub), *TASKS)
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    best = None
    for n in names:
        if not n.endswith('.json'):
            continue
        try:
            with open(os.path.join(folder, n), encoding='utf-8-sig') as f:
                text = f.read()
        except (OSError, ValueError):                 # 손으로 고쳐 UTF-8 이 아닌 파일(UnicodeDecodeError)도 건너뛴다
            continue
        if sid[:8] not in text:
            continue
        try:
            d = json.loads(text)
        except ValueError:
            continue
        sessions = d.get('sessions') if isinstance(d, dict) else None
        for s in sessions if isinstance(sessions, list) else []:
            if not isinstance(s, dict) or s.get('engine') or not isinstance(s.get('id'), str):
                continue                                  # Paseo 세션에는 훅이 돌지 않는다
            i = s['id']
            if i and (i == sid or len(i) == 8 and sid[:8] == i) and (
                    best is None or str(s.get('spawned_at') or '') >= str(best.get('spawned_at') or '')):
                best = s
    return best


def worktree_forms(path):
    """path 와, 그 안의 <저장소>/.claude/worktrees/<이름> 을 <저장소> 로 접은 꼴들."""
    return [path] + [path[:m.start()] + path[m.end():] or '/' for m in WORKTREE.finditer(path)]


def repo_top(path):
    """path 나 그 위에서 .git(폴더나 worktree 의 파일)이 있는 폴더. 없으면 None. git 을 부르지 않는다."""
    d = path.rstrip('/')
    while d:
        if os.path.exists(d + '/.git'):
            return d
        up = posixpath.dirname(d)
        if up == d:
            return None
        d = up.rstrip('/')
    return None


SID_CHARS = re.compile(r'[A-Za-z0-9-]{8,}')


def scope_exempt_roots(sid, nt=NT):
    """--scope 밖이어도 쓰는 자리(D-20261215-02). 정규화한 경로들이고 * 는 폴더 이름 한 칸이다.

    Claude 메모리(<설정>/projects/*/memory), 계획 파일(<설정>/plans), 이 세션 임시 폴더 둘이다. <설정> 은 CLAUDE_CONFIG_DIR,
    없으면 ~/.claude 다. 임시 폴더는 claude --bg 작업의 <설정>/jobs/<sessionId 앞 8자리>/tmp 와 Claude Code 가 세션마다 만드는
    <임시 루트>/claude-<uid>/<프로젝트>/<sessionId>(scratchpad 가 든 곳)다. 임시 루트는 CLAUDE_CODE_TMPDIR, 없으면 시스템
    임시 폴더다. /tmp 전체나 다른 세션 폴더는 들지 않는다. sid(훅 입력 session_id)를 모르면 임시 폴더는 뺀다.
    """
    cfg = os.environ.get('CLAUDE_CONFIG_DIR') or '~/.claude'
    out = [cfg + '/projects/*/memory', cfg + '/plans']
    sid = str(sid or '')
    if SID_CHARS.fullmatch(sid):
        out.append('%s/jobs/%s/tmp' % (cfg, sid[:8]))
        if len(sid) > 8:
            tmp = os.environ.get('CLAUDE_CODE_TMPDIR') or tempfile.gettempdir()
            uid = os.getuid() if hasattr(os, 'getuid') else '*'
            out.append('%s/claude-%s/*/%s' % (tmp, uid, sid))
    return [norm(p, nt) for p in out]


def scope_check(ts, session, nt, cwd, sid=''):
    """쓰기 범위(lk spawn --scope, --read-only)로 막을 이유, 아니면 None. ts 는 targets(names=True) 값이고 sid 는 훅 입력의
    session_id 다."""
    if not isinstance(session, dict):
        return None
    scope = session.get('scope')
    scope = [p for p in scope if isinstance(p, str) and p.strip()] if isinstance(scope, list) else []
    ro = session.get('read_only') is True
    if not ro and not scope:
        return None
    roots = [norm(p, nt) for p in scope]
    exempt = None
    for f, base, _, name in ts:
        if not f or f.startswith('/dev/') or name == 'git paths':
            continue                                  # git paths 는 뒤따르는 git path 항목(경로마다)으로 본다
        full = join(base, f)
        known = fixed_part(full)
        if known is None:
            continue                                  # 레인 판정처럼 어디인지 모르는 대상은 지나간다
        if ro:
            return ('이 세션은 읽기 전용으로 띄웠다(lk spawn --read-only). 파일을 쓰지 않는다: %s. 고칠 것은 보고에 적어 '
                    '허브에 보낸다.' % f)
        path = norm(known, nt, cwd)
        exempt = scope_exempt_roots(sid, nt) if exempt is None else exempt
        if any(under_root((repo_top(path) or path) if name == 'git' else path, r) for r in exempt):
            continue                                  # 메모리, 계획 파일, 이 세션 임시 폴더
        if known != full and any(holds(path, r) for r in roots):
            continue                                  # 풀지 못한 부분 아래에 범위가 있을 수 있다
        if name == 'git':                             # 저장소 전체가 대상이다. 범위를 품은 저장소면 된다
            forms = worktree_forms(repo_top(path) or path)
            if any(holds(v, r) or under_root(v, r) for v in forms for r in roots):
                continue
        elif any(under_root(v, r) for v in worktree_forms(path) for r in roots):
            continue
        return ('%s 는 이 세션의 쓰기 범위 밖이다(lk spawn --scope: %s). 범위 밖을 고쳐야 하면 쓰지 말고 허브에 보고한다.'
                % (f, ', '.join(scope)))
    return None


def check(inp, hub, project='', nt=NT, roster=None, message_hub_only=False, lanes=None, session=None):
    """막을 이유 문자열, 아니면 None. project 는 CLAUDE_PROJECT_DIR(없으면 입력의 cwd).

    roster 와 lanes 는 시험용이다. lanes 는 read_lanes() 꼴 (lanes, 파일, 이유)이고, 없고 roster 가 있으면 roster 의 "lanes" 를 쓴다.
    session 도 시험용이다. lk spawn 기록의 세션 항목이고({} 는 기록 없음), 없으면 입력의 session_id 로 허브 기록에서 찾는다.
    """
    if not hub:
        return None
    if lanes is None:
        lanes = read_lanes(hub) if roster is None else (roster.get('lanes') or {}, 'agents.json', '')
    got, where, why = lanes
    roots = lane_roots(hub, got, nt)
    cwd = inp.get('cwd') or ''
    mine = owner(norm(project or cwd, nt), roots)
    if inp.get('tool_name') == 'SendMessage':
        to = str((inp.get('tool_input') or {}).get('to') or '').strip()
        names = hub_names(read_roster(hub) if roster is None else roster)
        if message_hub_only and mine != HUB and to and not to.startswith('uds:') and to != 'main' \
                and to.split(' [')[0].casefold() not in {n.casefold() for n in names}:
            return '이 설정에서 워커는 허브(%s)에게만 메시지를 보낸다. 다른 세션에 전할 것은 허브에 보고해라.' % (
                ', '.join(sorted(names)) or 'agents.json 에서 lane 이 HUB 인 세션')
        return None
    ts = targets(inp, names=True)
    for f, base, dele, kind in ts:
        if not f or f.startswith('/dev/') or kind == 'git path':
            continue                                  # git 경로 항목은 쓰기 범위만 본다. 레인은 저장소 단위 항목으로 본다
        known = fixed_part(join(base, f))
        if known is None:
            continue                                  # $X/..., cd $X 뒤 상대 경로: 어디인지 모르니 판정하지 않는다
        path = norm(known, nt, cwd)
        lane = owner(path, roots)
        if lane and lane != mine:
            if lane == HUB:
                return '허브 폴더 파일은 허브만 고친다. 바꿀 내용은 SendMessage 로 허브 세션에 보고해라. (%s)' % f
            return '%s 는 레인 %s 소유다. 고칠 일은 SendMessage 로 허브에 요청해라.' % (f, lane)
        if got is None and lane != HUB:
            return ('레인 정의 %s 를 읽지 못해(%s) 허브 폴더 밖 쓰기를 모두 막는다. 허브 세션이나 사용자가 이 파일을 고치면 '
                    '풀린다. 허브 팀 세션이면 SendMessage 로 허브에 알린다. (%s)' % (where, why, f))
        # 풀지 못한 부분이 있으면 고정된 앞부분 아래 어디를 지우는지 모르니 이 검사는 하지 않는다
        under = dele and known == join(base, f) and next(((r, n) for r, n in roots if n != mine and holds(path, r)), None)
        if under:
            return '%s 아래에 레인 %s 경로(%s)가 있다. 지울 일은 SendMessage 로 허브에 요청해라.' % (f, under[1], under[0])
    if not ts:
        return None                                   # 쓰기가 없으면 기록을 찾지 않는다
    if session is None:
        session = find_session(hub, inp.get('session_id'))
    return scope_check(ts, session, nt, cwd, inp.get('session_id'))


def main():
    for s in (sys.stdin, sys.stdout, sys.stderr):
        s.reconfigure(encoding='utf-8')   # Windows 는 기본이 로캘 코드 페이지(cp949)
    try:
        inp = json.load(sys.stdin)
    except ValueError:
        return 0
    # 환경 변수(설정하지 않으면 오지 않는다)나 예전 hooks.json 이 넘기던 첫 인자 중 하나가 켜짐이면 메시지를 막는다
    vals = sys.argv[1:2] + [os.environ.get('CLAUDE_PLUGIN_OPTION_LANE_MESSAGE_HUB_ONLY', '')]
    flag = any(v.strip().lower() in ('true', '1', 'yes', 'on') for v in vals)
    hub = os.environ.get('CLAUDE_PLUGIN_OPTION_HUB_DIR', '')
    why = check(inp, hub, os.environ.get('CLAUDE_PROJECT_DIR', ''), message_hub_only=flag)
    if hub.strip():
        try:
            mark_guard(hub, inp.get('session_id'), inp.get('tool_name'))
        except Exception:
            pass                                      # 기록은 훅이 도는지 볼 때만 쓴다. 무슨 일이 있어도 판정을 바꾸지 않는다
    if why:
        print(why, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
