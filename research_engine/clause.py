"""Parse one sentence for a causal, temporal or part-whole cue."""

import re

from . import propositions as p
from . import relations as r


_CUE = re.compile(
    r"\b(?:"
    r"(?P<causal>causes|produces|does\s+not\s+(?:cause|produce)|"
    r"is\s+(?:not\s+)?the\s+cause\s+of)"
    r"|(?P<passive>is\s+(?:not\s+)?produced\s+by)"
    r"|(?P<temporal>is\s+(?:not\s+)?later\s+than)"
    r"|(?P<part>is\s+(?:not\s+)?(?:a\s+)?part\s+of)"
    r")\b",
    re.IGNORECASE,
)
_RELATIONS = {
    "causal": ("CAUSES", False),
    "passive": ("CAUSES", True),
    "temporal": ("PRECEDES", True),
    "part": ("PART_OF", False),
}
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
    relation, reverse = _RELATIONS[match.lastgroup]
    simple = (
        next(matches, None) is None
        and r._clear_argument(left)
        and r._clear_argument(right)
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
