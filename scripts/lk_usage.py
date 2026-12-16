"""Distinguish per-request Codex CLI usage from verified thread totals."""
import json
import os
from pathlib import Path
import uuid


def _counters(data):
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if type(v) is int and v >= 0}


def _verified_delta(thread, current, previous):
    """Verify the final token_count and measure the whole last request."""
    if not thread or str(uuid.UUID(thread)) != thread:
        return None
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    if not home.is_absolute():
        return None
    path, = (home / 'sessions').glob(f'*/*/*/rollout-*-{thread}.jsonl')
    if path.is_symlink() or not path.is_file():
        return None
    with path.open('rb') as stream:
        meta = json.loads(stream.readline())
        if meta['type'] != 'session_meta' or meta['payload']['id'] != thread:
            return None
        latest = turn = None
        for line in stream:
            # Large tool results and model input are irrelevant to accounting.
            if b'"response_item"' in line[:160] and b'"event_msg"' not in line[:160]:
                continue
            event = json.loads(line)
            if event['type'] == 'token_usage_record':
                turn = event['payload']
                continue
            if event['type'] != 'event_msg':
                continue
            payload = event['payload']
            kind = payload.get('type')
            if kind in ('task_started', 'turn_aborted', 'turn_failed'):
                # One request can include many model calls, even across compaction.
                previous = latest or previous
                latest = turn = None
            elif kind == 'token_count':
                info = payload.get('info') or {}
                if 'total_token_usage' in info:
                    latest = _counters(info['total_token_usage'])
    if not latest or any(latest.get(k) != v for k, v in current.items()):
        return None
    # Newer rollouts also record the request directly, even if counters reset.
    if turn and turn.get('thread_id') == thread:
        total = _counters(turn.get('thread_token_usage'))
        delta = _counters(turn.get('turn_token_usage'))
        if all(total.get(k) == v and k in delta for k, v in current.items()):
            return {k: delta[k] for k in current}
    # Old rollouts have only snapshots. A reset must never yield negative usage.
    return {k: v - previous.get(k, 0) if v >= previous.get(k, 0) else v
            for k, v in current.items()}


def record(row, usage):
    """Keep the CLI's additive semantics unless its counters match the rollout."""
    totals = _counters(row.get('total_usage')) or _counters(row.get('usage'))
    current = _counters(usage)
    row['usage'] = usage
    row['total_usage'] = totals
    delta = None
    if 'input_tokens' in current and len(current) == len(usage):
        try:
            delta = _verified_delta(row.get('thread_id'), current, totals)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
            pass  # Missing, ambiguous or unreadable rollout. Keep CLI semantics.
    if delta is not None:
        row['usage'] = delta
        totals.update(current)
    else:
        for key, value in current.items():
            totals[key] = totals.get(key, 0) + value
