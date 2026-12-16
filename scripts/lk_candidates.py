"""Narrow registered preference candidates using the work requested."""
import re

from lk_intent import requested


def _video(task):
    tools = set()
    if re.search(r'명령|터미널|커맨드|\b(?:cli|terminal|commands?)\b', task):
        tools.add('hyperframes-cli')
    if re.search(r'레지스트리|registry', task) or (
            re.search(r'효과|전환|프리셋|템플릿|effects?|transitions?|presets?', task)
            and re.search(r'목록|검색|찾|추천|카탈로그|라이브러리|browse|search|find|list', task)):
        tools.add('hyperframes-registry')
    if (re.search(r'음원|음악|소스|소재|클립|미디어|푸티지|assets?|footage|clips?|music', task)
            and re.search(r'수집|준비|확보|모아|구해|찾|검색|다운로드|collect|gather|source|download', task)):
        tools.add('media-use')

    # A migration can itself involve slides or music. Pick one video specialist.
    if re.search(r'remotion|리모션', task) and re.search(r'옮|변환|이전|이식|마이그레이션|migrat|convert|\bport\b', task):
        tools.add('remotion-to-hyperframes')
    elif re.search(r'슬라이드\s*쇼|slide\s*show', task):
        tools.add('slideshow')
    elif re.search(r'뮤직\s*비디오|music video', task) and 'media-use' not in tools:
        tools.add('music-to-video')
    elif re.search(r'제품\s*(?:출시|런칭|론칭)|product launch', task):
        tools.add('product-launch-video')
    elif re.search(r'모션\s*그래픽|motion graphics', task):
        tools.add('motion-graphics')
    return tools


def _visualization(task):
    if re.search(r'대화형|인터랙티브|시뮬레이션|interactive|simulation', task):
        return {'visualize'}
    if re.search(r'기업용\s*도표|비즈니스\s*도표|business diagram', task):
        return {'diagram-design'}
    if re.search(r'\b분해|분해도|조립도|부품|단면도|해부|물리\s*구조|exploded|cross[ -]section', task):
        return {'anatomy'}
    if re.search(r'차트|그래프|통계|추이|chart|graph', task) and not re.search(r'흐름도|flowchart', task):
        return set()
    if re.search(r'아키텍처|구성도|구조도|흐름도|순서도|관계도|시스템|다이어그램|architecture|diagram|flowchart', task):
        return {'archify'}
    return set()


def _skill_tools(task):
    # A skill can itself search data. Check the requested action on the skill first.
    if (re.search(r'설치(?:된|한|했|를|가|\s*후)|installed', task)
            and re.search(r'검사|검증|확인|점검|테스트|check|verify|test', task)):
        return set()
    if re.search(r'스킬(?:을|로)?\s*(?:새로\s*)?(?:제작|만들|작성|생성|개발)|'
                 r'(?:create|author|build)\b.*\bskill\b', task):
        return {'skill-creator'}
    if re.search(r'검색|추천|찾아|찾기|탐색|discover|find|search|recommend', task):
        return {'find-skills'}
    if re.search(r'설치해|설치하|\binstall\b', task):
        return {'skill-installer'}
    return set()


def _web_design(task):
    review = re.search(r'검수|점검|검토|확인|검사|리뷰|audit|review|check', task)
    existing = re.search(r'이미|기존|승인|확정|현재|운영 중|시안|existing|approved|current', task)
    return set() if review and existing else {'hallmark'}


ROUTES = {
    'hyperframes': _video,
    'visualization': _visualization,
    'skill-tools': _skill_tools,
    'web-design': _web_design,
}

# Only specialists covered by the built-in routes need narrowing. Other
# defaults belong to the group even when its route infers no specialist.
SPECIALISTS = {
    'hyperframes': {'hyperframes-cli', 'hyperframes-registry', 'media-use', 'remotion-to-hyperframes',
                    'slideshow', 'music-to-video', 'product-launch-video', 'motion-graphics'},
    'visualization': {'archify', 'anatomy', 'diagram-design', 'visualize'},
    'skill-tools': {'find-skills', 'skill-creator', 'skill-installer'},
}


def select(category, hint, names, optional, files, deny):
    """Leave explicit options to _profile's normal matching and ranking."""
    candidates = names + optional
    explicit = {n for n in candidates if n.casefold() in hint and requested(hint, n)}
    inferred = ROUTES[category](hint)
    if category == 'web-design':
        return [n for n in names if n != 'hallmark' or n in explicit or n in inferred]

    # Naming the base renderer still allows requests for tools and video types.
    installed = {n for n in candidates if n not in deny and n in files and files[n].is_file()}
    if (explicit & installed) - {'hyperframes'}:
        inferred.clear()
    # Never infer a name that failed the affirmative mention check above.
    inferred = {n for n in inferred.intersection(candidates) if n.casefold() not in hint}
    selected = explicit | inferred
    return ([n for n in names if n not in SPECIALISTS[category] or n in selected] +
            [n for n in optional if n in inferred and n not in names])
