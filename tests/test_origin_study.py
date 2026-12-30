"""End-to-end tests for origin evidence in study, CLI JSON, HTML and replay.

Uses freshly built local indexes only: the real corpus for Q0 and Q1, and a miniature corpus with different names.
The origin modules may not exist yet, so they are imported inside tests only. The fixtures below import
only code that already exists.
"""
import copy
import hashlib
import json
import re
import shutil
import subprocess
import sys
from html import escape
from pathlib import Path

import pytest

from research_engine.corpus import DEFAULT_CORPUS, build_index

ROOT = Path(__file__).resolve().parents[1]
Q0 = "How do the texts describe the relationship between consciousness and matter?"
Q1 = "What does the Mahabharata say arises from consciousness?"
CUES = ["proceeds", "arises", "produces"]
TARGET = "mahabharata_ganguli_v3:45641-45668"
SOURCE = DEFAULT_CORPUS / "sources" / "mahabharata_ganguli_v3.txt"
PRODUCES = "The Understanding\nproduces Consciousness."
PROCEEDS = "From Consciousness proceeds Space."
MINI_QUESTION = "What does the Tiny Sutra say arises from fire?"
MINI_LINES = ["THE TINY SUTRA", "", "SECTION I", "",
              'Kavi said, "From Fire arises Light. Fire produces Heat."',
              'Dhira objected, "Heat does not arise from Fire." The pupils waited.',
              "", "SECTION II", "", "Light proceeds from Fire, and Smoke arises from Fire."]
GRAPH_RELATIONS = {"CUE_FOR", "EDITION_OF", "MENTIONS", "DERIVED_FROM"}


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    path = tmp_path_factory.mktemp("origin_real") / "index.db"
    build_index(path)
    return path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build_mini(root):
    (root / "sources").mkdir(parents=True)
    raw = "\n".join(MINI_LINES).encode()
    (root / "sources" / "tiny_sutra.txt").write_bytes(raw)
    shutil.copy(DEFAULT_CORPUS / "schema.json", root / "schema.json")
    entry = dict(source_id="tiny_sutra", work="Tiny Sutra", collection="Mini", translator="A. Translator",
                 edition="Mini Edition", language="en", source_url="https://example.invalid/tiny",
                 license="Test only", quality="digital_transcription", source_file="sources/tiny_sutra.txt",
                 content_type="translation", source_sha256=sha(raw))
    (root / "manifest.json").write_text(json.dumps([entry]))
    rows = []
    for number, (first, last, reference) in enumerate([(5, 6, "Section I"), (10, 10, "Section II")]):
        text = "\n".join(MINI_LINES[first - 1:last]).strip()
        row = {k: v for k, v in entry.items() if k not in ("source_sha256", "content_type")}
        row.update(id=f"tiny_sutra:{first}-{last}", reference=reference, reference_granularity="section",
                   content_type="translation", text=text, text_sha256=sha(text.encode()), line_start=first,
                   line_end=last, chunk_index=number, word_count=len(text.split()))
        rows.append(row)
    (root / "chunks_text.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return root


@pytest.fixture()
def mini(tmp_path):
    corpus = build_mini(tmp_path / "corpus")
    database = tmp_path / "mini.db"
    build_index(database, corpus)
    return database, corpus


_CACHE = {}


def study_of(database, question, **options):
    """Run workflow.study once per database and question. Callers must not modify the result."""
    from research_engine.workflow import study
    key = (str(database), question, tuple(sorted(options.items())))
    if key not in _CACHE:
        _CACHE[key] = study(database, question, **options)
    return _CACHE[key]


def origins_of(run):
    assert "origins" in run["analysis"]
    return run["analysis"]["origins"]


def find(report, quote):
    matches = [r for r in report["records"] if r["quote"] == quote]
    assert len(matches) == 1, (quote, [r["quote"] for r in report["records"]])
    return matches[0]


def evidence_ids(run):
    return [item["passage"]["id"] for item in run["evidence"]]


def development_case(question):
    cases = json.loads((ROOT / "tests" / "origin_development.json").read_text(encoding="utf-8"))
    return next(case for case in cases if case["question"] == question)


def line_of(text, offset):
    return text.count("\n", 0, offset) + 1


# --- Q1 on the real corpus --------------------------------------------------------------------------------------

def test_q1_study_proposes_space_with_both_consecutive_quotes(database):
    run = study_of(database, Q1)
    assert run["request"]["work"] is None and run["request"]["reference"] is None
    report = origins_of(run)
    assert set(report) == {"target", "proposed", "records"}
    assert report["target"] == "consciousness"
    assert "Space" in report["proposed"]
    produces, proceeds = find(report, PRODUCES), find(report, PROCEEDS)
    for record in (produces, proceeds):
        assert record["passage_id"] == TARGET and record["source_id"] == "mahabharata_ganguli_v3"
        assert record["work"] == "Mahabharata" and record["reference"] == "Book 12, Section 210"
        assert record["translator"] == "Kisari Mohan Ganguli"
        assert record["sentence"] == record["quote"] and record["flags"] == []
    assert (produces["kind"], produces["origin"], produces["predicate"], produces["result"]) == (
        "production", "The Understanding", "produces", "Consciousness")
    assert (proceeds["kind"], proceeds["origin"], proceeds["predicate"], proceeds["result"]) == (
        "origin", "Consciousness", "proceeds", "Space")
    assert (produces["role"], produces["interpretation"]) == ("context", "wording")
    assert (proceeds["role"], proceeds["interpretation"]) == ("proposal", "unresolved")


def test_q1_quotes_sit_on_the_expected_source_lines_and_offsets(database):
    run = study_of(database, Q1)
    report = origins_of(run)
    passage = next(item["passage"] for item in run["evidence"] if item["passage"]["id"] == TARGET)
    produces, proceeds = find(report, PRODUCES), find(report, PROCEEDS)
    assert (produces["checks"]["quote_start"], produces["checks"]["quote_end"]) == (45647, 45648)
    assert (proceeds["checks"]["quote_start"], proceeds["checks"]["quote_end"]) == (45648, 45648)
    for record in (produces, proceeds):
        assert passage["text"][record["start"]:record["end"]] == record["quote"]
        assert record["checks"]["transcription_match"] is True
    assert produces["end"] <= proceeds["start"]


def test_q1_speaker_traces_to_the_cue_and_the_closing_mark(database):
    report = origins_of(study_of(database, Q1))
    source = SOURCE.read_bytes().decode("utf-8")
    for quote in (PRODUCES, PROCEEDS):
        record = find(report, quote)
        assert "preceptor" in record["speaker"].lower()
        speech = record["speech"]
        assert speech["line"] == 45589
        assert "preceptor" in speech["cue"].lower() and speech["cue"].endswith("said")
        assert line_of(source, speech["start"]) == 45589
        assert line_of(source, speech["end"] - 1) == 45705
        assert source[speech["start"]] in "'‘" and source[speech["end"] - 1] in "'’"


def test_q1_origin_records_follow_evidence_order_and_match_a_fresh_extraction(database):
    from research_engine import origin_answer, origin_text
    from research_engine.verify import Verifier
    run = study_of(database, Q1)
    report = origins_of(run)
    verifier = Verifier(DEFAULT_CORPUS, run["index"])
    flat = [record for item in run["evidence"] for record in origin_text.extract(item["passage"], verifier)]
    assert flat, "the evidence must contain origin wording"
    assert origin_answer.select("consciousness", flat) == report
    order = {pid: number for number, pid in enumerate(evidence_ids(run))}
    positions = [order[r["passage_id"]] for r in report["records"]]
    assert positions == sorted(positions)
    keys = [(r["passage_id"], r["start"], r["end"], r["predicate"]) for r in report["records"]]
    assert len(keys) == len(set(keys)), "a record appears once per passage occurrence"


def test_q1_runs_an_origins_search_last_with_the_planned_probe(database):
    run = study_of(database, Q1)
    labels = [search["label"] for search in run["searches"]]
    assert labels[0] == "question" and labels[-1] == "origins" and labels.count("origins") == 1
    assert labels[-2] == "focus1"
    assert labels[1:-2] and all(re.fullmatch(r"H\d+", label) for label in labels[1:-2])
    request = run["searches"][-1]["request"]
    assert request["probe"] == dict(anchors=["consciousness"], cues=CUES)
    assert request["query"] == Q1 and request["limit"] == 5
    assert request["work"] == "Mahabharata", "the origins search keeps the effective work scope"
    assert "exclude" not in request
    ids = evidence_ids(run)
    assert len(ids) == len(set(ids))
    target = next(item for item in run["evidence"] if item["passage"]["id"] == TARGET)
    assert "origins" in target["found_by"]
    assert len(target["found_by"]) == len(set(target["found_by"]))


def test_q1_keeps_the_ids_and_order_of_the_saved_before_run(database):
    case = development_case(Q1)
    before = json.loads((ROOT / "examples" / "origin_before.json").read_text(encoding="utf-8"))
    saved = next(item for item in before if item["id"] == case["id"])
    ids = evidence_ids(study_of(database, Q1))
    assert ids[:len(saved["ids"])] == saved["ids"]
    assert TARGET not in saved["ids"] and TARGET in ids


def test_q1_leaves_conclusion_reviews_and_graph_semantics_unchanged(database):
    run = study_of(database, Q1)
    analysis = run["analysis"]
    baseline = json.loads((ROOT / "examples" / "origin_baseline.json").read_text(encoding="utf-8"))
    assert analysis["conclusion"] == "Insufficient evidence to decide between readings."
    assert analysis["reviews"] == [] and analysis["propositions"] == []
    assert analysis["checks"]["reviewed_judgments"] == 0
    graph = analysis["graph"]
    assert graph["legend"] == baseline["analysis"]["graph"]["legend"]
    assert {edge["relation"] for edge in graph["edges"]} <= GRAPH_RELATIONS
    assert {node["kind"] for node in graph["nodes"]} <= {n["kind"] for n in baseline["analysis"]["graph"]["nodes"]}
    assert not any("origin" in node["id"].lower() or "origin" in node["kind"].lower() for node in graph["nodes"])
    assert all(claim["statement"].startswith("Wording found in the same passage") for claim in analysis["claims"])
    for key in ("readings", "graph", "shared", "issues", "claims", "findings", "conclusion", "reviews", "checks",
                "propositions"):
        assert key in analysis
    assert run["engine"] and run["kind"] == "research" and run["version"] == 1


def test_q1_exclusion_removes_a_passage_from_every_search_including_origins(database):
    from research_engine.research import investigate
    run = investigate(database, Q1, exclude=[TARGET])
    assert TARGET not in evidence_ids(run)
    request = run["searches"][-1]["request"]
    assert run["searches"][-1]["label"] == "origins" and request["exclude"] == [TARGET]
    assert all(r["passage_id"] != TARGET for r in run["analysis"]["origins"]["records"])


def test_a_targeted_follow_up_skips_the_origin_feature(database):
    from research_engine.research import investigate
    run = investigate(database, Q1, targeted=dict(anchors=["consciousness"], cues=["arises"]))
    assert "origins" not in run["analysis"]
    assert "origins" not in [search["label"] for search in run["searches"]]


@pytest.mark.parametrize("question", [
    "What is the role of devotion in the Bhagavad Gita?",
    "Does the Rigveda express uncertainty about creation?",
    "What does the Mahabharata say about consciousness?",
])
def test_unrelated_or_unsupported_questions_have_no_origin_section(database, question):
    run = study_of(database, question)
    assert "origins" not in run["analysis"]
    assert "origins" not in [search["label"] for search in run["searches"]]
    from research_engine.viewer import render_study
    assert "Origin evidence" not in render_study(run)


# --- Q0 ---------------------------------------------------------------------------------------------------------

def test_q0_shows_origin_evidence_without_a_directional_proposal(database):
    run = study_of(database, Q0)
    report = origins_of(run)
    assert report["target"] is None and report["proposed"] == []
    assert report["records"]
    assert all(r["role"] == "context" for r in report["records"])
    request = run["searches"][-1]["request"]
    assert run["searches"][-1]["label"] == "origins"
    assert request["probe"] == dict(anchors=["consciousness", "matter"], cues=CUES)
    from research_engine.viewer import render_study
    html = render_study(run)
    assert "Origin evidence" in html and "No proposed answer" in html and "Proposed answer" not in html


# --- HTML, CLI and replay ---------------------------------------------------------------------------------------

def test_study_html_shows_the_origin_section_with_per_study_links(database):
    from research_engine.viewer import render_study
    run = study_of(database, Q1)
    html = render_study(run)
    start = html.index("Origin evidence")
    section = html[start:html.index("Competing readings")]
    assert "Proposed answer" in section and "Space" in section
    assert escape(PRODUCES) in section and escape(PROCEEDS) in section
    assert 'href="#root-e' in section
    assert "does not establish causation" in section and "unresolved" in section
    assert "preceptor" in section.lower()
    assert "Search settings and decisions" in html and "origins · " in html
    assert "<script" not in html.lower()


def test_followup_sections_use_their_own_link_prefix(database):
    from research_engine.viewer import section
    run = study_of(database, Q1)
    html = section(run, "f7")
    start = html.index("Origin evidence")
    assert 'href="#f7-e' in html[start:html.index("Competing readings")]
    assert 'href="#root-e' not in html


def test_legacy_reports_without_origins_still_render(database):
    from research_engine import origin_html
    from research_engine.viewer import render_study
    legacy = json.loads((ROOT / "examples" / "origin_baseline.json").read_text(encoding="utf-8"))
    assert "origins" not in legacy["analysis"]
    html = render_study(legacy)
    assert "Origin evidence" not in html and legacy["request"]["question"] in html
    assert origin_html.render(None, lambda ids: "x") == ""


def run_cli(*arguments):
    return subprocess.run([sys.executable, "-m", "research_engine", *arguments], cwd=ROOT, capture_output=True,
                          text=True, timeout=300)


def test_cli_json_carries_the_same_origins_as_the_study(database):
    run = study_of(database, Q1)
    result = run_cli("research", str(database), Q1)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["analysis"]["origins"] == json.loads(json.dumps(origins_of(run)))
    assert "Space" in payload["analysis"]["origins"]["proposed"]


def test_cli_html_shows_the_origin_section(database):
    result = run_cli("research", str(database), Q1, "--html")
    assert result.returncode == 0, result.stderr
    assert "Origin evidence" in result.stdout and "Proposed answer" in result.stdout
    assert escape(PROCEEDS) in result.stdout


def test_replay_matches_a_saved_study_and_detects_tampering(database, tmp_path):
    from research_engine.notebook import replay_study
    saved = json.loads(json.dumps(study_of(database, Q1)))
    assert origins_of(saved)["proposed"]
    assert replay_study(database, saved) == dict(matched=True, changed_sections=[])

    wrong = copy.deepcopy(saved)
    wrong["analysis"]["origins"]["proposed"] = ["Wind"]
    result = replay_study(database, wrong)
    assert result["matched"] is False and "analysis" in result["changed_sections"]

    edited = copy.deepcopy(saved)
    edited["analysis"]["origins"]["records"][0]["quote"] = "Tampered wording."
    assert replay_study(database, edited)["matched"] is False

    stripped = copy.deepcopy(saved)
    del stripped["analysis"]["origins"]
    assert replay_study(database, stripped)["matched"] is False


def test_cli_replay_exit_code_reflects_the_origin_section(database, tmp_path):
    saved = json.loads(json.dumps(study_of(database, Q1)))
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    good.write_text(json.dumps(saved), encoding="utf-8")
    saved["analysis"]["origins"]["proposed"] = []
    bad.write_text(json.dumps(saved), encoding="utf-8")
    ok = run_cli("replay", str(database), str(good))
    assert ok.returncode == 0 and json.loads(ok.stdout)["matched"] is True
    changed = run_cli("replay", str(database), str(bad))
    assert changed.returncode == 1 and json.loads(changed.stdout)["matched"] is False


# --- a miniature index with different names and a quoted objection ----------------------------------------------

def test_miniature_index_proposes_only_unflagged_origin_results(mini):
    database, corpus = mini
    from research_engine import origin_answer
    run = study_of(database, MINI_QUESTION, corpus=corpus)
    report = origins_of(run)
    assert report["target"] == "fire"
    assert report["proposed"] == ["Light", "Smoke"]
    rows = {(r["origin"], r["predicate"], r["result"], r["speaker"], tuple(r["flags"]), r["role"])
            for r in report["records"]}
    assert ("Fire", "arises", "Light", "Kavi", (), "proposal") in rows
    assert ("Fire", "proceeds", "Light", None, (), "proposal") in rows
    assert ("Fire", "arises", "Smoke", None, (), "proposal") in rows
    assert ("Fire", "arise", "Heat", "Dhira", ("objection", "negative"), "context") in rows
    assert ("Fire", "produces", "Heat", "Kavi", (), "context") in rows
    assert "Heat" not in report["proposed"]
    # Dedup keeps every record but lists Light once.
    assert [r["result"] for r in report["records"]].count("Light") == 2
    assert origin_answer.select("fire", [{k: v for k, v in r.items() if k not in ("role", "interpretation")}
                                        for r in report["records"]]) == report


def test_miniature_probe_scope_deduplication_and_found_by(mini):
    database, corpus = mini
    run = study_of(database, MINI_QUESTION, corpus=corpus)
    last = run["searches"][-1]
    assert last["label"] == "origins"
    assert last["request"]["probe"] == dict(anchors=["fire"], cues=CUES)
    assert last["request"]["work"] == "Tiny Sutra" and last["request"]["limit"] == 5
    ids = evidence_ids(run)
    assert sorted(ids) == ["tiny_sutra:10-10", "tiny_sutra:5-6"] and len(ids) == len(set(ids))
    for item in run["evidence"]:
        assert item["found_by"].count("origins") == 1
        assert len(item["found_by"]) == len(set(item["found_by"]))


def test_miniature_exclusion_and_unsupported_questions(mini):
    database, corpus = mini
    from research_engine.research import investigate
    run = investigate(database, MINI_QUESTION, corpus=corpus, exclude=["tiny_sutra:10-10"])
    assert evidence_ids(run) == ["tiny_sutra:5-6"]
    assert run["searches"][-1]["request"]["exclude"] == ["tiny_sutra:10-10"]
    assert all(r["passage_id"] == "tiny_sutra:5-6" for r in run["analysis"]["origins"]["records"])
    other = study_of(database, "How does the Tiny Sutra describe light?", corpus=corpus)
    assert "origins" not in other["analysis"]


def test_miniature_html_shows_speakers_and_the_unresolved_note(mini):
    database, corpus = mini
    from research_engine.viewer import render_study
    html = render_study(study_of(database, MINI_QUESTION, corpus=corpus))
    section = html[html.index("Origin evidence"):html.index("Competing readings")]
    for value in ("Kavi", "Dhira", "Proposed answer", "Light, Smoke", "does not establish causation"):
        assert value in section, value
    assert "wording only" in section.lower()
    assert escape('Dhira objected, "Heat does not arise from Fire."') in section


def test_source_verification_failures_are_preserved(mini):
    database, corpus = mini
    from research_engine.workflow import study
    assert "origins" in study(database, MINI_QUESTION, corpus=corpus)["analysis"]
    source = corpus / "sources" / "tiny_sutra.txt"
    original = source.read_bytes()
    source.write_bytes(original.replace(b"Fire arises Light", b"Fire arises Night"))
    with pytest.raises(ValueError):
        study(database, MINI_QUESTION, corpus=corpus)
    source.write_bytes(original)
    assert "origins" in study(database, MINI_QUESTION, corpus=corpus)["analysis"]
    chunks = corpus / "chunks_text.jsonl"
    chunks.write_bytes(chunks.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        study(database, MINI_QUESTION, corpus=corpus)
