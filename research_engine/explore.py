"""Run a local study and build a standalone knowledge graph report."""
import argparse
import sqlite3
from pathlib import Path

from . import comparison, conflicts, explorer, knowledge, literature, proofs, recurrence, workflow


def _path_identity(path):
    try:
        resolved = path.resolve()
    except RuntimeError as exc:
        raise ValueError(f"Cannot resolve path: {path}") from exc
    try:
        stat = resolved.stat()
    except FileNotFoundError:
        return {resolved}
    return {resolved, (stat.st_dev, stat.st_ino)}


def _check_paths(database, graph, output, optional_inputs):
    protected = set()
    for path in [database, *optional_inputs]:
        if path is not None:
            protected.update(_path_identity(path))

    # SQLite manages these files alongside the resolved database paths.
    for suffix in ("-journal", "-wal", "-shm"):
        protected.update(_path_identity(Path(f"{database.resolve()}{suffix}")))

    graph_paths = _path_identity(graph)
    for suffix in ("-journal", "-wal", "-shm"):
        graph_paths.update(_path_identity(Path(f"{graph.resolve()}{suffix}")))
    if graph_paths & protected:
        raise ValueError("The graph database and its SQLite sidecars must be distinct from input files")
    if _path_identity(output) & (protected | graph_paths):
        raise ValueError("The output path must be distinct from the input files and graph database")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="existing corpus index")
    parser.add_argument("graph", type=Path, help="persistent SQLite graph database")
    parser.add_argument("question")
    parser.add_argument("--output", type=Path, required=True, help="standalone HTML report path")
    parser.add_argument("--follow", type=int, default=0, help="follow-up budget (0–3, default 0)")
    parser.add_argument("--limit", type=int, default=5, help="passages per search (1–20, default 5)")
    parser.add_argument("--work", help="restrict searches to this work")
    parser.add_argument("--reference", help="prioritize this reference in the main search")
    parser.add_argument("--reviews", type=Path, help="local review JSONL")
    parser.add_argument("--annotations", type=Path, help="local manual annotation JSONL")
    parser.add_argument("--papers", type=Path, help="local bibliography JSONL")
    parser.add_argument("--comparisons", type=Path, help="local comparison review JSONL")
    args = parser.parse_args(argv)

    try:
        optional_inputs = (args.reviews, args.annotations, args.papers, args.comparisons)
        _check_paths(args.database, args.graph, args.output, optional_inputs)
        reviews = literature.load_jsonl(args.reviews)
        annotations = literature.load_jsonl(args.annotations)
        papers = literature.import_papers(args.papers)
        entries = literature.load_jsonl(args.comparisons)
        study = workflow.study(args.database, args.question, limit=args.limit, work=args.work,
                               reference=args.reference, follow=args.follow, reviews=reviews, papers=papers)
        knowledge.ingest(args.graph, study, annotations)
        graph = knowledge.snapshot(args.graph)
        derived = proofs.derive(graph["claims"])
        potential_conflicts = conflicts.conflicts(derived)
        patterns = recurrence.patterns(graph)
        comparisons = comparison.compare(graph["claims"], papers, entries)
        html = explorer.render(study, graph, derived, potential_conflicts, patterns, comparisons)
        # A newly created graph can reveal an alias on a case-insensitive filesystem.
        _check_paths(args.database, args.graph, args.output, optional_inputs)
        args.output.write_text(html, encoding="utf-8")
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    except (KeyError, TypeError, IndexError, RecursionError) as exc:
        parser.error(f"Malformed input: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
