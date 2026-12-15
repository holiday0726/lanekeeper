"""허브 틀의 배정서와 보고 형식 시험: python3 -m pytest tests/test_templates.py

배정서는 머리말 두 문장과 다섯 칸(TASK, DELIVERABLE, SCOPE, VERIFY, STOP WHEN)이 고정이다. TASK 칸 안에 사용자 원문과
허브 해석 두 줄을 둔다. 보고에는 [질문] 줄이 있고, 허브는 그 질문에 답하지 않고 decisions.json 으로 보낸다.
"""
import os
import re

import pytest

HUB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'templates', 'hub')
HEAD = ('SCOPE 를 벗어나지 마라.', '막혔으면 막혔다고 말하고, 끝났다고 보고하지 마라.')
FIELDS = ('TASK:', 'DELIVERABLE:', 'SCOPE:', 'VERIFY:', 'STOP WHEN:')


def text(name):
    with open(os.path.join(HUB, name), encoding='utf-8') as f:
        return f.read()


def blocks(s):
    return re.findall(r'^```\n(.*?)^```$', s, re.S | re.M)


def assignment(s):
    found = [b for b in blocks(s) if b.startswith('[배정]')]
    assert len(found) == 1, '배정 형식 블록은 하나다'
    return found[0].splitlines()


def test_assignment_head_and_fields():
    lines = assignment(text('COORDINATION.md'))
    assert lines[0].startswith('[배정] T-YYYYMMDD-NN'), '대시보드가 첫머리 [배정] 으로 종류를 나눈다'
    assert lines[1] == ' '.join(HEAD), '머리말 두 문장은 고정이다'
    starts = [next(i for i, x in enumerate(lines) if x.startswith(f)) for f in FIELDS]
    assert starts == sorted(starts), '다섯 칸은 이 차례다'
    assert len([x for x in lines if re.match(r'[A-Z][A-Z ]+:', x)]) == len(FIELDS), '칸은 다섯뿐이다'
    task = lines[starts[0] + 1:starts[1]]
    assert [x.strip().split(':')[0] for x in task] == ['사용자 원문', '허브 해석'], 'TASK 칸 안에 두 줄'


def test_assignment_rules_say_fixed():
    s = text('COORDINATION.md')
    assert re.search(r'다섯 칸.*머리말 두 문장.*고정', s), '형식이 고정이라고 적는다'
    assert '없음' in s


def test_report_has_question_line():
    s = text('COORDINATION.md')
    [report] = [b for b in blocks(s) if b.startswith('[보고]')]
    assert any(x.startswith('[질문]') for x in report.splitlines()), '보고 형식에 [질문] 줄'
    rule = [x for x in s.splitlines() if '[질문]' in x and 'decisions.json' in x]
    assert rule and any('답하지 않' in x for x in rule), '허브는 [질문] 에 답하지 않고 decisions.json 으로 보낸다'


@pytest.mark.parametrize('name', ['CLAUDE.md', 'COORDINATION.md'])
def test_hub_rules_name_the_format(name):
    s = text(name)
    for h in HEAD:
        assert h in s, h
    for f in FIELDS:
        assert f.rstrip(':') in s, f
    assert '사용자 원문' in s and '허브 해석' in s


def test_claude_md_routes_questions():
    s = text('CLAUDE.md')
    assert any('[질문]' in x and 'decisions.json' in x and '답하지 않' in x for x in s.splitlines())
    assert '완료 조건' not in s, '배정 칸 이름은 VERIFY, STOP WHEN 이다'
    for cmd in ('lk verify', '--scope', '--read-only'):
        assert cmd in s, cmd
