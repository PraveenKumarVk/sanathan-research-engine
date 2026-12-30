"""Question intent for origin and creation-sequence questions."""
import re

from . import origin_query
from .rules import normalize, WORK_NAMES

_ALIASES = sorted({normalize(alias) for names in WORK_NAMES.values() for alias in names},
                  key=lambda alias: (-len(alias), alias))
_WORK = "(?:the )?(?:" + "|".join(re.escape(alias) for alias in _ALIASES) + ")"
_ATTRIBUTION = "(?:according to|as per|in) " + _WORK
_LEADING = re.compile(r"^" + _ATTRIBUTION + r" (?=(?:what|which)\b)")
_TRAILING = re.compile(r" " + _ATTRIBUTION + r"$")

_VERBS = "(?:arises|proceeds|comes|springs|flows|emerges|is born|is produced)"
_TARGET = r"(\w+(?: \w+){0,3})"
_FORMS = [
    re.compile(r"what (?:does " + _WORK + r" say )?" + _VERBS + r" from " + _TARGET),
    re.compile(r"which things arise from " + _TARGET),
    re.compile(r"what results from " + _TARGET),
]

_BLOCKED = {"and", "or", "from"}
_PREPOSITIONS = {"about", "at", "by", "for", "from", "in", "into", "of", "on", "to", "under", "with", "within"}
_SEQUENCE = re.compile(r"\b(?:creation sequence|order of creation)\b")


def _strip(text):
    text = _LEADING.sub("", text, count=1)
    return _TRAILING.sub("", text, count=1)


def _valid(target):
    words = target.split()
    return not (_BLOCKED & set(words)) and words[-1] not in _PREPOSITIONS


def plan(question):
    if not isinstance(question, str):
        return None
    normalized = normalize(question)
    if not normalized:
        return None

    stripped = _strip(normalized)
    legacy = origin_query.plan(stripped)
    if legacy is not None and legacy.get("target") is not None:
        return legacy

    for form in _FORMS:
        match = form.fullmatch(stripped)
        if match:
            target = match.group(1)
            if _valid(target):
                return origin_query.plan("what arises from " + target)
            break

    if _SEQUENCE.search(normalized):
        return dict(target=None,
                    probe=dict(anchors=["unmanifest", "consciousness", "primordial matter"],
                               cues=["proceeds", "flows", "produced"]))

    return origin_query.plan(question)
