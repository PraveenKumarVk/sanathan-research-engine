"""Command line: python3 -m research_engine.field_atlas DATABASE [options]."""

import argparse
import json
import sys
from collections import defaultdict
from contextlib import ExitStack, contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from . import adjudication, challenges, field_dashboard, field_store, fieldwork, interview
from . import groups, occurrences, panel, population, reach, traces
from .atlas import _read_array, _resolve
from .corpus import DEFAULT_CORPUS, PARTITIONS, digest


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
        database, *_sidecars(database), args.votes, args.heldout, args.ratings, args.reserve,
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


def _read_reserve(path, index, components):
    if path is None:
        return set()

    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Duplicate reserve field")
        return fields

    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or data.keys() != {"index_sha256", "groups"}:
        raise ValueError("Reserve must contain exactly index_sha256 and groups")
    canonical = json.dumps(index, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if data["index_sha256"] != digest(canonical.encode("utf-8")):
        raise ValueError("Reserve index_sha256 does not match the index")
    if not isinstance(data["groups"], list):
        raise ValueError("Reserve groups must be a list")

    reserved = set()
    for group in data["groups"]:
        if not isinstance(group, list) or not group or not all(isinstance(pid, str) for pid in group):
            raise ValueError("Each reserve group must be a nonempty list of passage IDs")
        if tuple(sorted(group)) != components.get(group[0]):
            raise ValueError(f"Reserve group must match the full overlap component for {group[0]!r}")
        if reserved.intersection(group):
            raise ValueError(f"Duplicate reserve group for {group[0]!r}")
        reserved.update(group)
    return reserved


def _reserved_passages(records, selected, components):
    if not selected:
        return set()
    by_passage = defaultdict(list)
    successors = defaultdict(list)
    for record in records:
        by_passage[record["passage_id"]].append(record["id"])
        if link := record.get("link"):
            successors[link["previous_id"]].append(record)

    reserved = {pid for seed in selected for pid in components[seed]}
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
                for member in components[pid]:
                    reserved.add(member)
                    pending.extend(by_passage[member])
            pending.append(successor["id"])
    return reserved


def _aliases(extracted, projected):
    raw = {record["id"]: record for record in extracted}
    aliases = {}
    fields = ("quote", "decision", "subject", "relation", "object", "speaker", "modality", "polarity")
    for record in projected:
        if members := record.get("occurrences"):
            # A conflicting projection retains its evidence IDs for display,
            # but those IDs cannot transfer reviews or evaluation labels.
            signature = tuple(record.get(field) for field in fields)
            safe = all(tuple(raw[item["id"]].get(field) for field in fields) == signature for item in members)
            aliases.update((item["id"], record["id"] if safe else None)
                           for item in members if item["id"] != record["id"])
    return aliases


def _representative_id(rid, aliases):
    if not isinstance(rid, str):
        raise ValueError("Record IDs must be strings")
    representative = aliases.get(rid, rid)
    if representative is None:
        raise ValueError(f"Conflicting interpretations prevent transferring alias {rid!r}")
    return representative


def _review_votes(votes, aliases):
    normalized = {}
    for vote in votes:
        item = dict(vote, id=_representative_id(vote["id"], aliases))
        key = item["id"], item["reviewer"].strip()
        if normalized.setdefault(key, item) != item:
            raise ValueError(f"Conflicting votes for record {key[0]!r} by {key[1]!r}")
    return list(normalized.values())


def _result(args, index, passages, scanned, extracted, projected, votes, heldout, ratings, selected, components):
    aliases = _aliases(extracted, projected)
    heldout = [_representative_id(rid, aliases) for rid in heldout]
    if ratings is not None:
        ratings = [
            dict(rating, id=_representative_id(rating.get("id"), aliases))
            if isinstance(rating, dict) else rating for rating in ratings
        ]
    review_votes = _review_votes(votes, aliases)
    records = adjudication.apply(projected, review_votes)
    evaluation = panel.report(records, heldout, ratings) if args.heldout is not None else None
    citations = {record["id"]: record["occurrences"] for record in projected if "occurrences" in record}
    if evaluation is not None:
        for item in evaluation["packet"]:
            selected.add(item["passage_id"])
            selected.update(link["passage_id"] for link in citations.get(item["id"], ()))
    # Collapse may rewrite or remove links. Follow all original dependencies.
    reserved = _reserved_passages(extracted, selected, components)
    blocked = {
        record["id"] for record in projected if record["passage_id"] in reserved
        or any(link["passage_id"] in reserved for link in citations.get(record["id"], ()))
    }
    for vote in review_votes:
        if vote["id"] in blocked:
            raise ValueError(f"Record {vote['id']!r} already has reviews in a reserved passage")

    if args.reviewer is not None:
        queue = [record for record in records if record["id"] not in blocked]
        updated = interview.review(
            queue, passages, review_votes, args.reviewer, args.school, sys.stdin, sys.stderr,
            review_deferred=args.review_deferred,
        )
        # Persist legacy votes against their original passage evidence.
        votes = votes + updated[len(review_votes):]
        records = adjudication.apply(projected, updated)
        if evaluation is not None:
            evaluation = panel.report(records, heldout, ratings)

    graph = dict(index=index, passages=passages, records=records, **reach.measure(passages, records, scanned))
    proofs = traces.trace(graph["edges"], records)
    cited = [item for proof in proofs for item in proof["evidence"]]
    if evaluation is not None:
        cited.extend(evaluation["packet"])
    for item in cited:
        rid = item.get("original_id", item.get("id"))
        if rid in citations:
            item["occurrences"] = citations[rid]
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
    parser.add_argument("--review-deferred", action="store_true",
                        help="offer deferred records for correction (requires --reviewer and --school)")
    parser.add_argument("--heldout", type=Path, help="JSON array of held-out record IDs")
    parser.add_argument("--ratings", type=Path, help="JSON array of scholarly ratings (requires --heldout)")
    parser.add_argument("--reserve", type=Path, help="JSON file of reserved passage groups")
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        return error.code

    try:
        if args.review_deferred or args.reviewer is not None or args.school is not None:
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
        components = groups.components(passages) if args.reserve is not None or heldout else {}
        selected = _read_reserve(args.reserve, index, components)

        session = field_store.session(store, passages, verifier) if store is not None else nullcontext()
        with ExitStack() as publication, session as state:
            extracted = fieldwork.extract_all(passages, verifier) if state is None else state.records
            votes = field_store.merge_votes(state.votes if state is not None else [], votes)
            projected = occurrences.collapse(extracted, passages, verifier)
            output, reserved = _result(
                args, index, passages, scanned, extracted, projected, votes, heldout, ratings, selected, components,
            )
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
