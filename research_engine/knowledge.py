"""Persistent knowledge graph stored in a separate SQLite database."""
from .corpus import DEFAULT_CORPUS


def ingest(path, study, annotations=(), *, corpus=DEFAULT_CORPUS):
    raise NotImplementedError("ingest is not implemented")


def snapshot(path):
    raise NotImplementedError("snapshot is not implemented")
