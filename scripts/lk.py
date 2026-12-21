#!/usr/bin/env python3
"""lk: 작업 세션을 띄우고 닫는다. 허브와 슈퍼바이저가 claude --bg, claude rm 대신 쓴다(설정 예시가 그 둘을 deny 한다).

  lk skills init [--catalog <Skills Hub>]
  lk skills route (--category <분류> | --skill <이름>) [--skill <이름>]... [--task <요약>] | --management
  lk hub [--engine claude|codex] [--hub <허브>]
  lk send <이름 또는 id> <배정문 또는 ->
  lk status|wait|recover <이름 또는 id>
  lk doctor|list|usage
  lk skills sync [--catalog <Skills Hub>]
  lk spawn --name task-T<YYYYMMDD>-<NN>-<주제> --cwd <저장소> [--engine claude|codex|antigravity] [--model <id>]
           [--category <분류>] [--skill <이름>]... [--task <요약>] [--effort high] [--verify "<명령>"]... [--scope <경로>]... [--read-only] [--hub <허브>]
           [-- <claude 나 paseo run 인자>...]
  lk spawn --resident <agents.json resident 이름> [--cwd <폴더>] [--effort high] [--hub <허브>] [-- <claude 인자>...]
  lk verify <T-YYYYMMDD-NN 또는 작업 세션 이름> [--session <이름 또는 id>] [--verbose] [--hub <허브>]
  lk close <이름 또는 id> [--hub <허브>]

플러그인 bin/lk 가 이 파일을 부른다. 플러그인이 켜져 있으면 bin/ 이 Bash 도구 PATH 에 있다.
허브 폴더: --hub, 환경 변수 LANEKEEPER_HUB_DIR, cwd 와 그 위 폴더 중 lanes.json 이나 resident 가 있는 agents.json 이 든 곳 순.
엔진: 기본 claude 는 claude --bg 로 띄운다. codex 는 직접 codex exec 로 띄우고 lk send 로 같은 스레드를 이어 쓴다.
  이전 Paseo 연동을 명시한 paseo-codex 와 antigravity 는 Paseo CLI 로 띄운다:
  paseo run --no-wait --json --title <이름> --provider <엔진> [--model <id>] [--thinking <effort>] --mode full-access
  --cwd <저장소> [-- 뒤 인자] "<대기 한 줄>". 문서 묶음은 첫 배정을 --message 로 전달한다. 후속 요청은 paseo send 를 사용한다.
  paseo-codex 는 --effort 를 --thinking 으로 넘기고, antigravity 는 thinking 이 없어 --effort 를 거부한다(모델 id 로 고른다).
  paseo 를 부를 때 PASEO_AGENT_ID, PASEO_WORKSPACE_ID 는 뺀다. 허브가 Paseo 세션이면 이 둘이 물려 오는데, 두면 paseo run 이
  --cwd 를 버리고 허브 폴더에 허브의 자식으로 띄운다(허브를 보관하면 같이 보관된다). paseo 가 없으면 claude 엔진은 그대로다.
  그 폴더의 local workspace 가 있으면 --workspace 로 다시 쓴다. -- 뒤로 --title, --cwd, --workspace, --new-workspace,
  --worktree 같은 자리 옵션은 받지 않는다(worktree 에서 일할 세션은 worktree 를 --cwd 로 준다).
동시 작업 세션 상한: 환경 변수 LANEKEEPER_MAX_TASKS(기본 8). claude agents --json(끝난 세션 done 빼고)과 paseo ls --global
--json(보관한 세션과 끝난 세션 빼고)을 이름으로 합쳐 task- 로 시작하는 세션을 센다. Paseo 에서 끝난 세션은 status 가 idle(차례를
마치고 기다림)이나 closed(데몬에 올라 있지 않음)인 것이다. Paseo 도 이 둘을 끝난 것으로 본다(0.15.1 agent-manager.js
hasFinishedStatus). running, initializing, error 와 status 가 없거나 모르는 값이면 센다. 같은 이름 거부도 두 목록을 함께 보고,
끝난 세션은 claude 의 done 처럼 보지 않는다(이름이 겹치면 lk close 가 id 로 닫게 한다). 그래서 대기 한 줄을 마친 Paseo 세션은
허브가 첫 배정을 paseo send 로 보내기 전까지 세지 않는다. paseo 가 있는데 paseo ls 가 실패하면 claude 엔진은 알리고
띄우고(Paseo 세션은 세지 못함), Paseo 엔진은 실패로 멈춘다.
상주 세션은 이름이 task- 로 시작하지 않으니 세지 않는다. 막힌(blocked) 세션도 떠 있으니 센다.
--resident: 이름이 agents.json resident 에 있을 때만(대소문자까지 같게, task- 아님, lane HUB 아님) 띄운다. 이름 규칙과
  상한을 보지 않고 T 번호 기록을 남기지 않는다. --cwd 가 없으면 명부의 cwd. 같은 이름이 떠 있으면 거부한다.

spawn 기록: <허브>/.lanekeeper/tasks/<T>.json 과 <저장소 git 공통 폴더>/lanekeeper/tasks/<T>.json 에 같은 내용을 쓴다.
  {"task": "T-YYYYMMDD-NN", "verify": ["명령", ...], "sessions": [{"name", "id", "cwd", "spawned_at", "by", "args",
   "git_at_spawn": {"head", "dirty": [git status --porcelain 줄]} 또는 null, "scope": [절대 경로], "read_only": true}],
   "updated_at": ISO}
  검증 명령은 각 세션에 저장한다. 최상위 verify 는 이전 버전 호환용이다. scope 와 read_only 는 준 세션 항목에만 있다(한 T 의 다른 세션에
  옮지 않는다). 상대 --scope 는 --cwd 기준 절대 경로로 둔다. 둘을 함께 주면 거부한다.
쓰기 범위: hooks/lane_guard.py 가 훅 입력의 session_id 로 허브 쪽 기록에서 이 항목을 찾아 범위 밖 쓰기나(scope) 모든
  쓰기를(read_only) 막는다. 항목의 id 는 claude --bg 출력의 짧은 id 로 sessionId 앞 8자리다. Paseo 엔진(codex,
  antigravity)에는 lanekeeper 훅이 돌지 않아 경고하고 기록에만 남긴다.
verify: T 기록의 verify 명령을 세션이 일한 폴더(lk close 와 같게 transcript 의 session_places 로 찾음. Paseo 세션은 띄운
  폴더)에서 셸로 돌리고, 그 폴더의 git rev-parse --git-dir 아래 lanekeeper/verify.jsonl 에 명령마다 한 줄
  {"task", "session", "cmd", "exit", "head", "at"} 를 남긴다. 작업 트리 밖이라 "변경 없음" 검사에 걸리지 않는다.
  원본은 같은 폴더 아래 실행별 디렉터리에 저장한다. --verbose 는 각 명령이 끝나면 전체 출력을 보여 준다.
  기록에 세션이 여럿이면 마지막 것(--session 으로 고름). claude agents 에 없는 세션은 짧은 id 로 transcript 파일을 찾는다. 하나라도 실패면 1.
close: claude agents --json 의 cwd 는 믿을 수 없어(떠 있는 세션은 옮겨 간 worktree 일 때도 있고, 멈춘 세션은 띄운 폴더다)
  세션이 일한 곳은 그 transcript 에서 찾는다(session_places).
  - 옮겨 간 worktree(worktree-state, relocated, EnterWorktree 결과) 하나하나: 커밋하지 않은 변경(무시되지 않은 새 파일 포함,
    <저장소>/.claude/worktrees 는 뺌)이 없고 HEAD 가 원격 추적 브랜치나 main/master 에 들어 있어야 한다. 폴더가 없어졌으면
    그 브랜치가 남아 있을 때 브랜치를 본다.
  - 띄운 폴더: worktree 로 옮겨 가지 않았거나, 나와서 띄운 저장소에서 끝났을 때만 같은 검사를 한다. transcript 의 마지막 cwd 가
    남의 저장소나 허브 폴더면(셸이 따라간 곳) 보지 않는다. lk spawn 기록의 git_at_spawn 이 있으면 그때부터
    있던 변경 줄은 빼고, HEAD 가 그때와 같으면(세션이 커밋하지 않음) 된다. 옮겨 간 세션은 띄운 폴더의 사용자 파일을 보지 않는다.
  - transcript 를 찾지 못하면 어디서 일했는지 모르니 거부한다. git 이 없거나 실패해도 거부한다.
  그다음 claude stop, 다시 같은 검사, 기록, claude rm 순이다. claude rm 이 worktree 와 그 git 폴더를 지우니
  기록이 먼저다. rm 이 0 을 돌려줘도 claude agents --json --all 에 행이 남으면 실패로 알린다.
  기록은 <허브>/.lanekeeper/closed.jsonl 에 세션마다 한 줄(같은 sessionId 는 다시 쓰지 않음). branch, head, git, verify.runs 는
  세션이 마지막에 일한 곳(workdir) 기준이고, places 에 본 곳마다 {path, branch, head, git} 를 둔다.
  verified 는 검증 명령마다 이 T 의 마지막 lk verify 가 0 으로 끝났고 그 head 가 닫는 커밋과 같은지다. 아니면 막지 않고
  경고만 내고 verified false, 이유는 verify_note 에 둔다(Paseo 세션도 같다).
  토큰은 대시보드 claude_tokens() 와 같은 값이다(본문, subagents, workflows 포함, cache_read 는 total 밖에 따로).
  사본 폴더는 메시지 id 로 합치고, 다른 sessionId 가 물려받은 같은 id 는 먼저 시작한 원본 세션에 한 번만 센다.
  재지시(redirects)는 lk close 를 부른 세션(CLAUDE_CODE_SESSION_ID)이 그 세션에 보낸 메시지 수에서 첫 배정 하나를 뺀 값이다.
  부른 세션을 모르면(Claude 세션 밖에서 부름) 받은 메시지 전체에서 하나를 뺀다. 원래 수는 messages_in, from_caller 에 둔다.
close(Paseo 세션, paseo ls --global 에 이름이나 id, shortId 가 있을 때): paseo inspect 의 Cwd(띄운 폴더)를 위와 같은 git 검사
  (lk spawn 기록의 git_at_spawn 을 빼고)로 보고, paseo stop, 다시 검사, 기록, paseo archive --force, paseo inspect 로 보관 확인
  순이다. paseo stop 은 cancel 이 실패해도 0 이라 running 이 풀릴 때까지 30초 기다리고, 그래도 돌면 기록하지 않고 1 로
  끝난다. agent archive 는 폴더를 지우지 않지만(0.15.1) 기록을 먼저 남긴다. 세션이 띄운 폴더 밖에 스스로 만든 worktree 는
  알 수 없어 보지 않는다(그런 일은 worktree 를 --cwd 로 주어 띄운다). 기록 줄은 via "paseo", engine(provider), provider
  (provider/model), sessionId(Paseo id)를 두고, tokens, messages_in, from_caller, redirects 는 null, paseo_last_usage 에
  paseo inspect 의 LastUsage 를 그대로 둔다. claude 목록과 Paseo 목록에 같은 이름이 있으면 거부한다(id 로 닫는다).
종료 코드: 0 됨, 2 규칙으로 거부(안전한지 모를 때 포함), 1 claude 나 paseo 실패, 기록 실패, 검증 명령 실패. 출력은 UTF-8 이다.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'hooks'))
sys.path.insert(0, os.path.join(ROOT, 'dashboard'))
from hubpath import guard_warning, native, task_name  # noqa: E402
import lk_skills
import lk_codex
import server  # noqa: E402  claude_tokens, transcript_path, claude_scan, merge_messages, BG_OUT

MAX_TASKS = 8
STATE = '.lanekeeper'
REPLACE_TRIES = 20   # write_json 이 os.replace 를 다시 하는 횟수(0.1초씩)


class Refuse(Exception):
    code = 2


class Fail(Exception):
    code = 1


def run_claude(args, cwd=None):
    """(종료 코드, stdout, stderr). 시험은 이 함수를 바꿔 끼운다."""
    try:
        r = subprocess.run([shutil.which('claude') or 'claude'] + list(args), cwd=cwd, capture_output=True,
                           encoding='utf-8', errors='replace', timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        return 127, '', str(e)
    return r.returncode, r.stdout or '', r.stderr or ''


# lk 를 부른 셸에 물려 온 Paseo 호출자 표시. 허브가 Paseo 세션이면 남는데, 두면 paseo run 이 --cwd 대신 허브의 폴더와
# workspace 에 허브의 자식(paseo.parent-agent-id)으로 띄운다(0.15.1 intent.js resolvePlacement). 허브를 보관하면 같이 보관된다
PASEO_CALLER_ENV = ('PASEO_AGENT_ID', 'PASEO_WORKSPACE_ID')


def run_paseo(args):
    """(종료 코드, stdout, stderr). paseo 가 없으면 127, 돌리지 못하거나 시간을 넘기면 126. 시험은 이 함수를 바꿔 끼운다."""
    exe = shutil.which('paseo')
    if not exe:
        return 127, '', 'paseo 를 찾지 못했다'
    env = {k: v for k, v in os.environ.items() if k not in PASEO_CALLER_ENV}
    try:
        r = subprocess.run([exe] + list(args), capture_output=True, encoding='utf-8', errors='replace', timeout=120,
                           env=env)
    except (OSError, subprocess.SubprocessError) as e:
        return 126, '', 'paseo 를 돌리지 못했다: %s' % e
    return r.returncode, r.stdout or '', r.stderr or ''


def git_run(cwd, *args):
    """(종료 코드, stdout, stderr). git 이 없거나 시간을 넘기면 None."""
    try:
        r = subprocess.run(['git', '-C', cwd] + list(args), capture_output=True, encoding='utf-8', errors='replace',
                           timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.returncode, r.stdout or '', r.stderr or ''


def git_out(cwd, *args):
    """git 출력(앞뒤 공백 뺌), 실패하면 None."""
    r = git_run(cwd, *args)
    return r[1].strip() if r and r[0] == 0 else None


def in_git(cwd):
    """cwd 나 그 위 폴더에 .git(폴더나 worktree 의 파일)이 있는지. git 의 오류 문구는 로캘마다 달라 기대지 않는다."""
    d = os.path.abspath(cwd)
    while not os.path.exists(os.path.join(d, '.git')):
        if os.path.dirname(d) == d:
            return False
        d = os.path.dirname(d)
    return True


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).astimezone().isoformat(timespec='seconds')


def version():
    try:
        with open(os.path.join(ROOT, '.claude-plugin', 'plugin.json'), encoding='utf-8') as f:
            return str(json.load(f)['version'])
    except (OSError, ValueError, KeyError):
        return ''


def is_hub(d):
    if os.path.isfile(os.path.join(d, 'lanes.json')):
        return True
    try:
        with open(os.path.join(d, 'agents.json'), encoding='utf-8-sig') as f:
            return isinstance(json.load(f).get('resident'), dict)
    except (OSError, ValueError, AttributeError):
        return False


def hub_dir(arg, cwd):
    """--hub, LANEKEEPER_HUB_DIR, cwd 와 그 위 폴더 순. 못 찾으면 None."""
    for d in (arg, os.environ.get('LANEKEEPER_HUB_DIR', '')):
        if d and d.strip() and not ('<' in d and '>' in d):   # 채우지 않은 설정 예시 자리표시는 없는 것으로 본다
            return os.path.abspath(native(d))
    d = os.path.abspath(cwd)
    while True:
        if is_hub(d):
            return d
        if os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)


def need_hub(a):
    hub = hub_dir(a.hub, os.getcwd())
    if not hub or not os.path.isdir(hub):
        raise Refuse('허브 폴더를 찾지 못했다. --hub <허브 폴더> 를 주거나 LANEKEEPER_HUB_DIR 를 설정한다')
    return hub


def max_tasks():
    try:
        return max(1, int(os.environ.get('LANEKEEPER_MAX_TASKS') or MAX_TASKS))
    except ValueError:
        return MAX_TASKS


def agents(claude, all_=False):
    code, out, err = claude(['agents', '--json'] + (['--all'] if all_ else []))
    if code != 0:
        raise Fail('claude agents --json 이 실패했다: ' + err.strip()[:300])
    try:
        rows = json.loads(out or '[]')
    except ValueError:
        raise Fail('claude agents --json 출력을 JSON 으로 읽지 못했다')
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


PASEO_FINISHED = ('idle', 'closed')   # 차례를 마쳤거나 데몬에 올라 있지 않다. 0.15.1 hasFinishedStatus 와 같다


def paseo_rows(paseo, need, lost='Paseo 세션은 세지 않았다'):
    """paseo ls --global --json 행(보관한 세션은 빠진다. 끝난 세션은 남으니 lk spawn 이 PASEO_FINISHED 로 뺀다).
    paseo 가 없으면 [], need 면 거부한다.

    실패하거나 JSON 이 아니면 need 면 Fail, 아니면 lost 를 붙여 알리고 [] 로 본다(claude 엔진을 Paseo 데몬 때문에 막지 않는다).
    """
    code, out, err = paseo(['ls', '--global', '--json'])
    if code == 127:
        if need:
            raise Refuse('paseo 를 찾지 못했다. paseo-codex, antigravity 엔진은 Paseo CLI 가 있어야 한다(%s)' % err.strip()[:200])
        return []
    rows = None
    if code == 0:
        try:
            rows = json.loads(out or '[]')
        except ValueError:
            pass
    if not isinstance(rows, list):
        why = ('paseo ls --global --json 이 실패했다(종료 코드 %d): %s' % (code, (err.strip() or out.strip())[:300]) if code
               else 'paseo ls --global --json 출력을 JSON 으로 읽지 못했다')
        if need:
            raise Fail(why)
        print('lk: %s. %s' % (why, lost), file=sys.stderr)
        return []
    return [r for r in rows if isinstance(r, dict)]


def paseo_inspect(paseo, pid):
    code, out, err = paseo(['inspect', pid, '--json'])
    try:
        d = json.loads(out) if code == 0 else None
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise Fail('paseo inspect %s 이 실패했다: %s' % (pid, (err.strip() or out.strip())[:300]))
    return d


def caller(rows):
    """lk 를 부른 Claude 세션의 이름. 세션 밖에서 불렀으면 ''."""
    sid = os.environ.get('CLAUDE_CODE_SESSION_ID', '')
    return next((str(r.get('name') or '') for r in rows if sid and r.get('sessionId') == sid), '')


def read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')
    for i in range(REPLACE_TRIES):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            # Windows 는 다른 프로세스가 연 파일 위로 바꾸지 못한다. lane_guard 훅이 쓰기마다 tasks/*.json 을 잠깐 읽는다
            if i == REPLACE_TRIES - 1:
                raise
            sleep(0.1)


def record_paths(hub, cwd, t):
    paths = [os.path.join(hub, STATE, 'tasks', t + '.json')]
    common = git_out(cwd, 'rev-parse', '--git-common-dir') if cwd and os.path.isdir(cwd) else None
    if common:
        paths.append(os.path.join(cwd, common, 'lanekeeper', 'tasks', t + '.json'))
    return paths


def record_spawn(hub, cwd, t, verify, sess):
    paths = record_paths(hub, cwd, t)
    rec = next((d for d in map(read_json, paths) if isinstance(d, dict)), None) or {'task': t, 'verify': [], 'sessions': []}
    # Keep legacy commands with their original sessions before rewriting the T summary.
    for old in rec.get('sessions', []):
        if isinstance(old, dict):
            old.setdefault('verify', list(rec.get('verify') or []))
    sess['verify'] = list(verify)
    if verify:
        rec['verify'] = list(verify)
    rec.setdefault('sessions', []).append(sess)
    rec['updated_at'] = iso(time.time())
    for p in paths:
        write_json(p, rec)
    return paths


def spawn_resident(a, extra, claude):
    """agents.json resident 에 있는 상주 세션을 띄운다. 이름 규칙과 작업 세션 상한을 보지 않고 T 번호 기록도 남기지 않는다.

    명부에 있는 이름만 받는 것은 --resident 가 이름 규칙과 상한을 건너뛰는 길이 되지 않게, 그리고 대시보드가 상주로 알아보는
    이름(명부의 resident)과 어긋나지 않게 하려는 것이다. 허브(lane HUB)는 사용자가 띄운다.
    """
    name = a.resident
    if name.startswith('task-'):
        raise Refuse('task- 이름은 작업 세션이다. --name 으로 띄운다: ' + name)
    for flag, given in (('--verify', a.verify), ('--scope', a.scope), ('--read-only', a.read_only)):
        if given:
            raise Refuse('%s 는 작업 세션(--name)에만 준다' % flag)
    hub = need_hub(a)
    d = read_json(os.path.join(hub, 'agents.json'))
    res = d.get('resident') if isinstance(d, dict) and isinstance(d.get('resident'), dict) else {}
    if not isinstance(res.get(name), dict):
        raise Refuse('agents.json resident 에 없는 이름이다: %s. 상주 세션은 명부에 먼저 적는다(이름은 대소문자까지 같게). '
                     '있는 이름: %s' % (name, ', '.join(sorted(res)) or '없음'))
    ent = res[name]
    if str(ent.get('lane') or '').upper() == 'HUB':
        raise Refuse('허브 세션은 사용자가 띄운다(lane 이 HUB 인 상주): ' + name)
    listed = str(ent.get('cwd') or '')
    cwd = os.path.abspath(native(a.cwd or listed))
    if not (a.cwd or listed):
        raise Refuse('--cwd 를 주거나 agents.json resident.%s.cwd 를 채운다' % name)
    if not os.path.isdir(cwd):
        raise Refuse('폴더가 없다: ' + cwd)
    if a.cwd and listed and not same(cwd, native(listed)):
        print('lk: 명부의 cwd(%s)와 다른 폴더에서 띄운다: %s' % (listed, cwd), file=sys.stderr)
    rows = agents(claude)
    live = [r for r in rows if r.get('name') == name]
    if live:
        raise Refuse('같은 이름의 세션이 이미 떠 있다: %s(id %s). 맥락을 새로 하려면 옛 세션을 claude stop 으로 멈추고, '
                     '다시 띄운다. 목록에서 지우는 claude rm 은 필요하면 사용자에게 부탁한다' % (
                         name, ', '.join(str(r.get('id') or r.get('sessionId')) for r in live)))
    args = claude_args(a, name) + extra
    code, out, err = claude(args, cwd)
    sys.stdout.write(out)
    sys.stderr.write(err)
    if code != 0:
        raise Fail('claude --bg 가 실패했다(종료 코드 %d)' % code)
    print('lk: 상주 세션 %s 를 띄웠다(작업 세션 상한 셈 밖, %s)' % (name, cwd))
    return 0


ENGINES = ('claude', 'codex', 'antigravity', 'paseo-codex')
PASEO_MODE = 'full-access'   # antigravity 는 이 모드뿐이다. codex 도 허브 작업 세션은 이 모드로 띄운다
WAIT_PROMPT = '허브 배정을 기다리세요. 배정 메시지가 오기 전에는 아무 일도 하지 마세요.'   # paseo run 은 프롬프트가 꼭 있어야 한다
# -- 뒤로 받지 않는 paseo run 옵션. 자리를 바꾸면 lk 의 띄울 때 상태와 lk close 가 보는 폴더가 어긋난다. --workspace 는
# Paseo 가 --new-workspace, --worktree 와 함께 받지 않는다
PASEO_FIXED = ('--title', '--name', '--provider', '--mode', '--cwd', '--workspace', '--new-workspace', '--worktree',
               '--no-wait', '--json')
STOP_POLLS = 15   # paseo stop 뒤 running 이 풀리기를 2초씩 기다리는 횟수(30초)
sleep = time.sleep   # 시험은 바꿔 끼운다


def claude_args(a, name):
    return ['--bg', '--name', name, '--effort', a.effort or 'high'] + (['--model', a.model] if a.model else [])


def spawn(a, extra, claude, paseo):
    if a.engine is not None and a.engine not in ENGINES:
        raise Refuse('--engine 은 %s 중 하나다. 받은 값: %s' % (', '.join(ENGINES), a.engine))
    if bool(a.name) == bool(a.resident):
        raise Refuse('--name(작업 세션)이나 --resident(상주 세션) 중 하나만 준다')
    routed = bool(a.category or a.skill or a.task is not None)
    if a.resident:
        if routed or a.message is not None or a.supervisor:
            raise Refuse('--resident 는 작업 배정을 받지 않는다')
        a.engine = a.engine or 'claude'
        if a.engine != 'claude':
            raise Refuse('상주 세션(--resident)은 claude 엔진으로만 띄운다. --engine %s 는 작업 세션(--name)에 준다' % a.engine)
        if os.environ.get('LANEKEEPER_ROUTED_HUB') == '1':
            if extra:
                raise Refuse('관리 세션은 -- 뒤 인자를 받지 않는다')
            management = lk_skills.plan(None, need_hub(a), management=True)
            extra = [lk_skills.FLAG, '--append-system-prompt', lk_skills.prompt(management)]
        return spawn_resident(a, extra, claude)
    if a.engine == 'antigravity' and a.effort:
        raise Refuse('antigravity 에는 thinking 단계가 없다. --effort 대신 모델 id 로 고른다(예: --model gemini-4-neon-xhigh)')
    info = task_name(a.name)
    if not info:
        raise Refuse('이름은 task-T<YYYYMMDD>-<NN>-<주제> 꼴이다(주제는 영어 소문자, 숫자, 하이픈). '
                     '예: task-T20261114-09-lanes-split. 받은 이름: %s' % a.name)
    if not a.cwd:
        raise Refuse('--cwd <저장소> 가 필요하다(허브 폴더에서 잘못 띄우지 않게 꼭 준다)')
    hub = need_hub(a)
    cwd = os.path.abspath(native(a.cwd))
    if not os.path.isdir(cwd):
        raise Refuse('폴더가 없다: ' + cwd)
    limits = write_limits(a, cwd)

    selection = None
    if a.supervisor:
        if routed or extra or a.engine not in (None, 'claude') or not a.name.endswith('-supervisor'):
            raise Refuse('--supervisor 는 Claude 관리 세션 이름 끝에 -supervisor를 붙여 사용한다')
        settings = os.path.join(hub, 'supervisor.settings.json')
        if not os.path.isfile(settings):
            raise Refuse('supervisor.settings.json 이 없다')
        plan = lk_skills.plan(None, hub, management=True)
        extra = [lk_skills.FLAG, '--settings', settings, '--add-dir', hub,
                 '--append-system-prompt', lk_skills.prompt(plan)]
    elif routed or os.environ.get('LANEKEEPER_ROUTED_HUB') == '1':
        if extra:
            raise Refuse('격리된 작업 세션은 -- 뒤 인자를 받지 않는다')
        selection = lk_skills.plan(a, hub)
        a.engine, a.model, a.effort = (selection[k] for k in ('engine', 'model', 'effort'))
        if selection['missing']:
            print('lk: 미설치 또는 제외된 후보: ' + ', '.join(selection['missing']), file=sys.stderr)
        if a.engine == 'claude':
            extra = [lk_skills.FLAG, '--append-system-prompt', lk_skills.prompt(selection)]
    a.engine = a.engine or 'claude'
    direct = a.engine == 'codex'
    if direct and (extra or a.scope):
        raise Refuse('Codex는 --scope 또는 -- 뒤 인자를 지원하지 않는다. --read-only 또는 별도 worktree를 사용한다')
    anti = a.engine == 'antigravity' and selection is not None
    if anti:
        if limits:
            raise Refuse('Antigravity 문서 세션은 쓰기 제한을 지원하지 않는다. Codex를 사용한다')
        if not a.message:
            raise Refuse('Antigravity 문서 작업은 --message로 첫 요청을 보낸다')
    if a.message is not None and not (direct or anti):
        raise Refuse('--message 는 Codex 또는 Antigravity 문서 세션에서만 사용한다')
    if direct:
        first = lk_codex.message(a.message) if a.message is not None else WAIT_PROMPT
        rows, prow = [], []
    else:
        rows = [] if anti and not shutil.which('claude') else agents(claude)
        prow = [r for r in paseo_rows(paseo, need=a.engine != 'claude') if r.get('status') not in PASEO_FINISHED]
    rows += [r for _, r in lk_codex.sessions(hub) if r['status'] in ('ready', 'running') or r['name'] == a.name]
    dup = [str(r.get('id') or r.get('sessionId') or '') for r in rows if r.get('name') == a.name] + [
        'Paseo ' + str(r.get('id') or '') for r in prow if r.get('name') == a.name]
    if dup:
        raise Refuse('같은 이름의 세션이 이미 떠 있다: %s(%s)' % (a.name, ', '.join(dup)))
    # 상한은 claude 와 Paseo 작업 세션(끝난 것 빼고)을 합쳐 센다. claude 는 예전처럼 행 수로, Paseo 는 claude 에 없는 이름만 더한다
    mine = [str(r.get('name') or '') for r in rows]
    tasks = sorted(n for n in mine + sorted({str(r.get('name') or '') for r in prow} - set(mine)) if n.startswith('task-'))
    limit = max_tasks()
    if len(tasks) >= limit:
        raise Refuse('작업 세션이 이미 %d개 떠 있어(상한 %d) 띄우지 않는다. 끝난 세션을 lk close 로 닫고 다시 띄운다: %s' % (
            len(tasks), limit, ', '.join(tasks)))
    if limits and a.engine != 'claude' and not direct:
        print('lk: 경고: Paseo 엔진(%s)에는 lanekeeper 훅이 돌지 않아 --scope, --read-only 로 쓰기를 막지 못한다. '
              '기록에만 남긴다. 범위는 배정서 SCOPE 칸으로 전한다' % a.engine, file=sys.stderr)
    base = snapshot(cwd)   # 세션이 쓰기 전에. lk close 가 띄운 폴더의 사용자 파일을 세션 변경과 가른다
    if a.engine == 'claude':
        sess = spawn_claude(a, extra, claude, cwd)
        if selection:
            # The appended system prompt may contain private bundle text.
            sess['args'] = sess['args'][:-1] + ['<skill prompt>']
    elif direct:
        instructions = 'Work only within the assigned scope.'
        if selection:
            instructions, inline = lk_skills.prompt_parts(selection)
            if inline:
                first = inline + '\n\n' + first
        sess = lk_codex.prepare(hub, a, cwd, instructions, info['task'])
    else:
        if a.engine == 'paseo-codex':
            a.engine = 'codex'
        first = lk_skills.prompt(selection) + '\n\n' + lk_codex.message(a.message) if anti else WAIT_PROMPT
        sess = spawn_paseo(a, extra, paseo, cwd, first)
    sess.setdefault('cwd', cwd)
    sess.setdefault('git_at_spawn', base)
    if selection:
        sess['skill_profile'] = {'category': selection['category'], 'skills': list(selection['skills']),
                                 'execution_mode': selection['execution_mode']}
    sess.update(limits)
    sess.update({'spawned_at': iso(time.time()), 'by': caller(rows)})
    if limits and not sess.get('id'):
        print('lk: 경고: claude 출력에서 세션 id 를 읽지 못해 lane_guard 가 이 세션을 찾지 못한다. --scope, --read-only 가 '
              '걸리지 않는다. 기록에만 남긴다', file=sys.stderr)
        limits = {}
    try:
        paths = record_spawn(hub, cwd, info['task'], a.verify, sess)
    except OSError as e:
        if direct:
            path = lk_codex.lookup(hub, sess['id'])
            if path:
                pending = lk_codex.load(path)
                pending.update(status='closed', error=str(e))
                lk_codex.save(path, pending)
            raise Fail('T 기록 실패로 Codex 실행을 취소했다: %s' % e)
        raise Fail('세션은 떴지만(%s) 기록을 남기지 못했다%s: %s' % (
            sess['id'] or a.name, '. 쓰기 범위가 걸리지 않았으니 lk close 로 닫고 다시 띄운다' if limits else '', e))
    if direct:
        lk_codex.start(lk_codex.lookup(hub, sess['id']), first)
    print('lk: 작업 세션 %d/%d. 기록 %s%s' % (len(tasks) + 1, limit, ', '.join(paths), describe_limits(limits)))
    return 0


def write_limits(a, cwd):
    """--scope, --read-only 를 세션 기록 항목 꼴로. 상대 --scope 는 --cwd 기준 절대 경로로 둔다(lk 는 허브 폴더에서 불린다)."""
    if a.scope and a.read_only:
        raise Refuse('--scope 와 --read-only 는 함께 주지 않는다(읽기 전용은 모든 쓰기를 막는다)')
    if any(not s.strip() for s in a.scope):
        raise Refuse('--scope 에 빈 경로가 있다')
    out = {}
    if a.scope:
        out['scope'] = [os.path.abspath(os.path.join(cwd, native(s))) for s in a.scope]
    if a.read_only:
        out['read_only'] = True
    return out


def describe_limits(limits):
    if limits.get('read_only'):
        return '. 읽기 전용 요청'
    if limits.get('scope'):
        return '. 쓰기 범위 %s' % ', '.join(limits['scope'])
    return ''


def spawn_claude(a, extra, claude, cwd):
    args = claude_args(a, a.name) + extra
    code, out, err = claude(args, cwd)
    sys.stdout.write(out)   # backgrounded · <id> 줄을 그대로 둔다. 대시보드가 이 줄로 누가 띄웠는지 잇는다
    sys.stderr.write(err)
    if code != 0:
        raise Fail('claude --bg 가 실패했다(종료 코드 %d). 기록을 남기지 않았다' % code)
    m = server.BG_OUT.search(out)
    return {'name': a.name, 'id': m.group(1) if m else '', 'args': args}


def paseo_workspace(paseo, cwd):
    """cwd 폴더의 local workspace id(paseo workspace ls --json 의 첫 것). 없거나 목록을 못 읽으면 ''.

    paseo run 은 --workspace 가 없으면 같은 폴더라도 부를 때마다 workspace 를 새로 만든다(0.15.1 실측). 작업마다 Paseo 화면에
    workspace 가 쌓이지 않게 폴더의 것을 다시 쓴다. worktree 와 background workspace 는 쓰지 않는다.
    """
    code, out, _ = paseo(['workspace', 'ls', '--json'])
    try:
        rows = json.loads(out) if code == 0 else []
    except ValueError:
        rows = []
    for w in rows if isinstance(rows, list) else []:
        if (isinstance(w, dict) and w.get('isolation') == 'local' and not w.get('background') and w.get('workspaceId')
                and same(os.path.expanduser(str(w.get('cwd') or '')), cwd)):
            return str(w['workspaceId'])
    return ''


def spawn_paseo(a, extra, paseo, cwd, first=WAIT_PROMPT):
    """paseo run 으로 codex, antigravity 세션을 띄운다. 문서 배정은 첫 요청을 직접 전달하고 기존 연동은 한 줄 대기한다.

    --no-wait 가 없으면 paseo run 은 첫 차례가 끝날 때까지 기다린다. --json 의 stdout 은 {agentId, status, provider, cwd,
    title} 하나이고 workspace 안내는 stderr 로 간다. codex 는 --effort 를 --thinking 으로 넘긴다(low..ultra).
    """
    fixed = [x for x in extra if x.split('=', 1)[0] in PASEO_FIXED]
    if fixed:
        raise Refuse('paseo run 의 %s 는 lk 가 정한다(제목은 --name, 폴더는 --cwd). worktree 에서 일할 세션은 worktree 를 '
                     '만들어 --cwd 로 준다. lk close 는 그 폴더를 본다' % ', '.join(fixed))
    wid = paseo_workspace(paseo, cwd)
    args = (['run', '--no-wait', '--json', '--title', a.name, '--provider', a.engine] +
            (['--model', a.model] if a.model else []) + (['--thinking', a.effort] if a.effort else []) +
            ['--mode', PASEO_MODE, '--cwd', cwd] + (['--workspace', wid] if wid else []) + extra + [first])
    code, out, err = paseo(args)
    if code != 0:
        raise Fail('paseo run 이 실패했다(종료 코드 %d): %s. 기록을 남기지 않았다' % (code, (err.strip() or out.strip())[:600]))
    try:
        res = json.loads(out)
    except ValueError:
        res = None
    pid = str(res.get('agentId') or '') if isinstance(res, dict) else ''
    if not pid:
        raise Fail('paseo run 출력에서 agentId 를 읽지 못했다. paseo ls --global 에서 %s 를 찾아 확인한다. '
                   '기록을 남기지 않았다: %s' % (a.name, out.strip()[:300]))
    sess = {'name': a.name, 'id': pid, 'engine': a.engine, 'model': a.model or '', 'args': args}
    if first != WAIT_PROMPT:
        sess['args'] = args[:-1] + ['<assignment>']
    got = os.path.expanduser(str(res.get('cwd') or ''))
    if got and not same(got, cwd):   # 띄울 때 상태는 cwd 에서 본 것이라 그 폴더에는 맞지 않는다. lk close 가 엄하게 본다
        print('lk: paseo 가 %s 대신 %s 에 띄웠다. paseo inspect %s 로 확인한다' % (cwd, got, pid), file=sys.stderr)
        sess.update({'cwd': got, 'git_at_spawn': None})
    print('lk: paseo 세션 · %s · %s · %s%s · %s' % (pid, a.name, a.engine, '/' + a.model if a.model else '', got or cwd))
    return sess


STATUS = ('status', '--porcelain', '--', ':/', ':(top,exclude).claude/worktrees')


def git_failed(args, r):
    why = (r[2].strip().splitlines() or ['종료 코드 %d' % r[0]])[-1][:200] if r else 'git 을 돌리지 못함'
    return (False, 'git %s 이 실패해 브랜치가 안전한지 확인하지 못했다(%s). 원인을 고친 뒤 닫는다' % (args[0], why),
            '', '')


def snapshot(cwd):
    """lk spawn 때 띄운 폴더의 git 상태 {'head', 'dirty'}. 세션이 그 폴더에서만 일했을 때 lk close 가 이것을 빼고 본다.

    nipa 처럼 루트 checkout 에 사용자 파일(.orca/, settings.local.json.bak-*)이 늘 있는 저장소에서, 세션이 만든 변경만 보려고 둔다.
    git 저장소가 아니거나 git 이 실패하면 None.
    """
    if not cwd or not os.path.isdir(cwd) or not in_git(cwd):
        return None
    r = git_run(cwd, *STATUS)
    if not r or r[0] != 0:
        return None
    return {'head': git_out(cwd, 'rev-parse', '--verify', '-q', 'HEAD') or '',
            'dirty': [x for x in r[1].splitlines() if x.strip()]}


def git_safety(cwd, base=None):
    """(닫아도 되는지, 설명, 브랜치, HEAD). 위로 .git 이 없으면 지울 커밋이 없으니 된다.

    .git 이 있는데 git 이 없거나 실패하거나 시간을 넘기면 안전한지 모르니 안 된다. 변경은 저장소 전체에서 보되
    <저장소>/.claude/worktrees 는 다른 세션의 worktree 라 뺀다(저장소 루트에서 연 세션도 닫을 수 있게).
    base(snapshot() 값)를 주면 그때 이미 있던 변경 줄은 빼고, HEAD 가 그때와 같으면 세션이 커밋하지 않았으니 된다.
    """
    if not cwd or not os.path.isdir(cwd):
        return True, '폴더 없음', '', ''
    if not in_git(cwd):
        return True, 'git 저장소 아님', '', ''
    r = git_run(cwd, *STATUS)
    if not r or r[0] != 0:
        return git_failed(STATUS, r)
    before = set((base or {}).get('dirty') or [])
    dirty = [x for x in r[1].splitlines() if x.strip() and x not in before]
    if dirty:
        return False, ('커밋하지 않은 변경이 있다(%s%s). 그 세션이 만든 변경이면 커밋하고 push 하거나 병합한 뒤 닫는다. '
                       '세션과 무관한 사용자 파일이면 커밋하지 말고 .git/info/exclude 에 넣거나 사용자에게 확인한다') % (
            dirty[0].strip(), ' 외 %d개' % (len(dirty) - 1) if len(dirty) > 1 else ''), '', ''
    r = git_run(cwd, 'rev-parse', '--verify', '-q', 'HEAD')
    if r and r[0] == 1:
        return True, '커밋 없음', '', ''
    if not r or r[0] != 0:
        return git_failed(('rev-parse',), r)
    head = r[1].strip()
    r = git_run(cwd, 'rev-parse', '--abbrev-ref', 'HEAD')
    if not r or r[0] != 0:
        return git_failed(('rev-parse',), r)
    branch = r[1].strip()
    if base and base.get('head') == head:
        return True, '띄울 때와 같은 커밋(%s), 띄울 때 있던 변경은 뺌' % head[:8], branch, head
    return ref_safety(cwd, head, branch)


def ref_safety(cwd, head, branch):
    """커밋 head 가 원격 추적 브랜치나 main/master 에 들어 있는지. (된다, 설명, 브랜치, HEAD)."""
    failed = git_failed
    r = git_run(cwd, 'for-each-ref', '--contains', head, '--format=%(refname)', 'refs/remotes')
    if not r or r[0] != 0:
        return failed(('for-each-ref',), r)
    if r[1].split():
        return True, '원격에 있음: ' + r[1].split()[0], branch, head
    for ref in ('main', 'master'):
        if ref == branch or git_out(cwd, 'rev-parse', '--verify', '-q', 'refs/heads/' + ref) is None:
            continue
        r = git_run(cwd, 'merge-base', '--is-ancestor', head, 'refs/heads/' + ref)
        if r and r[0] == 0:
            return True, '병합됨: ' + ref, branch, head
        if not r or r[0] != 1:
            return failed(('merge-base',), r)
    return False, ('브랜치 %s 의 커밋 %s 가 원격에 없고 main 이나 master 에도 병합되지 않았다. '
                   'push 하거나 병합한 뒤 닫는다' % (branch, head[:8])), branch, head


def real(p):
    """비교용 경로. Windows 의 짧은 이름(RUNNER~1), 대소문자, 슬래시가 달라도 같은 값."""
    return os.path.normcase(os.path.realpath(p))


def same(a, b):
    return bool(a and b) and real(a) == real(b)


def within(path, root):
    p, r = real(path), real(root)
    return p == r or p.startswith(r.rstrip(os.sep) + os.sep)


def toplevel(p):
    return (git_out(p, 'rev-parse', '--show-toplevel') if p and os.path.isdir(p) else None) or p


def session_places(path):
    """transcript 에서 세션이 일한 곳. {'launch': 첫 cwd, 'last': 마지막 cwd, 'entered': [{'path', 'branch', 'repo'}]}.

    claude agents --json 의 cwd 는 믿을 수 없다(2.1.325 실측: 떠 있는 77cf7a84 는 띄운 폴더였다가 worktree 로 바뀌었고, 멈춘
    시험 세션은 띄운 폴더로 돌아갔다). 옮겨 간 worktree 는 transcript 의
    worktree-state(worktreeSession.worktreePath, worktreeBranch, originalCwd), relocated(relocatedCwd),
    EnterWorktree 결과(toolUseResult.worktreePath)에 남는다. entered 는 이 셋에 나온 곳을 처음 나온 차례로 둔다.
    """
    launch = last = ''
    entered, enter_ids = {}, set()
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            if '"cwd"' not in line and 'orktree' not in line and '"relocated' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            c = d.get('cwd')
            if isinstance(c, str) and c:
                launch, last = launch or c, c
            hits = []
            w = d.get('worktreeSession')
            if d.get('type') == 'worktree-state' and isinstance(w, dict):
                hits.append((w.get('worktreePath'), w.get('worktreeBranch'), w.get('originalCwd')))
            if d.get('type') == 'relocated':
                hits.append((d.get('relocatedCwd'), '', ''))
            content = (d.get('message') or {}).get('content') if isinstance(d.get('message'), dict) else None
            for x in content if isinstance(content, list) else []:
                if isinstance(x, dict) and x.get('type') == 'tool_use' and x.get('name') == 'EnterWorktree':
                    enter_ids.add(x.get('id'))
                elif isinstance(x, dict) and x.get('type') == 'tool_result' and x.get('tool_use_id') in enter_ids:
                    t = d.get('toolUseResult')
                    if isinstance(t, dict):
                        hits.append((t.get('worktreePath'), t.get('worktreeBranch'), ''))
            t = d.get('toolUseResult')
            if not content and isinstance(t, dict) and t.get('worktreePath'):   # 본문 없이 결과만 남은 줄
                hits.append((t.get('worktreePath'), t.get('worktreeBranch'), ''))
            for p, b, o in hits:
                if isinstance(p, str) and p:
                    e = entered.setdefault(p, {'path': p, 'branch': '', 'repo': ''})
                    e['branch'], e['repo'] = e['branch'] or str(b or ''), e['repo'] or str(o or '')
    return {'launch': launch, 'last': last, 'entered': list(entered.values())}


def gone_safety(e, launch):
    """폴더가 없어진 worktree: 그 브랜치가 남아 있으면 브랜치를 본다. 브랜치도 없으면 잃을 것이 없다."""
    repo, branch = e.get('repo') or launch, e.get('branch')
    if not branch:
        return False, '폴더가 없어졌고 브랜치를 몰라 안전한지 확인하지 못했다', '', ''
    if not repo or not os.path.isdir(repo) or not in_git(repo):
        return False, '폴더가 없어졌고 브랜치 %s 가 든 저장소를 찾지 못했다' % branch, branch, ''
    r = git_run(repo, 'rev-parse', '--verify', '-q', 'refs/heads/' + branch)
    if r and r[0] == 1:
        return True, '폴더와 브랜치 %s 가 없어짐' % branch, branch, ''
    if not r or r[0] != 0:
        return git_failed(('rev-parse',), r)
    return ref_safety(repo, r[1].strip(), branch)


def spawn_base(hub, launch, t, r):
    """lk spawn 이 그 세션 기록에 남긴 띄운 폴더 git 상태. 없으면 None(lk spawn 밖에서 띄움, 0.8 전 기록)."""
    for d in map(read_json, record_paths(hub, launch, t) if t else []):
        for s in (d.get('sessions') or []) if isinstance(d, dict) else []:
            if isinstance(s, dict) and s.get('id') and s.get('id') == r.get('id') and isinstance(s.get('git_at_spawn'), dict):
                return s['git_at_spawn']
    return None


def session_safety(r, hub, t):
    """(닫아도 되는지, 설명, 본 곳 [{'path', 'branch', 'head', 'git'}], 세션이 마지막에 있던 곳, transcript).

    세션이 옮겨 간 worktree 는 claude rm 이 지울 수 있으니 하나하나 커밋과 push 를 본다. 띄운 폴더는 세션이 마지막에 거기
    있었을 때만 보고, lk spawn 기록에 그때 상태가 있으면 그때부터 있던 변경과 커밋은 뺀다. transcript 를 찾지 못하면 어디서
    일했는지 모르니 닫지 않는다.
    """
    sid, row_cwd = str(r.get('sessionId') or ''), str(r.get('cwd') or '')
    path = server.transcript_path(sid, row_cwd) if sid else None
    if not path:
        return (False, '세션 transcript 를 찾지 못해(sessionId %s) 세션이 옮겨 간 worktree 를 알 수 없다. 닫지 않는다'
                % (sid or '없음'), [], None, None)
    try:
        s = session_places(path)
    except OSError as e:
        return False, '세션 transcript 를 읽지 못해 세션이 일한 곳을 알 수 없다(%s)' % e, [], None, path
    launch, last = s['launch'] or row_cwd, s['last'] or row_cwd
    entered = [e for e in s['entered'] if not same(e['path'], launch)]
    seen, work, alive = [], None, None
    for e in entered:
        ok, why, branch, head = git_safety(e['path']) if os.path.isdir(e['path']) else gone_safety(e, launch)
        seen.append({'path': e['path'], 'branch': branch or e['branch'], 'head': head, 'git': why})
        if not ok:
            return False, 'worktree %s: %s' % (e['path'], why), seen, None, path
        if os.path.isdir(e['path']):
            alive = seen[-1]
            if last and within(last, e['path']):
                work = seen[-1]
    # transcript 의 cwd 는 셸을 따라 남의 저장소나 허브 폴더로도 간다(nipa 190개 중 19개가 그런 곳에서 끝남). 그런 곳은 세션이
    # 일한 곳이 아니니 보지 않는다. 띄운 폴더는 옮겨 가지 않았거나, worktree 에서 나와 띄운 저장소에서 끝났을 때 본다
    if not entered or work is None and last and same(toplevel(last), toplevel(launch)):
        base = spawn_base(hub, launch, t, r)
        ok, why, branch, head = git_safety(launch, base)
        seen.append({'path': launch, 'branch': branch, 'head': head, 'git': why})
        if not ok:
            hint = '' if base or entered or not why.startswith('커밋하지 않은') else (
                '. 띄운 폴더에 늘 있는 사용자 파일이면 그 저장소의 .git/info/exclude 에 적거나, 세션을 lk spawn 으로 띄워 '
                '띄울 때 상태를 남긴다')
            return False, why + hint, seen, None, path
        work = seen[-1]
    work = work or alive or seen[-1]
    return True, work['git'], seen, work, path


def roster_task(hub, name):
    """0.7 까지 agents.json task 에 적던 T 번호."""
    d = read_json(os.path.join(hub, 'agents.json'))
    v = ((d or {}).get('task') or {}).get(name) if isinstance(d, dict) else None
    return str(v.get('task') or '') if isinstance(v, dict) else ''


def verify_record(hub, launch, cwd, t, session=None):
    """spec 은 lk spawn 기록(띄운 폴더나 세션 폴더 저장소)에서, runs 는 세션이 일한 폴더의 git 폴더에서 읽는다."""
    paths = (record_paths(hub, launch, t) + record_paths(hub, cwd, t)[1:]) if t else []
    record = next((d for d in map(read_json, paths) if isinstance(d, dict)), {})
    entries = record.get('sessions', [])
    match = next((r for r in reversed(entries) if session and r.get('id') == session), {})
    spec = match.get('verify', record.get('verify', [])) if match or not entries else []
    runs = []
    gd = git_out(cwd, 'rev-parse', '--git-dir') if cwd and os.path.isdir(cwd) else None
    if gd:
        try:
            with open(os.path.join(cwd, gd, 'lanekeeper', 'verify.jsonl'), encoding='utf-8') as f:
                for line in f:
                    try:
                        run = json.loads(line)
                        if not isinstance(run, dict) or run.get('task') != t:
                            continue
                        if run.get('session') and run['session'] != session:
                            continue
                        if not run.get('session') and (len(entries) > 1 or (entries and not match)):
                            continue
                        runs.append(run)
                    except ValueError:
                        continue
        except OSError:
            pass
    return {'spec': spec, 'runs': runs}


def verified_of(v, t, head):
    """(검증됐는지, 아니면 이유). v 는 verify_record() 값이다.

    검증 명령(spec, 없으면 기록에 나온 명령)마다 이 T 의 마지막 실행이 0 으로 끝났고, 그 HEAD 가 닫는 커밋(head)과 같아야 한다.
    HEAD 가 없는 옛 줄은 커밋을 비교하지 않는다.
    """
    runs = [r for r in v.get('runs') or [] if isinstance(r, dict) and (not t or r.get('task') == t)]
    spec = [c for c in v.get('spec') or [] if isinstance(c, str) and c.strip()]   # lk verify 가 돌리는 명령만
    cmds = spec or list(dict.fromkeys(str(r.get('cmd')) for r in runs))
    if not cmds:
        return False, '검증 명령도 lk verify 기록도 없다'
    for c in cmds:
        mine = [r for r in runs if r.get('cmd') == c]
        if not mine:
            return False, 'lk verify 로 돌린 기록이 없다: %s' % c
        r = mine[-1]
        if r.get('exit') != 0:
            return False, '마지막 lk verify 가 실패했다(exit %s): %s' % (r.get('exit'), c)
        if head and r.get('head') and r['head'] != head:
            return False, '마지막 lk verify 는 다른 커밋(%s)에서 돌았다. 닫는 커밋은 %s: %s' % (
                str(r['head'])[:8], head[:8], c)
    return True, ''


def warn_unverified(rec):
    if not rec.get('verified'):
        print('lk: 경고: 검증되지 않은 채 닫는다(%s). 기록에 verified false 로 남긴다. 막지는 않는다' % rec.get('verify_note'),
              file=sys.stderr)


T_ID = re.compile(r'T-\d{8}-\d{2,3}')
VERIFY_TIMEOUT = 1800   # 검증 명령 하나의 상한(초)


def task_id(s):
    """T-YYYYMMDD-NN, 또는 작업 세션 이름에서 그 T 번호. 아니면 None."""
    s = str(s or '').strip()
    return s if T_ID.fullmatch(s) else (task_name(s) or {}).get('task')


def find_transcript(short):
    """claude agents 에 없는 세션(이미 rm)의 transcript. 파일 이름이 sessionId 라 짧은 id 로 앞자리를 맞춘다. 가장 최근 것."""
    hits = glob.glob(os.path.join(server.PROJECTS, '*', glob.escape(short) + '*.jsonl')) if short else []
    return max(hits, key=os.path.getmtime) if hits else None


def work_place(s, row_cwd):
    """session_places() 값에서 세션이 마지막에 일한 폴더. (폴더, 못 찾은 이유).

    session_safety() 가 기록의 workdir 를 고르는 규칙과 같다: 마지막 cwd 를 품은 옮겨 간 worktree, 옮겨 가지 않았거나 띄운
    저장소로 돌아왔으면 띄운 폴더, 그 밖에는 남아 있는 마지막 worktree.
    """
    launch, last = s['launch'] or row_cwd, s['last'] or row_cwd
    entered = [e for e in s['entered'] if not same(e['path'], launch)]
    alive = [e['path'] for e in entered if os.path.isdir(e['path'])]
    work = ([p for p in alive if last and within(last, p)] or [None])[-1]
    if not entered or work is None and last and same(toplevel(last), toplevel(launch)):
        work = launch
    work = work or (alive[-1] if alive else '')
    if not work or not os.path.isdir(work):
        return '', '세션이 일한 폴더가 남아 있지 않다(%s)' % (work or launch or '모름')
    return work, ''


def session_workdir(sess, claude):
    """lk spawn 기록의 세션 항목이 일한 폴더. (폴더, 못 찾은 이유). lk close 가 보는 자리와 같다.

    Paseo 세션은 띄운 폴더(lk close 도 그 폴더를 본다). claude 세션은 transcript 에서 찾는다. claude agents --json --all 에
    있으면 그 sessionId 로, 없으면(이미 닫힘) 짧은 id 로 transcript 파일을 찾는다.
    """
    cwd = str(sess.get('cwd') or '')
    if sess.get('engine'):
        return (cwd, '') if cwd and os.path.isdir(cwd) else ('', '띄운 폴더가 없다: %s' % (cwd or '기록에 없음'))
    short = str(sess.get('id') or '')
    if not short:
        return '', '기록에 세션 id 가 없어 transcript 를 찾지 못한다'
    try:
        row = next((r for r in agents(claude, all_=True) if r.get('id') == short), None)
    except Fail:
        row = None                                    # claude 가 실패해도 transcript 파일로 찾는다
    sid = str((row or {}).get('sessionId') or '')
    path = server.transcript_path(sid, str((row or {}).get('cwd') or cwd)) if sid else None
    path = path or find_transcript(short)
    if not path:
        return '', 'transcript 를 찾지 못해(id %s) 세션이 일한 곳을 모른다' % short
    try:
        return work_place(session_places(path), cwd)
    except OSError as e:
        return '', 'transcript 를 읽지 못했다(%s)' % e


def verify(a, claude):
    """T 기록의 검증 명령을 세션이 일한 폴더에서 돌리고 <git-dir>/lanekeeper/verify.jsonl 에 명령마다 한 줄 남긴다.

    줄은 {"task", "session", "cmd", "exit", "head", "at"} 이다. git 폴더라 작업 트리의 변경 검사에 걸리지 않고, lk close 가 같은 자리를
    읽는다(verify_record). 모두 통과면 0, 하나라도 실패면 1, 돌리기 전에 거부하면 2.
    """
    import lk_verify

    hub = need_hub(a)
    t = task_id(a.task)
    if not t:
        raise Refuse('T 번호는 T-YYYYMMDD-NN 꼴이다(작업 세션 이름도 받는다). 받은 값: %s' % a.task)
    path = os.path.join(hub, STATE, 'tasks', t + '.json')
    rec = read_json(path)
    if not isinstance(rec, dict):
        raise Refuse('lk spawn 기록이 없다: %s' % path)
    sessions = [s for s in rec.get('sessions') or [] if isinstance(s, dict)]
    if a.task != t:
        sessions = [s for s in sessions if s.get('name') == a.task]
    if a.session:
        sessions = [s for s in sessions if a.session in (s.get('name'), s.get('id'))]
    if not sessions:
        if not rec.get('verify') and not rec.get('sessions'):
            raise Refuse('%s 기록에 검증 명령이 없다' % t)
        raise Refuse('%s 기록에 해당 세션이 없다' % t)
    if (a.session or a.task != t) and len(sessions) > 1:
        raise Refuse('같은 이름의 세션이 여러 개다. --session ID로 선택한다')
    if not a.session and a.task == t:
        sessions = [s for s in sessions if s.get('read_only') is not True] or sessions
    sess = sessions[-1]
    cmds = [c for c in sess.get('verify', rec.get('verify')) or [] if isinstance(c, str) and c.strip()]
    if not cmds:
        raise Refuse('%s 기록에 검증 명령이 없다. lk spawn --verify 로 지정한다' % t)
    where, why = session_workdir(sess, claude)
    if not where:
        raise Refuse('%s(%s): %s' % (sess.get('name') or t, sess.get('id') or '', why))
    gd = git_out(where, 'rev-parse', '--git-dir')
    if not gd:
        raise Refuse('%s 는 git 저장소가 아니라 검증 기록 자리(<git-dir>/lanekeeper/verify.jsonl)가 없다' % where)
    out = os.path.join(where, gd, 'lanekeeper', 'verify.jsonl')
    started = time.monotonic()
    try:
        logs = lk_verify.new_log_dir(out, t)
    except OSError as e:
        raise Fail('검증 로그 폴더를 만들지 못했다(%s): %s' % (out, e))
    passed = 0
    for index, cmd in enumerate(cmds, 1):
        head = git_out(where, 'rev-parse', '--verify', '-q', 'HEAD') or ''
        log = logs / ('%04d.log' % index)
        if a.verbose:
            print('lk: 검증 %s(%s, %s, %s): %s' % (t, sess.get('name') or sess.get('id'), where, head[:8] or 'HEAD 없음', cmd))
        try:
            code, reason = lk_verify.run_verify(cmd, where, log, VERIFY_TIMEOUT)
        except OSError as e:
            raise Fail('검증 로그를 남기지 못했다(%s): %s' % (log, e))
        try:
            with open(out, 'a', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps({'task': t, 'cmd': cmd, 'exit': code, 'head': head, 'at': iso(time.time()),
                                    'session': sess.get('id')},
                                   ensure_ascii=False) + '\n')
        except OSError as e:
            raise Fail('검증 기록을 남기지 못했다(%s): %s' % (out, e))
        passed += code == 0
        if a.verbose or (code and index - passed <= lk_verify.MAX_FAILURES):
            try:
                lk_verify.show_result(index, code, reason, log, a.verbose)
            except OSError as e:
                raise Fail('검증 로그를 출력하지 못했다(%s): %s' % (log, e))
    omitted = len(cmds) - passed - lk_verify.MAX_FAILURES
    if not a.verbose and omitted > 0:
        print('lk: 나머지 실패 %d개는 원본 로그 참조' % omitted)
    session = str(sess.get('name') or sess.get('id') or '')[:100]
    print('lk: %s(%s) 검증 %d개 중 %d개 통과 (%.2f초). 기록 %s. 원본 %s' %
          (t, session, len(cmds), passed, time.monotonic() - started, out, logs))
    return 0 if passed == len(cmds) else 1


def received(path, name):
    """그 세션이 받은 다른 세션 메시지. 대기열에 들어갔다 전달되며 두 번 남은 것은 하나로 센다(msg_id, 없으면 본문과 시각)."""
    if not path:
        return []
    try:
        recv = server.claude_scan(path)['recv']
    except OSError:
        return []
    return server.merge_messages([], [dict(x, to=name) for x in recv])


def close_record(r, rows, hub, t, places, work, path):
    name, sid, cwd = str(r.get('name')), str(r.get('sessionId') or ''), str(r.get('cwd') or '')
    who = caller(rows)
    msgs = received(path, name)
    mine = sum(1 for m in msgs if who and m['from'] == who)
    now, started = time.time(), r.get('startedAt')
    started = started / 1000 if isinstance(started, (int, float)) else None
    last = os.path.getmtime(path) if path else None
    v = verify_record(hub, cwd, work['path'], t, r.get('id'))
    ok, note = verified_of(v, t, work['head'])
    return {'closed_at': iso(now), 'task': t, 'name': name, 'id': r.get('id'), 'sessionId': sid, 'cwd': cwd,
            'workdir': work['path'], 'branch': work['branch'], 'head': work['head'], 'git': work['git'], 'places': places,
            'started_at': iso(started) if started else '', 'last_activity_at': iso(last) if last else '',
            'elapsed_s': round(now - started) if started else None,
            'active_s': round(last - started) if started and last else None,
            'tokens': server.claude_tokens(path), 'messages_in': len(msgs), 'from_caller': mine, 'caller': who,
            'redirects': max((mine if who else len(msgs)) - 1, 0), 'verify': v, 'verified': ok, 'verify_note': note,
            'transcript': path or '', 'lk': version()}


def append_once(path, rec):
    """같은 sessionId 줄이 이미 있으면 쓰지 않는다(rm 이 실패해 다시 닫을 때)."""
    if rec.get('task'):
        record = read_json(os.path.join(os.path.dirname(path), 'tasks', rec['task'] + '.json')) or {}
        for entry in record.get('sessions', []):
            if entry.get('id') == rec.get('id') and entry.get('skill_profile'):
                rec['skill_profile'] = entry['skill_profile']
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try:
                    if json.loads(line).get('sessionId') == rec['sessionId'] and rec['sessionId']:
                        return False
                except (ValueError, AttributeError):
                    continue
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    return True


def stamp(s):
    """Paseo 의 ISO 시각(2026-11-26T01:00:00.000Z)을 초로. 못 읽으면 None."""
    try:
        return datetime.fromisoformat(str(s).replace('Z', '+00:00')).timestamp()
    except ValueError:
        return None


def paseo_record(p, info, rows, hub, t, place):
    """Paseo 세션 closed.jsonl 줄. 토큰과 받은 메시지는 lk 가 읽을 transcript 가 없어 비워 둔다(None).

    paseo_last_usage 는 paseo inspect 의 LastUsage 를 그대로 둔다(Paseo 가 provider 마다 다르게 채우니 합계로 쓰지 않는다).
    """
    pid, cwd = str(p.get('id') or ''), place['path']
    now, started, last = time.time(), stamp(info.get('CreatedAt')), stamp(info.get('UpdatedAt'))
    provider, model = str(info.get('Provider') or ''), str(info.get('Model') or '')
    model = '' if model == '-' else model   # inspect.js 는 모델을 모르면 "-" 를 낸다
    v = verify_record(hub, cwd, cwd, t, pid)
    ok, note = verified_of(v, t, place['head'])
    return {'closed_at': iso(now), 'via': 'paseo', 'engine': provider, 'provider': provider + ('/' + model if model else ''),
            'task': t, 'name': str(p.get('name') or ''), 'id': pid, 'sessionId': pid, 'cwd': cwd, 'workdir': cwd,
            'branch': place['branch'], 'head': place['head'], 'git': place['git'], 'places': [place],
            'started_at': iso(started) if started else '', 'last_activity_at': iso(last) if last else '',
            'elapsed_s': round(now - started) if started else None,
            'active_s': round(last - started) if started and last else None,
            'tokens': None, 'paseo_last_usage': info.get('LastUsage'), 'messages_in': None, 'from_caller': None,
            'caller': caller(rows), 'redirects': None, 'verify': v, 'verified': ok, 'verify_note': note, 'transcript': '',
            'lk': version()}


def close_paseo(hub, p, rows, paseo):
    """Paseo 세션 닫기: 띄운 폴더 검사, paseo stop, 다시 검사, 기록, paseo archive --force 순이다.

    세션이 일한 곳은 paseo inspect 의 Cwd(lk spawn 의 --cwd)다. Paseo 는 도구 호출마다 폴더를 남기지 않고 codex transcript 의
    명령도 코드 덩어리라, 세션이 스스로 만든 worktree 는 찾지 못한다. 그런 일은 허브가 worktree 를 --cwd 로 주어 띄운다.
    agent archive 는 폴더를 지우지 않는다(0.15.1: 실행을 멈추고 기록에 archivedAt 을 단다. 폴더를 지우는 것은 workspace
    archive 이고 Paseo 가 만든 worktree 만이다). 그래도 claude rm 때처럼 기록을 먼저 남긴다.
    """
    name, pid = str(p.get('name') or ''), str(p.get('id') or '')
    if not name.startswith('task-'):
        raise Refuse('작업 세션(이름이 task- 로 시작)만 닫는다. 상주 세션은 lk close 로 닫지 않는다: ' + (name or pid))
    t = (task_name(name) or {}).get('task') or roster_task(hub, name)
    info = paseo_inspect(paseo, pid)
    cwd = str(info.get('Cwd') or '')
    if not cwd:
        raise Refuse('paseo inspect %s 에 Cwd 가 없어 세션이 일한 곳을 알 수 없다. 닫지 않는다' % pid)
    base = spawn_base(hub, cwd, t, {'id': pid})
    ok, why, _, _ = git_safety(cwd, base)
    if not ok:
        raise Refuse(why + ('' if base or not why.startswith('커밋하지 않은') else
                            '. 띄운 폴더에 늘 있는 사용자 파일이면 그 저장소의 .git/info/exclude 에 적거나, 세션을 lk spawn 으로 '
                            '띄워 띄울 때 상태를 남긴다'))
    # 쉬는 세션에는 아무 일도 하지 않고 0 이다. cancel 이 실패해도 경고만 찍고 0 이라(0.15.1 stop.js) 종료 코드를 믿지 않고
    # running 이 풀릴 때까지 기다린다. 다시 검사는 run 이 끝난 뒤라야 마지막 쓰기를 잡는다
    code, out, err = paseo(['stop', pid])
    for i in range(STOP_POLLS + 1):
        if paseo_inspect(paseo, pid).get('Status') != 'running':
            break
        if i < STOP_POLLS:
            sleep(2)
    else:
        raise Fail('paseo stop %s 뒤 %d초가 지나도 세션이 아직 돈다(%s). 기록하지 않고 보관하지 않았다. 잠시 뒤 lk close 를 '
                   '다시 부른다' % (pid, STOP_POLLS * 2, (err.strip() or out.strip() or 'paseo stop 종료 코드 %d' % code)[:300]))
    ok, why, branch, head = git_safety(cwd, base)   # 멈추는 사이 커밋하거나 썼을 수 있다
    if not ok:
        raise Refuse(why + '. 세션은 멈춰 두었다(paseo send %s 로 다시 연다)' % pid)
    path = os.path.join(hub, STATE, 'closed.jsonl')
    place = {'path': cwd, 'branch': branch, 'head': head, 'git': why}
    rec = paseo_record(p, info, rows, hub, t, place)
    try:
        append_once(path, rec)
    except OSError as e:
        raise Fail('기록을 남기지 못해 보관하지 않았다. 세션은 멈춰 두었다(paseo send %s 로 다시 연다): %s' % (pid, e))
    warn_unverified(rec)
    # --force: 멈춘 직후에도 running 으로 남아 있으면 archive 가 거부한다. 검사를 마쳤으니 남은 차례는 끊는다
    code, out, err = paseo(['archive', pid, '--force'])
    if code != 0:
        raise Fail('paseo archive %s 이 실패했다. 기록은 남겼다(%s): %s' % (pid, path, (err.strip() or out.strip())[:300]))
    if not paseo_inspect(paseo, pid).get('Archived'):
        raise Fail('paseo archive %s 이 0 을 돌려줬지만 paseo inspect 에 보관되지 않은 것으로 나온다. 기록은 남겼다(%s)' % (pid, path))
    print('lk: %s 를 닫았다(Paseo %s 보관, %s, %s). 기록 %s' % (name, pid, cwd, why, path))
    return 0


def close_direct(hub, path):
    with lk_codex.lock(path):
        row = lk_codex.load(path)
        if row['status'] in ('running', 'closed'):
            raise Refuse('실행 중이거나 닫힌 세션이다. lk status 로 확인한다')
        cwd, t = row['cwd'], row['task']
        ok, why, branch, head = git_safety(cwd, spawn_base(hub, cwd, t, row))
        if not ok:
            raise Refuse(why)
        place = {'path': cwd, 'branch': branch, 'head': head, 'git': why}
        info = dict(Provider='codex', Model=row['model'], CreatedAt=iso(row['created']),
                    UpdatedAt=iso(row.get('updated', row['created'])))
        rec = paseo_record(row, info, [], hub, t, place)
        rec.pop('paseo_last_usage', None)
        rec.update(via='codex', sessionId=row.get('thread_id', ''), tokens=row.get('total_usage', row.get('usage')))
        append_once(os.path.join(hub, STATE, 'closed.jsonl'), rec)
        warn_unverified(rec)
        row['status'] = 'closed'
        lk_codex.save(path, row)
        print('lk: Codex 세션 종료', row['name'])
    return 0


def close(a, claude, paseo):
    hub = need_hub(a)
    direct = lk_codex.lookup(hub, a.key)
    if direct:
        return close_direct(hub, direct)
    rows = [] if claude is run_claude and not shutil.which('claude') else agents(claude, all_=True)
    hit = [r for r in rows if a.key and (r.get('name') == a.key or r.get('id') == a.key)]
    prow = paseo_rows(paseo, need=False, lost='Paseo 세션은 찾지 못했다')
    phit = [r for r in prow if a.key and a.key in (r.get('name'), r.get('id'), r.get('shortId'))]
    if not hit and not phit:
        raise Refuse('claude agents --json --all 과 paseo ls --global 에 없는 세션이다: ' + a.key)
    if len(hit) + len(phit) > 1:
        raise Refuse('이름이 같은 세션이 %d개다. id 로 닫는다: %s' % (len(hit) + len(phit), ', '.join(
            [str(r.get('id')) for r in hit] + ['Paseo ' + str(r.get('id')) for r in phit])))
    if phit:
        return close_paseo(hub, phit[0], rows, paseo)
    r = hit[0]
    name, sid = str(r.get('name') or ''), r.get('id')
    if not name.startswith('task-'):
        raise Refuse('작업 세션(이름이 task- 로 시작)만 닫는다. 상주 세션은 lk close 로 닫지 않는다: ' + (name or str(sid)))
    if not sid:
        raise Refuse('background 세션만 닫는다(claude rm 이 받을 id 가 없다): ' + name)
    t = (task_name(name) or {}).get('task') or roster_task(hub, name)
    ok, why, _, _, _ = session_safety(r, hub, t)
    if not ok:
        raise Refuse(why)
    code, out, err = claude(['stop', sid])   # 멈춘 세션에 다시 불러도 0 이었다(2.1.325). 끝난 차례지만 살아 있는 세션도 멈춘다
    sys.stdout.write(out)
    if code != 0 and any(x.get('id') == sid for x in agents(claude)):   # 이미 끝나 목록에 없으면 멈출 것이 없다
        raise Fail('claude stop %s 이 실패했고 세션이 아직 떠 있다: %s' % (sid, err.strip()[:300]))
    ok, why, places, work, tpath = session_safety(r, hub, t)   # 멈추는 사이 커밋하거나 옮겨 갔을 수 있다
    if not ok:
        raise Refuse(why + '. 세션은 멈춰 두었다(claude attach %s 로 다시 연다)' % sid)
    path = os.path.join(hub, STATE, 'closed.jsonl')
    rec = close_record(r, rows, hub, t, places, work, tpath)
    try:
        append_once(path, rec)
    except OSError as e:
        raise Fail('기록을 남기지 못해 지우지 않았다. 세션은 멈춰 두었다(claude attach %s 로 다시 연다): %s' % (sid, e))
    warn_unverified(rec)
    code, out, err = claude(['rm', sid])
    sys.stdout.write(out)
    sys.stderr.write(err)
    if code != 0:
        raise Fail('claude rm %s 이 실패했다. 기록은 남겼다(%s). 위 출력을 사용자에게 보인다' % (sid, path))
    if any(x.get('id') == sid for x in agents(claude, all_=True)):
        raise Fail('claude rm %s 이 0 을 돌려줬지만 세션이 claude agents --json --all 에 남아 있다(지우지 않고 남긴 worktree 가 '
                   '있을 수 있다). 기록은 남겼다(%s). 위 출력을 사용자에게 보인다' % (sid, path))
    print('lk: %s 를 닫았다(%s, %s). 기록 %s' % (name, work['path'], why, path))
    return 0


def guard_check(hub, claude):
    """차례 중인 Claude 작업 세션이 있는데 lane_guard 기록이 없거나 오래됐으면 stderr 로 경고한다. stdout 의 JSON 은 그대로다."""
    try:
        why = guard_warning(hub, agents(claude))
    except Fail as e:
        if not shutil.which('claude'):
            return                                    # claude 가 없는 PC(Codex 전용)에는 훅이 도는 Claude 세션도 없다
        why = '%s. 그래서 lane_guard 기록은 보지 못했다' % e
    if why:
        print('lk: 경고: ' + why, file=sys.stderr)


def overview(action, hub, claude, paseo):
    if action == 'doctor':
        code = lk_skills.doctor(hub)
        guard_check(hub, claude)
        return code
    if action == 'usage':
        history = os.path.join(hub, STATE, 'closed.jsonl')
        records = []
        if os.path.isfile(history):
            with open(history, encoding='utf-8') as f:
                for line in f:
                    if line.strip():
                        r = json.loads(line)
                        records.append({k: r.get(k) for k in ('task', 'name', 'id', 'tokens', 'skill_profile', 'verified')})
    else:
        records = [{k: r.get(k) for k in ('id', 'name', 'task', 'engine', 'status', 'model', 'thread_id')}
                   for _, r in lk_codex.sessions(hub)]
        if shutil.which('claude'):
            try:
                records.extend(dict(id=r.get('id'), name=r.get('name'), engine='claude', status=r.get('status'))
                               for r in agents(claude))
            except Fail as e:
                print(str(e), file=sys.stderr)
        if shutil.which('paseo'):
            records.extend(dict(id=r.get('id'), name=r.get('name'), engine=r.get('provider'), status=r.get('status'))
                           for r in paseo_rows(paseo, need=False))
    print(json.dumps(records, ensure_ascii=False, indent=2))
    return 0


def main(argv=None, claude=run_claude, paseo=None):
    paseo = paseo or run_paseo   # 부를 때 푼다. 시험이 lk.run_paseo 를 바꿔 끼운다
    argv = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if '--' in argv:
        i = argv.index('--')
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(prog='lk', description='lanekeeper 작업 세션 띄우기, 검증, 닫기')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sp = sub.add_parser('spawn', help='작업 세션(--name)이나 상주 세션(--resident)을 띄운다. claude 는 claude --bg, '
                                      'codex 는 직접 실행, antigravity 는 paseo run')
    sp.add_argument('--name', default='', help='task-T<YYYYMMDD>-<NN>-<주제>')
    sp.add_argument('--resident', default='', metavar='이름', help='agents.json resident 에 있는 상주 세션 이름(claude 엔진만)')
    sp.add_argument('--cwd', default='', help='세션을 열 저장소. 작업 세션은 꼭 준다. 상주는 없으면 명부의 cwd')
    sp.add_argument('--engine', default=None, metavar='|'.join(ENGINES),
                    help='기본 claude. codex 는 직접 실행. antigravity, paseo-codex 는 이전 Paseo 연동')
    sp.add_argument('--model', default='', metavar='모델 id', help='claude 및 codex 는 --model, Paseo 는 provider 의 모델 id(paseo '
                                                                 'provider models <엔진>). 없으면 기본 모델')
    sp.add_argument('--effort', default=None, help='claude --effort(기본 high, 복잡한 일은 xhigh). codex 는 model_reasoning_effort, paseo-codex 는 --thinking 으로 '
                                                   '넘기고 없으면 provider 기본값. antigravity 는 받지 않는다(모델 id 로 고른다)')
    sp.add_argument('--verify', action='append', default=[], metavar='명령', help='완료 확인 명령(여러 번)')
    sp.add_argument('--supervisor', action='store_true', help='허브의 supervisor.settings.json을 쓰는 Claude 관리 세션')
    sp.add_argument('--scope', action='append', default=[], metavar='경로',
                    help='이 세션이 쓸 수 있는 경로(여러 번). 상대 경로는 --cwd 기준. 밖은 lane_guard 훅이 막는다(claude 엔진만)')
    sp.add_argument('--read-only', action='store_true', help='Claude 훅 또는 Codex 읽기 전용 샌드박스 사용')
    sp.add_argument('--hub', default='', help='허브 폴더')
    lk_skills.parser(sub, sp)
    for action in ('doctor', 'list', 'usage'):
        op = sub.add_parser(action)
        op.add_argument('--hub', default='')
    cp = sub.add_parser('close', help='기록을 남기고 닫는다. 직접 실행한 Codex는 작업 완료 후 닫는다')
    cp.add_argument('key', metavar='이름|id')
    cp.add_argument('--hub', default='', help='허브 폴더')
    vp = sub.add_parser('verify', help='T 기록의 검증 명령을 세션이 일한 폴더에서 돌리고 <git-dir>/lanekeeper/verify.jsonl 에 '
                                       '남긴다')
    vp.add_argument('task', metavar='T-YYYYMMDD-NN', help='T 번호(작업 세션 이름도 받는다)')
    vp.add_argument('--session', default='', metavar='이름|id', help='T 에 세션이 여럿일 때 고른다. 없으면 마지막에 띄운 세션')
    vp.add_argument('--verbose', action='store_true', help='명령마다 실행이 끝나면 전체 출력을 보여 준다')
    vp.add_argument('--hub', default='', help='허브 폴더')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'spawn':
            if a.message == '-':
                a.message = lk_codex.message('-')
            if a.name and not task_name(a.name):
                raise Refuse('이름은 task-T<YYYYMMDD>-<NN>-<주제> 꼴이다')
            with lk_codex.gate(need_hub(a)):
                return spawn(a, extra, claude, paseo)
        if extra:
            raise Refuse('lk %s 는 -- 뒤 인자를 받지 않는다' % a.cmd)
        if a.cmd in ('doctor', 'list', 'usage'):
            return overview(a.cmd, need_hub(a), claude, paseo)
        if a.cmd == 'hub':
            return lk_skills.launch_hub(need_hub(a), a)
        if a.cmd == 'send':
            hub = need_hub(a)
            a.message = lk_codex.message(a.message)
            with lk_codex.gate(hub):
                if sum(r['status'] in ('running', 'ready') for _, r in lk_codex.sessions(hub)) >= max_tasks():
                    raise Refuse('동시 실행 상한에 도달했다')
                return lk_codex.command(a, hub)
        if a.cmd in ('status', 'wait', 'recover'):
            return lk_codex.command(a, need_hub(a))
        if a.cmd == 'skills':
            if a.action in ('init', 'sync'):
                lk_skills.init(a.catalog, sync=a.action == 'sync')
            else:
                print(json.dumps(lk_skills.plan(a, need_hub(a), a.management), ensure_ascii=False, indent=2))
            return 0
        if a.cmd == 'verify':
            return verify(a, claude)
        return close(a, claude, paseo)
    except (Refuse, Fail) as e:
        print('lk: ' + str(e), file=sys.stderr)
        return e.code
    except (OSError, ValueError, KeyError, TypeError) as e:
        print('lk: ' + str(e), file=sys.stderr)
        return 2


if __name__ == '__main__':
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding='utf-8', errors='backslashreplace')   # Bash 도구가 UTF-8 로 읽는다(Windows 기본은 cp949)
    sys.exit(main())
