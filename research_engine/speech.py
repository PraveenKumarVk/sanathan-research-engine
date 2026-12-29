"""Identify quotation, grouping and explicit speakers for each sentence."""

import re

from .propositions import _MARK, _QUOTE_PAIRS, _context, _sentence_spans


_SPEECH_CUE = re.compile(
    r"\b(?P<name>[^\W\d_]+(?:[-‐‑'’][^\W\d_]+)*)\s+"
    r"(?i:said|says|spake|replied|answered|asked|spoke|objects|objected)\b\s*[:,]?\s*"
    rf"(?P<opener>[{re.escape(''.join(_QUOTE_PAIRS))}])?"
)
_PRONOUNS = frozenset("""
    i me you he him she her it we us they them thou thee ye someone somebody
    anyone anybody everyone everybody noone nobody one who whoever this that
    these those something anything everything nothing
""".split())


def _speaker(name):
    if name[0].isupper() and name.casefold() not in _PRONOUNS:
        return name
    return None


def contexts(text):
    """Return one context dict per sentence span of text."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")

    results = []
    scopes = []
    quote_closers = _QUOTE_PAIRS.values()
    open_speaker = None
    speaker_depth = 0

    for start, end in _sentence_spans(text):
        quote = text[start:end]
        body = quote
        in_quotation = any(scope in quote_closers for scope in scopes)
        speaker = open_speaker
        if any(scope in quote_closers for scope in scopes[speaker_depth:]):
            speaker = None

        prefix = _SPEECH_CUE.match(quote)
        explicit = False
        opener = -1
        if prefix:
            name = _speaker(prefix["name"])
            explicit = name is not None or prefix["name"].casefold() in _PRONOUNS
            if name is not None:
                body = quote[prefix.end():]
                if not in_quotation:
                    opener = prefix.start("opener")
            if explicit:
                speaker = None if in_quotation else name

        # A second speech cue can leave a sentence with multiple speakers.
        cue_start = prefix.end() if explicit else 0
        for cue in _SPEECH_CUE.finditer(quote, cue_start):
            if _speaker(cue["name"]) or cue["name"].casefold() in _PRONOUNS:
                speaker = None
                break

        # Observe each scope transition, including a close and reopen in one span.
        quoted = grouped = False
        cursor = 0
        for mark in _MARK.finditer(quote):
            mark_quoted, mark_grouped = _context(quote[cursor:mark.end()], scopes)
            quoted |= mark_quoted
            grouped |= mark_grouped
            cursor = mark.end()
            if len(scopes) < speaker_depth:
                open_speaker = None
                speaker_depth = 0
            if mark.start() == opener and scopes and scopes[-1] == _QUOTE_PAIRS[mark.group()]:
                open_speaker = name
                speaker_depth = len(scopes)
        tail_quoted, tail_grouped = _context(quote[cursor:], scopes)
        results.append(dict(
            start=start, end=end, quote=quote, speaker=speaker,
            quoted=quoted or tail_quoted or explicit, grouped=grouped or tail_grouped, body=body,
        ))

    return results
