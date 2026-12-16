"""Exercise preference selection through the normal profile and dependency checks."""
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk_skills as sk


@pytest.fixture
def route(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))

    def select(category, task, defaults=(), optional=(), *, installed=None, required=(),
               deny=(), requires=None, preference=True):
        bundle = 'hub-' + category
        root = tmp_path / ('preferences' if preference else 'bundles')
        files = {}
        for name in [bundle, *(installed if installed is not None else [*defaults, *optional])]:
            path = root / name / 'SKILL.md'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('# ' + name)
            files[name] = path
        item = dict(skills=list(defaults), optional=list(optional), bundle=str(files[bundle]))
        cfg = dict(catalog=str(tmp_path), categories={category: item}, management=['admin'],
                   deny=deny, requires=requires or {})
        monkeypatch.setattr(sk, 'group_defaults', lambda _: dict(engine='claude', model='',
                            effort='high', instructions='', required=required))
        args = SimpleNamespace(category=category, task=task, skill=[])
        plan = sk._profile(args, cfg, files, False)
        assert bundle in plan['skills']
        return set(plan['skills']) - {bundle}

    return select


@pytest.mark.parametrize('task,expected', [
    ('전환 프리셋을 검색해서 고르고 싶어', {'hyperframes-registry'}),
    ('터미널에서 렌더링할 때 쓸 옵션을 알려줘', {'hyperframes-cli'}),
    ('영상에 넣을 음악과 소스 영상을 모아 줘', {'media-use'}),
    ('사진으로 슬라이드 쇼를 만들고 CLI 명령도 알려줘', {'slideshow', 'hyperframes-cli'}),
    ('Remotion 프로젝트를 하이퍼프레임으로 변환해 줘', {'remotion-to-hyperframes'}),
    ('기존 영상의 자막과 음악 싱크를 맞춰줘', set()),
    ('슬라이드쇼 효과를 hyperframes-cli로 확인', {'hyperframes-cli'}),
    ('Remotion 슬라이드쇼를 HyperFrames로 이식해 줘', {'remotion-to-hyperframes'}),
    ('슬라이드쇼를 만들되 slideshow는 제외', set()),
    ('영상의 배경 음원을 구해 줘', {'media-use'}),
])
def test_video(route, task, expected):
    options = ['hyperframes-registry', 'hyperframes-cli', 'media-use', 'slideshow',
               'remotion-to-hyperframes', 'music-to-video']
    assert route('hyperframes', task, ['hyperframes'], options) == {'hyperframes'} | expected


@pytest.mark.parametrize('task,expected', [
    ('배포 파이프라인의 흐름도', {'archify'}),
    ('기어박스 부품 조립도', {'anatomy'}),
    ('모터의 내부 구조와 분해 과정을 그려 줘', {'anatomy'}),
    ('시스템 사용량을 막대그래프로 비교하고 색으로 구분해 줘', set()),
    ('대화형 시뮬레이션으로 실험', {'visualize'}),
    ('서버 구성도를 Anatomy로 그려 줘', {'anatomy'}),
])
def test_visualization(route, task, expected):
    options = ['archify', 'anatomy', 'diagram-design', 'visualize', 'unrelated']
    assert route('visualization', task, optional=options) == expected


@pytest.mark.parametrize('task,expected', [
    ('설치 전에 공개 스킬을 검색해 줘', {'find-skills'}),
    ('스킬을 새로 작성하고 예시를 추가해 줘', {'skill-creator'}),
    ('중복 기록을 찾아내는 스킬을 만들어 줘', {'skill-creator'}),
    ('스킬 검색 기능을 구현하는 스킬 제작', {'skill-creator'}),
    ('설치된 스킬이 동작하는지 테스트해 줘', set()),
    ('설치한 스킬이 목록에 검색되는지 점검해 줘', set()),
    ('스킬 설치 후 호출을 검증해 줘', set()),
    ('find-skills 설치 상태 점검', {'find-skills'}),
])
def test_skill_tools(route, task, expected):
    options = ['find-skills', 'skill-creator', 'skill-installer', 'unrelated']
    assert route('skill-tools', task, optional=options) == expected


def test_site_review(route):
    defaults = ['hallmark', 'design-taste-frontend']
    review = '기존 웹사이트의 접근성을 검수해 줘'
    assert route('web-design', review, defaults) == {'design-taste-frontend'}
    assert route('web-design', 'hallmark로 ' + review, defaults) == set(defaults)
    assert route('web-design', '새 홈페이지 기획', defaults) == set(defaults)
    assert route('web-design', review, defaults, preference=False) == set(defaults)


def test_only_declared_installed_explicit_names_override_inference(route):
    options = ['archify', 'anatomy']
    assert route('visualization', 'anatomy 서버 흐름도', optional=options,
                 installed=['archify']) == {'archify'}
    assert route('visualization', '분해도', optional=['archify'],
                 installed=options) == set()
    assert route('other', '분해도', optional=options) == set(options)


def test_access_and_dependencies(route):
    options = ['archify', 'anatomy']
    assert route('visualization', '흐름도', optional=options, required=['anatomy'],
                 installed=options + ['base'], requires={'anatomy': ['base']}) == {*options, 'base'}
    assert route('visualization', 'archify 흐름도', optional=options, deny=['archify']) == set()
    with pytest.raises(ValueError, match='미설치 또는 제외'):
        route('visualization', '차트', optional=options, required=['archify'], deny=['archify'])
    with pytest.raises(ValueError, match='관리 스킬'):
        route('visualization', 'admin', optional=['admin'])
