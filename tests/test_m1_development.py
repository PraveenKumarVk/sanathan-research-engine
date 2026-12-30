"""Milestone 1: all 30 development questions on one shared temporary default index.

The fixture runs each study once from the question alone. Labels never reach the search. Live retrieval checks use only
evidence, the development labels and the historical snapshot. Saved artifacts are read inside test_saved_results only.
"""
import json
from pathlib import Path

import pytest

from research_engine.corpus import build_index

ROOT = Path(__file__).resolve().parents[1]
ABSTAIN = ["D11", "D18", "D29"]


def read(*parts):
    return json.loads(ROOT.joinpath(*parts).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    from research_engine.workflow import study
    cases = read("tests", "origin_development.json")
    previous = read("examples", "origin_after.json")["cases"]
    database = tmp_path_factory.mktemp("m1_development") / "index.db"
    build_index(database)
    runs = [study(database, case["question"], limit=5, work=None, reference=None, follow=0) for case in cases]
    return dict(cases=cases, previous=previous, runs=runs, database=database)


def ids_of(run):
    return [item["passage"]["id"] for item in run["evidence"]]


def proposed_of(run):
    return list(run["analysis"].get("origins", {}).get("proposed", []))


def test_live_retrieval(live):
    cases, previous, runs = live["cases"], live["previous"], live["runs"]
    assert len(cases) == len(runs) == 30
    after = {row["id"]: row for row in previous}
    assert [case["id"] for case in cases] == [row["id"] for row in previous]
    found = expected = 0
    counter_hits = {}
    for case, run in zip(cases, runs):
        assert run["request"]["question"] == case["question"]
        assert run["request"]["work"] is None and run["request"]["reference"] is None
        assert run["request"]["limit"] == 5 and run["request"]["follow"] == 0
        ids = ids_of(run)
        assert len(ids) == len(set(ids)), f'{case["id"]} lists a passage twice'
        wanted, counter = set(case["expected_ids"]), set(case["counter_ids"])
        assert not wanted & counter
        hits = wanted & set(ids)
        old = wanted & set(after[case["id"]]["ids"])
        assert old <= hits, f'{case["id"]} lost {sorted(old - hits)}'
        found += len(hits)
        expected += len(wanted)
        counter_hits[case["id"]] = sorted(counter & set(ids))
    assert expected == 36
    assert found > 16, f"{found}/{expected}"
    for identifier in ABSTAIN:
        run = runs[[case["id"] for case in cases].index(identifier)]
        assert proposed_of(run) == [], identifier
    print("expected hits", f"{found}/{expected}")
    print("counter hits (reported separately)", {k: v for k, v in counter_hits.items() if v})


def test_saved_results(live):
    from research_engine import origin_metrics
    cases, previous, runs = live["cases"], live["previous"], live["runs"]
    path = ROOT / "examples" / "m1_results.json"
    text = path.read_text(encoding="utf-8")
    saved = json.loads(text)
    assert text.endswith("\n") and not text.endswith("\n\n") and text.startswith("{\n")
    expected = json.loads(json.dumps(origin_metrics.score(cases, runs, previous), ensure_ascii=False))
    assert saved == expected
    assert set(saved) == {"cases", "totals"} and len(saved["cases"]) == 30
    for case, run, row in zip(cases, runs, saved["cases"]):
        ids = ids_of(run)
        wanted, counter = case["expected_ids"], case["counter_ids"]
        assert row["id"] == case["id"] and row["ids"] == ids and row["proposed"] == proposed_of(run)
        assert row["found"] == len(set(wanted) & set(ids)) and row["expected"] == len(wanted)
        assert row["counter_found"] == len(set(counter) & set(ids)) and row["counter_expected"] == len(counter)
        assert row["duplicates"] == len(ids) - len(set(ids)) == 0
        assert row["abstentions"] == int(not proposed_of(run))
    for key in ("found", "expected", "counter_found", "counter_expected", "duplicates", "abstentions"):
        assert saved["totals"][key] == sum(row[key] for row in saved["cases"])
    assert saved["totals"]["found"] > 16 and saved["totals"]["expected"] == 36

    worksheet_text = (ROOT / "examples" / "m1_review.json").read_text(encoding="utf-8")
    worksheet = json.loads(worksheet_text)
    assert worksheet_text.endswith("\n") and not worksheet_text.endswith("\n\n")
    items = []
    for case, run in zip(cases, runs):
        report = run["analysis"].get("origins")
        rows = run["analysis"].get("origin_reviews", [])
        records = report["records"] if report else []
        assert len(rows) == len(records)
        for record, row in zip(records, rows):
            items.append(dict(case_id=case["id"], question=case["question"], meaning_id=row["meaning_id"],
                              record=record, reviewer="", version="", decision="", note=""))
    assert worksheet == dict(status="pending", items=json.loads(json.dumps(items, ensure_ascii=False)))
    assert all(item["reviewer"] == item["version"] == item["decision"] == item["note"] == ""
               for item in worksheet["items"])
