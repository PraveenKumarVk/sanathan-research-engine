"""Command line: python3 -m research_engine.field_atlas DATABASE [options]."""

import argparse
import json
import sys
from collections import defaultdict
from contextlib import ExitStack, contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from . import adjudication, challenges, field_dashboard, field_store, fieldwork, interview
from . import panel, population, reach, traces
from .atlas import _read_array, _resolve
from .corpus import DEFAULT_CORPUS, PARTITIONS


def _sidecars(database):
    return [Path(f"{database}{suffix}") for suffix in ("-journal", "-wal", "-shm")]


def _path_keys(path):
    resolved = _resolve(path)
    yield resolved
    try:
        info = resolved.stat()
    except FileNotFoundError:
        return
    yield info.st_dev, info.st_ino


def _check_output_paths(args, database, verifier, store, html):
    root = verifier.root
    inputs = [
        database, *_sidecars(database), args.votes, args.heldout, args.ratings,
        root, root / "manifest.json", root / "schema.json", *(root / name for name in PARTITIONS),
        *(root / source["source_file"] for source in verifier.manifest.values()),
    ]
    occupied = {key for path in inputs if path is not None for key in _path_keys(path)}
    outputs = ([store, *_sidecars(store)] if store is not None else []) + [html]
    for path in outputs:
        if path is None:
            continue
        keys = set(_path_keys(path))
        if occupied & keys:
            raise ValueError(f"Output path aliases an input or another output: {path}")
        occupied.update(keys)


@contextmanager
def _publish_html(target, html):
    # Keep the previous page until the store transaction has committed.
    with TemporaryDirectory(dir=target.parent) as directory:
        staged = Path(directory) / "report"
        backup = Path(directory) / "previous"
        staged.write_text(html, encoding="utf-8", newline="\n")
        had_previous = target.exists()
        if had_previous:
            if not target.is_file():
                raise ValueError(f"HTML output is not a regular file: {target}")
            backup.hardlink_to(target)
        staged.replace(target)
        try:
            yield
        except BaseException:
            if had_previous:
                backup.replace(target)
            else:
                target.unlink()
            raise


def _reserved_passages(records, packet):
    reserved = {item["passage_id"] for item in packet}
    by_passage = defaultdict(list)
    successors = defaultdict(list)
    for record in records:
        by_passage[record["passage_id"]].append(record["id"])
        if link := record.get("link"):
            successors[link["previous_id"]].append(record)

    pending = [rid for pid in reserved for rid in by_passage[pid]]
    visited = set()
    while pending:
        rid = pending.pop()
        if rid in visited:
            continue
        visited.add(rid)
        for successor in successors[rid]:
            pid = successor["passage_id"]
            # Shared links carry context onward. A pronoun relying on that
            # context also reserves every record in its own passage.
            if successor["link"]["kind"] == "pronoun" and pid not in reserved:
                reserved.add(pid)
                pending.extend(by_passage[pid])
            pending.append(successor["id"])
    return reserved


def _result(args, index, passages, scanned, extracted, votes, heldout, ratings):
    records = adjudication.apply(extracted, votes)
    evaluation = panel.report(records, heldout, ratings) if args.heldout is not None else None
    reserved = _reserved_passages(records, evaluation["packet"]) if evaluation else set()
    for record in records:
        if record["reviews"] and record["passage_id"] in reserved:
            raise ValueError(f"Record {record['id']!r} already has reviews in a reserved passage")

    if args.reviewer is not None:
        queue = [record for record in records if record["passage_id"] not in reserved]
        votes = interview.review(queue, passages, votes, args.reviewer, args.school, sys.stdin, sys.stderr)
        records = adjudication.apply(extracted, votes)
        if evaluation is not None:
            evaluation = panel.report(records, heldout, ratings)

    graph = dict(index=index, passages=passages, records=records, **reach.measure(passages, records, scanned))
    proofs = traces.trace(graph["edges"], records)
    hypotheses = challenges.search(proofs, records)
    return dict(graph=graph, votes=votes, proofs=proofs, hypotheses=hypotheses, evaluation=evaluation), reserved


def main(argv=None):
    """Run the Field Atlas and return the command's exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="existing corpus index")
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS, help="indexed corpus directory")
    parser.add_argument("--votes", type=Path, help="JSON array of candidate review votes")
    parser.add_argument("--store", type=Path, help="persistent Field Atlas database")
    parser.add_argument("--html", type=Path, help="offline HTML dashboard destination")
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

        database = _resolve(args.database)
        index, passages, scanned, verifier = population.verified_passages(database, args.corpus)
        store = _resolve(args.store) if args.store is not None else None
        html = _resolve(args.html) if args.html is not None else None
        if store is not None or html is not None:
            _check_output_paths(args, database, verifier, store, html)

        session = field_store.session(store, passages, verifier) if store is not None else nullcontext()
        with ExitStack() as publication, session as state:
            if state is None:
                extracted = fieldwork.extract_all(passages, verifier)
            else:
                extracted = state.records
                votes = field_store.merge_votes(state.votes, votes)
            output, reserved = _result(args, index, passages, scanned, extracted, votes, heldout, ratings)
            payload = (json.dumps(output, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
            if state is not None:
                state.save(output["votes"])
            if html is not None:
                publication.enter_context(_publish_html(html, field_dashboard.render(output, reserved=reserved)))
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
