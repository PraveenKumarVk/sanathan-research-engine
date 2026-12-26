"""Provisional, school-specific senses for key concepts. Glosses are editorial aids."""
from .rules import normalize, contains


def senses(text, school=""):
    """Return possible senses of concepts found in text, optionally for one school."""
    raise NotImplementedError("ontology.senses is not implemented")
