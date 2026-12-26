"""Persistent incremental Field Atlas storage."""

import sqlite3
from contextlib import contextmanager


@contextmanager
def session(path, passages, verifier):
    """Yield a state with records, votes and save(votes); commit on clean exit."""
    raise NotImplementedError("field_store.session is not implemented")
    yield


def merge_votes(saved, incoming):
    """Return saved votes plus new incoming votes, rejecting conflicts."""
    raise NotImplementedError("field_store.merge_votes is not implemented")
