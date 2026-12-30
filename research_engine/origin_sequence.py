"""Chains of consecutive origin and production records."""
from .rules import normalize

ARTICLES = ("a", "an", "the")
KINDS = ("origin", "production")


def _key(text):
    words = normalize(text or "").split()
    if words and words[0] in ARTICLES:
        words = words[1:]
    return " ".join(words)


def _scope(record):
    return (record.get("passage_id"), record.get("source_id"), record.get("speaker"), record.get("speech"))


def chains(records):
    if not records:
        return []
    found = []
    run, nodes, last = [], set(), None

    def flush():
        nonlocal run, nodes, last
        if len(run) >= 2:
            found.append(list(run))
        run, nodes, last = [], set(), None

    for index, record in enumerate(records):
        origin, result = _key(record.get("origin")), _key(record.get("result"))
        if (record.get("flags") or not origin or not result or origin == result
                or record.get("kind") not in KINDS):
            flush()
            continue
        start, end = record.get("start"), record.get("end")
        if last is not None:
            scope, prev_end, prev_result = last
            if (scope != _scope(record) or prev_end is None or start is None or prev_end > start
                    or prev_result != origin or result in nodes):
                flush()
        if not run:
            nodes = {origin}
        run.append(int(index))
        nodes.add(result)
        last = (_scope(record), end, result)
    flush()
    return found
