"""Recognise translator commentary that is not a source claim."""

import re


def is_note(text):
    """Return True when text is an editorial note about the translation."""
    normalized = ' '.join(text.casefold().split())
    return bool(re.search(
        r"\b(?:follows the commentator|is preceded by [^\W\d_]+ understood"
        r"|section contains many such sentences)\b",
        normalized,
    ))
