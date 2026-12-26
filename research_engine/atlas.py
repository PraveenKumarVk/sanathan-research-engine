"""Command line: python3 -m research_engine.atlas DATABASE [options]."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import discovery, evaluation, hypotheses, inference, population, workspace
from .corpus import DEFAULT_CORPUS, PARTITIONS


_SELECTORS = {"source_id", "school", "subject", "relation", "object"}


def _invalid_constant(value):
    raise ValueError(f"Invalid JSON constant {value}")


def _read_array(path):
    if path is None:
        return []
    try:
        items = json.loads(path.read_text(encoding="utf-8"), parse_constant=_invalid_constant)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
    if not isinstance(items, list):
        raise ValueError(f"{path}: expected a JSON array")
    return items


def _assess_queries(proofs, queries):
    results = []
    for index, query in enumerate(queries, 1):
        if not isinstance(query, dict) or query.keys() != _SELECTORS:
            raise ValueError(f"Query {index} must contain {', '.join(sorted(_SELECTORS))}")
        try:
            assessment = hypotheses.assess(proofs, **query)
        except ValueError as error:
            raise ValueError(f"Query {index}: {error}") from error
        results.append(dict(query=query, assessment=assessment))
    return results


def _resolve(path):
    try:
        return path.resolve()
    except RuntimeError as error:
        raise ValueError(f"Cannot resolve path: {path}") from error


def _html_target(args):
    target = _resolve(args.html)
    database = _resolve(args.database)
    manifest = args.corpus / "manifest.json"
    sources = json.loads(manifest.read_bytes())
    inputs = [
        args.database, args.votes, args.queries, args.heldout, args.ratings,
        args.corpus, manifest, args.corpus / "schema.json",
        *(args.corpus / name for name in PARTITIONS),
        *(args.corpus / source["source_file"] for source in sources),
        *(Path(f"{database}{suffix}") for suffix in ("-journal", "-wal", "-shm")),
    ]
    for path in inputs:
        if path is None:
            continue
        if target == _resolve(path):
            raise ValueError("HTML output must be distinct from all input paths")
        try:
            alias = target.samefile(path)
        except FileNotFoundError:
            continue
        if alias:
            raise ValueError("HTML output must be distinct from all input paths")
    return target


def _write_html(target, html):
    # Stage the report next to its destination so a failed write leaves it intact.
    with NamedTemporaryFile(dir=target.parent, mode="w", encoding="utf-8",
                            newline="\n", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(html)
            stream.close()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    """Run the atlas pipeline; return 0 on success."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="existing corpus index")
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS, help="indexed corpus directory")
    parser.add_argument("--votes", type=Path, help="JSON array of candidate review votes")
    parser.add_argument("--queries", type=Path, help="JSON array of hypothesis queries")
    parser.add_argument("--html", type=Path, help="offline HTML workspace destination")
    parser.add_argument("--heldout", type=Path, help="JSON array of held-out record IDs")
    parser.add_argument("--ratings", type=Path, help="JSON array of scholarly ratings (requires --heldout)")
    args = parser.parse_args(argv)

    try:
        if args.ratings is not None and args.heldout is None:
            raise ValueError("--ratings requires --heldout")
        votes = _read_array(args.votes)
        queries = _read_array(args.queries)
        heldout = _read_array(args.heldout)
        ratings = _read_array(args.ratings)

        graph = population.populate(_resolve(args.database), args.corpus, votes)
        proofs = inference.derive(graph["edges"])
        results = _assess_queries(proofs, queries)
        leads = discovery.questions(proofs)

        packet = None
        assessment = None
        if args.heldout is not None:
            packet = evaluation.packet(graph["records"], heldout)
            assessment = dict(packet=packet)
            if args.ratings is not None:
                assessment["score"] = evaluation.score(graph["records"], heldout, ratings)

        output = dict(graph=graph, proofs=proofs, results=results, leads=leads,
                      packet=packet, evaluation=assessment)
        payload = (json.dumps(output, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
        if args.html is not None:
            target = _html_target(args)
            _write_html(target, workspace.render(graph, proofs, results, leads))
    except (OSError, ValueError, KeyError, TypeError, IndexError, RecursionError) as error:
        message = " ".join(str(error).splitlines())
        parser.exit(2, f"{parser.prog}: error: {message}\n")

    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(payload)
    else:
        sys.stdout.write(payload.decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
