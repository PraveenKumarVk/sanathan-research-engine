"""Checks of the saved origin-evidence artifacts. Every artifact is loaded at test time.

The independent reserved set is never read here. Ratings and exact machine versions are not asserted.
"""
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
Q0 = "How do the texts describe the relationship between consciousness and matter?"
Q1 = "What does the Mahabharata say arises from consciousness?"
TARGET = "mahabharata_ganguli_v3:45641-45668"
REVISION = "06e1571"
TOPICS = {"consciousness and existence", "creation", "time and space", "life and rebirth", "matter and reality"}
CASE_KEYS = {"id", "topic", "question", "expected_ids", "alternatives", "counter_ids", "uncertainty", "status"}
BEFORE_KEYS = {"id", "conclusion", "ids", "proposed", "clauses"}
BEFORE_CLAUSE_KEYS = {"quote", "subject", "predicate", "object", "speaker", "decision"}
AFTER_CLAUSE_KEYS = BEFORE_CLAUSE_KEYS | {"kind", "flags", "start", "end", "checks"}
TOTAL_KEYS = {"found", "expected", "counter_found", "counter_expected", "duplicates", "abstentions"}
PASSAGE_ID = re.compile(r"[a-z0-9_]+:(\d+)-(\d+)")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def development():
    return load(ROOT / "tests" / "origin_development.json")


def before():
    return load(EXAMPLES / "origin_before.json")


def after():
    return load(EXAMPLES / "origin_after.json")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def line_range(passage_id):
    match = PASSAGE_ID.fullmatch(passage_id)
    assert match, passage_id
    return passage_id.rsplit(":", 1)[0], int(match[1]), int(match[2])


def overlaps(first, second):
    a, b = line_range(first), line_range(second)
    return a[0] == b[0] and a[1] <= b[2] and b[1] <= a[2]


def case_for(cases, question):
    return next(case for case in cases if case["question"] == question)


def totals_for(cases, entries):
    """Recompute the retrieval totals. cases are development cases and entries are before/after entries."""
    total = Counter()
    for case, entry in zip(cases, entries):
        ids = entry["ids"]
        total["found"] += len(set(case["expected_ids"]) & set(ids))
        total["expected"] += len(case["expected_ids"])
        total["counter_found"] += len(set(case["counter_ids"]) & set(ids))
        total["counter_expected"] += len(case["counter_ids"])
        total["duplicates"] += len(ids) - len(set(ids))
        total["abstentions"] += not entry["proposed"]
    return {key: total[key] for key in TOTAL_KEYS}


# --- development cases ------------------------------------------------------------------------------------------

def test_development_has_thirty_distinct_cases_with_six_per_topic():
    from research_engine.rules import normalize
    cases = development()
    assert len(cases) == 30
    assert {case["topic"] for case in cases} == TOPICS
    assert Counter(case["topic"] for case in cases) == {topic: 6 for topic in TOPICS}
    assert len({case["id"] for case in cases}) == 30
    assert len({normalize(case["question"]) for case in cases}) == 30
    assert all(set(case) == CASE_KEYS for case in cases)


def test_development_includes_q0_and_q1_with_the_verified_q1_passage():
    cases = development()
    assert case_for(cases, Q0)["topic"] in TOPICS
    q1 = case_for(cases, Q1)
    assert q1["expected_ids"] == [TARGET]
    assert q1["status"] == "provisional"


def test_development_labels_are_provisional_lists_of_verified_passage_ids():
    ids = set()
    with (ROOT / "hindu_scriptures_v1" / "chunks_text.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            ids.add(json.loads(line)["id"])
    for case in development():
        assert case["status"] == "provisional"
        assert isinstance(case["uncertainty"], str) and case["uncertainty"].strip()
        for key in ("expected_ids", "alternatives", "counter_ids"):
            assert isinstance(case[key], list)
            for passage_id in case[key]:
                assert passage_id in ids, (case["id"], passage_id)
                first, last = line_range(passage_id)[1:]
                assert first <= last
        assert not set(case["expected_ids"]) & set(case["counter_ids"])
        assert not set(case["alternatives"]) & set(case["expected_ids"] + case["counter_ids"])
        assert len(case["expected_ids"]) == len(set(case["expected_ids"]))


def test_development_includes_zero_hit_and_insufficient_evidence_controls():
    controls = [case for case in development() if not case["expected_ids"]]
    assert len(controls) >= 2
    assert all(not case["counter_ids"] and not case["alternatives"] for case in controls)
    assert all("control" in case["uncertainty"].lower() for case in controls)
    assert any("zero-hit" in case["uncertainty"].lower() for case in controls)
    assert any("insufficient" in case["uncertainty"].lower() for case in controls)


def test_development_labels_stay_clear_of_the_field_reserve():
    reserve = [passage for group in load(ROOT / "tests" / "field_reserve.json")["groups"] for passage in group]
    for case in development():
        for passage_id in case["expected_ids"] + case["alternatives"] + case["counter_ids"]:
            assert not any(overlaps(passage_id, held) for held in reserve), (case["id"], passage_id)


# --- baseline and before snapshots ------------------------------------------------------------------------------

def test_baseline_is_the_unchanged_q0_study_from_the_original_commit():
    baseline = load(EXAMPLES / "origin_baseline.json")
    assert baseline["kind"] == "research" and baseline["version"] == 1
    assert baseline["request"] == dict(question=Q0, limit=5, work=None, reference=None, follow=0)
    assert "origins" not in baseline["analysis"]
    assert [search["label"] for search in baseline["searches"]] == ["question", "H1", "H2"]
    assert baseline["evidence"] and baseline["queue"] is not None and baseline["followups"] == []
    assert baseline["analysis"]["conclusion"] == "Insufficient evidence to decide between readings."
    assert set(baseline["index"]["input_sha256"]) == {"manifest.json", "schema.json", "chunks_text.jsonl"}


def test_baseline_uses_the_original_commits_engine_fingerprints():
    baseline = load(EXAMPLES / "origin_baseline.json")
    listing = subprocess.run(["git", "ls-tree", "--name-only", REVISION, "research_engine/"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.split()
    names = {Path(path).name for path in listing if path.endswith(".py")}
    assert set(baseline["engine"]) == names
    assert not any(name.startswith("origin_") for name in baseline["engine"])
    for name, fingerprint in baseline["engine"].items():
        blob = subprocess.run(["git", "show", f"{REVISION}:research_engine/{name}"], cwd=ROOT,
                              capture_output=True, check=True).stdout
        assert hashlib.sha256(blob).hexdigest() == fingerprint, name
    current = {path.name: sha(path) for path in sorted((ROOT / "research_engine").glob("*.py"))}
    assert baseline["engine"] != current, "the baseline must not carry the current engine's fingerprints"


def test_before_snapshot_matches_the_development_cases_and_the_baseline_run():
    cases, entries = development(), before()
    assert len(entries) == 30
    assert [entry["id"] for entry in entries] == [case["id"] for case in cases]
    for case, entry in zip(cases, entries):
        assert set(entry) == BEFORE_KEYS
        assert isinstance(entry["conclusion"], str) and entry["conclusion"]
        assert entry["ids"] and all(isinstance(i, str) for i in entry["ids"])
        assert entry["proposed"] == []
        assert set(entry["clauses"]) == set(case["expected_ids"])
        for clauses in entry["clauses"].values():
            assert isinstance(clauses, list)
            assert all(set(clause) == BEFORE_CLAUSE_KEYS for clause in clauses)
            assert all(clause["decision"] in {"accept", "defer", "reject"} for clause in clauses)
    baseline = load(EXAMPLES / "origin_baseline.json")
    q0 = next(entry for case, entry in zip(cases, entries) if case["question"] == Q0)
    assert q0["ids"] == [item["passage"]["id"] for item in baseline["evidence"]]
    assert q0["conclusion"] == baseline["analysis"]["conclusion"]


def test_before_snapshot_records_the_original_q1_omissions():
    cases, entries = development(), before()
    index = [case["question"] for case in cases].index(Q1)
    entry = entries[index]
    assert TARGET not in entry["ids"], "the baseline missed the passage"
    clauses = {clause["quote"]: clause for clause in entry["clauses"][TARGET]}
    understanding = clauses["The Understanding\nproduces Consciousness."]
    space = clauses["From Consciousness proceeds Space."]
    assert (understanding["subject"], understanding["object"], understanding["decision"]) == (
        "The Understanding", "Consciousness", "accept")
    assert (space["subject"], space["predicate"], space["object"], space["decision"]) == (
        "Consciousness", "proceeds", "Space", "defer")
    assert understanding["speaker"] is None and space["speaker"] is None


def test_review_worksheet_records_inputs_settings_fingerprints_and_only_split_counts():
    review = load(EXAMPLES / "origin_review.json")
    worksheet = review["worksheet"]
    baseline = load(EXAMPLES / "origin_baseline.json")
    assert worksheet["revision"] == REVISION
    assert worksheet["inputs"] == baseline["index"]["input_sha256"]
    assert worksheet["settings"]["limit"] == 5 and worksheet["settings"]["follow"] == 0
    assert worksheet["settings"]["work"] is None and worksheet["settings"]["reference"] is None
    assert worksheet["questions"] == dict(Q0=Q0, Q1=Q1)
    fingerprints = worksheet["fingerprints"]
    assert fingerprints["baseline"] == sha(EXAMPLES / "origin_baseline.json")
    assert fingerprints["before"] == sha(EXAMPLES / "origin_before.json")
    assert fingerprints["development"] == sha(ROOT / "tests" / "origin_development.json")
    split = worksheet["split"]
    assert split["development"] == dict(cases=30, per_topic=6)
    assert split["reserved"] == dict(cases=20, per_topic=4)
    assert split["disjoint"] is True
    text = json.dumps(review)
    assert "origin_reserved" not in text and "expected_ids" not in text


def test_review_worksheet_inspects_q1_and_leaves_human_fields_empty():
    review = load(EXAMPLES / "origin_review.json")
    q1 = review["q1"]
    assert q1["question"] == Q1 and q1["target_passage"] == TARGET
    assert q1["retrieval"]["target_retrieved"] is False and TARGET not in q1["retrieval"]["evidence_ids"]
    quotes = {clause["quote"]: clause for clause in q1["fieldwork_extract"]["clauses"]}
    assert quotes["From Consciousness proceeds Space."]["decision"] == "defer"
    assert quotes["The Understanding\nproduces Consciousness."]["decision"] == "accept"
    assert q1["missing_answers"] and q1["existing_correct_extractions"]
    assert q1["attribution"]["speaker_in_fieldwork"] == ["None"]
    sheet = review["reviewer_worksheet"]
    assert sheet["reviewer"] == "" and sheet["omissions"] == [] and sheet["corrections"] == []
    assert sheet["disagreements"] == [] and sheet["status"] == "pending"
    assert TARGET in [item["passage_id"] for item in sheet["relevant_passages"]]
    assert all(item["relevant"] is None and item["note"] == "" for item in sheet["relevant_passages"])


# --- current Q0 study and after results -------------------------------------------------------------------------

def test_current_q0_study_has_origin_evidence_without_a_proposal():
    current = load(EXAMPLES / "origin_current.json")
    baseline = load(EXAMPLES / "origin_baseline.json")
    assert current["kind"] == "research" and current["request"] == baseline["request"]
    origins = current["analysis"]["origins"]
    assert origins["target"] is None and origins["proposed"] == []
    assert origins["records"] and all(record["role"] == "context" for record in origins["records"])
    assert current["searches"][-1]["label"] == "origins"
    assert current["index"]["input_sha256"] == baseline["index"]["input_sha256"]
    assert current["analysis"]["conclusion"] == baseline["analysis"]["conclusion"]


def test_current_engine_fingerprints_differ_from_the_baseline_and_include_the_origin_modules():
    current = load(EXAMPLES / "origin_current.json")["engine"]
    baseline = load(EXAMPLES / "origin_baseline.json")["engine"]
    assert {"origin_query.py", "origin_text.py", "origin_answer.py", "origin_html.py"} <= set(current)
    assert not {"origin_query.py", "origin_text.py", "origin_answer.py", "origin_html.py"} & set(baseline)
    assert current != baseline


def test_after_cases_match_before_cases_in_order_and_keep_the_earlier_ids():
    cases, entries, result = development(), before(), after()
    assert set(result) >= {"cases", "totals"}
    assert [entry["id"] for entry in result["cases"]] == [case["id"] for case in cases]
    for case, old, new in zip(cases, entries, result["cases"]):
        assert set(new) == BEFORE_KEYS == set(old)
        assert new["conclusion"] == old["conclusion"]
        assert new["ids"][:len(old["ids"])] == old["ids"], case["id"]
        assert set(new["clauses"]) == set(case["expected_ids"])
        assert all(isinstance(value, str) for value in new["proposed"])


def test_after_clauses_store_origin_and_result_as_subject_and_object_and_stay_unreviewed():
    for entry in after()["cases"]:
        for clauses in entry["clauses"].values():
            for clause in clauses:
                assert set(clause) >= AFTER_CLAUSE_KEYS
                assert clause["decision"] == "unreviewed"
                assert clause["kind"] in {"production", "origin"}
                assert isinstance(clause["flags"], list) and isinstance(clause["predicate"], str)
                assert clause["start"] < clause["end"]
                assert set(clause["checks"]) >= {"quote_start", "quote_end"}


def test_q1_after_retrieves_the_passage_and_proposes_space_with_the_speaker():
    cases, result = development(), after()
    index = [case["question"] for case in cases].index(Q1)
    entry = result["cases"][index]
    assert TARGET in entry["ids"]
    assert "Space" in entry["proposed"]
    clauses = {clause["quote"]: clause for clause in entry["clauses"][TARGET]}
    space = clauses["From Consciousness proceeds Space."]
    assert (space["subject"], space["predicate"], space["object"], space["kind"]) == (
        "Consciousness", "proceeds", "Space", "origin")
    assert "preceptor" in space["speaker"].lower() and space["flags"] == []
    understanding = clauses["The Understanding\nproduces Consciousness."]
    assert (understanding["subject"], understanding["object"], understanding["kind"]) == (
        "The Understanding", "Consciousness", "production")
    assert (space["checks"]["quote_start"], space["checks"]["quote_end"]) == (45648, 45648)
    assert (understanding["checks"]["quote_start"], understanding["checks"]["quote_end"]) == (45647, 45648)


def test_q0_after_has_no_directional_proposal():
    cases, result = development(), after()
    entry = result["cases"][[case["question"] for case in cases].index(Q0)]
    assert entry["proposed"] == []


def test_reported_totals_equal_totals_recomputed_from_the_saved_cases():
    cases, result = development(), after()
    totals = result["totals"]
    assert set(totals) >= {"before", "after"}
    for period in ("before", "after"):
        assert set(totals[period]) >= TOTAL_KEYS
    assert {key: totals["before"][key] for key in TOTAL_KEYS} == totals_for(cases, before())
    assert {key: totals["after"][key] for key in TOTAL_KEYS} == totals_for(cases, result["cases"])


def test_totals_are_internally_consistent_and_retrieval_does_not_regress():
    cases, totals = development(), after()["totals"]
    expected = sum(len(case["expected_ids"]) for case in cases)
    counter = sum(len(case["counter_ids"]) for case in cases)
    for period in ("before", "after"):
        assert totals[period]["expected"] == expected and totals[period]["counter_expected"] == counter
        assert 0 <= totals[period]["found"] <= expected and 0 <= totals[period]["counter_found"] <= counter
        assert 0 <= totals[period]["abstentions"] <= len(cases) and totals[period]["duplicates"] >= 0
    assert totals["before"]["abstentions"] == len(cases), "the before run proposed nothing"
    assert totals["after"]["found"] >= totals["before"]["found"]
    assert totals["after"]["found"] > totals["before"]["found"], "Q1 gains its missing passage"
    assert totals["after"]["abstentions"] < totals["before"]["abstentions"]


def test_proposals_exist_only_for_cases_with_a_directed_origin_question():
    from research_engine.origin_query import plan
    cases, result = development(), after()
    for case, entry in zip(cases, result["cases"]):
        planned = plan(case["question"])
        if planned is None or planned["target"] is None:
            assert entry["proposed"] == [], case["id"]


# --- documents --------------------------------------------------------------------------------------------------

def test_language_results_gives_the_worksheet_path_and_marks_unmeasured_items_pending():
    text = (ROOT / "LANGUAGE_RESULTS.md").read_text(encoding="utf-8")
    assert "examples/origin_review.json" in text
    assert Q1 in text and "pending" in text.lower()
    assert re.search(r"independent evaluation[^.\n]*(has not|have not|not yet|was not|is not)", text, re.I)


def test_readme_documents_the_q0_and_q1_commands():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert Q0 in text and Q1 in text
    assert "python3 -m research_engine research" in text or "-m research_engine research" in text
