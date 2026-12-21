"""Dashboard server tests: python3 -m pytest dashboard/test_server.py"""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import server


def rec(**kw):
    return json.dumps(kw, ensure_ascii=False) + '\n'


def A(name, group, act, **kw):
    return dict(name=name, group=group, lastActivity=act, **kw)


def ev(t, **kw):
    return rec(timestamp='t', type='event_msg', payload=dict(type=t, **kw))


def item(**kw):
    return ev('item_completed', item=kw)


def meta(sid, source='exec'):
    return rec(timestamp='t', type='session_meta', payload={'id': sid, 'cwd': '/w/' + sid[:8], 'source': source,
               'originator': 'codex_exec', 'cli_version': '0.163.0', 'timestamp': '2026-10-26T01:07:10.402Z'})


def iso(sec):
    return datetime.fromtimestamp(sec, timezone.utc).isoformat().replace('+00:00', 'Z')


U1, U2, U3, U4, U5 = ('01a00000-0000-7000-8000-00000000000%d' % i for i in range(1, 6))
NOW = 1792976830.0


def test_read_transcript():
    lines = [
        rec(type='user', timestamp='t1', origin={'kind': 'human'}, message={'content': '대시보드 만들어'}),
        rec(type='user', timestamp='t2', isMeta=True, origin={'kind': 'peer'}, message={'content':
            'Another Claude session sent a message:\n<cross-session-message from="uds:x" from-name="hub">[배정] 할 일</cross-session-message>'}),
        rec(type='user', timestamp='t3', isMeta=True, message={'content': 'skill body'}),
        rec(type='attachment', timestamp='t4', attachment={'type': 'queued_command', 'origin': {'kind': 'peer'},
            'prompt': '<cross-session-message from-name="web">보고</cross-session-message>'}),
        rec(type='assistant', timestamp='t5', message={'content': [
            {'type': 'thinking', 'thinking': ''},
            {'type': 'text', 'text': '알겠습니다'},
            {'type': 'tool_use', 'id': 'a', 'name': 'Bash', 'input': {'command': 'ls', 'description': 'List files'}},
            {'type': 'tool_use', 'id': 'b', 'name': 'SendMessage', 'input': {'to': 'hub', 'summary': '보고', 'message': '끝'}}]}),
        rec(type='user', timestamp='t6', message={'content': [{'type': 'tool_result', 'tool_use_id': 'a', 'is_error': True, 'content': 'boom'}]}),
        rec(type='api-request', body='secret'),
    ]
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='', suffix='.jsonl', delete=False) as f:
        f.write(''.join(lines) + '{"type": "user", "partial')   # last line still being written
    r = server.read_transcript(f.name, -1)
    kinds = [e['k'] for e in r['events']]
    assert kinds == ['user', 'peer', 'peer', 'reply', 'tool', 'send', 'result'], kinds
    assert r['events'][1]['from'] == 'hub' and r['events'][1]['text'] == '[배정] 할 일'
    assert r['events'][2]['from'] == 'web'
    assert r['events'][4]['sum'] == 'List files' and r['events'][6]['err'] is True
    assert r['offset'] == len(''.join(lines).encode()), 'partial line must not be consumed'
    assert server.read_transcript(f.name, r['offset'])['events'] == []
    os.unlink(f.name)


# roster: resident / task / other, and a broken or missing file falls back to other
def test_roster():
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='', suffix='.json', delete=False) as f:
        json.dump({'_note': 'x', 'resident': {'hub': {'lane': 'HUB'}, 'web': {'lane': 'WEB'}, 'bad': 'str'},
                   'task': {'task-ui': {'task': 'T-1', 'lane': '도구'}}}, f)
    ro = server.roster(f.name)
    assert ro['hub'] == {'group': 'resident', 'lane': 'HUB', 'task': '', 'order': 0}
    assert ro['web']['order'] == 1 and 'bad' not in ro
    assert ro['task-ui']['group'] == 'task' and ro['task-ui']['task'] == 'T-1'
    assert ro.get('stranger', {'group': 'other'})['group'] == 'other'
    for broken in ('{"resident": ', '[1, 2]', '{"resident": [1]}', '{"task": {"x": null}}'):
        with open(f.name, 'w', encoding='utf-8', newline='') as g:
            g.write(broken)
        assert server.roster(f.name) == {}, broken
    os.unlink(f.name)
    assert server.roster(f.name) == {}


# task roster from the live list and names: task- prefix makes a task, the T number comes from the name, the lane from
# the hub folder, an agents.json entry, or the cwd under lanes.json. nipa's agents.json (no lanes, lowercase hub lane,
# task names without T) must still sort
def test_names_from_rows(tmp_path):
    hub, web = tmp_path / 'hub', tmp_path / 'web'
    hub.mkdir()
    (hub / 'agents.json').write_text(json.dumps({
        'resident': {'hub': {'lane': 'hub', 'cwd': str(hub)}, 'WF1': {'lane': 'WF1', 'cwd': '/w', 'note': 'x'}},
        'task': {'task-lanekeeper-update': {'lane': 'lanekeeper', 'task': 'T-20261113-04'}}}), encoding='utf-8')
    rows = [dict(name='hub', cwd=str(hub / 'reports')), dict(name='WF1', cwd=str(tmp_path / 'wf1')),
            dict(name='task-T20261114-09-a', cwd=str(web / '.claude' / 'worktrees' / 'x')),
            dict(name='task-lanekeeper-update', cwd=str(web)), dict(name='task-x', cwd='/elsewhere'),
            dict(name='stranger', cwd=str(web)), dict(name=None, cwd=str(web)),
            dict(name='codex a', cwd=str(web), engine='codex')]
    n = server.names_of(rows, str(hub / 'agents.json'), str(hub))
    assert n['hub'] == {'group': 'resident', 'lane': 'HUB', 'task': ''}, '허브 폴더 세션은 HUB'
    assert n['WF1'] == {'group': 'resident', 'lane': 'WF1', 'task': ''}
    assert n['task-T20261114-09-a'] == {'group': 'task', 'lane': '', 'task': 'T-20261114-09'}, 'lanes.json 이 없으면 lane 없음'
    assert n['task-lanekeeper-update'] == {'group': 'task', 'lane': 'lanekeeper', 'task': 'T-20261113-04'}, '0.7 까지의 등록'
    assert n['task-x'] == {'group': 'task', 'lane': '', 'task': ''} and n['stranger']['group'] == 'other'
    assert 'codex a' not in n and None not in n
    (hub / 'lanes.json').write_text(json.dumps({'lanes': {'WEB': [str(web)]}}), encoding='utf-8')
    n = server.names_of(rows, str(hub / 'agents.json'), str(hub))
    assert n['task-T20261114-09-a']['lane'] == 'WEB' and n['stranger']['lane'] == 'WEB', 'worktree 는 저장소 레인'
    assert n['task-lanekeeper-update']['lane'] == 'lanekeeper', 'agents.json 에 적은 lane 이 앞선다'
    (hub / 'lanes.json').write_text('{broken', encoding='utf-8')
    (hub / 'agents.json').write_text('{broken', encoding='utf-8')
    n = server.names_of(rows, str(hub / 'agents.json'), str(hub))
    assert n['task-T20261114-09-a'] == {'group': 'task', 'lane': '', 'task': 'T-20261114-09'}, '파일이 깨져도 이름으로 나눈다'
    assert n['hub']['lane'] == 'HUB' and n['WF1']['group'] == 'other'
    # 허브 폴더에서 띄운 작업 세션도 lane 은 HUB 지만 허브 자리는 상주 세션이 먼저다
    two = {'task-T20261114-09-x': {'group': 'task', 'lane': 'HUB'}, 'hub': {'group': 'resident', 'lane': 'HUB'}}
    assert server.hub_name(two) == 'hub' and server.hub_name({'w': {'lane': 'WEB'}}) is None
    assert server.hub_name({'task-T20261114-09-x': {'group': 'task', 'lane': 'HUB'}}) == 'task-T20261114-09-x'
    # 0.8.0 P6: 허브 폴더의 다른 세션(other)보다 상주가 먼저, 그다음 other, 마지막 task
    three = {'stray': {'group': 'other', 'lane': 'HUB'}, 'task-T20261114-09-x': {'group': 'task', 'lane': 'HUB'},
             'hub': {'group': 'resident', 'lane': 'HUB'}}
    assert server.hub_name(three) == 'hub'
    assert server.hub_name({k: three[k] for k in ('task-T20261114-09-x', 'stray')}) == 'stray'
    # E1: 명부의 소문자 hub lane 은 허브가 떠 있지 않아도 HUB 다(nipa agents.json)
    (hub / 'agents.json').write_text(json.dumps({'resident': {'hub': {'lane': 'hub'}, 'WF1': {'lane': 'WF1'}}}),
                                     encoding='utf-8')
    n = server.names_of([], str(hub / 'agents.json'), str(hub))
    assert n['hub']['lane'] == 'HUB' and n['WF1']['lane'] == 'WF1' and server.hub_name(n) == 'hub'
    # 닫힌 세션: 목록에도 agents.json 에도 없으면 결정 탭과 흐름 탭이 이름에서 T 번호를 읽는다
    m = server.merge_decisions([{'id': 'D-1', 'title': 't', 'source': 'task-T20261101-03-old'}], [], {})
    assert m['now'][0]['who'] == {'group': 'task', 'closed': True, 'task': 'T-20261101-03'}


# layout: busy / wait / done, then task above resident above other, then latest activity first
def test_arrange():
    rows = [A('r-done', 'resident', 9, kind='background', state='done', status='idle'),
            A('o-busy', 'other', 9, kind='background', state='working', status='busy'),
            A('r-busy', 'resident', 9, kind='interactive', status='busy'),
            A('t-busy', 'task', 1, kind='background', state='working', status='busy'),
            A('r-idle-old', 'resident', 1, kind='interactive', status='idle'),
            A('r-blocked', 'resident', 5, kind='background', state='blocked', status='idle'),
            A('t-blocked', 'task', 2, kind='background', state='blocked', status='idle'),
            A('o-blocked', 'other', 9, kind='background', state='blocked', status='idle'),
            A('t-done', 'task', 3, kind='background', state='done', status='idle')]
    got = [(a['section'], a['name']) for a in server.arrange(rows)]
    assert got == [('busy', 't-busy'), ('busy', 'r-busy'), ('busy', 'o-busy'),
                   ('wait', 't-blocked'), ('wait', 'r-blocked'), ('wait', 'r-idle-old'), ('wait', 'o-blocked'),
                   ('done', 't-done'), ('done', 'r-done')], got


# decisions: file items by status plus live blocked needs, each section in display order
def test_decisions():
    names = {'web': {'group': 'resident', 'lane': 'WEB', 'task': '', 'order': 0},
             'task-x': {'group': 'task', 'lane': '도구', 'task': 'T-9', 'order': 0}}
    rows = [A('task-x', 'task', 5, state='blocked', needs='권한 승인?', sessionId='s1'),
            A('web', 'resident', 9, state='blocked', needs='어느 쪽?', sessionId='s2'),
            A('busy-one', 'other', 9, state='working', needs='옛 질문', sessionId='s3'),
            A('done-one', 'other', 9, state='done', needs='옛 질문', sessionId='s4'),
            A('quiet', 'other', 9, state='blocked', needs='', sessionId='s5')]
    items = [{'id': 'o1', 'status': 'open', 'title': 'a', 'source': 'web', 'raised': '2026-10-20 19:30', 'refs': 'one'},
             {'id': 'o2', 'status': 'open', 'title': 'b', 'source': 'flow-env', 'raised': '2026-10-20 21:00'},
             {'id': 'x', 'status': '???', 'title': 'c', 'raised': '2026-10-20 18:00'},
             {'id': 'w1', 'status': 'waiting', 'until': '사용자가 다시 말할 때', 'raised': '2026-10-20 19:00'},
             {'id': 'w2', 'status': 'waiting', 'until': '2026-10-22', 'raised': '2026-10-20 19:00'},
             {'id': 'w3', 'status': 'waiting', 'until': '2026-10-21', 'raised': '2026-10-20 18:00'},
             {'id': 'w4', 'status': 'waiting', 'until': '나중', 'raised': '2026-10-20 20:00'},
             {'id': 'd1', 'status': 'decided', 'decided_at': '2026-10-20 20:10'},
             {'id': 'd2', 'status': 'decided'},
             {'id': 'd3', 'status': 'decided', 'decided_at': '2026-10-20 21:30'}]
    m = server.merge_decisions(items, rows, names)
    assert [d.get('id') or d['source'] for d in m['now']] == ['web', 'task-x', 'o2', 'o1', 'x'], m['now']
    assert m['now'][1]['live'] and m['now'][1]['task'] == 'T-9' and m['now'][1]['sid'] == 's1'
    assert [d['id'] for d in m['waiting']] == ['w3', 'w2', 'w4', 'w1']
    assert [d['id'] for d in m['decided']] == ['d3', 'd1', 'd2']
    o1, o2 = m['now'][3], m['now'][2]
    assert o1['refs'] == ['one'] and o1['options'] == [] and o1['who']['group'] == 'resident'
    assert o2['who'] == {'group': 'task', 'closed': True}   # not listed, not running: closed one-off
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='', suffix='.json', delete=False) as f:
        f.write('{"items": {"a": 1}}')
    assert server.load_decisions(f.name) == ([], 'items 가 목록이 아님')
    with open(f.name, 'w', encoding='utf-8', newline='') as g:
        g.write('{"items": [1, "x", {"id": "ok"}]}')
    assert server.load_decisions(f.name) == ([{'id': 'ok'}], '')
    for broken in ('{"items": ', '[1]'):
        with open(f.name, 'w', encoding='utf-8', newline='') as g:
            g.write(broken)
        assert server.load_decisions(f.name)[0] == [] and server.load_decisions(f.name)[1], broken
    os.unlink(f.name)
    assert server.load_decisions(f.name) == ([], '파일 없음')
    m = server.merge_decisions([], rows, {})
    assert len(m['now']) == 2 and not m['waiting'] and not m['decided']   # live asks survive a missing file


# codex: rollout parser, then rows from a fake ~/.codex (liveness passed in, no /proc)
def test_codex():
    busy = [meta(U1), ev('task_started', turn_id='a'),
            rec(timestamp='t', type='response_item', payload={'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': '# AGENTS.md'}]}),
            item(type='UserMessage', content=[{'type': 'text', 'text': '조사해'}, {'type': 'local_image', 'path': '/x.png'}, {'type': 'mention', 'name': 'Ponytail'}]),
            item(type='Reasoning', id='r', summary_text=[]),
            item(type='AgentMessage', id='m', content=[{'type': 'Text', 'text': '보겠습니다'}], phase='commentary'),
            item(type='CommandExecution', id='c1', command=['/bin/bash', '-lc', 'ls docs\nwc -l'], status='failed', exit_code=2, aggregated_output='no such'),
            item(type='McpToolCall', id='c2', server='cbm', tool='search_graph', arguments={'pattern': 'x'}, status='completed',
                 result={'content': [{'type': 'text', 'text': '{"total":1}'}]}),
            item(type='FileChange', id='c3', changes={'/w/a.md': {'type': 'add', 'content': 'x'}}, status='completed', stdout='', stderr=''),
            item(type='Extension', id='c4', kind='web.search', query='codex'),
            item(type='ContextCompaction', id='cc'),
            ev('turn_aborted', reason='interrupted'),
            ev('task_started', turn_id='b')]
    tmp = tempfile.mkdtemp()
    day = os.path.join(tmp, 'sessions', '2026', '10', '26')
    os.makedirs(day)
    def roll(sid, lines, age=0, tail=''):
        path = os.path.join(day, f'rollout-2026-10-26T10-07-10-{sid}.jsonl')
        with open(path, 'w', encoding='utf-8', newline='') as g:
            g.write(''.join(lines) + tail)
        os.utime(path, (NOW - age, NOW - age))
        return path
    p1 = roll(U1, busy, tail='{"timestamp":"t","type":"event_msg","payl')   # last line still being written
    r = server.read_transcript(p1, -1, server.codex_events_of)
    assert [e['k'] for e in r['events']] == ['user', 'reply', 'tool', 'result', 'tool', 'result', 'tool', 'result',
                                             'tool', 'result', 'note', 'note'], r['events']
    e = r['events']
    assert e[0]['text'] == '조사해\n[이미지]\n@Ponytail'
    assert e[2]['name'] == 'shell' and e[2]['sum'] == 'ls docs' and e[3] == {'k': 'result', 't': 't', 'id': 'c1', 'err': True, 'text': 'no such'}
    assert e[4]['name'] == 'cbm.search_graph' and e[5]['text'] == '{"total":1}' and not e[5]['err']
    assert e[6]['sum'] == 'a.md' and e[8]['name'] == 'web.search' and e[8]['sum'] == 'codex'
    assert e[11]['text'] == '턴 중단: interrupted'
    assert r['offset'] == len(''.join(busy).encode()), 'partial line must not be consumed'
    roll(U2, [meta(U2, 'cli'), ev('task_started'), item(type='UserMessage', content=[{'type': 'text', 'text': '첫 지시'}]),
              ev('task_complete'), ev('task_started'), item(type='UserMessage', content=[{'type': 'text', 'text': '둘째 지시'}]),
              item(type='AgentMessage', content=[{'type': 'Text', 'text': '어느 쪽?'}], questions=[{'title': '어느 쪽?'}], delivery='async'),
              item(type='AgentMessage', content=[{'type': 'Text', 'text': '끝'}]), ev('task_complete')], age=60)
    roll(U3, [meta(U3), ev('task_started'), ev('task_complete')], age=3600)
    roll(U4, [meta(U4, {'subagent': {'thread_spawn': {'parent_thread_id': U1}}}), ev('task_started')])
    roll(U5, [meta(U5, 'cli'), ev('task_started')], age=25 * 3600)
    with open(os.path.join(tmp, 'session_index.jsonl'), 'w', encoding='utf-8', newline='') as g:
        g.write(rec(id=U2, thread_name='보고서 계획') + '{broken\n')
    rows = server.codex_rows(tmp, live={U1: 11, U2: 22, U4: 44, U5: 55}, now=NOW)
    got = {a['sessionId']: (a['name'], a['state'], a['status'], a['pid'], a['detail']) for a in rows}
    assert got == {U1: ('codex 00000001', 'working', 'busy', 11, '조사해\n[이미지]\n@Ponytail'),
                   U2: ('보고서 계획', 'idle', 'idle', 22, '둘째 지시'),   # async questions never mean blocked
                   U3: ('codex 00000003', 'done', 'idle', None, '')}, got   # U4 subagent, U5 older than 24h
    c1 = next(a for a in rows if a['sessionId'] == U1)
    assert c1['engine'] == 'codex' and c1['source'] == 'exec' and c1['startedAt'] == 1792976830402 and c1['path'] == p1
    assert 'id' not in c1   # no claude job id: job_state() and /api/logs must not touch codex rows
    with open(p1, 'a', encoding='utf-8', newline='') as g:   # turn ends: incremental read picks it up
        g.write('l"}\n' + ev('task_complete'))
    assert {a['sessionId']: a['state'] for a in server.codex_rows(tmp, live={U1: 11}, now=NOW)}[U1] == 'idle'
    mixed = server.arrange(rows + [A('c-busy', 'other', NOW * 1000, kind='interactive', status='busy'),
                                   A('t-done', 'task', 1, kind='background', state='done', status='idle')])
    assert [(a['section'], a['name']) for a in mixed] == [
        ('busy', 'codex 00000001'), ('busy', 'c-busy'), ('wait', '보고서 계획'), ('done', 't-done'), ('done', 'codex 00000003')], mixed
    shutil.rmtree(tmp)


# usage: claude usage.json and codex token_count rate_limits, each missing / broken / stale / ok
def test_usage():
    tmp = tempfile.mkdtemp()
    cj, MS = os.path.join(tmp, 'usage.json'), int(NOW * 1000)
    def cwrite(body, age=0):
        with open(cj, 'w', encoding='utf-8', newline='') as g:
            g.write(body if isinstance(body, str) else json.dumps(body))
        os.utime(cj, (NOW - age, NOW - age))
    U = lambda now=MS: server.usage(cj, os.path.join(tmp, 'codex'), now)
    assert U() == {'now': MS, 'claude': {'state': 'missing'}, 'codex': {'state': 'missing'}}
    cwrite({'at': MS - 60000, 'rate_limits': {'five_hour': {'used_percentage': 16, 'resets_at': NOW + 3600},
            'seven_day': {'used_percentage': 85.5, 'resets_at': NOW - 1}, 'opus': {'used_percentage': None}, 'x': 3}})
    c = U()['claude']
    assert c['state'] == 'ok' and c['at'] == MS - 60000, c
    assert c['windows'] == [{'key': 'five_hour', 'minutes': 300, 'used': 16.0, 'resets': MS + 3600000, 'reset': False},
                            {'key': 'seven_day', 'minutes': 10080, 'used': 85.5, 'resets': MS - 1000, 'reset': True}], c
    assert U(MS + 31 * 60000)['claude']['state'] == 'stale'   # stale is decided per request, not cached
    cwrite({'at': MS, 'rate_limits': {}}, age=-5)   # rewrite: the mtime cache must notice
    assert U()['claude'] == {'at': MS, 'windows': [], 'state': 'ok'}
    for broken in ('{"at": ', '[1]', '{"at": 1}', '{"at": 1, "rate_limits": [1]}', '{"at": "x", "rate_limits": {}}'):
        cwrite(broken, age=len(broken))
        c = U()['claude']
        assert c['state'] == 'broken' and c['error'], (broken, c)
    cday = os.path.join(tmp, 'codex', 'sessions', '2026', '10', '26')
    os.makedirs(cday)
    def tc(ts, used, plan='pro', rl=True):
        return rec(timestamp=ts, type='event_msg', payload={'type': 'token_count', 'info': {}, 'rate_limits': None if not rl else {
            'limit_id': 'codex', 'primary': {'used_percent': used, 'window_minutes': 10080, 'resets_at': NOW + 60},
            'secondary': None, 'plan_type': plan}})
    def croll(name, lines, age):
        path = os.path.join(cday, f'rollout-{name}.jsonl')
        with open(path, 'w', encoding='utf-8', newline='') as g:
            g.write(''.join(lines))
        os.utime(path, (NOW - age, NOW - age))
    croll('a', [meta(U1), ev('task_started')], age=0)   # newest file, no token_count yet
    assert U()['codex'] == {'state': 'missing'}
    # b written later (mtime) but its last token_count is older than c's
    croll('b', [meta(U2), tc('2026-10-26T01:00:00Z', 10), tc('2026-10-26T01:05:00Z', 20, rl=False)], age=10)
    croll('c', [meta(U3), tc('2026-10-26T01:06:00Z', 30, 'plus') + '{"timestamp":"t","type":"event_msg","pay'], age=20)
    croll('d', [meta(U4), '{broken\n', tc('2026-10-26T01:07:00Z', 99)], age=90000)   # newer record, but mtime says the file is older: never read
    x = U()['codex']
    assert x == {'at': server.iso_ms('2026-10-26T01:06:00Z'), 'plan': 'plus', 'state': 'ok', 'windows': [
        {'key': 'primary', 'minutes': 10080, 'used': 30.0, 'resets': MS + 60000, 'reset': False}]}, x
    assert U(x['at'] + 31 * 60000)['codex']['state'] == 'stale'
    shutil.rmtree(tmp)


# sub-agents: <project>/<sid>/subagents/agent-*.meta.json + .jsonl, found under any project folder
def test_subagents():
    sp = tempfile.mkdtemp()
    sd = os.path.join(sp, '-some-cwd', 'sid1', 'subagents')
    os.makedirs(sd)
    def sub(name, meta, age):
        base = os.path.join(sd, 'agent-' + name)
        with open(base + '.meta.json', 'w', encoding='utf-8', newline='') as f:
            json.dump(meta, f)
        if age is not None:
            with open(base + '.jsonl', 'w', encoding='utf-8', newline='') as f:
                f.write('{}\n')
            os.utime(base + '.jsonl', (time.time() - age,) * 2)
    sub('aaa', {'agentType': 'Explore', 'description': '조사', 'finished': True}, age=100)
    sub('bbb', {'agentType': 'general-purpose', 'description': '진행'}, age=10)
    sub('ccc', {'agentType': 'Plan', 'description': '멈춤'}, age=9000)
    sub('ddd', {'agentType': 'Plan', 'description': '기록 없음'}, age=None)
    open(os.path.join(sd, 'agent-bad.meta.json'), 'w', encoding='utf-8', newline='').write('{broken')
    old, server.PROJECTS = server.PROJECTS, sp
    try:
        subs = server.subagents_of('sid1')
        by = {s['id']: s for s in subs}
        assert set(by) == {'aaa', 'bbb', 'ccc', 'ddd'}, by
        assert by['aaa']['state'] == 'done' and by['bbb']['state'] == 'busy' and by['ccc']['state'] == 'idle', by
        assert by['bbb']['type'] == 'general-purpose' and by['bbb']['desc'] == '진행'
        assert [s['at'] for s in subs] == sorted((s['at'] for s in subs), reverse=True)
        assert server.subagents_of('nope') == [] and server.subagents_of('') == []
    finally:
        server.PROJECTS = old
        shutil.rmtree(sp)


# messages: SendMessage calls and peer receipts across transcripts, one record per message
def test_messages():
    for text, kind in (('[배정] T-1', 'assign'), ('[배정 보완] T-1', 'assign'), (' [보고] 끝', 'report'), ('[알림] dev', 'notice'),
                       ('[예고 배정] T-2', 'other'), ('[보고서] x', 'other'), ('[허브] x', 'other'), ('T-1 보고', 'other'), ('', 'other')):
        assert server.kind_of(text) == kind, (text, kind)
    def send(ts, sid, to, msg, summary=''):
        return rec(type='assistant', timestamp=iso(ts), message={'id': 'm' + sid, 'content': [
            {'type': 'tool_use', 'id': sid, 'name': 'SendMessage', 'input': {'to': to, 'summary': summary, 'message': msg}}]})
    def result(sid, ok=True, msg_id=None, as_text=False):
        r = {'success': ok, 'message': '→ x'}
        if msg_id:
            r['msg_id'] = msg_id
        return rec(type='user', toolUseResult=None if as_text else r, message={'content': [
            {'type': 'tool_result', 'tool_use_id': sid, 'content': [{'type': 'text', 'text': json.dumps(r)}]}]})
    def peer(ts, frm, msg, msg_id=None, addr='uds:/run/user/1/cc-socks/9.sock', queued=False):
        o = {'kind': 'peer', 'from': addr, 'name': frm, 'msg_id': msg_id, 'body': msg} if msg_id else {'kind': 'peer'}
        text = f'<cross-session-message from="{addr}" from-name="{frm}" from-mode="prompting">\n{msg}\n</cross-session-message>'
        if queued:
            return rec(type='attachment', timestamp=iso(ts), attachment={'type': 'queued_command', 'prompt': text, 'origin': o})
        return rec(type='user', timestamp=iso(ts), origin=o, isMeta=True, message={'content': 'Another Claude session sent a message:\n' + text})
    T0 = NOW - 3600
    mp = tempfile.mkdtemp()
    def tr(folder, sid, lines, age=0, tail=''):
        os.makedirs(os.path.join(mp, folder), exist_ok=True)
        path = os.path.join(mp, folder, sid + '.jsonl')
        with open(path, 'w', encoding='utf-8', newline='') as g:
            g.write(''.join(lines) + tail)
        os.utime(path, (NOW - age, NOW - age))
        return path
    hub = tr('-hub', 'hubsid', [
        rec(type='agent-name', agentName='hub'),
        send(T0, 's1', 'web', '[배정] T-1 할 일\n자세히', '할 일 배정'), result('s1', msg_id='m1'),
        send(T0 + 60, 's2', 'uds:/run/user/1/cc-socks/222.sock', '[알림] dev 재기동'), result('s2', msg_id='m2', as_text=True),
        send(T0 + 70, 's3', 'gone', '못 감'), result('s3', ok=False),                       # failed: not delivered
        send(T0 + 80, 's4', 'web', '아직 결과 없음'),                                          # no result yet
        send(T0 + 90, 's5', 'release [a1b2c3]', '옛 형식 메시지'), result('s5', msg_id='m5'),   # the receipt has no msg_id
        send(T0 + 95, 's10', 'worker', '서브에이전트에게'), result('s10'),                     # success without msg_id: a sub-agent
        peer(T0 + 200, 'web', '[보고] T-1 끝', 'm3'),
        peer(T0 + 300, 'task-old', '[보고] 닫힌 세션 보고', 'm4', queued=True),
        peer(T0 + 310, 'task-old', '[보고] 닫힌 세션 보고', 'm4'),                             # queued, then delivered: one message
        rec(type='queue-operation', operation='enqueue', timestamp=iso(T0 + 300), content='<cross-session-message from-name="x">echo</cross-session-message>'),
        rec(type='user', timestamp=iso(T0 + 400), message={'content': '[Cross-session idle notice] "web" ... is idle now'}),
        rec(type='user', timestamp=iso(T0 + 410), origin={'kind': 'peer', 'from': 'a5730', 'name': 'Explore', 'handback': True},
            message={'content': '<cross-session-message from="a5730" from-name="Explore">조사 결과</cross-session-message>'}),
        send(NOW - 30 * 3600, 's6', 'web', '[배정] 어제 일'), result('s6', msg_id='m6'),         # outside 24 h
    ], tail='{"type":"assistant","message"')
    tr('-web', 'websid', [
        rec(type='agent-name', agentName='web-old'),
        peer(T0 + 5, 'hub', '[배정] T-1 할 일\n자세히', 'm1'),
        peer(T0 + 65, 'hub', '[알림] dev 재기동', 'm2'),
        send(T0 + 190, 's7', 'hub', '[보고] T-1 끝'), result('s7', msg_id='m3'),
        rec(type='agent-name', agentName='web'),                                               # renamed: the node takes the latest name
    ])
    tr('-rel', 'relsid', [rec(type='agent-name', agentName='release'), peer(T0 + 95, 'hub', '옛 형식 메시지', queued=True)])
    tr('-old', 'oldsid', [rec(type='agent-name', agentName='old'), send(NOW - 50 * 3600, 's8', 'hub', '[보고] 옛날'), result('s8', msg_id='m8')],
       age=40 * 3600)
    os.makedirs(os.path.join(mp, '-hub', 'hubsid', 'subagents'))
    with open(os.path.join(mp, '-hub', 'hubsid', 'subagents', 'agent-x.jsonl'), 'w', encoding='utf-8', newline='') as g:
        g.write(send(T0, 's9', 'main', '서브에이전트 메시지') + result('s9', msg_id='m9'))
    names = {'hub': {'group': 'resident', 'lane': 'HUB', 'task': '', 'order': 0}, 'web': {'group': 'resident', 'lane': 'WEB', 'task': '', 'order': 1}}
    live = [dict(name='web', sessionId='websid', pid=222, state='working', status='busy', kind='background')]
    M = lambda hours=24: server.messages(hours, now=NOW, root=mp, rows=live, names=names)
    r = M()
    got = [(m['id'], m['from'], m['to'], m['kind'], m['src']) for m in r['messages']]
    assert got == [('m4', 'task-old', 'hub', 'report', 'recv'),          # sender transcript missing: the receipt stands in
                   ('m3', 'web', 'hub', 'report', 'send'),
                   ('m5', 'hub', 'release', 'other', 'send'),            # joined on body head and time
                   ('m2', 'hub', 'web', 'notice', 'send'),               # uds address named by the receiver's transcript
                   ('m1', 'hub', 'web', 'assign', 'send')], got
    assert r['total'] == 5 and r['hub'] == 'hub' and r == M()   # same answer twice: the page skips re-drawing
    m1 = r['messages'][-1]
    assert m1['sum'] == '할 일 배정' and m1['text'] == '[배정] T-1 할 일\n자세히' and m1['t'] == T0 * 1000
    assert r['messages'][1]['sum'] == '[보고] T-1 끝'   # no summary: first line
    assert {(e['from'], e['to']): e['count'] for e in r['edges']} == {('hub', 'web'): 2, ('web', 'hub'): 1, ('hub', 'release'): 1, ('task-old', 'hub'): 1}
    nodes = {n['name']: n for n in r['nodes']}
    assert nodes['hub']['sent'] == 3 and nodes['hub']['got'] == 2 and nodes['hub']['group'] == 'resident' and not nodes['hub']['listed']
    assert nodes['web']['listed'] and nodes['web']['state'] == 'working' and nodes['web']['sessionId'] == 'websid'
    assert nodes['task-old']['group'] == 'task' and nodes['release']['group'] == 'task'   # neither listed nor in agents.json
    assert [m['id'] for m in M(0)['messages']][-3:] == ['m1', 'm6', 'm8'] and M(0)['total'] == 7   # all: the 30 h and 50 h ones too
    assert M(0.5)['total'] == 0 and M(1.5)['total'] == 5
    assert server.merge_messages([], [dict(t=1, to='web', **{'from': 'hub'}, addr='', msg_id=None, text='x')])[0]['src'] == 'recv'
    # the uds address of a receipt names the send's target when no receipt of that message exists, then a live pid
    sends = [dict(t=1, to='uds:/x/7.sock', sum='', text='a', ok=True, msg_id='q1', **{'from': 'hub'}),
             dict(t=2, to='uds:/x/8.sock', sum='', text='b', ok=True, msg_id='q2', **{'from': 'hub'}),
             dict(t=3, to='uds:/x/6.sock', sum='', text='c', ok=True, msg_id='q3', **{'from': 'hub'})]
    recvs = [dict(t=0, to='hub', addr='uds:/x/7.sock', msg_id='q0', text='hi', **{'from': 'api'})]
    assert [m['to'] for m in server.merge_messages(sends, recvs, {8: 'release'})][:3] == ['uds:/x/6.sock', 'release', 'api']
    with open(hub, 'a', encoding='utf-8', newline='') as g:   # the partial line completes and a new report arrives: read incrementally
        g.write(',"x":1}\n' + peer(NOW - 10, 'web', '[보고] 새 보고', 'm10'))
    assert server.messages(24, now=NOW, root=mp, rows=live, names=names)['messages'][0]['id'] == 'm10'
    shutil.rmtree(mp)


# who started whom: `claude --bg` calls in the starter's transcript, then a tree over the listed rows
def test_parents():
    def bash(ts, uid, cmd, out):
        return (rec(type='assistant', timestamp=iso(ts), message={'id': 'm' + uid, 'content': [
                    {'type': 'tool_use', 'id': uid, 'name': 'Bash', 'input': {'command': cmd}}]}) +
                rec(type='user', timestamp=iso(ts + 1), message={'content': [
                    {'type': 'tool_result', 'tool_use_id': uid, 'content': [{'type': 'text', 'text': out}]}]}))
    bg = lambda job, name: f'backgrounded · {job} · {name} (idle — send a prompt to start)\n  claude attach {job}    open in this terminal'
    mp = tempfile.mkdtemp()
    def tr(sid, name, *lines, age=0):
        os.makedirs(os.path.join(mp, '-w'), exist_ok=True)
        path = os.path.join(mp, '-w', sid + '.jsonl')
        with open(path, 'w', encoding='utf-8', newline='') as g:
            g.write(rec(type='agent-name', agentName=name) + ''.join(lines))
        os.utime(path, (NOW - age, NOW - age))
    T = NOW - 600
    tr('hubsid', 'hub',
       bash(T, 'b1', 'cd ~/w && claude --bg --name task-a-supervisor --settings ~/hub/supervisor.settings.json', bg('aaaa0001', 'task-a-supervisor')),
       bash(T + 5, 'b2', 'claude --bg --name gone-supervisor 2>&1 | grep -o "attach [0-9a-f]*"', 'attach dead0001'),   # only the hint kept
       bash(T + 9, 'b3', 'grep -h backgrounded ~/.claude/projects/*/*.jsonl', bg('cccc0004', 'x')),   # output of another command: not a start
       bash(T + 9, 'b4', 'claude agents --json', 'attach cccc0004'))
    tr('aaaa0001-0000', 'task-a-supervisor',
       bash(T + 20, 'b5', 'for n in w1 w2; do timeout 60 claude --bg --name $n 2>&1 | head -1; done', bg('bbbb0001', 'w1') + '\n' + bg('bbbb0002', 'w2')))
    tr('bbbb0001-0000', 'w1', bash(T + 30, 'b6', 'claude --bg --name w1-sub', bg('eeee0001', 'w1-sub')))   # depth 3
    tr('dead0001-0000', 'gone-supervisor', bash(T + 40, 'b7', 'claude --bg --name orphan', bg('ffff0001', 'orphan')))
    tr('c0de0001-0000', 'p', bash(T + 50, 'b8', 'claude --bg --name q', bg('c0de0002', 'q')))
    tr('c0de0002-0000', 'q', bash(T + 51, 'b9', 'claude --resume x --bg --name p', 'stopped c0de0001\nnote: started a copy as c0de0001'))
    tr('0d0b0001-0000', 'hub', bash(T - 3600, 'b11', 'claude --bg --name early', bg('ea001001', 'early')),   # an earlier hub session
       bash(T - 3500, 'b12', 'lk spawn --name task-T20261114-09-lk --cwd ~/w --verify "pytest"', bg('1c000001', 'task-T20261114-09-lk')))
    tr('oldsid', 'old', bash(T - 90 * 86400, 'b10', 'claude --bg --name w9', bg('9999aaaa', 'w9')), age=90 * 86400)   # outside the window
    found = server.launches(NOW * 1000 - 86400000, root=mp)
    assert found['aaaa0001'] == ('hubsid', 'hub') and found['dead0001'] == ('hubsid', 'hub') and 'cccc0004' not in found
    assert found['bbbb0001'][0] == found['bbbb0002'][0] == 'aaaa0001-0000' and '9999aaaa' not in found
    assert found['c0de0001'] == ('c0de0002-0000', 'q')   # `started a copy as`
    assert found['1c000001'] == ('0d0b0001-0000', 'hub'), 'lk spawn 이 띄운 세션도 잇는다'

    row = lambda name, job: dict(name=name, id=job, sessionId=(job + '-0000') if job else name + 'sid')
    rows = [row('hub', None), row('task-a-supervisor', 'aaaa0001'), row('w1', 'bbbb0001'), row('w2', 'bbbb0002'),
            row('w1-sub', 'eeee0001'), row('orphan', 'ffff0001'), row('alone', '12345678'), row('early', 'ea001001'), row('p', 'c0de0001'), row('q', 'c0de0002'),
            dict(name='codex x', id='bbbb0001', sessionId='codexsid', engine='codex')]
    rows[0]['sessionId'] = 'hubsid'
    by = {a['name']: a for a in server.link_parents(rows, found)}
    assert by['task-a-supervisor']['parent'] == 'hubsid' and by['task-a-supervisor']['launcher'] == 'hub'
    assert by['w1']['parent'] == by['w2']['parent'] == 'aaaa0001-0000'
    assert by['w1-sub']['parent'] == 'bbbb0001-0000' and by['w1-sub']['launcherGone'] is False   # depth 3
    # the one that started it is closed: up past it to the hub, and its name is kept for the card
    assert by['orphan']['parent'] == 'hubsid' and by['orphan']['launcher'] == 'gone-supervisor' and by['orphan']['launcherGone'] is True
    assert 'parent' not in by['alone'] and 'launcher' not in by['alone'] and 'parent' not in by['hub']   # no record: under the hub as before
    # started by an earlier hub session that a person opened: under the hub, and no closed-starter note
    assert 'parent' not in by['early'] and by['early']['launcher'] == 'hub' and by['early']['launcherGone'] is False
    assert ('parent' in by['p']) != ('parent' in by['q']), '순환은 한쪽을 끊는다'
    assert 'parent' not in by['codex x']
    shutil.rmtree(mp)


# dev occupancy: the hub's dev-occupancy.json, missing / broken / stale / ok
def test_dev_occupancy():
    dp = tempfile.mkdtemp()
    df, MS = os.path.join(dp, 'dev-occupancy.json'), int(NOW * 1000)
    def dwrite(body, age=0):
        with open(df, 'w', encoding='utf-8', newline='') as g:
            g.write(body if isinstance(body, str) else json.dumps(body))
        os.utime(df, (NOW - age, NOW - age))
    D = lambda now=MS: server.dev_occupancy(df, now)
    assert D() == {'state': 'missing', 'error': '파일 없음'}
    up = iso(NOW - 600)
    dwrite({'updated_at': up, 'items': [
        {'who': 'task-web-supervisor', 'kind': 'run', 'what': 'web dev 비교 실행', 'since': '2026-10-26T15:10:00+09:00', 'until': '', 'note': '허브 추정'},
        'junk', {'who': 'release', 'kind': 'restart', 'what': 'dev Langflow 재기동', 'since': iso(NOW + 900), 'until': None}]})
    d = D()
    assert d['state'] == 'ok' and d['updatedAt'] == MS - 600000, d
    assert [i['who'] for i in d['items']] == ['release', 'task-web-supervisor']   # restart first, junk dropped
    assert d['items'][0]['sinceAt'] == MS + 900000 and d['items'][0]['until'] == '' and d['items'][0]['untilAt'] is None
    assert d['items'][1]['sinceAt'] == server.iso_ms('2026-10-26T06:10:00Z') and d['items'][1]['note'] == '허브 추정'
    assert D(MS + 2 * 3600 * 1000)['state'] == 'stale'   # updated_at older than 2 h: faded, decided per request
    dwrite({'items': []}, age=-5)   # rewrite (the mtime cache must notice); no updated_at counts as stale
    assert D() == {'state': 'stale', 'updatedAt': None, 'items': []}
    for broken in ('{"items": ', '[1]', '{"updated_at": "x"}', '{"items": {"a": 1}}', '{"items": "x"}'):
        dwrite(broken, age=len(broken) + 10)
        d = D()
        assert d['state'] == 'broken' and d['error'], (broken, d)
    shutil.rmtree(dp)


# tokens: 처리 토큰 = input + cache write + output, once per API message id, sub-agent transcripts included
def test_tokens():
    tp = tempfile.mkdtemp()
    def asst(mid, i, o, cr, cw, **kw):
        return rec(type='assistant', message=dict(id=mid, usage={'input_tokens': i, 'output_tokens': o, 'cache_read_input_tokens': cr,
                   'cache_creation_input_tokens': cw, 'service_tier': 'standard'}, content=[]), **kw)
    tf = os.path.join(tp, 's.jsonl')
    with open(tf, 'w', encoding='utf-8', newline='') as g:   # one API message logged once per content block: count it once, the last copy wins
        g.write(asst('a', 3, 1, 100, 10) + asst('a', 3, 50, 100, 10) + asst('b', 2, 20, 300, 0) + rec(type='user', message={'content': 'x'})
                + rec(type='assistant', message={'id': 'c', 'content': []}) + '{"type":"assistant","message":{"usage"')
    k = {'input': 5, 'output': 70, 'cacheRead': 400, 'cacheWrite': 10, 'engine': 'claude'}
    assert server.claude_tokens(tf) == dict(k, total=85, subagents=0, workflows=0)   # cache reads stay out of the total
    assert server.claude_tokens(None) is None
    os.makedirs(os.path.join(tp, 's', 'subagents'))
    with open(os.path.join(tp, 's', 'subagents', 'agent-x.jsonl'), 'w', encoding='utf-8', newline='') as g:
        g.write(asst('e', 10, 5, 1000, 7) + asst('e', 10, 6, 1000, 7))
    with open(os.path.join(tp, 's', 'subagents', 'agent-x.meta.json'), 'w', encoding='utf-8', newline='') as g:
        g.write('{}')   # not a transcript
    assert server.claude_tokens(tf) == {'input': 15, 'output': 76, 'cacheRead': 1400, 'cacheWrite': 17, 'engine': 'claude',
                                          'total': 108, 'subagents': 1, 'workflows': 0}
    with open(tf, 'a', encoding='utf-8', newline='') as g:   # incremental: the partial line completes as a new message
        g.write(',"x":1}}\n' + asst('d', 1, 1, 1, 1))
    assert server.claude_tokens(tf)['total'] == 111
    os.makedirs(os.path.join(tp, 'jobs', 'j1'))
    with open(os.path.join(tp, 'jobs', 'j1', 'state.json'), 'w', encoding='utf-8', newline='') as g:
        json.dump({'detail': 'd', 'tokens': 793023}, g)
    old, server.JOBS = server.JOBS, os.path.join(tp, 'jobs')
    try:
        assert server.job_state('j1') == {'detail': 'd', 'needs': ''}   # state.json tokens is not used
    finally:
        server.JOBS = old
    cu = {'input_tokens': 6836614, 'cached_input_tokens': 6730112, 'output_tokens': 27138, 'reasoning_output_tokens': 11467, 'total_tokens': 6863752}
    cday = os.path.join(tp, 'codex', 'sessions', '2026', '10', '26')
    os.makedirs(cday)
    with open(os.path.join(cday, f'rollout-x-{U1}.jsonl'), 'w', encoding='utf-8', newline='') as g:
        g.write(meta(U1) + ev('token_count', info={'total_token_usage': dict(cu, total_tokens=1)}, rate_limits=None)
                + ev('token_count', info={'total_token_usage': cu}, rate_limits=None) + ev('token_count', info=None, rate_limits=None))
    os.utime(os.path.join(cday, f'rollout-x-{U1}.jsonl'), (NOW, NOW))
    t = server.codex_rows(os.path.join(tp, 'codex'), live={}, now=NOW)[0]['tokens']
    assert t == {'total': 133640, 'input': 106502, 'cacheRead': 6730112, 'output': 27138, 'reasoning': 11467, 'engine': 'codex'}, t
    assert t['total'] == cu['input_tokens'] - cu['cached_input_tokens'] + cu['output_tokens']   # reasoning is inside output
    shutil.rmtree(tp)
    assert server.parse_hours(None) == (24, '') and server.parse_hours('0') == (0, '') and server.parse_hours('1.5') == (1.5, '')
    for bad in ('x', '', 'nan', 'inf', '-3'):
        h, why = server.parse_hours(bad)
        assert h is None and why.startswith('hours'), (bad, why)


def token_asst(mid, i, o, cr, cw, ts='2026-11-14T01:00:00Z'):
    return rec(type='assistant', timestamp=ts, message={'id': mid, 'content': [], 'usage': dict(zip(server.USAGE_KEYS, (i, o, cr, cw)))})


def token_file(root, relative, text):
    p = root / relative
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')
    return str(p)


def test_claude_tokens_workflows(tmp_path, monkeypatch):
    monkeypatch.setattr(server, 'PROJECTS', str(tmp_path))
    main = token_file(tmp_path, '-lane/sid.jsonl', token_asst('body', 1, 2, 100, 3))
    token_file(tmp_path, '-lane/sid/subagents/agent-x.jsonl', token_asst('sub', 4, 5, 200, 6))
    wf = '-lane/sid/subagents/workflows/build/agent-y.jsonl'
    token_file(tmp_path, wf, token_asst('workflow', 7, 8, 300, 9) + token_asst('workflow', 7, 10, 300, 9)
               + token_asst('body', 1, 2, 100, 3))
    token_file(tmp_path, '-lane/sid/subagents/workflows/test/agent-z.jsonl', token_asst('test', 10, 11, 400, 12))
    token_file(tmp_path, '-lane/sid/subagents/workflows/test/agent-z.meta.json', '{}')
    token_file(tmp_path, '-lane/sid/other.jsonl', token_asst('ignored', 999, 999, 999, 999))
    # Hand sum by id: body=106, sub=215, workflow=326 (last content block), test=433; sum=1080.
    t = server.claude_tokens(main)
    assert t == {'input': 22, 'output': 28, 'cacheRead': 1000, 'cacheWrite': 30, 'total': 80,
                 'subagents': 1, 'workflows': 2, 'engine': 'claude'}
    assert t['total'] + t['cacheRead'] == 1080
    # New workflow bytes must invalidate the totals without rereading old messages or consuming partial lines.
    with open(tmp_path / wf, 'a', encoding='utf-8') as f:
        f.write(token_asst('next', 1, 2, 10, 3).rstrip('\n'))
    assert server.claude_tokens(main) == t
    with open(tmp_path / wf, 'a', encoding='utf-8') as f:
        f.write('\n')
    assert server.claude_tokens(main)['total'] == 86
    assert server.claude_tokens(main)['cacheRead'] == 1010
    # A standalone path still includes its workflows without searching unrelated project folders.
    monkeypatch.setattr(server, 'PROJECTS', str(tmp_path / 'elsewhere'))
    assert server.claude_tokens(main)['total'] == 86
    assert server.claude_tokens(main)['workflows'] == 2


def test_claude_tokens_copies_hand_sum(tmp_path, monkeypatch):
    monkeypatch.setattr(server, 'PROJECTS', str(tmp_path))
    start = lambda hour: rec(type='user', timestamp=f'2026-11-14T{hour:02d}:00:00Z', message={'content': 'start'})
    shared = token_asst('inherited', 3, 5, 100, 7)
    original = token_file(tmp_path, '-z-SUP/z-original.jsonl', start(0) + shared + token_asst('original', 2, 4, 200, 6))
    renamed = token_file(tmp_path, '-a-HUB/z-original.jsonl', start(0) + shared)
    token_file(tmp_path, '-b-hub/z-original.jsonl', start(0) + shared + token_asst('copy-only', 1, 2, 300, 3))
    sub = token_asst('sub', 4, 5, 400, 6)
    token_file(tmp_path, '-z-SUP/z-original/subagents/agent-x.jsonl', sub)
    token_file(tmp_path, '-a-HUB/z-original/subagents/agent-x.jsonl', sub)
    wf = token_asst('workflow', 7, 8, 500, 9)
    token_file(tmp_path, '-z-SUP/z-original/subagents/workflows/build/agent-y.jsonl', wf)
    token_file(tmp_path, '-b-hub/z-original/subagents/workflows/build/agent-y.jsonl', wf)
    resume = token_file(tmp_path, '-0-resume/a-resume.jsonl', start(2) + shared + token_asst('resume', 10, 20, 600, 30))
    token_file(tmp_path, '-0-resume/a-resume/subagents/workflows/build/agent-y.jsonl', wf)
    # REPORT.md's hand-sum method: union ids over sid copies, then move shared ids to the earlier sid.
    # sid         | input | output | cache_read | cache_write | four-kind sum
    # z-original  |    17 |     24 |       1500 |          31 |          1572
    # a-resume    |    10 |     20 |        600 |          30 |           660
    # Ask for the resume first: neither folder order, sid order, mtime nor call order owns an id.
    assert server.claude_tokens(resume) == {'input': 10, 'output': 20, 'cacheRead': 600, 'cacheWrite': 30,
                                          'total': 60, 'subagents': 0, 'workflows': 1, 'engine': 'claude'}
    expected = {'input': 17, 'output': 24, 'cacheRead': 1500, 'cacheWrite': 31, 'total': 72,
                'subagents': 2, 'workflows': 2, 'engine': 'claude'}
    assert server.claude_tokens(original) == server.claude_tokens(renamed) == expected
    assert sum(server.claude_tokens(p)['total'] + server.claude_tokens(p)['cacheRead'] for p in (original, resume)) == 2232
    # Returned results cannot mutate the shared cache.
    server.claude_tokens(original)['input'] = 999
    assert server.claude_tokens(original) == expected


def test_claude_tokens_new_original_and_removed_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(server, 'PROJECTS', str(tmp_path))
    shared = token_asst('shared', 1, 2, 100, 3)
    resume = token_file(tmp_path, '-resume/resume.jsonl', rec(type='system', timestamp='2026-11-14T02:00:00Z') + shared)
    assert server.claude_tokens(resume)['total'] == 6
    original = token_file(tmp_path, '-original/original.jsonl', rec(type='system', timestamp='2026-11-14T00:00:00Z') + shared)
    assert server.claude_tokens(resume)['total'] == 0
    assert server.claude_tokens(original)['cacheRead'] == 100
    os.unlink(original)
    assert server.claude_tokens(resume)['total'] == 6
    # Truncated transcripts drop old ids from both the incremental scanner and the totals cache.
    token_file(tmp_path, '-resume/resume.jsonl', token_asst('new', 2, 3, 4, 5))
    assert server.claude_tokens(resume)['total'] == 10
    assert server.claude_tokens(resume)['cacheRead'] == 4


def test_claude_tokens_start_fallback_and_ties(tmp_path, monkeypatch):
    monkeypatch.setattr(server, 'PROJECTS', str(tmp_path))
    # No body: a subagent's earliest assistant timestamp supplies the owning sid's start.
    shared = token_asst('shared', 1, 2, 100, 3)
    token_file(tmp_path, '-orphan/a-orphan/subagents/workflows/build/agent-x.jsonl', shared)
    body = token_file(tmp_path, '-lane/b-body.jsonl', shared)
    assert server.claude_tokens(body)['total'] == 0   # equal timestamps: a-orphan sorts first
    assert server.claude_tokens(str(tmp_path / '-orphan/a-orphan.jsonl'))['total'] == 6
    # Unknown starts sort after known ones, and sid breaks ties between unknown starts.
    unknown = token_asst('unknown', 2, 3, 200, 4, ts='invalid')
    a = token_file(tmp_path, '-lane/a-unknown.jsonl', unknown + token_asst('shared', 1, 2, 100, 3, ts='invalid'))
    z = token_file(tmp_path, '-lane/z-unknown.jsonl', unknown)
    assert server.claude_tokens(z)['total'] == 0
    assert server.claude_tokens(a)['total'] == 9


def test_claude_tokens_largest_copy_start(tmp_path, monkeypatch):
    monkeypatch.setattr(server, 'PROJECTS', str(tmp_path))
    shared = token_asst('shared', 1, 2, 100, 3)
    token_file(tmp_path, '-short/a-sid.jsonl', rec(type='system', timestamp='2026-11-14T00:00:00Z') + shared)
    largest = token_file(tmp_path, '-large/a-sid.jsonl', rec(type='system', timestamp='2026-11-14T02:00:00Z')
                         + shared + token_asst('own', 4, 5, 200, 6))
    other = token_file(tmp_path, '-other/b-sid.jsonl', rec(type='system', timestamp='2026-11-14T01:00:00Z') + shared)
    # Same primary-body rule as the baseline: the longest copy supplies the start, not the first folder.
    assert server.claude_tokens(largest)['total'] == 15
    assert server.claude_tokens(other)['total'] == 6


def test_token_refresh_does_not_block_or_duplicate_scan(tmp_path, monkeypatch):
    monkeypatch.setattr(server, 'PROJECTS', str(tmp_path))
    entered, release = threading.Event(), threading.Event()
    calls, threads = [], []
    original_thread = threading.Thread
    totals = {'sid': {'total': 6}}

    def scan(path):
        calls.append(path)
        entered.set()
        assert release.wait(5)
        return totals

    def thread(**kw):
        t = original_thread(**kw)
        threads.append(t)
        return t

    monkeypatch.setattr(server, 'claude_token_totals', scan)
    monkeypatch.setattr(server.threading, 'Thread', thread)
    path = str(tmp_path / '-lane/sid.jsonl')
    try:
        assert server.refresh_token_totals(path) is None
        assert entered.wait(5)
        assert server.refresh_token_totals(path) is None
        assert calls == [path] and len(threads) == 1
    finally:
        release.set()
        for t in threads:
            t.join(5)
    # A refresh keeps the last completed snapshot available while new bytes are being read.
    release.clear()
    try:
        assert server.refresh_token_totals(path) == totals
        assert len(threads) == 2
    finally:
        release.set()
        threads[-1].join(5)


# todos: <tasks>/<sid>/<id>.json grouped by session, old <todos>/<sid>-agent-<id>.json lists read too
def test_todos():
    d = tempfile.mkdtemp()
    tasks, old = os.path.join(d, 'tasks'), os.path.join(d, 'todos')
    now = time.time()


    def todo(sid, tid, age, **kw):
        os.makedirs(os.path.join(tasks, sid), exist_ok=True)
        p = os.path.join(tasks, sid, tid + '.json')
        with open(p, 'w', encoding='utf-8', newline='') as f:
            json.dump(dict({'id': tid, 'subject': 's' + tid, 'blocks': [], 'blockedBy': []}, **kw), f)
        os.utime(p, (now - age, now - age))


    todo('live-sid', '2', 60, status='pending')
    todo('live-sid', '10', 60, status='pending', blockedBy=['2'], owner='w')
    todo('live-sid', '1', 60, status='completed')
    todo('live-sid', '3', 30, status='in_progress', activeForm='하는 중')
    todo('live-sid', 'x', 60, status='weird')
    with open(os.path.join(tasks, 'live-sid', '9.json'), 'w', encoding='utf-8', newline='') as f:
        f.write('{"id": "9", "subj')           # half written
    open(os.path.join(tasks, 'live-sid', '.lock'), 'w').close()
    os.makedirs(os.path.join(tasks, 'empty-sid'))  # only lock files, no todos
    todo('0123456789abcdef', '1', 10 * 86400, status='pending')   # closed and stale
    os.makedirs(old)
    with open(os.path.join(old, 'oldsid-agent-oldsid.json'), 'w', encoding='utf-8', newline='') as f:
        json.dump([{'content': '옛 형식', 'status': 'in_progress', 'activeForm': '옛 형식 하는 중'}], f)
    os.utime(os.path.join(old, 'oldsid-agent-oldsid.json'), (now - 10, now - 10))
    rows = [{'sessionId': 'live-sid', 'name': 'web', 'state': 'working', 'group': 'resident', 'lane': 'WEB'}]
    t = server.todos(rows, tasks, old, now)
    assert [g['sid'] for g in t['groups']] == ['oldsid', 'live-sid', '0123456789abcdef'], t['groups']
    o, live, gone = t['groups']
    assert o['items'][0]['subject'] == '옛 형식' and o['closed'] and o['name'] == 'oldsid'
    assert live['name'] == 'web' and not live['closed'] and live['group'] == 'resident' and live['at'] == int((now - 30) * 1000)
    assert [i['id'] for i in live['items']] == ['3', '2', '10', 'x', '1'], live['items']   # numeric ids, unknown status with pending
    assert live['items'][2]['blockedBy'] == ['2'] and live['items'][2]['owner'] == 'w'
    assert gone['closed'] and gone['stale'] and gone['name'] == '01234567' and 'group' not in gone
    assert t['counts'] == {'in_progress': 2, 'pending': 2}, t['counts']   # stale groups and unknown status stay out of the tab count
    assert server.todos([], os.path.join(d, 'none'), os.path.join(d, 'none')) == {'groups': [], 'counts': {'in_progress': 0, 'pending': 0}}
    shutil.rmtree(d)


def test_static_files():
    missing = [n for n, _ in server.STATIC.values() if not os.path.isfile(os.path.join(server.ROOT, n))]
    assert not missing, missing   # every page and vendor file the server hands out is in the folder
    import re
    page = open(os.path.join(server.ROOT, 'index.html'), encoding='utf-8').read()
    agents_js = open(os.path.join(server.ROOT, 'js', 'agents.js'), encoding='utf-8').read()
    wanted = set(re.findall(r'(?:src|href)="(/[^"]+)"', page)) | set(re.findall(r"add\('(/[^']+)'\)", agents_js))
    assert {'/js/office.js', '/vendor/three.min.js', '/js/main.js', '/app.css'} <= wanted, wanted
    assert not wanted - set(server.STATIC), wanted - set(server.STATIC)   # every file the page asks for is served
    assert 'three' not in page, 'three.js loads only when the 3D office is turned on'
    shipped = {'/js/' + n for n in os.listdir(os.path.join(server.ROOT, 'js'))}
    assert shipped <= set(server.STATIC), shipped - set(server.STATIC)


def test_parse_offset_and_token():
    assert server.parse_offset(None) == (-1, '') and server.parse_offset('0') == (0, '') and server.parse_offset('-1') == (-1, '')
    for bad in ('', 'x', '1.5', '1e3', ' 1', '9' * 16):
        off, why = server.parse_offset(bad)
        assert off is None and why.startswith('from'), (bad, why)
    assert server.token_ok(None, None, token='') and server.token_ok('x', 'lk_token=y', token='')
    assert server.token_ok('s3', None, token='s3') and server.token_ok(None, 'a=1; lk_token=s3', token='s3')
    assert not server.token_ok(None, None, token='s3') and not server.token_ok('s4', 'lk_token=s3', token='s3')
    assert not server.token_ok(None, 'lk_token=s4', token='s3') and not server.token_ok(None, '"broken', token='s3')


def serve(tmp, **env):
    """Run the real server on a free port; returns (port, process)."""
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, os.path.join(server.ROOT, 'server.py')], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, env=dict(os.environ, HUB_DIR=tmp, PORT=str(port), **env))
    for _ in range(50):
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:%d/x' % port, timeout=1)
        except urllib.error.HTTPError:
            break
        except OSError:
            time.sleep(0.1)
    return port, p


def get(port, path, cookie=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    c.request('GET', path, headers={'Cookie': cookie} if cookie else {})
    r = c.getresponse()
    out = (r.status, dict(r.getheaders()), r.read())
    c.close()
    return out


def test_http_offset_and_token(tmp_path):
    port, p = serve(str(tmp_path))
    try:
        st, _, body = get(port, '/api/transcript?sid=x&from=abc')
        assert st == 400 and 'from' in json.loads(body)['error'], body   # was a 500 from int()
        assert get(port, '/')[0] == 200
    finally:
        p.terminate()
        p.wait()
    port, p = serve(str(tmp_path), LANEKEEPER_TOKEN='s3cret')
    try:
        st, h, _ = get(port, '/api/dev')
        assert st == 401 and h.get('X-Lanekeeper-Version') is not None   # the hook still sees which version is up
        assert get(port, '/?token=wrong')[0] == 401
        st, h, _ = get(port, '/?token=s3cret')
        assert st == 302 and h['Location'] == '/' and 'lk_token=s3cret' in h['Set-Cookie'] and 'HttpOnly' in h['Set-Cookie']
        assert get(port, '/api/dev', cookie='lk_token=s3cret')[0] == 200
        assert get(port, '/api/dev', cookie='lk_token=nope')[0] == 401
    finally:
        p.terminate()
        p.wait()


def fake_claude(tmp, rows):
    """PATH 앞에 둘 가짜 claude. claude agents --json --all 에 rows 를 낸다."""
    bin_dir = os.path.join(tmp, 'bin')
    os.makedirs(bin_dir, exist_ok=True)
    with open(os.path.join(bin_dir, 'rows.json'), 'w', encoding='utf-8') as f:
        json.dump(rows, f)
    path = os.path.join(bin_dir, 'claude')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('#!%s\nimport sys\nsys.stdout.write(open(%r, encoding="utf-8").read())\n'
                % (sys.executable, os.path.join(bin_dir, 'rows.json')))
    os.chmod(path, 0o755)
    return bin_dir


def test_http_guard_warning(tmp_path):
    """/api/agents 의 guard: 일하는 Claude 작업 세션이 있는데 lane_guard 기록이 없거나 오래되면 경고 문장, 아니면 null."""
    if os.name == 'nt':
        return   # 가짜 claude 를 셸 스크립트로 만든다
    busy = {'name': 'task-T20261221-03-lane-guard-ro', 'status': 'busy', 'state': 'working', 'kind': 'background',
            'cwd': str(tmp_path), 'sessionId': '288358c1-0000'}
    hub = tmp_path / 'hub'
    (hub / '.lanekeeper').mkdir(parents=True)
    mark = hub / '.lanekeeper' / 'lane_guard.json'
    env = dict(PATH=fake_claude(str(tmp_path), [busy]) + os.pathsep + os.environ.get('PATH', ''),
               HOME=str(tmp_path))   # 이 PC 의 ~/.codex, ~/.claude 를 읽지 않는다
    port, p = serve(str(hub), **env)
    try:
        st, _, body = get(port, '/api/agents')
        d = json.loads(body)
        assert st == 200 and [a['name'] for a in d['agents']] == [busy['name']], body
        assert d['guard'] and 'lane_guard' in d['guard'] and '없다' in d['guard'], d['guard']
        old = datetime.fromtimestamp(time.time() - 3600).astimezone().isoformat(timespec='seconds')
        mark.write_text(json.dumps({'at': old}), encoding='utf-8')
        d = json.loads(get(port, '/api/agents')[2])
        assert d['guard'] and '60분' in d['guard'], d['guard']
        mark.write_text(json.dumps({'at': datetime.now().astimezone().isoformat(timespec='seconds')}), encoding='utf-8')
        assert json.loads(get(port, '/api/agents')[2])['guard'] is None
    finally:
        p.terminate()
        p.wait()
    js = {n: open(os.path.join(server.ROOT, 'js', n), encoding='utf-8').read() for n in ('core.js', 'main.js', 'agents.js')}
    assert "let guardWarn = ''" in js['core.js']
    assert "guardWarn = d.guard || ''" in js['main.js'], 'pollAgents 가 응답의 guard 를 버리지 않는다'
    assert "guardWarn ? h('div', { class: 'banner' }, guardWarn)" in js['agents.js'], '목록 화면 위에 경고 띠를 띄운다'
