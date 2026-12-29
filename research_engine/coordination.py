"""Split a sentence that coordinates exactly two simple clauses."""

import re

from . import clause, speech, propositions as p


_SEPARATOR = re.compile(r"(?:;\s*(?:and\b\s+)?|,\s*and\b\s+)", re.IGNORECASE)


def spans(text):
    """Return (start, end) pairs for two coordinated simple clauses, or []."""
    if not text.strip() or "?" in text or any(
        pattern.search(text)
        for pattern in (p._MARK, p._HEDGE, p._CONDITIONAL, p._REPORTED, speech._SPEECH_CUE)
    ):
        return []

    separators = list(_SEPARATOR.finditer(text))
    if len(separators) != 1:
        return []

    separator = separators[0]
    pairs = []
    for range_start, range_end in ((0, separator.start()), (separator.end(), len(text))):
        fragment = text[range_start:range_end]
        start = range_start + len(fragment) - len(fragment.lstrip())
        end = range_start + len(fragment.rstrip())
        if start >= end:
            return []

        analysis = clause.parse(text[start:end])
        if (
            analysis is None
            or not analysis["simple"]
            or analysis.get("kind") == "emanation"
            or analysis["left"].casefold() in speech._PRONOUNS
            or analysis["right"].casefold() in speech._PRONOUNS
        ):
            return []
        pairs.append((start, end))

    return pairs
