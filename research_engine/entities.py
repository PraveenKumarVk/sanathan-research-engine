"""Stable entity identifiers and graph edges for proposition records."""


def entity_id(text):
    raise NotImplementedError("entity_id is not implemented")


def edge(record, passage, study_id):
    raise NotImplementedError("edge is not implemented")
