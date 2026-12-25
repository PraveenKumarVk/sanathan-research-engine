"""Validate and index the prepared corpus without modifying original passages."""

import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

DEFAULT_CORPUS = Path(__file__).resolve().parents[1] / "hindu_scriptures_v1"
PARTITIONS = ("chunks_text.jsonl", "chunks_ocr.jsonl", "chunks_noncommercial.jsonl")
TOKENIZER = "porter unicode61"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def quality_flags(row, duplicate_reference=False):
    flags = []
    if row["quality"] == "ocr_unverified":
        flags.append("ocr_needs_scan_verification")
    if row["content_type"] != "translation":
        flags.append("mixed_or_secondary_content")
    if row["reference_granularity"] == "source_lines":
        flags.append("source_line_reference")
    if duplicate_reference:
        flags.append("duplicate_reference")
    return flags


def build_index(database, corpus=DEFAULT_CORPUS, include_ocr=False,
                include_noncommercial=False):
    corpus = Path(corpus)
    inputs = {name: (corpus / name).read_bytes() for name in ("manifest.json", "schema.json")}
    hashes = {name: digest(data) for name, data in inputs.items()}
    manifest = {item["source_id"]: item for item in json.loads(inputs["manifest.json"])}
    schema = json.loads(inputs["schema.json"])
    files = [PARTITIONS[0]]
    if include_ocr:
        files.append(PARTITIONS[1])
    if include_noncommercial:
        files.append(PARTITIONS[2])

    source_lines = {}
    counts = Counter()
    flags = Counter()
    duplicates = Counter()
    with closing(sqlite3.connect(database)) as connection, connection:
        # SQLite DDL is transactional only when a transaction is explicit.
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("DROP TABLE IF EXISTS passage_search")
        connection.execute("DROP TABLE IF EXISTS passages")
        connection.execute("DROP TABLE IF EXISTS index_metadata")
        connection.execute("CREATE TABLE index_metadata (metadata TEXT NOT NULL)")
        connection.execute("""
            CREATE TABLE passages (
                id TEXT PRIMARY KEY, source_id TEXT NOT NULL,
                work TEXT NOT NULL, reference TEXT NOT NULL,
                line_start INTEGER NOT NULL, line_end INTEGER NOT NULL,
                partition TEXT NOT NULL, record TEXT NOT NULL
            )
        """)
        connection.execute(f"""
            CREATE VIRTUAL TABLE passage_search USING fts5(
                id UNINDEXED, work, reference, text, tokenize='{TOKENIZER}'
            )
        """)
        for filename in files:
            checksum = hashlib.sha256()
            with (corpus / filename).open("rb") as stream:
                for line in stream:
                    checksum.update(line)
                    row = json.loads(line)
                    missing = set(schema["required"]) - row.keys()
                    if missing:
                        raise ValueError(f"Missing fields: {sorted(missing)}")
                    source = manifest[row["source_id"]]
                    for key in ("work", "translator", "edition", "source_file",
                                "source_url", "quality", "license", "collection", "language"):
                        if row[key] != source[key]:
                            raise ValueError(f"{row['id']}: inconsistent {key}")
                    if row["source_id"] not in source_lines:
                        raw = (corpus / source["source_file"]).read_bytes()
                        if digest(raw) != source["source_sha256"]:
                            raise ValueError(f"{row['source_id']}: source checksum mismatch")
                        source_lines[row["source_id"]] = raw.decode("utf-8").split("\n")
                    lines = source_lines[row["source_id"]]
                    start, end = row["line_start"], row["line_end"]
                    if not 1 <= start <= end <= len(lines):
                        raise ValueError(f"{row['id']}: invalid line range")
                    if ("\n".join(lines[start - 1:end]).strip() != row["text"]
                            or digest(row["text"].encode()) != row["text_sha256"]):
                        raise ValueError(f"{row['id']}: text verification failed")
                    connection.execute("INSERT INTO passages VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                       (row["id"], row["source_id"], row["work"],
                                        row["reference"], start, end, filename,
                                        json.dumps(row, ensure_ascii=False)))
                    connection.execute("INSERT INTO passage_search VALUES (?, ?, ?, ?)",
                                       (row["id"], row["work"], row["reference"], row["text"]))
                    counts[filename] += 1
                    flags.update(quality_flags(row))
                    if row["reference_granularity"] in ("verse", "sutra"):
                        duplicates[(row["source_id"], row["reference"])] += 1
            hashes[filename] = checksum.hexdigest()
        connection.execute("CREATE INDEX passage_location ON passages(source_id, line_start)")
        connection.execute("CREATE INDEX passage_reference ON passages(work COLLATE NOCASE, reference)")
        connection.execute("CREATE INDEX source_reference ON passages(source_id, reference)")
        metadata = {
            "passages": sum(counts.values()), "partitions": dict(counts),
            "quality_flags": dict(flags),
            "repeated_verse_or_sutra_references": sum(n > 1 for n in duplicates.values()),
            "input_sha256": hashes, "tokenizer": TOKENIZER,
            "sqlite_version": sqlite3.sqlite_version,
        }
        connection.execute("INSERT INTO index_metadata VALUES (?)",
                           (json.dumps(metadata, sort_keys=True),))
    return metadata
