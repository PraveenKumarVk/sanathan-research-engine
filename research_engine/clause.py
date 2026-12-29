"""Parse one sentence for a supported relation cue."""

import re

from . import editorial, propositions as p
from . import relations as r


_ORIGIN = r"from\s+(?P<source>[^.!?]+?)\s+(?P<origin_verb>proceeds?|(?:is|are)\s+produced(?!\s+by\b))\b"
_ORIGIN_START = re.compile(_ORIGIN, re.IGNORECASE)
_ORIGIN_JOIN = re.compile(r"(?:[,;]\s*(?:and\s+)?|\s+and\s+)(?=from\s)", re.IGNORECASE)
_CUE = re.compile(
    r"\b(?:"
    r"(?P<passive>(?:is|are|was|were)\s+(?:not\s+)?(?:caused|produced)\s+by)"
    r"|(?P<causal>is\s+(?:not\s+)?the\s+cause\s+of|(?:does|did)\s+not\s+(?:cause|produce)|"
    r"has\s+(?:caused|produced)|causes|produces|caused|produced)"
    r"|(?P<later>is\s+(?:not\s+)?(?:preceded\s+by|later\s+than))"
    r"|(?P<plural_later>(?:are(?:\s+(?:not|no|never))?|aren['’]t)\s+later\s+than)"
    r"|(?P<follow>follows|followed)"
    r"|(?P<earlier>is\s+(?:not\s+)?earlier\s+than|precedes|preceded)"
    r"|(?P<part>is\s+(?:not\s+)?(?:a\s+)?part\s+of)"
    r"|(?P<contains>contains|contained)"
    r"|(?P<depends>(?:depends|depended)\s+on)"
    rf"|(?P<origin>^{_ORIGIN})"
    r"|(?P<distinct>is\s+(?:not\s+)?distinct\s+from)"
    r")\b",
    re.IGNORECASE,
)
_RELATIONS = {
    "passive": ("CAUSES", True),
    "causal": ("CAUSES", False),
    "later": ("PRECEDES", True),
    "plural_later": ("PRECEDES", True),
    "follow": ("PRECEDES", True),
    "earlier": ("PRECEDES", False),
    "part": ("PART_OF", False),
    "contains": ("PART_OF", True),
    "depends": ("DEPENDS_ON", False),
    "origin": ("DEPENDS_ON", False),
    "distinct": ("IS_DISTINCT_FROM", False),
}
_BARE_PAST = frozenset({"caused", "produced", "preceded", "followed", "contained"})
_AUXILIARY_END = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being|have|has|had|do|does|did)"
    r"(?:n['’]t|\s+(?:not|never))?$",
    re.IGNORECASE,
)
_NEGATOR = re.compile(r"(?:^|\s)(?:no|\w+n['’]t)(?=\s|$)", re.IGNORECASE)
_EDITORIAL = re.compile(r"\b(?:edition|text|printing)\s+contains\s+(?:a\s+)?misprints?\b", re.IGNORECASE)
_OBJECTION = re.compile(r"\b(?:objected\b|objects\b(?=\s*(?:that\b|:|,?\s*[\"'“‘«])))", re.IGNORECASE)
_CLOSELY = re.compile(r"\s+closely$", re.IGNORECASE)
_NAME = re.compile(rf"(?:[^\W\d_]\.\s+)*{p._WORD}")
_IMITATION = re.compile(r"^(?:the\s+)?(?:example|lead)\b", re.IGNORECASE)
_QUOTES = {'"': '"', "“": "”", "‘": "’"}


def _coordinated_origins(quote):
    """Return verbatim spans when a sentence coordinates From-clauses."""
    first = _ORIGIN_START.match(quote)
    if first is None:
        return []

    joins = list(_ORIGIN_JOIN.finditer(quote, first.end()))
    if not joins or not all(_ORIGIN_START.match(quote, join.end()) for join in joins):
        return []

    starts = [0, *(join.end() for join in joins)]
    ends = [*(join.start() for join in joins), len(quote)]
    return [(start, start + len(quote[start:end].rstrip())) for start, end in zip(starts, ends)]


def parse(sentence):
    """Return the first cue analysis of a sentence, or None."""
    parsed = _parse_versioned(sentence)
    return parsed[0] if parsed is not None else None


def _parse_versioned(sentence):
    """Return the analysis and the version of the rule that produced it."""
    if not isinstance(sentence, str):
        raise ValueError("Input must be a string")

    text = sentence.strip().rstrip(".!?").rstrip()
    if len(text) >= 2 and _QUOTES.get(text[0]) == text[-1]:
        text = text[1:-1].strip().rstrip(".!?").rstrip()
    if _EDITORIAL.search(text):
        return None

    matches = _CUE.finditer(text)
    match = next(matches, None)
    if match is None:
        return None

    cue = match.lastgroup
    left = text[:match.start()].strip()
    right = text[match.end():].strip()
    predicate = match.group()
    version = 2 if cue == "plural_later" else 1
    ambiguous = False
    if cue == "origin":
        left = match["source"].strip()
        predicate = match["origin_verb"]
        version = 3
    elif cue == "follow":
        left, modifiers = _CLOSELY.subn("", left)
        # Following a person or an example can describe adherence or imitation.
        ambiguous = bool(_IMITATION.match(right)) or all(
            phrase[:1].isupper() and _NAME.fullmatch(phrase) for phrase in (left, right)
        )
        if modifiers or ambiguous:
            version = 2

    if predicate.casefold() in _BARE_PAST and _AUXILIARY_END.search(left):
        return None

    relation, reverse = _RELATIONS[cue]
    predicate_words = predicate.casefold().split()
    negative = "not" in predicate_words or (
        cue == "plural_later" and bool(
            {"no", "never"}.intersection(predicate_words) or _NEGATOR.search(predicate)
        )
    )
    simple = (
        next(matches, None) is None
        and not ambiguous
        and r._clear_argument(left)
        and r._clear_argument(right)
        and not (_NEGATOR.search(left) or _NEGATOR.search(right))
        and left.casefold().split() != right.casefold().split()
        and "?" not in sentence
        and not editorial.is_note(text)
        and not any(pattern.search(text) for pattern in (p._HEDGE, p._CONDITIONAL, p._REPORTED, _OBJECTION))
    )
    analysis = dict(
        left=left,
        predicate=predicate,
        right=right,
        relation=relation,
        reverse=reverse,
        negative=negative,
        simple=simple,
    )
    if cue == "origin":
        analysis["kind"] = "emanation"
    return analysis, version
