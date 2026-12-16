"""Recognize coordinated development requests before single-category ranking."""
import re
from typing import NamedTuple

# Split only at the end of an action. Noun phrases such as "수정 계획서" stay intact.
_ACTION = re.compile(
    r'(?P<plan>계획(?:을|도)?(?:\s*(?:세워(?:서)?|세우|세운|수립|작성|잡아|짜|만들어))?|조사|분석|검토)'
    r'|(?P<change>수정|해결|고치|고쳐(?:서)?|구현|개발|리팩터링|추가|개선|최적화|보완|복구)'
)
_END = re.compile(
    r'(?:\s*(?:및|하고|후)\s*커밋)?'
    r'(?:하고(?:\s*나서|서)?|고|해서|해|해?\s*주고|한\s*(?:다음|뒤|후)에?)?'
    r'(?:\s*(?:줘|주세요))?'
    r'(?:\s+(?:(?:그\s*)?(?:다음|후|뒤)에?|및|그리고))?'
    r'(?=[\s,.;+]|$)'
)
_DEVELOPMENT = re.compile(
    r'코드|오류|버그|에러|장애|서비스|모듈|기능|구현|리팩터링|개발|서버|배포|테스트|'
    r'워크플로|파이프라인|적재|데이터베이스|쿼리|저장소|커밋|API|SQL|ETL|backend|frontend', re.I)
_MEDIA = re.compile(r'제안서|문구|문장|오탈자|자막|영상|효과음|디자인|포스터')
_DOCUMENT = re.compile(r'문서|보고서|리포트|정리본|발표\s*자료|자료|슬라이드|pptx?|docx|xlsx|pdf', re.I)
_DELIVERY = re.compile(r'업로드|올려|올리|전송|공유(?!\s*(?:폴더|드라이브|링크))|전달|upload', re.I)
_SHARED_SAVE = re.compile(
    r'(?:공유\s*폴더|(?:구글|공유)\s*드라이브|\b(?:google\s*|g|one)?drive)(?:의\s+[^,.;\n]+)?\s*(?:에|로)\s*저장', re.I)
# Only a prohibition on delivery vetoes it. Code changes and deployment have separate scopes.
_NO_DELIVERY = re.compile(
    r'(?:업로드|올리|전송|공유|전달|저장|upload)\s*(?:은|는|을|를|도)?\s*'
    r'(?:절대\s*)?(?:(?:하\s*)?지(?:는|도)?\s*(?:마|말|않)|말고|금지|제외|없이|불필요|필요\s*없|안\s*(?:해|하|돼|됨))'
    r'|안\s*올리|작성만', re.I)

# A first-person commitment can precede or follow the delivery noun in Korean.
_TRANSFER_NOUN = r'(?:업로드|공유|전달|전송|저장)(?:은|는|을|를)?'
_USER_SUBJECT = r'(?:내가|제가)\s*(?:(?:직접|나중에|따로)\s*)*'
_USER_DELIVERY = re.compile(
    rf'(?:{_TRANSFER_NOUN}\s*(?:나중에\s*)?{_USER_SUBJECT}|{_USER_SUBJECT}{_TRANSFER_NOUN}\s*)'
    r'(?:할게|하겠|할\s*거|합니다|해둘게|올릴게|올리겠|보낼게|보내겠)')


class Work(NamedTuple):
    task: str
    title: str
    scope: str
    sequential: bool


def decompose(summary):
    work = []
    start = 0
    for verb in _ACTION.finditer(summary):
        end = _END.match(summary, verb.end())
        if not end:
            continue
        # A following space alone does not imply a new assignment.
        suffix = end.group().strip()
        rest = summary[end.end():].lstrip()
        if not suffix and rest and not re.match(r'[,.;+]|완료|끝나|이후|각각|그리고', rest):
            continue
        subject = summary[start:verb.start()].strip(' ,.;+\n')
        subject = re.sub(r'^(?:그리고|또한|및)\s+', '', subject)
        # A document can itself contain action words (e.g. "검토").
        if not subject or _DOCUMENT.search(subject) or _MEDIA.search(subject):
            break
        part = subject + ' ' + summary[verb.start():end.end()].strip()
        sequential = bool(re.search(r'(?:(?:후|뒤|다음)에?|나서)$', suffix))
        action = verb.group()
        if action.startswith('계획'):
            action = '계획'
        elif action.startswith(('고치', '고쳐')):
            action = '수정'
        title = subject + ' ' + action
        nominal = suffix in ('', '및')
        work.append(Work(part, title, 'plan' if verb['plan'] else 'modify', sequential))
        start = end.end()

    tail = summary[start:].strip(' ,.;+\n')
    if not work or (not tail and len(work) < 2):
        return None
    if not any(_DEVELOPMENT.search(item.task) for item in work):
        return None
    document = _DOCUMENT.search(tail)
    if tail and not document:
        return None
    # A description can qualify a single report, but cannot cancel a preceding explicit action.
    if document and nominal and re.search(r'담은|정리한|설명하는|다룬|포함한', tail[:document.start()]):
        return None
    return work, tail


def document_requirements(tail, conditional):
    # Copy only output types and known skill hints, never arbitrary delivery instructions.
    terms = {word for words in conditional.values() for word in words if word}
    patterns = [_DOCUMENT.pattern] + [re.escape(word) for word in sorted(terms, key=len, reverse=True)]
    matches = re.finditer('|'.join(patterns), tail, re.I)
    return ' '.join(dict.fromkeys(match.group() for match in matches))


def build(summary, parts, select, conditional):
    work, tail = parts
    tasks = []
    deliveries = []

    def add(category, task, scope, dependencies):
        key = 'task-%d' % (len(tasks) + 1)
        tasks.append(dict(select(category, task), id=key, task=task, scope=scope,
                          read_only=scope == 'plan', depends_on=dependencies))
        return key

    sources = {}
    dependencies = []
    for item in work:
        key = add('development', item.task, item.scope, dependencies)
        sources[key] = item.title
        dependencies = [key] if item.sequential else []
    if tail:
        separate = re.search(r'각각|각자|별도|하나씩|건별|작업별|대상별|각\s*문서', tail)
        groups = [[key] for key in sources] if separate else [list(sources)]
        requirements = document_requirements(tail, conditional)
        deliver = ((_DELIVERY.search(tail) or _SHARED_SAVE.search(tail))
                   and not _NO_DELIVERY.search(summary) and not _USER_DELIVERY.search(tail))
        for group in groups:
            subject = ', '.join(sources[key] for key in group)
            brief = f'{subject} 검증 결과를 바탕으로 {requirements} 작성'
            doc = add('document', brief, 'document', group)
            if deliver:
                deliveries.append(dict(action='upload', depends_on=[doc], request=tail,
                                       verify_before_delivery=True))

    checks = ['이전 대화의 대상과 저장소 확인']
    next_step = '독립 작업별 lk spawn, 계획은 --read-only. 검증한 결과만 후속 작업에 인계한다.'
    if deliveries:
        checks.append('전달 대상별 폴더와 권한 확인')
        next_step += ' 허브가 문서를 검증한 뒤 대상별로 전달한다.'
    return dict(kind='compound', execution_mode='orchestrated', summary=summary, tasks=tasks,
                hub=dict(checks=checks, deliveries=deliveries, next_step=next_step))
