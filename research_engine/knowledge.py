"""Persistent knowledge graph stored in a separate SQLite database."""

import json
import sqlite3
from contextlib import closing
from itertools import groupby
from pathlib import Path

from . import annotation, entities
from .corpus import DEFAULT_CORPUS
from .proposition_reviews import apply_reviews
from .propositions import extract_propositions
from .research import canonical, fingerprint
from .rules import VOCABULARY
from .verify import Verifier


_SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS passages (
    id TEXT PRIMARY KEY,
    record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mentions (
    concept TEXT NOT NULL,
    work TEXT NOT NULL,
    passage_id TEXT NOT NULL REFERENCES passages(id),
    PRIMARY KEY (concept, work, passage_id)
);
CREATE TABLE IF NOT EXISTS claim_bodies (
    id TEXT PRIMARY KEY,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claim_versions (
    id TEXT NOT NULL REFERENCES claim_bodies(id),
    version TEXT NOT NULL,
    edge TEXT NOT NULL,
    studies TEXT NOT NULL,
    PRIMARY KEY (id, version)
);
"""


def _list(value, name):
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list")
    return value


def _string(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonblank string")
    return value


def _remember_passage(passages, row):
    pid = _string(row["id"], "Passage ID")
    _string(row["work"], "Passage work")
    flags = _list(row["quality_flags"], "Passage quality flags")
    if any(not isinstance(flag, str) for flag in flags):
        raise ValueError("Passage quality flags must be strings")
    encoded = canonical(row)
    if passages.setdefault(pid, encoded) != encoded:
        raise ValueError(f"Inconsistent passage {pid}")
    return pid


def _pilot_records(analysis, selected, question, verifier):
    if "propositions" not in analysis:
        return []
    supplied = _list(analysis["propositions"], "Propositions")
    reviews = [review for record in supplied
               for review in _list(record["reviews"], "Proposition reviews")]
    extracted = [record for row in selected.values()
                 for record in extract_propositions(row, verifier)]
    checked = apply_reviews(reviews, question, extracted)
    if canonical(checked) != canonical(supplied):
        raise ValueError("Propositions do not match verified extraction and reviews")
    return checked


def _mentions(graph, selected):
    for edge in _list(graph["edges"], "Graph edges"):
        if _string(edge["relation"], "Graph edge relation") != "MENTIONS":
            continue
        concept = _string(edge["target"], "Mention target")
        prefix, _, key = concept.partition(":")
        if prefix != "concept" or key not in VOCABULARY:
            raise ValueError(f"Unknown mention target {concept}")
        evidence = _list(edge["evidence"], "Mention evidence")
        if not evidence:
            raise ValueError("Mention requires evidence")
        for pid in evidence:
            if _string(pid, "Mention passage ID") not in selected:
                raise ValueError(f"Mention references unselected passage {pid}")
            yield concept, selected[pid]["work"], pid


def _prepare(study, annotations, corpus):
    if not isinstance(study, dict) or not isinstance(annotations, (list, tuple)):
        raise ValueError("Expected a study object and a sequence of annotations")
    study_id = fingerprint(study)
    runs = [study, *_list(study.get("followups", []), "Follow-ups")]
    passages, selected_passages, mentions, edges = {}, {}, set(), []
    for run in runs:
        if run["kind"] != "research":
            raise ValueError("Expected a research run")
        question = _string(run["request"]["question"], "Research question")
        analysis = run["analysis"]
        verifier = Verifier(corpus, run["index"])
        evidence = _list(run["evidence"], "Evidence")
        selected = {}
        for item in evidence:
            row = item["passage"]
            pid = _remember_passage(passages, row)
            if pid in selected:
                raise ValueError(f"Repeated selected passage {pid}")
            selected[pid] = row
            for context in _list(item["context"], "Evidence context"):
                _remember_passage(passages, context)
        verifier.check_records(evidence, run["index"])

        for item in evidence:
            if "quote" in item:
                quote = _string(item["quote"], "Evidence quote")
                checks = verifier.check(item["passage"], quote)
                if "checks" in item and canonical(item["checks"]) != canonical(checks):
                    raise ValueError("Evidence checks do not match verified quotation")

        for pid, row in selected.items():
            selected_passages[pid] = (row, verifier)
        mentions.update(_mentions(analysis["graph"], selected))
        for record in _pilot_records(analysis, selected, question, verifier):
            edge = entities.edge(record, selected[record["passage_id"]], study_id)
            if edge is not None:
                edges.append(edge)

    for entry in annotations:
        if not isinstance(entry, dict):
            raise ValueError("Annotation must be an object")
        pid = _string(entry.get("passage_id"), "Annotation passage ID")
        if pid not in selected_passages:
            raise ValueError(f"Annotation references unselected passage {pid}")
        row, verifier = selected_passages[pid]
        record = annotation.annotate(row, entry, verifier)
        edges.append(entities.edge(record, row, study_id))

    return study_id, passages, mentions, edges


def _store_edge(connection, edge, study_id):
    claim_id = edge["id"]
    version_edge = {key: value for key, value in edge.items() if key != "studies"}
    version = fingerprint(version_edge)
    body = {key: value for key, value in version_edge.items() if key != "school"}
    body["record"] = {key: value for key, value in edge["record"].items()
                      if key not in ("review_status", "reviews")}
    encoded_body = canonical(body)
    existing = connection.execute("SELECT body FROM claim_bodies WHERE id = ?", (claim_id,)).fetchone()
    if existing is None:
        connection.execute("INSERT INTO claim_bodies VALUES (?, ?)", (claim_id, encoded_body))
    elif existing[0] != encoded_body:
        raise ValueError(f"Inconsistent claim body {claim_id}")

    encoded_edge = canonical(version_edge)
    existing = connection.execute(
        "SELECT edge, studies FROM claim_versions WHERE id = ? AND version = ?",
        (claim_id, version),
    ).fetchone()
    if existing is None:
        connection.execute("INSERT INTO claim_versions VALUES (?, ?, ?, ?)",
                           (claim_id, version, encoded_edge, canonical([study_id])))
    else:
        saved_edge, saved_studies = existing
        if saved_edge != encoded_edge:
            raise ValueError(f"Inconsistent claim version {claim_id}")
        studies = sorted({study_id, *json.loads(saved_studies)})
        connection.execute("UPDATE claim_versions SET studies = ? WHERE id = ? AND version = ?",
                           (canonical(studies), claim_id, version))


def ingest(path, study, annotations=(), *, corpus=DEFAULT_CORPUS):
    """Verify and atomically import a study, its immediate follow-ups, and annotations."""
    try:
        study_id, passages, mentions, edges = _prepare(study, annotations, corpus)
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.executescript(_SCHEMA)
            for pid, record in passages.items():
                existing = connection.execute("SELECT record FROM passages WHERE id = ?", (pid,)).fetchone()
                if existing is None:
                    connection.execute("INSERT INTO passages VALUES (?, ?)", (pid, record))
                elif existing[0] != record:
                    raise ValueError(f"Inconsistent passage {pid}")
            connection.executemany(
                "INSERT INTO mentions VALUES (?, ?, ?) ON CONFLICT DO NOTHING", sorted(mentions)
            )
            for edge in edges:
                _store_edge(connection, edge, study_id)
    except (AttributeError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("Malformed study or annotation") from exc


def _confirmed_claims(history):
    for _, versions in groupby(history, key=lambda edge: edge["id"]):
        versions = list(versions)
        schools = {edge["school"] for edge in versions if edge["school"]}
        reviews = {fingerprint(review): review for edge in versions
                   for review in edge["record"]["reviews"]}
        if len(schools) > 1 or {review["decision"] for review in reviews.values()} != {"confirm"}:
            continue
        studies = sorted({study for edge in versions for study in edge["studies"]})
        record = dict(versions[0]["record"], review_status="confirmed",
                      reviews=[reviews[key] for key in sorted(reviews)])
        yield dict(versions[0], school=next(iter(schools), ""), record=record, studies=studies)


def snapshot(path):
    """Read one consistent, deterministically ordered view of the convention database."""
    result = dict(claims=[], history=[], mentions=[], passages={})
    if not Path(path).exists():
        return result
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("BEGIN")
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'claim_versions'"
        ).fetchone() is None:
            return result
        result["passages"] = {pid: json.loads(record) for pid, record in connection.execute(
            "SELECT id, record FROM passages ORDER BY id"
        )}
        result["mentions"] = [
            dict(concept=concept, work=work, passage_id=pid)
            for concept, work, pid in connection.execute(
                "SELECT concept, work, passage_id FROM mentions ORDER BY concept, work, passage_id"
            )
        ]
        result["history"] = [dict(json.loads(edge), studies=json.loads(studies))
                             for edge, studies in connection.execute(
                                 "SELECT edge, studies FROM claim_versions ORDER BY id, version"
                             )]
    result["claims"] = list(_confirmed_claims(result["history"]))
    return result
