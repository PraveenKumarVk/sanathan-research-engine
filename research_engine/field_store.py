"""Persistent incremental Field Atlas storage."""

import json
import sqlite3
from collections import defaultdict
from contextlib import closing, contextmanager
from copy import deepcopy

from . import adjudication, fieldwork
from .corpus import digest


_APPLICATION_ID = 0x4641544C  # FATL
_SCHEMA_VERSION = 1
_EXTRACTION_VERSION = 1

_SCHEMA = {
    "passages": """CREATE TABLE passages (
        id TEXT NOT NULL PRIMARY KEY, row_data TEXT NOT NULL,
        fingerprint TEXT NOT NULL, tail_id TEXT, checksum TEXT NOT NULL
    )""",
    "records": """CREATE TABLE records (
        id TEXT NOT NULL PRIMARY KEY, passage_id TEXT NOT NULL REFERENCES passages(id),
        position INTEGER NOT NULL, raw TEXT NOT NULL, evidence TEXT NOT NULL,
        effective TEXT NOT NULL
    )""",
    "votes": """CREATE TABLE votes (
        record_id TEXT NOT NULL REFERENCES records(id), reviewer TEXT NOT NULL,
        position INTEGER NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY (record_id, reviewer)
    )""",
}


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _fingerprint(*values):
    return digest(_json(values).encode("utf-8"))


def _open_schema(connection, path):
    application_id, = connection.execute("PRAGMA application_id").fetchone()
    version, = connection.execute("PRAGMA user_version").fetchone()
    schema = dict(connection.execute(
        "SELECT name, sql FROM sqlite_schema WHERE sql IS NOT NULL"
    ))
    if (application_id, version, schema) == (_APPLICATION_ID, _SCHEMA_VERSION, _SCHEMA):
        return
    if application_id or version or schema or path.stat().st_size:
        raise ValueError("Unrelated or incompatible Field Atlas database")

    for definition in _SCHEMA.values():
        connection.execute(definition)
    connection.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
    connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")


def _vote_key(vote):
    if not isinstance(vote, dict) or any(
        not isinstance(vote.get(field), str) or not vote[field].strip() for field in ("id", "reviewer")
    ):
        raise ValueError("Votes require a nonblank id and reviewer")
    return vote["id"], vote["reviewer"].strip()


def _checksum(pid, row_data, fingerprint, tail_id, records):
    return _fingerprint(pid, row_data, fingerprint, tail_id, [
        (record["id"], record["position"], record["raw"], record["evidence"]) for record in records
    ])


def _check_span(row, record):
    start, end, quote = record["start"], record["end"], record["quote"]
    text = row["text"]
    if (type(start) is not int or type(end) is not int
            or not 0 <= start < end <= len(text) or text[start:end] != quote):
        raise ValueError(f"Invalid cached quotation span for {row['id']!r}")


def _load(connection):
    passages = {row["id"]: dict(row) for row in connection.execute("SELECT * FROM passages")}
    records = {row["id"]: dict(row) for row in connection.execute(
        "SELECT * FROM records ORDER BY passage_id, position"
    )}
    votes = {(row["record_id"], row["reviewer"]): dict(row) for row in connection.execute(
        "SELECT * FROM votes ORDER BY position"
    )}

    by_passage = defaultdict(list)
    for entry in records.values():
        if entry["passage_id"] not in passages:
            raise ValueError("Cached record has no passage")
        by_passage[entry["passage_id"]].append(entry)

    raw_by_passage = {}
    for pid, entry in passages.items():
        items = by_passage[pid]
        if entry["checksum"] != _checksum(
            pid, entry["row_data"], entry["fingerprint"], entry["tail_id"], items
        ):
            raise ValueError(f"Corrupt cached passage {pid!r}")
        row = json.loads(entry["row_data"])
        if not isinstance(row, dict) or row.get("id") != pid or not isinstance(row.get("text"), str):
            raise ValueError(f"Invalid cached row for {pid!r}")
        raw = []
        for position, item in enumerate(items):
            record = json.loads(item["raw"])
            if (not isinstance(record, dict) or record.get("id") != item["id"]
                    or record.get("passage_id") != pid or item["position"] != position):
                raise ValueError(f"Invalid cached record for {pid!r}")
            _check_span(row, record)
            raw.append(record)
        tail_id = entry["tail_id"]
        if tail_id is not None and (not raw or raw[-1]["id"] != tail_id or raw[-1]["decision"] != "accept"):
            raise ValueError(f"Invalid cached tail for {pid!r}")
        raw_by_passage[pid] = raw

    saved_votes = []
    for position, (key, entry) in enumerate(votes.items()):
        vote = json.loads(entry["payload"])
        if _vote_key(vote) != key or entry["position"] != position:
            raise ValueError("Corrupt cached vote")
        saved_votes.append(vote)
    raw_records = [record for raw in raw_by_passage.values() for record in raw]
    for record in adjudication.apply(raw_records, saved_votes):
        entry = records.get(record["id"])
        if entry is None or entry["effective"] != _json(record):
            raise ValueError("Corrupt cached review data")
    return (passages, records, votes), by_passage, raw_by_passage, saved_votes


def _check_cached_records(row, records, verifier):
    for record in records:
        if _json(verifier.check(row, record["quote"])) != _json(record["checks"]):
            raise ValueError(f"Cached source verification differs for {row['id']!r}")


def _refresh(passages, verifier, cached, by_passage, raw_by_passage):
    predecessors = fieldwork.predecessor_ids(passages)
    tails = {}
    passage_entries = {}
    record_entries = {}
    records_by_passage = {}
    for pid in sorted(passages, key=lambda pid: (fieldwork._line_range(passages[pid]) or (0, 0), pid)):
        row = passages[pid]
        if not isinstance(row.get("text"), str):
            raise ValueError("Each passage must have text")
        row_data = _json(row)
        previous, previous_evidence = tails.get(predecessors[pid], (None, None))
        fingerprint = _fingerprint(_EXTRACTION_VERSION, row_data, previous_evidence)
        entry = cached.get(pid)
        if entry is not None and entry["fingerprint"] == fingerprint:
            if entry["row_data"] != row_data:
                raise ValueError(f"Cached row differs for {pid!r}")
            records = raw_by_passage[pid]
            _check_cached_records(row, records, verifier)
            tail_id = entry["tail_id"]
            tail = records[-1] if tail_id is not None else None
            entries = by_passage[pid]
        else:
            records, tail = fieldwork.extract_passage(row, verifier, previous)
            tail_id = tail["id"] if tail is not None else None
            entries = []
            row_fingerprint = digest(row_data.encode("utf-8"))
            for position, record in enumerate(records):
                # A linked record inherits the evidence its antecedent relied on.
                link = record.get("link")
                dependency = record_entries[link["previous_id"]]["evidence"] if link else None
                raw = _json(record)
                item = dict(id=record["id"], passage_id=pid, position=position, raw=raw,
                            evidence=_fingerprint(row_fingerprint, raw, dependency))
                entries.append(item)
                record_entries[item["id"]] = item
            entry = dict(id=pid, row_data=row_data, fingerprint=fingerprint, tail_id=tail_id,
                         checksum=_checksum(pid, row_data, fingerprint, tail_id, entries))

        passage_entries[pid] = entry
        records_by_passage[pid] = records
        record_entries.update((item["id"], item) for item in entries)
        if tail is not None:
            tails[pid] = tail, record_entries[tail_id]["evidence"]

    records = [record for pid in sorted(records_by_passage) for record in records_by_passage[pid]]
    return records, passage_entries, record_entries


def _sync(connection, table, keys, before, after, delete=False):
    if delete:
        where = " AND ".join(f"{column} = ?" for column in keys)
        connection.executemany(
            f"DELETE FROM {table} WHERE {where}",
            (tuple(before[key][column] for column in keys) for key in before if key not in after),
        )
        return

    changed = [row for key, row in after.items() if before.get(key) != row]
    if not changed:
        return
    columns = tuple(changed[0])
    placeholders = ", ".join("?" for column in columns)
    updates = ", ".join(f"{column} = excluded.{column}" for column in columns if column not in keys)
    connection.executemany(
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON CONFLICT ({', '.join(keys)}) DO UPDATE SET {updates}",
        (tuple(row[column] for column in columns) for row in changed),
    )


class _State:
    def __init__(self, records, votes):
        self._raw_records = records
        self.records = deepcopy(records)
        self.votes = deepcopy(votes)
        self._saved = None
        self._save_failed = False

    def save(self, votes):
        """Validate and stage votes and adjudicated records for commit."""
        if self._save_failed:
            raise ValueError("A failed save invalidated this Field Atlas session")
        try:
            effective = {record["id"]: _json(record) for record in adjudication.apply(self._raw_records, votes)}
            entries = {}
            for position, vote in enumerate(votes):
                rid, reviewer = _vote_key(vote)
                entries[rid, reviewer] = dict(
                    record_id=rid, reviewer=reviewer, position=position, payload=_json(vote)
                )
            self.votes = deepcopy(votes)
        except BaseException:
            self._save_failed = True
            self._saved = None
            raise
        self._saved = effective, entries


@contextmanager
def session(path, passages, verifier):
    """Yield raw records and retained votes, committing only a successful save."""
    try:
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE")
            _open_schema(connection, path)
            try:
                before, by_passage, raw_by_passage, saved_votes = _load(connection)
            except (KeyError, TypeError) as error:
                raise ValueError("Corrupt Field Atlas data") from error
            records, passage_entries, record_entries = _refresh(
                passages, verifier, before[0], by_passage, raw_by_passage,
            )
            votes = [
                vote for vote in saved_votes if vote["id"] in record_entries
                and before[1][vote["id"]]["evidence"] == record_entries[vote["id"]]["evidence"]
            ]
            state = _State(records, votes)
            yield state
            if state._saved is None:
                connection.rollback()
                return

            effective, vote_entries = state._saved
            record_entries = {
                rid: dict(entry, effective=effective[rid]) for rid, entry in record_entries.items()
            }
            tables = (
                ("passages", ("id",), before[0], passage_entries),
                ("records", ("id",), before[1], record_entries),
                ("votes", ("record_id", "reviewer"), before[2], vote_entries),
            )
            for table in reversed(tables):
                _sync(connection, *table, delete=True)
            for table in tables:
                _sync(connection, *table)
    except sqlite3.Error as error:
        raise ValueError(f"Invalid Field Atlas database: {error}") from error


def merge_votes(saved, incoming):
    """Return saved votes plus new incoming votes, rejecting conflicts."""
    merged = list(saved)
    saved_by_key = {}
    for vote in merged:
        key = _vote_key(vote)
        if saved_by_key.setdefault(key, vote) != vote:
            raise ValueError(f"Conflicting saved vote for {key!r}")

    seen = set()
    for vote in incoming:
        key = _vote_key(vote)
        if key in seen:
            raise ValueError(f"Duplicate incoming vote for {key!r}")
        seen.add(key)
        if key not in saved_by_key:
            merged.append(vote)
        elif vote != saved_by_key[key]:
            raise ValueError(f"Conflicting vote for {key!r}")
    return deepcopy(merged)
