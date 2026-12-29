"""Validate a reserved field evaluation and print its scores."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .field_metrics import summarize
from .groups import components
from .panel import report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", metavar="RUN", type=Path)
    parser.add_argument("reserve", metavar="RESERVE", type=Path)
    parser.add_argument("ratings", metavar="RATINGS", type=Path)
    parser.add_argument("missed", metavar="MISSED", type=Path)
    args = parser.parse_args(argv)

    try:
        run, reserve, ratings, missed = (
            json.loads(path.read_text(encoding="utf-8"))
            for path in (args.run, args.reserve, args.ratings, args.missed)
        )
        if not isinstance(ratings, list) or not isinstance(missed, list):
            raise ValueError("Ratings and missed items must be JSON arrays")

        graph = run["graph"]
        index = json.dumps(graph["index"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        if reserve["index_sha256"] != hashlib.sha256(index.encode()).hexdigest():
            raise ValueError("Reserve digest does not match the graph index")

        groups = reserve["groups"]
        if not isinstance(groups, list):
            raise ValueError("Reserve groups must be a JSON array")
        passage_components = components(graph["passages"])
        reserved_passages = set()
        for group in groups:
            if not isinstance(group, list) or not group:
                raise ValueError("Each reserve group must be a nonempty JSON array")
            if tuple(group) != passage_components.get(group[0]):
                raise ValueError(f"Reserve group must match a sorted passage component: {group!r}")
            if reserved_passages.intersection(group):
                raise ValueError(f"Reserve group repeats passage IDs: {group!r}")
            reserved_passages.update(group)

        records = graph["records"]
        packet = run["evaluation"]["packet"]
        if not isinstance(records, list) or not isinstance(packet, list):
            raise ValueError("Graph records and the evaluation packet must be JSON arrays")

        candidate_ids = set()
        for record in records:
            if record["passage_id"] not in reserved_passages:
                continue
            record_id = record["id"]
            if record.get("reviews"):
                raise ValueError(f"Reserved record {record_id!r} already has reviews")
            if record_id in candidate_ids:
                raise ValueError(f"Duplicate reserved record ID {record_id!r}")
            candidate_ids.add(record_id)

        packet_ids = [item["id"] for item in packet]
        if len(packet_ids) != len(candidate_ids) or set(packet_ids) != candidate_ids:
            raise ValueError("The packet must contain each reserved candidate exactly once")
        if report(records, packet_ids, ratings)["packet"] != packet:
            raise ValueError("The evaluation packet does not match the panel report")

        scores = summarize(records, packet_ids, ratings, missed)
        print(json.dumps(scores, sort_keys=True))
    except (OSError, KeyError, TypeError, IndexError, AttributeError, ValueError) as error:
        print(f"{parser.prog}: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
