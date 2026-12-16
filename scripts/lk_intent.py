"""Match affirmative skill mentions in a case-folded task or message."""
import re


# A Korean particle or verb ending can follow a complete name without a space.
_PARTICLE = (
    r'(?:(?:으로|로|에서|에게|에|부터|까지|만|와|과|랑|이랑|이나|나|의|을|를|이|가)'
    r'(?:는|도|만)?|은|는|도)'
)
_ENDING = r'(?:해(?:줘요?|주고|주세요|줄래|서|도|야)?|하(?:고|면|자|세요|기|는|도록)|한|할|합니다)'
_RIGHT = re.compile(rf'(?:{_ENDING})?(?!\w|-\w)')

# Anchor the prohibition to this mention. Searching the remainder of the
# sentence would also veto earlier requests directed at a different action.
_NEGATED = re.compile(
    r'[ \t]*(?:(?:절대|아직|따로|굳이|직접)[ \t]*)*'
    r'(?:[가-힣]*지(?:는|도)?[ \t]*(?:마|말|않)|말고|금지|제외|없이|빼고|생략|불필요|'
    r'필요가?[ \t]*없|안[ \t]*(?:해|하|돼|됨|쓸|써|만들))'
)
_NEGATIVE_PREFIX = re.compile(
    r"""\b(?:no|not|never|without|don['’]t)(?:[ \t]+(?:use|create|make|a|the))*[ \t]+[`'"‘“]?\Z"""
)


def requested(hint, word):
    """Any positive occurrence counts, including one after a prohibition."""
    word = word.casefold().strip()
    if not word:
        return False
    token = r'[ \t]+'.join(map(re.escape, word.split()))
    # Catalogs may use a legacy Office extension for its XML and macro variants.
    if word in ('doc', 'xls', 'ppt', 'pps'):
        token += r'[xm]?'
    pattern = rf"""(?<!\w)(?<!\w-){token}[`'"’”]?(?:{_PARTICLE})?"""
    for match in re.finditer(pattern, hint):
        if not _RIGHT.match(hint, match.end()):
            continue
        if not _NEGATED.match(hint, match.end()) and not _NEGATIVE_PREFIX.search(hint, 0, match.start()):
            return True
    return False
