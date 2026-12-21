"""허브 폴더와 레인 경로 판정, 작업 세션 이름 규칙, lane_guard 실행 기록. 두 훅(lane_guard, open_dashboard), scripts,
대시보드가 같이 쓴다.

Windows 경로는 문자열로만 다뤄 Linux 에서도 시험할 수 있다: 역슬래시와 / 를 같게, 대소문자를 무시,
Git Bash 꼴 /c/Users 와 Cygwin 꼴 /cygdrive/c/Users 를 c:/Users 로 본다.
"""
import json
import os
import posixpath
import re
import time
from datetime import datetime

NT = os.name == 'nt'
DRIVE = re.compile(r'/(?:cygdrive/)?([A-Za-z])(?=/|$)')
TASK_NAME = re.compile(r'task-T(\d{8})-(\d{2,3})-([a-z0-9]+(?:-[a-z0-9]+)*)')


def task_name(name):
    """작업 세션 이름 task-T<YYYYMMDD>-<NN>-<주제> 를 {'task': 'T-YYYYMMDD-NN', 'topic': 주제} 로. 아니면(없는 날짜 포함) None.

    lk spawn 이 이 꼴만 띄우고, 대시보드는 이름에서 T 번호를 읽는다. 주제는 영어 소문자, 숫자, 하이픈 하나씩이다.
    """
    m = TASK_NAME.fullmatch(str(name or ''))
    if not m:
        return None
    try:
        datetime.strptime(m.group(1), '%Y%m%d')
    except ValueError:
        return None
    return {'task': 'T-%s-%s' % (m.group(1), m.group(2)), 'topic': m.group(3)}


def native(p, nt=NT):
    """설정값을 이 OS 가 여는 경로로: ~ 를 풀고, Windows 에서는 /c/x 를 c:/x 로."""
    p = os.path.expanduser((p or '').strip())
    if nt:
        p = p.replace('\\', '/')
        m = DRIVE.match(p)
        if m:
            p = m.group(1) + ':' + p[m.end():]
    return p


def norm(p, nt=NT, base=''):
    """비교용 경로. 상대 경로는 base 기준. Linux 는 심볼릭 링크까지 푼다(realpath)."""
    p = native(p, nt)
    if nt:
        if base and not re.match(r'[A-Za-z]:(/|$)|/', p):   # c: 만 남은 것(/c 를 바꾼 꼴)도 드라이브다
            p = native(base, nt).rstrip('/') + '/' + p
        return posixpath.normpath(p).casefold()
    return os.path.realpath(os.path.join(native(base, nt), p) if base else p)


def inside(path, root):
    """norm() 을 거친 두 경로에서 path 가 root 이거나 그 아래인지. C:/hub2 는 C:/hub 아래가 아니다."""
    return path == root or path.startswith(root.rstrip('/') + '/')


# lane_guard 가 돌 때마다 고쳐 쓰는 마지막 실행 기록(허브 폴더 아래). {"at": ISO 시각, "session": 앞 8자리, "tool": 도구 이름}.
# 훅이 아예 돌지 않는 고장(설정하지 않은 선택 옵션을 hooks.json 이 치환하면 Claude Code 가 훅을 건너뛴다)은 차단도 오류도
# 남기지 않는다. lk doctor 와 대시보드가 이 기록의 나이로 그 고장을 알아챈다
GUARD_MARK = ('.lanekeeper', 'lane_guard.json')
GUARD_STALE_MINUTES = 30   # 차례 중인 작업 세션이 있는데 기록이 이보다 오래면 경고한다. LANEKEEPER_GUARD_STALE_MINUTES 로 바꾼다


def guard_mark_path(hub):
    return os.path.join(native(hub), *GUARD_MARK)


def mark_guard(hub, session='', tool=''):
    """lane_guard 가 판정을 마친 시각을 남긴다. 실패는 삼킨다(기록은 판정과 무관하고, 훅을 기다리게 하지 않는다).

    세션 여럿이 같은 파일을 동시에 고치니 pid 를 붙인 임시 파일에 쓰고 바꿔 넣는다. 허브의 .lanekeeper 가 없으면 만들지만
    허브 폴더 자체는 만들지 않는다.
    """
    path = guard_mark_path(hub)
    tmp = '%s.%d.tmp' % (path, os.getpid())
    body = json.dumps({'at': datetime.now().astimezone().isoformat(timespec='seconds'),
                       'session': str(session or '')[:8], 'tool': str(tool or '')})
    try:
        try:
            f = open(tmp, 'w', encoding='utf-8')
        except FileNotFoundError:
            os.mkdir(os.path.dirname(path))
            f = open(tmp, 'w', encoding='utf-8')
        with f:
            f.write(body)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass


def guard_last(hub):
    """lane_guard 가 마지막으로 돈 시각(epoch 초). 기록이 없으면 None, 내용을 읽지 못하면 파일 수정 시각."""
    path = guard_mark_path(hub)
    try:
        mtime = os.stat(path).st_mtime
    except OSError:
        return None
    try:
        with open(path, encoding='utf-8') as f:
            return datetime.fromisoformat(json.load(f)['at']).timestamp()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return mtime


def guard_stale():
    """경고 기준(초). LANEKEEPER_GUARD_STALE_MINUTES 가 양수면 그 분, 아니면 30분."""
    try:
        m = float(os.environ.get('LANEKEEPER_GUARD_STALE_MINUTES') or GUARD_STALE_MINUTES)
    except ValueError:
        m = GUARD_STALE_MINUTES
    return (m if m > 0 else GUARD_STALE_MINUTES) * 60


def busy_tasks(rows):
    """claude agents --json 행에서 차례 중(status busy)인 Claude 작업 세션 이름들.

    Codex 처럼 lanekeeper 훅이 돌지 않는 엔진(engine 이 claude 가 아님)과, 차례를 기다리느라 도구를 부르지 않는 세션은 뺀다.
    """
    return sorted(r['name'] for r in rows if isinstance(r, dict) and task_name(r.get('name'))
                  and (r.get('engine') or 'claude') == 'claude' and r.get('status') == 'busy')


def guard_warning(hub, rows, now=None, stale=None):
    """차례 중인 Claude 작업 세션이 있는데 lane_guard 기록이 없거나 stale 초보다 오래면 경고 문장, 아니면 None.

    rows 는 claude agents --json 행이다. 긴 명령 하나만 도는 세션도 그동안은 훅을 부르지 않으니 단정하지 않고 확인을 권한다.
    """
    busy = busy_tasks(rows)
    if not hub or not busy:
        return None
    stale = guard_stale() if stale is None else stale
    now = time.time() if now is None else now
    last = guard_last(hub)
    who = '차례 중인 작업 세션 %d개(%s%s)' % (len(busy), ', '.join(busy[:3]), ' 외' if len(busy) > 3 else '')
    check = ('쓰기 보호 훅이 돌지 않는지 세션 기록의 PreToolUse 훅 오류(hook_non_blocking_error)와 플러그인 설정'
             '(/plugin manage)을 확인한다')
    if last is None:
        return 'lane_guard 훅 기록(%s)이 없다. %s가 있다. %s.' % (guard_mark_path(hub), who, check)
    if now - last <= stale:
        return None
    return 'lane_guard 훅이 %d분째 기록을 남기지 않았다(마지막 %s, 기준 %g분). %s가 있다. %s.' % (
        (now - last) // 60, time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(last)), stale / 60, who, check)
