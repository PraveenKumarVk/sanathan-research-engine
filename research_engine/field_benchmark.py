"""Score Field Atlas extraction and reasoning on a labelled JSON fixture."""

import argparse
import json
import sys
from pathlib import Path

from . import adjudication, benchmark_metrics, fieldwork, reach, traces


_PASSAGE_STRINGS = {
    "id", "source_id", "work", "edition", "translator", "reference", "quality", "content_type", "text",
}
_PASSAGE_FIELDS = _PASSAGE_STRINGS | {"line_start", "line_end", "quality_flags"}
_EXTRACTION_RELATIONS = {"CAUSES", "PRECEDES", "PART_OF", "DEPENDS_ON", "IS_DISTINCT_FROM"}
_PROOF_RELATIONS = {"PRECEDES", "CAUSAL_PATH", "CAUSE_THEN_ORDER", "PART_OF_CAUSE"}
_TRIPLE = ("subject", "relation", "object")
_PROOF = ("source_id", "school", *_TRIPLE)
_DEFAULT = Path(__file__).resolve().parents[1] / "tests" / "field_gold.json"


def _nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def _span(start, end, text):
    return type(start) is int and type(end) is int and 0 <= start < end <= len(text)


class _FixtureVerifier:
    def check(self, row, quote):
        offset = row["text"].find(quote)
        if not quote.strip() or offset < 0:
            raise ValueError(f"Quote is absent from fixture passage {row['id']!r}")
        first = row["line_start"] + row["text"].count("\n", 0, offset)
        return dict(quote_start=first, quote_end=first + quote.count("\n"), transcription_match=True)


def _passages(value):
    if not isinstance(value, dict):
        raise ValueError("passages must be an object keyed by passage ID")
    for pid, row in value.items():
        if (
            not isinstance(row, dict) or row.keys() != _PASSAGE_FIELDS
            or not all(_nonblank(row[field]) for field in _PASSAGE_STRINGS)
            or row["id"] != pid
            or type(row["line_start"]) is not int or type(row["line_end"]) is not int
            or not 1 <= row["line_start"] <= row["line_end"]
            or not isinstance(row["quality_flags"], list)
            or not all(_nonblank(flag) for flag in row["quality_flags"])
        ):
            raise ValueError(f"Invalid passage {pid!r}")
    return value


def _extraction_labels(labels, passages):
    for label in labels:
        if not isinstance(label, list) or len(label) != 6:
            raise ValueError("Extraction labels must be six-element arrays")
        pid, start, end, subject, relation, obj = label
        if (
            not all(map(_nonblank, (pid, subject, relation, obj)))
            or pid not in passages or relation not in _EXTRACTION_RELATIONS
            or not _span(start, end, passages[pid]["text"])
        ):
            raise ValueError(f"Invalid extraction label {label!r}")
        yield tuple(label)


def _extract(passages):
    rows = {
        pid: dict(row, partition="chunks_ocr.jsonl" if row["quality"] == "ocr_unverified" else "chunks_text.jsonl")
        for pid, row in passages.items()
    }
    return [
        (record["passage_id"], record["start"], record["end"], *(record[field] for field in _TRIPLE))
        for record in fieldwork.extract_all(rows, _FixtureVerifier())
        if record["decision"] == "accept"
    ]


def _records(records, passages):
    if not isinstance(records, list):
        raise ValueError("records must be an array")
    sources = {}
    for record in records:
        if not isinstance(record, dict) or not all(
            _nonblank(record.get(field))
            for field in ("id", "passage_id", "source_id", "quote", "reference", "decision", "relation")
        ):
            raise ValueError("Invalid reasoning record")
        rid, pid = record["id"], record["passage_id"]
        if rid in sources or pid not in passages or record["source_id"] != passages[pid]["source_id"]:
            raise ValueError(f"Invalid or duplicate record reference for {rid!r}")
        text = passages[pid]["text"]
        start, end = record.get("start"), record.get("end")
        if not _span(start, end, text) or text[start:end] != record["quote"]:
            raise ValueError(f"Invalid quote span for record {rid!r}")
        if (
            record["decision"] not in ("accept", "reject", "defer")
            or record["relation"] not in _EXTRACTION_RELATIONS
            or "speaker" not in record
            or (record["speaker"] is not None and not _nonblank(record["speaker"]))
            or any(
                field not in record or (record[field] is not None and not _nonblank(record[field]))
                for field in ("subject", "object")
            )
        ):
            raise ValueError(f"Invalid evidence fields for record {rid!r}")
        sources[rid] = record["source_id"]
    return sources


def _reasoning_labels(labels, sources):
    for label in labels:
        if not isinstance(label, list) or len(label) != 6:
            raise ValueError("Reasoning labels must be six-element arrays")
        source, school, subject, relation, obj, steps = label
        if (
            not all(map(_nonblank, (source, school, subject, relation, obj)))
            or relation not in _PROOF_RELATIONS
            or not isinstance(steps, list) or len(steps) < 2
            or any(not _nonblank(step) or sources.get(step) != source for step in steps)
        ):
            raise ValueError(f"Invalid reasoning label {label!r}")
        yield (*label[:5], tuple(steps))


def _reason(passages, item):
    sources = _records(item["records"], passages)
    records = adjudication.apply(item["records"], item["votes"])
    edges = reach.measure(passages, records, len(passages))["edges"]
    proofs = traces.trace(edges, records)
    sources.update((edge["id"], edge["source_id"]) for edge in edges)
    predictions = [
        (*(proof[field] for field in _PROOF), tuple(proof["steps"]))
        for proof in proofs if len(proof["steps"]) > 1
    ]
    return predictions, sources


def run(data) -> dict:
    """Return separate multiset scores for accepted spans and multi-step proofs."""
    if not isinstance(data, dict) or data.keys() != {"extraction", "reasoning"}:
        raise ValueError("Benchmark must contain extraction and reasoning arrays")

    results = {}
    seen = set()
    for suite in ("extraction", "reasoning"):
        cases = data[suite]
        if not isinstance(cases, list):
            raise ValueError(f"{suite} must be an array")
        fields = {"case", "passages", "expected"}
        if suite == "reasoning":
            fields.update(("records", "votes"))
        expected, predicted = [], []
        for item in cases:
            if not isinstance(item, dict) or item.keys() != fields or not _nonblank(item["case"]):
                raise ValueError(f"Invalid {suite} case")
            name = item["case"]
            if name in seen:
                raise ValueError(f"Duplicate case {name!r}")
            seen.add(name)
            try:
                passages = _passages(item["passages"])
                labels = item["expected"]
                if not isinstance(labels, list):
                    raise ValueError("expected must be an array")
                if suite == "extraction":
                    predictions = _extract(passages)
                    normalized = _extraction_labels(labels, passages)
                else:
                    predictions, sources = _reason(passages, item)
                    normalized = _reasoning_labels(labels, sources)
                predicted.extend((name, *prediction) for prediction in predictions)
                expected.extend((name, *label) for label in normalized)
            except ValueError as error:
                raise ValueError(f"{name}: {error}") from error
        results[suite] = benchmark_metrics.score(expected, predicted)
    return results


def _json_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def _bad_constant(value):
    raise ValueError(f"Invalid JSON constant {value!r}")


def main(argv=None):
    """Read a benchmark file and print its scores as sorted JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=_DEFAULT)
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        return error.code

    try:
        data = json.loads(args.path.read_text(encoding="utf-8"), object_pairs_hook=_json_object,
                          parse_constant=_bad_constant)
        result = run(data)
    except (OSError, ValueError, RecursionError) as error:
        print(f"{parser.prog}: error: {error}", file=sys.stderr)
        return 2

    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
