"""lk verify 전용 원본 로그와 제한된 실패 출력."""
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

BLOCK = 64 * 1024
MAX_FAILURES = 3
CAUSE = re.compile(rb'error\b|fail(?:ed|ures?)?\b|traceback|exception\b|panic:|fatal:|assert\b', re.I)


def _restrict_windows(directory):
    # 구버전 Windows Python은 mkdir의 0700을 무시한다. 계정 이름 대신 SID를 쓴다.
    system = Path(os.environ['SystemRoot']) / 'System32'
    user = subprocess.run([str(system / 'whoami.exe'), '/user', '/fo', 'csv', '/nh'],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    sid = re.search(rb'"(S-1-[0-9-]+)"\s*$', user.stdout)
    if user.returncode or not sid:
        raise OSError('검증 로그 소유자를 확인하지 못했다')
    grant = '*%s:(OI)(CI)F' % sid[1].decode('ascii')
    result = subprocess.run([str(system / 'icacls.exe'), str(directory), '/inheritance:r', '/grant:r', grant],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode:
        raise OSError('검증 로그 권한을 제한하지 못했다')


def new_log_dir(record, task):
    """실행마다 새 폴더를 만들고 권한을 제한한 뒤에만 명령을 실행한다."""
    root = Path(record).parent
    root.mkdir(mode=0o700, exist_ok=True)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError('검증 기록 폴더가 링크다: %s' % root)
    directory = Path(tempfile.mkdtemp(prefix='verify-%s-' % task, dir=str(root)))
    if os.name == 'nt':
        _restrict_windows(directory)
    return directory


def run_verify(cmd, cwd, path, timeout):
    """셸의 stdout과 stderr를 바이트 그대로 같은 파일에 쓴다. 파이프나 메모리에 쌓지 않는다."""
    sys.stdout.flush()
    sys.stderr.flush()
    with open(path, 'xb', opener=lambda name, flags: os.open(name, flags, 0o600)) as log:
        try:
            result = subprocess.run(cmd, shell=True, cwd=cwd, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
            return result.returncode, ''
        except subprocess.TimeoutExpired:
            return 124, '%s초가 지나 멈췄다' % timeout
        except OSError as e:
            return 127, '돌리지 못했다(%s)' % e


def _cause_offset(log, size):
    overlap = b''
    while log.tell() < size:
        block = log.read(min(BLOCK, size - log.tell()))
        if not block:
            break
        window = overlap + block
        match = CAUSE.search(window)
        if match:
            return log.tell() - len(window) + match.start()
        overlap = window[-32:]  # 블록 경계에 걸친 단어
    return None


def excerpt(path):
    """첫 오류 앞뒤를 찾는다. 표시가 없으면 끝부분을 쓴다. 한 줄도 매우 클 수 있다."""
    with path.open('rb') as log:
        size = os.fstat(log.fileno()).st_size
        offset = _cause_offset(log, size)
        log.seek(max(0, size - 4096))
        tail = log.read(4096).decode('utf-8', 'replace').splitlines()
        lines = [line[-160:] for line in tail[-8:]]
        if offset is not None:
            log.seek(max(0, offset - 1024))
            before = log.read(min(offset, 1024)).decode('utf-8', 'replace').splitlines(keepends=True)
            after = log.read(4096).decode('utf-8', 'replace').splitlines()
            context = ''.join(line[-160:] for line in before[-3:])
            context += '\n'.join(line[:160] for line in after[:5])
            if len(after) > 5 or log.tell() < size:
                lines = context.splitlines() + ['…'] + lines[-2:]
            else:
                lines = context.splitlines()
    return '\n'.join('  ' + ''.join(c if c.isprintable() else ' ' for c in line) for line in lines)


def show_result(index, code, reason, path, verbose):
    if reason:
        print('lk: ' + reason[:240], file=sys.stderr)
    if verbose:
        with path.open(encoding='utf-8', errors='replace') as log:
            shutil.copyfileobj(log, sys.stdout, length=BLOCK)
        print()
    print('lk: 검증 #%d exit %d. 원본 %s' % (index, code, path))
    if not verbose:
        print(excerpt(path))
