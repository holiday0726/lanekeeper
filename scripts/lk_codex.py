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

ISOLATE = ['--strict-config', '-c', 'skills.include_instructions=false', '--disable', 'skill_search']


def parser(sub, spawn):
    spawn.add_argument('--message', help='Codex 첫 배정문. - 는 표준 입력')
    for command in ('send', 'status'):
        p = sub.add_parser(command, help='직접 실행한 Codex 세션에 배정하거나 결과를 확인한다')
        p.add_argument('key', help='작업 이름 또는 lk 세션 ID')
        p.add_argument('--hub', default='')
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
    marker = path.with_suffix('.lock')
    try:
        marker.open('x').close()
    except FileExistsError:
        raise ValueError('다른 세션 명령이 진행 중이다')
    try:
        yield
    finally:
        marker.unlink()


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
    save(directory / 'state.json', row)
    return {k: row[k] for k in ('id', 'name', 'via', 'engine', 'model', 'effort', 'cwd')}


def start(path, text):
    with lock(path):
        row = load(path)
        if row['status'] not in ('ready', 'idle', 'error'):
            raise ValueError('실행 중이거나 닫힌 세션이다')
        row.update(status='running', reply='', error='', updated=time.time())
        save(path, row)
        try:
            proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), str(path)],
                                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    start_new_session=True)
            with proc.stdin:
                proc.stdin.write(text.encode('utf-8'))
        except OSError as e:
            row.update(status='error', error=str(e))
            save(path, row)
            raise
    print('lk: Codex', row['id'], row['name'], '→ lk status', row['id'])


def worker(path):
    row = load(path)
    try:
        text = sys.stdin.buffer.read().decode('utf-8')
        if not text.strip():
            raise ValueError('배정문을 읽지 못했다')
        env = {k: v for k, v in os.environ.items() if not k.startswith('PASEO_') and
               k not in ('CODEX_THREAD_ID', 'LANEKEEPER_ROUTED_HUB')}
        prompt = row['instructions'] + '\n\n' + text
        completed = False
        with (path.parent / 'stderr.log').open('wb') as err:
            with subprocess.Popen([shutil.which('codex') or 'codex', *args(row)], cwd=row['cwd'], env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err) as p:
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
                        save(path, row)
                    elif kind == 'item.completed' and event['item']['type'] == 'agent_message':
                        row['reply'] = event['item']['text']
                    elif kind == 'turn.completed':
                        completed = True
                        row['usage'] = event.get('usage')
                    elif kind == 'turn.failed':
                        row['error'] = str(event.get('error', 'turn.failed'))[:500]
        if p.returncode or not completed or not row.get('thread_id'):
            raise ValueError(row['error'] or 'Codex 실행 실패. 로그 ' + str(path.parent / 'stderr.log'))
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
        start(path, message(a.message))
    else:
        row = load(path)
        row.pop('instructions', None)
        print(json.dumps(row, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    worker(Path(sys.argv[1]))
