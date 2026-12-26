"""Command line: python3 -m research_engine.field_atlas DATABASE [options]."""

import argparse
import json
import sys
from pathlib import Path

from . import adjudication, challenges, fieldwork, interview, panel, population, reach, traces
from .atlas import _read_array, _resolve
from .corpus import DEFAULT_CORPUS
from .verify import Verifier


def main(argv=None):
    """Run the Field Atlas and return the command's exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="existing corpus index")
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS, help="indexed corpus directory")
    parser.add_argument("--votes", type=Path, help="JSON array of candidate review votes")
    parser.add_argument("--reviewer", help="reviewer name for interactive review (requires --school)")
    parser.add_argument("--school", help="school for interactive review (requires --reviewer)")
    parser.add_argument("--heldout", type=Path, help="JSON array of held-out record IDs")
    parser.add_argument("--ratings", type=Path, help="JSON array of scholarly ratings (requires --heldout)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        return error.code

    try:
        if args.reviewer is not None or args.school is not None:
            if not ((args.reviewer or "").strip() and (args.school or "").strip()):
                raise ValueError("--reviewer and --school must be supplied together with nonblank names")
        if args.ratings is not None and args.heldout is None:
            raise ValueError("--ratings requires --heldout")

        votes = _read_array(args.votes)
        heldout = _read_array(args.heldout)
        ratings = _read_array(args.ratings) if args.ratings is not None else None

        baseline = population.populate(_resolve(args.database), args.corpus)
        index, passages, scanned = baseline["index"], baseline["passages"], baseline["scanned"]
        verifier = Verifier(args.corpus, index)
        extracted = [record for pid in sorted(passages) for record in fieldwork.extract(passages[pid], verifier)]
        records = adjudication.apply(extracted, votes)

        if args.reviewer is not None:
            queue = records
            if args.heldout is not None:
                packet = panel.report(records, heldout, ratings)["packet"]
                reserved = {item["passage_id"] for item in packet}
                queue = [record for record in records if record["passage_id"] not in reserved]
            votes = interview.review(queue, passages, votes, args.reviewer, args.school, sys.stdin, sys.stderr)
            records = adjudication.apply(extracted, votes)

        graph = dict(index=index, passages=passages, records=records, **reach.measure(passages, records, scanned))
        proofs = traces.trace(graph["edges"], records)
        hypotheses = challenges.search(proofs, records)
        evaluation = panel.report(records, heldout, ratings) if args.heldout is not None else None
        output = dict(graph=graph, votes=votes, proofs=proofs, hypotheses=hypotheses, evaluation=evaluation)
        payload = (json.dumps(output, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError) as error:
        message = " ".join(str(error).splitlines())
        print(f"{parser.prog}: error: {message}", file=sys.stderr)
        return 2

    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(payload)
    else:
        sys.stdout.write(payload.decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
