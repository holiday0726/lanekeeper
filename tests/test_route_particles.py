"""Isolate route keyword scores from the embedding service and user catalog."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk_skills  # noqa: E402


def classify(monkeypatch, keyword, task, *, threshold=0.5, margin=0.025):
    cfg = {
        'categories': {'target': {'description': 'target'}, 'other': {'description': 'other'}},
        'keywords': {'target': [keyword]},
        'embedding': {'threshold': threshold, 'margin': margin},
    }
    # Equal similarities leave the keyword as the only source of a lead.
    monkeypatch.setattr(lk_skills, 'embed', lambda opt, texts: [[1.0], [0.32], [0.32]])
    return lk_skills.classify(cfg, task)


@pytest.mark.parametrize('keyword, task', [
    ('기능 추가', '검색 결과에 최신순 정렬 기능을 추가해 줘.'),
    ('코드 수정', '저장 코드를 수정해 줘.'),
    ('문장 교정', '문장교정 부탁해.'),
    ('테스트 작성', '테스트를작성해 줘.'),
    ('오류 분석', '오류  를  분석해 줘.'),
    ('보안 점검', '보안\t  점검 부탁해.'),
    ('중복 코드 제거', '중복코드를\n제거해 줘.'),
    ('기능 추가', '기능 추가해 줘.'),
    ('code review', 'Please do a CODE REVIEW.'),
    ('검토', '재검토해 줘.'),
    ('test', 'Retest the change.'),
])
def test_keyword_hit(monkeypatch, keyword, task):
    assert classify(monkeypatch, keyword, task) == 'target'


@pytest.mark.parametrize('keyword, task', [
    ('기능 추가', '기능은 추가해 줘.'),
    ('코드 수정', '코드를 먼저 수정해 줘.'),
    ('문장교정', '문장을 교정해 줘.'),
    ('code review', 'codereview'),
    ('code review', 'CODE  REVIEW'),
    ('API 연동', 'API를 연동해 줘.'),
])
def test_no_extra_match(monkeypatch, keyword, task):
    with pytest.raises(ValueError, match='분류 불확실'):
        classify(monkeypatch, keyword, task)


@pytest.mark.parametrize('task', ['기능 추가', '기능을 추가', '기능추가'])
def test_bonus_uses_configured_length(monkeypatch, task):
    # Five characters give a 0.295 bonus, regardless of the matched text length.
    assert classify(monkeypatch, '기능 추가', task, threshold=0.61) == 'target'
    with pytest.raises(ValueError, match='분류 불확실'):
        classify(monkeypatch, '기능 추가', task, threshold=0.62)
    with pytest.raises(ValueError, match='분류 불확실'):
        classify(monkeypatch, '기능 추가', task, margin=0.30)
