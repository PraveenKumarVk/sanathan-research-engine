"""Parse one sentence for a supported relation cue."""

import re

from . import propositions as p
from . import relations as r


_CUE = re.compile(
    r"\b(?:"
    r"(?P<passive>(?:is|are|was|were)\s+(?:not\s+)?(?:caused|produced)\s+by)"
    r"|(?P<causal>is\s+(?:not\s+)?the\s+cause\s+of|(?:does|did)\s+not\s+(?:cause|produce)|"
    r"has\s+(?:caused|produced)|causes|produces|caused|produced)"
    r"|(?P<later>is\s+(?:not\s+)?(?:preceded\s+by|later\s+than)|follows|followed)"
    r"|(?P<earlier>is\s+(?:not\s+)?earlier\s+than|precedes|preceded)"
    r"|(?P<part>is\s+(?:not\s+)?(?:a\s+)?part\s+of)"
    r"|(?P<contains>contains|contained)"
    r"|(?P<depends>(?:depends|depended)\s+on)"
    r"|(?P<distinct>is\s+(?:not\s+)?distinct\s+from)"
    r")\b",
    re.IGNORECASE,
)
_RELATIONS = {
    "passive": ("CAUSES", True),
    "causal": ("CAUSES", False),
    "later": ("PRECEDES", True),
    "earlier": ("PRECEDES", False),
    "part": ("PART_OF", False),
    "contains": ("PART_OF", True),
    "depends": ("DEPENDS_ON", False),
    "distinct": ("IS_DISTINCT_FROM", False),
}
_BARE_PAST = frozenset({"caused", "produced", "preceded", "followed", "contained"})
_AUXILIARY_END = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being|have|has|had|do|does|did)"
    r"(?:n['’]t|\s+(?:not|never))?$",
    re.IGNORECASE,
)
_NEGATOR = re.compile(r"(?:^|\s)(?:no|\w+n['’]t)(?=\s|$)", re.IGNORECASE)
_QUOTES = {'"': '"', "“": "”", "‘": "’"}


def parse(sentence):
    """Return the first cue analysis of a sentence, or None."""
    if not isinstance(sentence, str):
        raise ValueError("Input must be a string")

    text = sentence.strip().rstrip(".!?").rstrip()
    if len(text) >= 2 and _QUOTES.get(text[0]) == text[-1]:
        text = text[1:-1].strip().rstrip(".!?").rstrip()

    matches = _CUE.finditer(text)
    match = next(matches, None)
    if match is None:
        return None

    left = text[:match.start()].strip()
    right = text[match.end():].strip()
    predicate = match.group()
    if predicate.casefold() in _BARE_PAST and _AUXILIARY_END.search(left):
        return None

    relation, reverse = _RELATIONS[match.lastgroup]
    simple = (
        next(matches, None) is None
        and r._clear_argument(left)
        and r._clear_argument(right)
        and not (_NEGATOR.search(left) or _NEGATOR.search(right))
        and left.casefold().split() != right.casefold().split()
        and "?" not in sentence
        and not any(pattern.search(text) for pattern in (p._HEDGE, p._CONDITIONAL, p._REPORTED))
    )
    return dict(
        left=left,
        predicate=predicate,
        right=right,
        relation=relation,
        reverse=reverse,
        negative="not" in predicate.casefold().split(),
        simple=simple,
    )
