"""Exercise intent matching through both selection paths without a user catalog."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import lk_skills  # noqa: E402


def profile(monkeypatch, category, task, *, optional=(), message=None):
    policy = json.loads((SCRIPTS / 'groups' / (category + '.json')).read_text(encoding='utf-8'))
    monkeypatch.setattr(lk_skills, 'group_defaults', lambda name: policy)
    item = dict(skills=['base'], optional=list(optional))
    cfg = dict(categories={category: item}, management=[], requires={})
    names = ['base', *policy['required'], *policy['conditional'], *optional]
    files = {name: Path(__file__) for name in names}
    args = SimpleNamespace(category=category, task=task, message=message, skill=[])
    return lk_skills._profile(args, cfg, files, False)


@pytest.mark.parametrize('category, task, required', [
    ('document', '검색 키워드가 반복되는 부분만 자연스럽게 고쳐 줘.', ['chan-humanizer']),
    ('scene-video', '발표 자료는 만들지 말고 첫 장면의 효과음만 교체해 줘.', ['scene-video']),
    ('development', '설정값을 바꿔 줘. 커밋은 하지 마.', []),
])
def test_negative_requests_preserve_required(monkeypatch, category, task, required):
    result = profile(monkeypatch, category, task)
    assert result['matched'] == []
    assert result['required'] == required
    assert set(result['skills']) == {'base', *required}


@pytest.mark.parametrize('category, task, matched', [
    ('document', '워드로 저장하고 키워드도 확인해 줘.', ['officecli']),
    ('document', '기획안.PpTx에 구성도를 추가해 줘.', ['archify', 'officecli']),
    ('document', 'report.docx의 표가 잘리지 않게 고쳐 줘.', ['officecli']),
    ('document', '발표 자료는 만들지 말고 흐름도만 그려 줘.', ['archify']),
    ('scene-video', 'PPTX는 제외하고 기존 XLSX에서 시간을 읽어 줘.', ['officecli']),
    ('development', '커밋은 하지 말고 커밋 메시지만 써 줘.', ['git-message']),
    ('development', '커밋하지 마. 대신 Pull Request를 작성해 줘.', ['git-message']),
    ('development', '수정하고 커밋해줘. 배포는 하지 마.', ['git-message']),
    ('development', '커밋하고 배포하지 마.', ['git-message']),
    ('development', '커밋해주고 추가 커밋은 하지 마.', ['git-message']),
    ('development', 'Do not commit. Just run the tests.', []),
    ('development', 'Do not commit. Create a pull request.', ['git-message']),
    ('development', 'PR 생성까지 해 줘.', ['git-message']),
    ('development', 'recommit, commitment, commit_id를 찾아 줘.', []),
    ('development', '수정만 하고 커밋하지 마세요.', []),
    ('document', '슬라이드쇼와 패스워드를 확인해 줘.', []),
])
def test_conditional_mentions(monkeypatch, category, task, matched):
    result = profile(monkeypatch, category, task)
    assert result['matched'] == matched
    assert set(matched) <= set(result['required'])


@pytest.mark.parametrize('message, requested', [
    ('pre-draft.tool draft.tool-kit draftXtool', False),
    ('draft.tool은 사용하지 말고 본문만 써 줘.', False),
    ('`draft.tool`은 쓰지 말아 줘.', False),
    ('DRAFT.tool로 작성해 줘.', True),
    ('draft.tool 없이 시작하고 나중에 draft.tool을 써 줘.', True),
])
def test_optional_message(monkeypatch, message, requested):
    result = profile(monkeypatch, 'development', None, optional=['draft.tool'], message=message)
    assert ('draft.tool' in result['skills']) == requested
    assert result['matched'] == (['draft.tool'] if requested else [])
    assert result['required'] == []
