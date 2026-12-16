"""Direct Codex CLI turns. The hub owns the session, the CLI owns the thread."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

import lk_resume

ISOLATE = ['--strict-config', '-c', 'skills.include_instructions=false', '--disable', 'skill_search']


def parser(sub, spawn):
    spawn.add_argument('--message', help='Codex 또는 Antigravity 문서 첫 배정문. - 는 표준 입력')
    for command in ('send', 'status', 'wait', 'recover'):
        p = sub.add_parser(command, help='직접 실행한 Codex 세션에 배정하거나 결과를 확인한다')
        p.add_argument('key', help='작업 이름 또는 lk 세션 ID')
        p.add_argument('--hub', default='')
        if command == 'wait':
            p.add_argument('--timeout', type=int, default=300)
        if command == 'send':
            p.add_argument('message', help='다음 요청. - 는 표준 입력')


def folder(hub):
    key = hashlib.sha256(os.fsencode(os.path.realpath(hub))).hexdigest()
    return Path.home() / '.lanekeeper' / 'codex' / key


def save(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, path)


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sessions(hub):
    for path in folder(hub).glob('cx-*/state.json'):
        row = load(path)
        if row['status'] != 'closed':
            yield path, row


def lookup(hub, key):
    hits = [p for p, r in sessions(hub) if key in (r['id'], r['name'], r.get('thread_id'))]
    if len(hits) > 1:
        raise ValueError('세션 ID로 지정한다')
    return hits[0] if hits else None


@contextlib.contextmanager
def lock(path):
    # The OS releases this lock even if the CLI exits between two writes.
    with path.with_suffix('.lock').open('a+b') as stream:
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def gate(hub):
    root = folder(hub)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return lock(root / 'capacity')


def alive(pid):
    if not pid:
        return False
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = kernel.OpenProcess(0x100000, False, pid)
        if not handle:
            return ctypes.get_last_error() != 87
        try:
            return kernel.WaitForSingleObject(wintypes.HANDLE(handle), 0) != 0
        finally:
            kernel.CloseHandle(wintypes.HANDLE(handle))
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def recover(path):
    with lock(path):
        row = load(path)
        if row['status'] not in ('running', 'ready'):
            raise ValueError('복구할 실행이 없다')
        if any(alive(row.get(k)) for k in ('worker_pid', 'cli_pid')):
            raise ValueError('실행 중인 프로세스가 있어 복구할 수 없다')
        if 'worker_pid' not in row and row['status'] == 'running':
            raise ValueError('이전 버전 기록에 PID가 없어 종료 여부를 확인할 수 없다')
        row.update(status='error', error='프로세스 종료 확인. lk send 로 재개하거나 lk close 로 닫는다',
                   updated=time.time())
        save(path, row)


def message(raw):
    text = sys.stdin.read() if raw == '-' else raw
    if not text or not text.strip():
        raise ValueError('빈 배정문')
    return text


def args(row):
    cmd = ['exec', *ISOLATE, '--json', '--skip-git-repo-check', '--sandbox',
           'read-only' if row['read_only'] else 'workspace-write']
    if row['model']:
        cmd.extend(['--model', row['model']])
    if row['effort']:
        cmd.extend(['-c', 'model_reasoning_effort=' + json.dumps(row['effort'])])
    if row.get('thread_id'):
        cmd.extend(['resume', row['thread_id']])
    return cmd + ['-']


def prepare(hub, a, cwd, instructions, task):
    if not shutil.which('codex'):
        raise ValueError('codex CLI를 찾을 수 없다')
    sid = 'cx-' + uuid.uuid4().hex[:16]
    directory = folder(hub) / sid
    directory.mkdir(parents=True, mode=0o700)
    row = dict(id=sid, name=a.name, engine='codex', via='direct', model=a.model or '',
               effort=a.effort or '', cwd=cwd, read_only=a.read_only, task=task,
               instructions=instructions, status='ready', created=time.time())
    # spawn prepends any inline bundles to the assignment before calling start.
    row['_first_chars'] = len(a.message or '')
    save(directory / 'state.json', row)
    return {k: row[k] for k in ('id', 'name', 'via', 'engine', 'model', 'effort', 'cwd')}


def start(path, text):
    with lock(path):
        row = load(path)
        if row['status'] not in ('ready', 'idle', 'error'):
            raise ValueError('실행 중이거나 닫힌 세션이다')
        if row['status'] != 'ready':
            skills = lk_resume.selected_skills(row.get('instructions', ''))
            if skills:
                lk_resume.check_skills(skills)
                row['_check_skills'] = True
            row.pop('_first_chars', None)
        if row['status'] != 'idle':
            row.pop('_resume', None)
        row.update(status='running', reply='', error='', updated=time.time(), worker_pid=None, cli_pid=None)
        save(path, row)
        try:
            proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), str(path)],
                                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    start_new_session=True)
            row['worker_pid'] = proc.pid
            save(path, row)
            with proc.stdin:
                proc.stdin.write(text.encode('utf-8'))
        except OSError as e:
            row.update(status='error', error=str(e))
            save(path, row)
            raise
    print('lk: Codex', row['id'], row['name'], '→ lk status', row['id'])


def worker(path):
    text = sys.stdin.buffer.read().decode('utf-8')
    row = load(path)
    try:
        if not text.strip():
            raise ValueError('배정문을 읽지 못했다')
        env = {k: v for k, v in os.environ.items() if not k.startswith('PASEO_') and
               k not in ('CODEX_THREAD_ID', 'LANEKEEPER_ROUTED_HUB')}
        prompt, context = lk_resume.prompt(row, text)
        completed = False
        started = False
        with (path.parent / 'stderr.log').open('wb') as err:
            with subprocess.Popen([shutil.which('codex') or 'codex', *args(row)], cwd=row['cwd'], env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err) as p:
                row['cli_pid'] = p.pid
                save(path, row)
                with p.stdin:
                    p.stdin.write(prompt.encode('utf-8'))
                for line in p.stdout:
                    event = json.loads(line)
                    kind = event.get('type')
                    if kind == 'thread.started':
                        thread = str(uuid.UUID(event['thread_id']))
                        if row.get('thread_id', thread) != thread:
                            raise ValueError('Codex 스레드 ID 불일치')
                        row['thread_id'] = thread
                        started = True
                        save(path, row)
                    elif kind == 'item.completed' and event['item']['type'] == 'agent_message':
                        row['reply'] = event['item']['text']
                    elif kind == 'turn.completed':
                        completed = True
                        import lk_usage
                        lk_usage.record(row, event.get('usage'))
                    elif kind == 'turn.failed':
                        row['error'] = str(event.get('error') or 'turn.failed')[:500]
        if p.returncode or row['error'] or not completed or not row.get('thread_id'):
            raise ValueError(row['error'] or 'Codex 실행 실패. 로그 ' + str(path.parent / 'stderr.log'))
        if started:
            lk_resume.remember(row, prompt, context)
        row['status'] = 'idle'
    except Exception as e:
        row.update(status='error', error=str(e))
    row['updated'] = time.time()
    save(path, row)


def command(a, hub):
    path = lookup(hub, a.key)
    if not path:
        raise ValueError('직접 실행 중인 Codex 세션이 없다')
    if a.cmd == 'send':
        start(path, a.message)
    else:
        if a.cmd == 'recover':
            with gate(hub):
                recover(path)
        row = load(path)
        if a.cmd == 'wait':
            deadline = time.monotonic() + a.timeout
            while row['status'] in ('ready', 'running'):
                if time.monotonic() >= deadline:
                    return 124
                time.sleep(.25)
                row = load(path)
        row.pop('instructions', None)
        row.pop('_first_chars', None)
        row.pop('_resume', None)
        print(json.dumps(row, ensure_ascii=False, indent=2))
        if a.cmd == 'wait' and row['status'] != 'idle':
            return 1
    return 0


if __name__ == '__main__':
    worker(Path(sys.argv[1]))
