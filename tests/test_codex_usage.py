"""Usage reported by codex exec and exec resume, without invoking Codex."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk_usage  # noqa: E402


THREAD = '12345678-1234-4abc-8def-123456789abc'


@pytest.fixture
def rollout(tmp_path, monkeypatch):
    monkeypatch.setenv('CODEX_HOME', str(tmp_path))
    path = tmp_path / 'sessions/2026/12/16' / f'rollout-2026-12-16T12-45-45-{THREAD}.jsonl'
    path.parent.mkdir(parents=True)
    append(path, 'session_meta', id=THREAD)
    return path


def append(path, kind, **payload):
    with path.open('a') as stream:
        print(json.dumps(dict(type=kind, payload=payload)), file=stream)


def count(path, **tokens):
    append(path, 'event_msg', type='token_count', info=dict(total_token_usage=tokens))


def test_resume_three_requests(rollout):
    row = dict(thread_id=THREAD)
    for inputs, cached, outputs, delta in [(15155, 0, 21, 15155), (30602, 15152, 26, 15447),
                                           (46251, 30596, 31, 15649)]:
        usage = dict(input_tokens=inputs, cached_input_tokens=cached, output_tokens=outputs)
        append(rollout, 'event_msg', type='task_started')
        count(rollout, **usage, total_tokens=inputs + outputs)
        append(rollout, 'event_msg', type='task_complete')
        lk_usage.record(row, usage)
        assert row['total_usage'] == usage
        assert row['usage']['input_tokens'] == delta
    assert row['usage'] == dict(input_tokens=15649, cached_input_tokens=15444, output_tokens=5)


def test_request_spans_multiple_calls_after_failure_and_compaction(rollout):
    row = dict(thread_id=THREAD, total_usage=dict(input_tokens=300))
    count(rollout, input_tokens=120)
    append(rollout, 'event_msg', type='turn_aborted')
    append(rollout, 'event_msg', type='task_started')
    count(rollout, input_tokens=150)
    append(rollout, 'compacted', message='summary')
    count(rollout, input_tokens=190)
    append(rollout, 'event_msg', type='token_count', info=None)
    lk_usage.record(row, dict(input_tokens=190))
    assert row['total_usage'] == dict(input_tokens=190)
    assert row['usage'] == dict(input_tokens=70)


@pytest.mark.parametrize('with_record', [False, True])
def test_reset_with_and_without_turn_record(rollout, with_record):
    row = dict(thread_id=THREAD, total_usage=dict(input_tokens=300))
    append(rollout, 'event_msg', type='task_started')
    append(rollout, 'compacted', message='summary')
    if with_record:
        append(rollout, 'token_usage_record', thread_id=THREAD,
               thread_token_usage=dict(input_tokens=90), turn_token_usage=dict(input_tokens=40))
    count(rollout, input_tokens=90)
    lk_usage.record(row, dict(input_tokens=90))
    assert row['total_usage'] == dict(input_tokens=90)
    assert row['usage'] == dict(input_tokens=40 if with_record else 90)


@pytest.mark.parametrize('case', ['missing', 'wrong_thread', 'stale', 'partial_match',
                                  'failed', 'broken', 'ambiguous'])
def test_unverified_cli_counts_are_additive(rollout, case):
    row = dict(thread_id=THREAD)
    usage = dict(input_tokens=10, output_tokens=2)
    lk_usage.record(row, usage)
    count(rollout, **usage)
    if case == 'missing':
        rollout.unlink()
    elif case == 'wrong_thread':
        rollout.write_text(rollout.read_text().replace(THREAD, 'other'))
    elif case == 'stale':
        count(rollout, input_tokens=20, output_tokens=4)
    elif case == 'partial_match':
        count(rollout, input_tokens=10, output_tokens=3)
    elif case == 'failed':
        append(rollout, 'event_msg', type='turn_aborted')
    elif case == 'broken':
        with rollout.open('a') as stream:
            stream.write('{"type":')
    elif case == 'ambiguous':
        rollout.with_name(f'rollout-duplicate-{THREAD}.jsonl').write_bytes(rollout.read_bytes())
    lk_usage.record(row, usage)
    assert row['total_usage'] == dict(input_tokens=20, output_tokens=4)
    assert row['usage'] == usage


def test_legacy_state_and_missing_usage(rollout):
    row = dict(thread_id=THREAD, usage=dict(input_tokens=10))
    lk_usage.record(row, dict(input_tokens=15))
    assert row['total_usage'] == dict(input_tokens=25)
    lk_usage.record(row, None)
    assert row['usage'] is None
    assert row['total_usage'] == dict(input_tokens=25)


def test_invalid_counters_cannot_confirm_a_match(rollout):
    row = dict(thread_id=THREAD, total_usage=dict(input_tokens=10, output_tokens=None))
    count(rollout, input_tokens=20, output_tokens=3)
    lk_usage.record(row, dict(input_tokens=20, output_tokens=True))
    assert row['total_usage'] == dict(input_tokens=30)
