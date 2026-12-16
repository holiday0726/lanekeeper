"""Reuse only a verified, uninterrupted Codex conversation. Never persist prompt bodies."""
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

import lk_execution
import lk_inline


_CONTINUE = ('Continue under the same scope, permissions and group rules. Use only the listed skills. '
             'Honor required and requested skills and prerequisites. Report gaps to the hub.')
_RELOAD = ('Discard earlier inline bundle text. Read the current matching bundle first from its '
           'listed path. The listed paths override bundle discovery and optional candidates.')
_UNKNOWN = (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError)


def selected_skills(instructions):
    # Only prompt_parts' final path map is authoritative, even after a catalog sync.
    try:
        skills = json.loads(instructions.splitlines()[-1])
    except _UNKNOWN:
        return {}
    return skills if isinstance(skills, dict) else {}


def _skill_path(source):
    if isinstance(source, str):
        path = Path(source)
        if path.is_absolute() and '..' not in path.parts and path.name == 'SKILL.md':
            return path


def check_skills(skills):
    missing = []
    for name, source in skills.items():
        path = _skill_path(source)
        if path is None:
            continue
        try:
            if path.is_file() and path.resolve(strict=True) == path:
                continue
        except (OSError, RuntimeError, ValueError):
            pass
        missing.append(name)
    if missing:
        raise ValueError('세션에 배정된 스킬 누락: ' + ', '.join(missing) + '. lk spawn으로 새로 배정하세요.')


def _fingerprint(row, instructions, skills, inline):
    # Reuse the inline reader's no-follow and regular-file checks for every selected file.
    settings = [instructions, row['cwd'], row['read_only'], row['model'], row['effort'],
                os.environ.get('CODEX_HOME')]
    digest = hashlib.sha256(json.dumps(settings).encode())
    for name, source in skills.items():
        path = _skill_path(source)
        if path is None:
            return None
        data = lk_inline._read(path, 1024 * 1024)
        if not data:
            return None
        file_hash = hashlib.sha256(data)
        if inline and f'--- BEGIN LK BUNDLE {name} ' in inline:
            marker = f'--- BEGIN LK BUNDLE {name} {file_hash.hexdigest()} ---'
            if marker not in inline:
                return None
        digest.update(file_hash.digest())
    return digest.hexdigest()


def _rollout(thread):
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    if not home.is_absolute() or str(uuid.UUID(thread)) != thread:
        raise ValueError('unknown Codex home or thread')
    path, = (home / 'sessions').glob(f'*/*/*/rollout-*-{thread}.jsonl')
    if path.is_symlink() or not path.is_file():
        raise ValueError('invalid rollout')
    return path


def _prefix(stream, proof):
    """Check both before sending and after exec appends to the rollout."""
    remaining = proof['size']
    if type(remaining) is not int or remaining <= 0:
        return None
    digest = hashlib.sha256()
    while remaining:
        block = stream.read(min(remaining, 1024 * 1024))
        if not block:
            return None
        digest.update(block)
        remaining -= len(block)
    return digest if digest.hexdigest() == proof['sha256'] else None


def _retained(thread, previous):
    with _rollout(thread).open('rb') as stream:
        return bool(_prefix(stream, previous)) and not stream.read(1)


def _confirmed(stream, thread, prompt, previous):
    """Check the actual model input, not a tool echo, summary or UI user_message event."""
    if previous:
        digest = _prefix(stream, previous)
        if not digest:
            return None
    else:
        digest = hashlib.sha256()
        header = stream.readline()
        digest.update(header)
        meta = json.loads(header)
        if meta['type'] != 'session_meta' or meta['payload']['id'] != thread:
            return None
    active = seen = complete = False
    turn = None
    for line in stream:
        digest.update(line)
        if not line.endswith(b'\n'):
            return None
        record = json.loads(line)
        kind, payload = record['type'], record['payload']
        if kind == 'session_meta' or payload.get('thread_id', thread) != thread:
            return None
        # exec can record usage after each model call, including before tool output.
        # Hash those lines, but only ignore accounting attached to the active turn.
        if (kind == 'token_usage_record' and active and turn
                and payload.get('thread_id') == thread and payload.get('turn_id') == turn):
            continue
        event = payload.get('type', '')
        if kind == 'event_msg' and event == 'task_started':
            if previous and (active or complete):
                return None
            active, seen, complete = True, False, False
            turn = payload.get('turn_id')
        elif kind == 'event_msg' and event == 'task_complete':
            complete = active and seen and payload.get('turn_id') == turn
            active = False
        elif kind == 'response_item' and event == 'message' and payload['role'] == 'user':
            content = payload['content']
            seen = (active and len(content) == 1 and content[0]['type'] == 'input_text'
                    and content[0]['text'] == prompt)
            complete = False
        elif (kind not in ('event_msg', 'response_item', 'turn_context', 'world_state')
              or 'compact' in event or event in ('thread_rolled_back', 'turn_aborted', 'turn_failed', 'error')):
            active = seen = complete = False
            if previous:
                return None
    return digest.hexdigest() if complete else None


def prompt(row, text):
    previous = row.pop('_resume', None)
    first_chars = row.pop('_first_chars', None)
    instructions = row['instructions']
    resumed = bool(row.get('thread_id'))
    inline = ''
    if not resumed and first_chars is not None:
        # Without --message the first assignment is the single-line WAIT_PROMPT.
        assignment = text[-first_chars:] if first_chars else text.rsplit('\n\n', 1)[-1]
        inline = text[:-len(assignment)]
    followup = resumed or first_chars is None
    if followup and 'Execution mode: direct' in instructions and lk_execution.choose(
            'development', None, text)[0] != 'direct':
        instructions = re.sub(r'For self-contained questions, [^\n]*?This overrides default bundle workflows\.',
                              '', instructions, count=1)
        instructions = re.sub(r'Execution mode: direct (?:\([^\n)]*\)\.)?', 'Execution mode: standard. ',
                              instructions, count=1)
        instructions += ('\nThe earlier direct-mode shortcut no longer applies. Follow group and bundle '
                         'rules and use the code graph first for codebase investigation or changes.')

    skills = selected_skills(row['instructions'])
    fingerprint = None
    retained = False
    try:
        if skills:
            fingerprint = _fingerprint(row, instructions, skills, inline)
        if (resumed and fingerprint and previous and previous['thread'] == row['thread_id']
                and previous['fingerprint'] == fingerprint):
            retained = _retained(row['thread_id'], previous)
    except _UNKNOWN:
        pass
    # Recheck after reading the files and rollout, outside the fallback for unverified turns.
    if row.pop('_check_skills', False):
        check_skills(skills)
    if retained:
        return _CONTINUE + '\n\n' + text, (fingerprint, previous)
    if inline and not fingerprint:
        text = assignment
        instructions += '\n' + _RELOAD
    elif followup and any(name.startswith('hub-') for name in skills):
        instructions += '\n' + _RELOAD
    return instructions + '\n\n' + text, (fingerprint, None)


def remember(row, prompt, context):
    fingerprint, previous = context
    if not fingerprint:
        return
    try:
        thread = row['thread_id']
        with _rollout(thread).open('rb') as stream:
            digest = _confirmed(stream, thread, prompt, previous)
            if digest:
                row['_resume'] = dict(thread=thread, fingerprint=fingerprint, size=stream.tell(), sha256=digest)
    except _UNKNOWN:
        # Missing, ambiguous or unreadable evidence must never fail a successful turn.
        pass
