"""Link consecutive accepted sentences through a shared or pronoun subject."""

from .terminology import resolve


def link(previous, current, across):
    """Return a continuity link dict from previous to current, or None."""
    raise NotImplementedError("continuity.link is not implemented")
