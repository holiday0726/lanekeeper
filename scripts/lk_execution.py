"""Choose the worker's approach locally. Modes never grant skills or permissions."""
import re


_CODE = re.compile(
    r'(?m)^[ \t]*(?:def\s+\w+\(|class\s+\w+[:(]|for\s+\w+\s+in\s+.+:|'
    r'(?:(?:let|const|var)\s+)?[a-zA-Z_]\w*\s*=(?!=)\s*\S)|'
    r'\b(?:print|console\.log|function\s+\w+)\s*\(|\b\w+\.\w+\([^)]*\)|'
    r'`[^`\n]*(?:\w+\(|==|=>| = | \+ | / )[^`\n]*`')
_ONLY = re.compile(
    r'(?:코드|스니펫|예제)(?:만(?!으로는)|로만)|'
    r'(?:아래|다음|제공[한된]|주어진)\s*(?:\w+\s+)?코드.{0,100}(?:정답|답|결과|출력)만|'
    r'\b(?:using|use|from|based on) only (?:the |this )?(?:provided |given |following )?(?:code|snippet)\b',
    re.I | re.S)
_QUESTION = re.compile(
    r'원인|진단|분석|설명|왜|어떤|무엇|출력|결과|정답|답만|판단|예측|'
    r'\b(?:why|what|diagnose|explain|output|answer)\b', re.I)
_PROJECT = re.compile(
    r'저장소|레포|리포지토리|코드\s*베이스|프로젝트|호출자|호출\s*관계|그래프|'
    r'파일|폴더|디렉터리|경로|커밋|배포|구현|리팩터링|테스트|실행해|적용해|수정해|고쳐|'
    r'외부|검색|접속|조사|업로드|https?://|'
    r'\b(?:repo(?:sitory)?|codebase|project|files?|callers?|commit|deploy|implement|refactor|'
    r'tests?|run|execute|edit|modify|patch|git|pr)\b|'
    r'\.(?:py|js|ts|go|java|rs|csv|log|json|txt)(?![a-z(])', re.I)
_DATA_FILE = re.compile(r'(?<![\w./-])[\w./-]+\.(?:csv|tsv|log|jsonl?|txt)(?![a-z])', re.I)
_BROAD = re.compile(r'보고서|제안서|발표\s*자료|문서\s*작성|업로드|전송|저장해|구현|배포|커밋|'
                    r'저장소|코드\s*베이스|코드\s*수정|리팩터링|테스트|전체|여러|모든|\*\.|'
                    r'docx|xlsx|pptx|pdf', re.I)


def choose(category, summary, message):
    # A routing summary cannot establish that code is present in the actual assignment.
    text = message or summary or ''
    context = (summary or '') + '\n' + (message or '')
    if category == 'development' and not _PROJECT.search(context):
        if _ONLY.search(text) and _QUESTION.search(text) and _CODE.search(text):
            return 'direct', '제공된 코드만으로 답할 수 있는 개발 질문'
    if not _BROAD.search(context):
        if category == 'document' and re.search(r'문장|문구|문체|맞춤법|오탈자|오타', text) and re.search(
                r'교정|다듬|고쳐|수정|자연스럽|윤문|검사', text):
            return 'focused', '문장 또는 문구 교정'
        if category == 'development' and re.search(r'집계|합산|건수|합계|카운트|count|aggregate', text, re.I):
            files = set(_DATA_FILE.findall(text))
            single = re.search(r'단일\s*(?:로그|파일)|(?:로그|파일)\s*(?:하나|한\s*개)', text)
            if len(files) == 1 or (not files and single):
                return 'focused', '단일 데이터 파일 집계'
    return 'standard', '일반 작업 또는 범위가 불명확한 요청'
