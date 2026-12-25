"""Command-line entry point."""

import argparse
import json
import sqlite3
from pathlib import Path

from .corpus import DEFAULT_CORPUS, build_index
from .report import render_html
from .workflow import study
from .audit import audit
from .notebook import save, history, replay_study
from .viewer import render_study
from .literature import import_papers, load_jsonl
from .retrieval import STRATEGIES, run_search


def evaluate(database, questions, limit, strategy="bm25"):
    results = []
    for line in Path(questions).read_text(encoding="utf-8").splitlines():
        question = json.loads(line)
        if question["expected_work"] is None:
            results.append({"query": question["query"], "status": "requires_claim_review"})
            continue
        hits = run_search(database, question["query"], limit=limit, neighbors=0,
                          strategy=strategy)["results"]
        rank = next((i for i, hit in enumerate(hits, 1)
                     if hit["passage"]["work"] == question["expected_work"]
                     and hit["passage"]["reference"].startswith(
                         question["expected_reference_prefix"])), None)
        results.append({"query": question["query"], "first_matching_rank": rank,
                        "ranked_ids": [hit["passage"]["id"] for hit in hits]})
        if "expected_ids" in question:
            results[-1]["expected_ids"] = question["expected_ids"]
    expected = [(r, pid) for r in results for pid in r.get("expected_ids", [])]
    metrics = {}
    if expected:
        missing = [pid for r, pid in expected if pid not in r["ranked_ids"]]
        metrics = {"anchor_recall": (len(expected) - len(missing)) / len(expected),
                   "anchors": len(expected), "missing_ids": missing}
    scored = [row for row in results if "first_matching_rank" in row]
    matched = sum(row["first_matching_rank"] is not None for row in scored)
    return {**metrics, "limit": limit, "strategy": strategy, "matched_questions": matched,
            "evaluated_questions": len(scored),
            "question_hit_rate": matched / len(scored) if scored else None,
            "results": results}


def replay(database, path, **inputs):
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved.get("kind") == "research":
        return replay_study(database, saved, **inputs)
    actual = run_search(database, **saved["request"])
    changed = sorted(key for key in set(saved) | set(actual)
                     if key not in saved or key not in actual or saved[key] != actual[key])
    return {"matched": not changed, "changed_sections": changed}


def main():
    parser = argparse.ArgumentParser(description="Scripture research evidence index")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("database")
    build.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    build.add_argument("--include-ocr", action="store_true")
    build.add_argument("--include-noncommercial", action="store_true")
    find = commands.add_parser("search")
    find.add_argument("database")
    find.add_argument("query", nargs="?", default="")
    find.add_argument("--work")
    find.add_argument("--reference")
    find.add_argument("--neighbors", type=int, default=1)
    output = find.add_mutually_exclusive_group()
    output.add_argument("--explain", action="store_true", help="Print replayable JSON with ranking steps")
    output.add_argument("--html", action="store_true", help="Print an offline HTML report")
    inspect = commands.add_parser("audit", help="Check research citations and alternative-reading fixtures")
    inspect.add_argument("database")
    inspect.add_argument("--questions", type=Path, default=DEFAULT_CORPUS.parent / "tests/anchors.jsonl")
    inspect.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    inspect.add_argument("--limit", type=int, default=10)
    assess = commands.add_parser("evaluate")
    assess.add_argument("database")
    assess.add_argument("--questions", type=Path,
                        default=DEFAULT_CORPUS / "research_questions.jsonl")
    for command in (find, assess):
        command.add_argument("--limit", type=int, default=10)
        command.add_argument("--strategy", choices=STRATEGIES, default="bm25")
    check = commands.add_parser("replay", help="Rerun a saved --explain trace and check for changes")
    check.add_argument("database")
    check.add_argument("trace", type=Path)
    research = commands.add_parser("research", help="Investigate a question on device")
    research.add_argument("database")
    research.add_argument("question")
    research.add_argument("--work")
    research.add_argument("--reference")
    research.add_argument("--limit", type=int, default=5)
    research.add_argument("--follow", type=int, choices=range(4), default=0)
    research.add_argument("--html", action="store_true")
    research.add_argument("--save", type=Path, help="Keep the JSON and HTML in a notebook directory")
    past = commands.add_parser("history")
    console = commands.add_parser("console", help="Run the interactive terminal notebook")
    console.add_argument("database")
    desktop = commands.add_parser("desktop", help="Open the local research notebook")
    desktop.add_argument("database")
    for command in (past, desktop, console):
        command.add_argument("--memory", type=Path, default=Path("notebook"))
    for command in (research, check, desktop, console):
        command.add_argument("--papers", type=Path, help="Local literature JSONL")
        command.add_argument("--reviews", type=Path, help="Attributed review JSONL")
        command.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    args = parser.parse_args()
    try:
        if args.command in ("research", "desktop", "console", "replay"):
            inputs = dict(papers=import_papers(args.papers), reviews=load_jsonl(args.reviews),
                          corpus=args.corpus)
        if args.command == "audit":
            result = audit(args.database, args.questions, args.limit, args.corpus)
        elif args.command == "history":
            result = history(args.memory)
        elif args.command == "console":
            from .desktop import terminal
            terminal(args.database, args.memory, inputs)
            return
        elif args.command == "desktop":
            from .desktop import launch
            launch(args.database, args.memory, inputs)
            return
        elif args.command == "research":
            result = study(args.database, args.question, work=args.work, reference=args.reference,
                           limit=args.limit, follow=args.follow, **inputs)
            if args.save:
                save(result, args.save)
            if args.html:
                print(render_study(result))
                return
        elif args.command == "build":
            result = build_index(args.database, args.corpus, args.include_ocr,
                                 args.include_noncommercial)
        elif args.command == "search":
            trace = run_search(args.database, args.query, work=args.work, reference=args.reference,
                               limit=args.limit, neighbors=args.neighbors, strategy=args.strategy)
            if args.html:
                print(render_html(trace))
                return
            result = trace if args.explain else trace["results"]
        elif args.command == "replay":
            result = replay(args.database, args.trace, **inputs)
        else:
            result = evaluate(args.database, args.questions, args.limit, args.strategy)
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.command == "replay" and not result["matched"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
