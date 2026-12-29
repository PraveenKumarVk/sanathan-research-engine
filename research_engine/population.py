"""Populate a knowledge graph from every eligible passage in a built index."""

import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from . import entities, judgments, ontology, propositions, relations
from .corpus import PARTITIONS, TOKENIZER, digest, quality_flags
from .verify import Verifier


_LOCATION_FIELDS = ("source_id", "work", "reference", "line_start", "line_end")
_REFERENCE_GRANULARITIES = ("verse", "sutra")
_EDGE_FIELDS = ("id", "source_id", "passage_id", "relation", "review_status", "school")


def _read_index(database):
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        connection.execute("BEGIN")
        metadata_rows = connection.execute("SELECT metadata FROM index_metadata").fetchmany(2)
        if len(metadata_rows) != 1:
            raise ValueError("Expected exactly one index metadata row")
        metadata = json.loads(metadata_rows[0][0])
        if not isinstance(metadata, dict):
            raise ValueError("Invalid index metadata")

        indexed = {}
        for pid, *fields in connection.execute(
            "SELECT id, source_id, work, reference, line_start, line_end, partition, record "
            "FROM passages"
        ):
            if not isinstance(pid, str) or pid in indexed:
                raise ValueError(f"Invalid or duplicate index passage ID: {pid!r}")
            indexed[pid] = fields
    return metadata, indexed


def _canonical_json(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def _verify_partitions(corpus, metadata, indexed):
    hashes = metadata["input_sha256"]
    required = {"manifest.json", "schema.json", PARTITIONS[0]}
    if not isinstance(hashes, dict) or not required <= hashes.keys() <= required.union(PARTITIONS):
        raise ValueError("Invalid index input fingerprints")
    if digest((corpus / "schema.json").read_bytes()) != hashes["schema.json"]:
        raise ValueError("Corpus schema changed")

    rows = {}
    counts = Counter()
    flags = Counter()
    references = Counter()
    for partition in PARTITIONS:
        if partition not in hashes:
            continue
        checksum = hashlib.sha256()
        with (corpus / partition).open("rb") as stream:
            for line in stream:
                checksum.update(line)
                expected = json.loads(line)
                pid = expected["id"]
                fields = indexed.pop(pid, None)
                if fields is None:
                    raise ValueError(f"Missing index entry for {pid!r} in {partition}")
                *location, indexed_partition, record = fields
                row = json.loads(record)
                if (indexed_partition != partition
                        or location != [expected[key] for key in _LOCATION_FIELDS]
                        or _canonical_json(row) != _canonical_json(expected)):
                    raise ValueError(f"Index entry differs from {partition} for {pid!r}")
                rows[pid] = dict(row, partition=partition)
                counts[partition] += 1
                flags.update(quality_flags(row))
                if row["reference_granularity"] in _REFERENCE_GRANULARITIES:
                    references[row["source_id"], row["reference"]] += 1
        if checksum.hexdigest() != hashes[partition]:
            raise ValueError(f"Corpus partition changed: {partition}")
    if indexed:
        raise ValueError("Index contains passages absent from the fingerprinted partitions")

    expected_stats = dict(
        passages=len(rows), partitions=dict(counts), quality_flags=dict(flags),
        repeated_verse_or_sutra_references=sum(count > 1 for count in references.values()),
        tokenizer=TOKENIZER,
    )
    for key, expected in expected_stats.items():
        if _canonical_json(metadata[key]) != _canonical_json(expected):
            raise ValueError(f"Index metadata mismatch: {key}")
    return rows, references


def verified_passages(database, corpus):
    """Return index metadata, eligible rows, scan count and their source verifier."""
    passages = {}
    try:
        corpus = Path(corpus)
        metadata, indexed = _read_index(database)
        rows, references = _verify_partitions(corpus, metadata, indexed)
        verifier = Verifier(corpus, metadata)
        scanned = len(rows)
        for pid in sorted(rows):
            row = rows.pop(pid)
            repeated = (row["reference_granularity"] in _REFERENCE_GRANULARITIES
                        and references[row["source_id"], row["reference"]] > 1)
            row["quality_flags"] = quality_flags(row, repeated)
            if propositions._material_issue(row):
                continue
            verifier.check(row, row["text"])
            passages[pid] = row
    except (OSError, sqlite3.Error, KeyError, TypeError) as error:
        raise ValueError(f"Invalid index or corpus: {error}") from error
    return metadata, passages, scanned, verifier


def populate(database, corpus, votes=()):
    """Return a JSON-ready graph for the index at database, verified against corpus."""
    metadata, passages, scanned, verifier = verified_passages(database, corpus)
    mentions = {}
    records = []
    try:
        for pid, row in passages.items():
            mentions[pid] = ontology.senses(row["text"])
            records.extend(relations.extract(row, verifier))
    except (OSError, sqlite3.Error, KeyError, TypeError) as error:
        raise ValueError(f"Invalid index or corpus: {error}") from error

    records = judgments.reviewed(records, votes)
    edges = [
        dict(
            {field: record[field] for field in _EDGE_FIELDS},
            subject=entities.entity_id(record["subject"]),
            object=entities.entity_id(record["object"]),
        )
        for record in records if record["decision"] == "accept"
    ]
    return dict(index=metadata, scanned=scanned, skipped=scanned - len(passages),
                passages=passages, mentions=mentions, records=records, edges=edges)
