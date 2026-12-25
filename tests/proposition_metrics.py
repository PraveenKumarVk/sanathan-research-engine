"""Score proposition extraction on the local temporal evaluation fixture."""
import json
from collections import Counter
from pathlib import Path

from research_engine.propositions import extract_propositions

FIXTURE = Path(__file__).with_name("temporal_eval.jsonl")


def _key(record):
    return record["subject"], record["object"], record["start"], record["end"]


def score(cases, extract):
    """Return exact-match LATER_THAN metrics by observed passage group."""
    groups = {}
    for case in cases:
        row = case["row"]
        if row.get("quality") == "ocr_unverified" or row.get("partition") == "chunks_ocr.jsonl":
            group = "ocr"
        elif row.get("content_type") != "translation":
            group = "mixed"
        else:
            group = "digital"

        records = list(extract(row))
        decisions = Counter(record["decision"] for record in records)
        expected = Counter(_key(record) for record in case["expected"])
        predicted = Counter(
            _key(record)
            for record in records
            if record["decision"] == "accept" and record["relation"] == "LATER_THAN"
        )
        matches = (expected & predicted).total()

        counts = groups.setdefault(group, dict(cases=0, tp=0, fp=0, fn=0, abstentions=0))
        counts["cases"] += 1
        counts["tp"] += matches
        counts["fp"] += predicted.total() - matches
        counts["fn"] += expected.total() - matches
        if decisions["defer"] and not decisions["accept"]:
            counts["abstentions"] += 1

    for counts in groups.values():
        tp = counts["tp"]
        predictions = tp + counts["fp"]
        positives = tp + counts["fn"]
        counts["precision"] = tp / predictions if predictions else None
        counts["recall"] = tp / positives if positives else None

    return {"LATER_THAN": dict(sorted(groups.items()))}


def main():
    """Print fixture scores using a synthetic quote-checking verifier."""

    class FixtureVerifier:
        def check(self, row, quote):
            if not quote or quote not in row["text"]:
                raise ValueError("Quote is empty or absent from the fixture passage")
            return {}

    verifier = FixtureVerifier()
    with FIXTURE.open(encoding="utf-8") as fixture:
        cases = (json.loads(line) for line in fixture if line.strip())
        result = score(cases, lambda row: extract_propositions(row, verifier))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
