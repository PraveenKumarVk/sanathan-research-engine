"""Milestone 1 development run: score all 30 development questions and write a pending review worksheet.

Run from the project root:

    python3 scripts/m1_development.py

Each study sees only its question. Labels are used for scoring after the searches finish.
Completed human judgments belong in a separate JSONL file, never in examples/m1_review.json.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_engine import origin_metrics  # noqa: E402
from research_engine.corpus import build_index  # noqa: E402
from research_engine.workflow import study  # noqa: E402

CASES = ROOT / "tests" / "origin_development.json"
PREVIOUS = ROOT / "examples" / "origin_after.json"
RESULTS = ROOT / "examples" / "m1_results.json"
REVIEW = ROOT / "examples" / "m1_review.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def worksheet(cases, runs):
    """One pending item per selected record, in case order and record order."""
    items = []
    for case, run in zip(cases, runs):
        analysis = run["analysis"]
        report = analysis.get("origins")
        records = report["records"] if report else []
        rows = analysis.get("origin_reviews", [])
        if len(rows) != len(records):
            raise ValueError(f"{case['id']}: origin_reviews does not align with records")
        for record, row in zip(records, rows):
            items.append(dict(case_id=case["id"], question=case["question"], meaning_id=row["meaning_id"],
                              record=record, reviewer="", version="", decision="", note=""))
    return dict(status="pending", items=items)


def main():
    cases = read(CASES)
    previous = read(PREVIOUS)["cases"]
    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / "index.db"
        build_index(database)
        runs = [study(database, case["question"], limit=5, work=None, reference=None, follow=0)
                for case in cases]
    result = origin_metrics.score(cases, runs, previous)
    sheet = worksheet(cases, runs)
    write(RESULTS, result)
    write(REVIEW, sheet)
    totals = result["totals"]
    print(f"found {totals['found']}/{totals['expected']}, counter {totals['counter_found']}/"
          f"{totals['counter_expected']}, duplicates {totals['duplicates']}, "
          f"abstentions {totals['abstentions']}, review items {len(sheet['items'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
