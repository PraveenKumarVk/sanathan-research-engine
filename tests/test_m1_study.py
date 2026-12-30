"""Milestone 1: end-to-end studies with paraphrases, the full creation sequence, human reviews, CLI and replay.

The real corpus is used for the Mahabharata checks. A temporary corpus with different names covers an altered
sequence, scope, exclusions, follow-ups and review validation. Modules under test are imported inside tests.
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
from tests.test_origin_study import (PRODUCES, PROCEEDS, Q0, Q1, TARGET, database, find,  # noqa: F401
                                     origins_of, study_of)

ROOT = Path(__file__).resolve().parents[1]
ORDER = "What is the order of creation in the Mahabharata?"
PARAPHRASES = ["In the Mahabharata, what comes from consciousness?",
               "Which things arise from consciousness in the Mahabharata?"]
DIRECTED_CUES = ["flows", "springs", "emerges", "born", "produced", "proceed", "arise"]
BROAD_CUES = ["flows", "springs", "proceeds", "produces", "unmanifest", "prakriti"]
SEQUENCE_PROBE = dict(anchors=["unmanifest", "consciousness", "primordial matter"],
                      cues=["proceeds", "flows", "produced"])
INVALID = re.escape("Invalid origin review")

# Seven links in the Mahabharata passage: quote, kind, predicate, origin, result, source lines.
LINKS = [
    ("From the\nUnmanifest flows the Understanding determined by acts.", "origin", "flows", "the Unmanifest",
     "the Understanding", (45646, 45647)),
    (PRODUCES, "production", "produces", "The Understanding", "Consciousness", (45647, 45648)),
    ("From Consciousness proceeds Space.", "origin", "proceeds", "Consciousness", "Space", (45648, 45648)),
    ("From Space\nproceeds Wind.", "origin", "proceeds", "Space", "Wind", (45648, 45649)),
    ("From the Wind proceeds Heat.", "origin", "proceeds", "the Wind", "Heat", (45649, 45649)),
    ("From Heat proceeds Water", "origin", "proceeds", "Heat", "Water", (45649, 45649)),
    ("from Water is produced the Earth.", "production", "produced", "Water", "the Earth", (45650, 45650)),
]
NODES = ["unmanifest", "understanding", "consciousness", "space", "wind", "heat", "water", "earth"]

# A different work, different names and a changed word order.
STRANGE = ["THE STRANGE SUTRA", "",
           "SECTION I", "",
           'Voss said, "In the order of creation the Unmanifest is first. From the Unmanifest flows the Spark '
           'determined by Wind. The Spark produces Ember. From Ember proceeds Frost, and from Frost is produced '
           'the Salt. The speaker pauses."',
           'Mira replied, "From Salt is produced Glass."',
           "", "SECTION II", "",
           'Dara said, "From the Unmanifest flows Breath. Breath produces Flame."']
STRANGE_PASSAGES = [(5, 6, "Section I"), (10, 10, "Section II")]
STRANGE_ORDER = "What is the order of creation in the Strange Sutra?"
STRANGE_NODES = [("unmanifest", "spark", "ember", "frost", "salt"), ("unmanifest", "breath", "flame")]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build_strange(root):
    (root / "sources").mkdir(parents=True)
    raw = "\n".join(STRANGE).encode()
    (root / "sources" / "strange_sutra.txt").write_bytes(raw)
    shutil.copy(DEFAULT_CORPUS / "schema.json", root / "schema.json")
    entry = dict(source_id="strange_sutra", work="Strange Sutra", collection="Mini", translator="A. Translator",
                 edition="Mini Edition", language="en", source_url="https://example.invalid/strange",
                 license="Test only", quality="digital_transcription", source_file="sources/strange_sutra.txt",
                 content_type="translation", source_sha256=sha(raw))
    (root / "manifest.json").write_text(json.dumps([entry]))
    rows = []
    for number, (first, last, reference) in enumerate(STRANGE_PASSAGES):
        text = "\n".join(STRANGE[first - 1:last]).strip()
        row = {k: v for k, v in entry.items() if k not in ("source_sha256", "content_type")}
        row.update(id=f"strange_sutra:{first}-{last}", reference=reference, reference_granularity="section",
                   content_type="translation", text=text, text_sha256=sha(text.encode()), line_start=first,
                   line_end=last, chunk_index=number, word_count=len(text.split()))
        rows.append(row)
    (root / "chunks_text.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return root


@pytest.fixture(scope="module")
def strange(tmp_path_factory):
    root = tmp_path_factory.mktemp("strange")
    corpus = build_strange(root / "corpus")
    database = root / "strange.db"
    build_index(database, corpus)
    return database, corpus


def meaning(record):
    fields = [record["passage_id"], record["start"], record["end"], record["quote"], record["kind"],
              record["origin"], record["predicate"], record["result"], record["speaker"], record["flags"]]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def review(question, record, decision="confirm", reviewer="Rhea", version="1", note="Checked against the source."):
    return dict(kind="origin", question=question, meaning_id=meaning(record), passage_id=record["passage_id"],
                quote=record["quote"], reviewer=reviewer, version=version, note=note, decision=decision)


def strange_study(strange, question=STRANGE_ORDER, **options):
    from research_engine.workflow import study
    database, corpus = strange
    return study(database, question, corpus=corpus, **options)


def strip_article(text):
    from research_engine.rules import normalize
    words = normalize(text).split()
    return " ".join(words[1:] if words and words[0] in ("a", "an", "the") else words)


def nodes(report, sequence):
    records = [report["records"][i] for i in sequence]
    return [strip_article(records[0]["origin"])] + [strip_article(r["result"]) for r in records]


def machine_part(run):
    """Everything a human decision may not change."""
    analysis = {k: v for k, v in run["analysis"].items() if k != "origin_reviews"}
    return dict(analysis=analysis, evidence=run["evidence"], searches=run["searches"])


def in_target(report, quote):
    matches = [r for r in report["records"] if r["passage_id"] == TARGET and r["quote"] == quote]
    assert len(matches) == 1, quote
    return matches[0]


def seven_links(run):
    report = origins_of(run)
    sequences = run["analysis"]["origin_sequences"]
    here = [s for s in sequences if any(report["records"][i]["passage_id"] == TARGET for i in s)]
    assert len(here) == 1, sequences
    assert len(here[0]) == 7
    return report, here[0]


# --- Q1 and its paraphrases on the real corpus ------------------------------------------------------------------

@pytest.mark.parametrize("question", PARAPHRASES)
def test_a_paraphrase_proposes_space_with_the_same_cited_clause(database, question):
    base = origins_of(study_of(database, Q1))
    run = study_of(database, question)
    report = origins_of(run)
    assert set(report) == {"target", "proposed", "records"}
    assert report["target"] == "consciousness" and "Space" in report["proposed"]
    assert find(report, PROCEEDS) == find(base, PROCEEDS)
    assert find(report, PROCEEDS)["role"] == "proposal"
    assert run["request"]["question"] == question and run["request"]["work"] is None


@pytest.mark.parametrize("question", [Q1] + PARAPHRASES)
def test_directed_studies_search_the_scope_probe_and_origins_in_order(database, question):
    run = study_of(database, question)
    labels = [search["label"] for search in run["searches"]]
    assert labels[0] == "question" and labels[-1] == "origins" and labels.count("origins") == 1
    middle = labels[1:-1]
    assert all(re.fullmatch(r"H\d+|focus[12]", label) for label in middle)
    assert middle.count("focus1") == 1 and "focus2" not in middle
    hypotheses = [label for label in middle if label.startswith("H")]
    assert hypotheses == sorted(hypotheses, key=lambda label: int(label[1:]))
    focus = next(s for s in run["searches"] if s["label"] == "focus1")["request"]
    assert focus["probe"] == dict(anchors=["consciousness"], cues=DIRECTED_CUES)
    assert focus["query"] == question and focus["limit"] == 5 and focus["work"] == "Mahabharata"
    assert "exclude" not in focus
    assert run["searches"][-1]["request"]["probe"] == dict(anchors=["consciousness"],
                                                             cues=["proceeds", "arises", "produces"])


def test_the_machine_proposal_comes_from_the_same_clause_for_all_wordings(database):
    clauses = {question: find(origins_of(study_of(database, question)), PROCEEDS)
               for question in [Q1] + PARAPHRASES}
    assert all(clause == clauses[Q1] for clause in clauses.values())


# --- the full creation sequence on the real corpus --------------------------------------------------------------

@pytest.mark.parametrize("question", [ORDER, Q1])
def test_the_creation_sequence_has_all_seven_verified_links_in_order(database, question):
    run = study_of(database, question)
    report, sequence = seven_links(run)
    passage = next(item["passage"] for item in run["evidence"] if item["passage"]["id"] == TARGET)
    records = [report["records"][i] for i in sequence]
    assert sequence == sorted(sequence) and all(type(i) is int for i in sequence)
    assert [r["start"] for r in records] == sorted(r["start"] for r in records)
    assert nodes(report, sequence) == NODES
    for record, (quote, kind, predicate, origin, result, lines) in zip(records, LINKS):
        assert record["passage_id"] == TARGET and record["source_id"] == "mahabharata_ganguli_v3"
        assert record["speaker"] == "The preceptor" and record["flags"] == []
        assert record["quote"] == quote
        assert (record["kind"], record["predicate"], " ".join(record["origin"].split()), record["result"]) == (
            kind, predicate, origin, result)
        assert (record["checks"]["quote_start"], record["checks"]["quote_end"]) == lines
        assert record["checks"]["transcription_match"] is True
        assert passage["text"][record["start"]:record["end"]] == record["quote"]
        assert record["sentence"] in passage["text"]
    assert min(r["checks"]["quote_start"] for r in records) == 45646
    assert max(r["checks"]["quote_end"] for r in records) == 45650
    assert [r["kind"] for r in records].count("production") == 2
    assert len({json.dumps(r["speech"], sort_keys=True) for r in records}) == 1


@pytest.mark.parametrize("question", [ORDER, Q1])
def test_exact_qualifications_stay_in_the_quotes(database, question):
    report, sequence = seven_links(study_of(database, question))
    records = [report["records"][i] for i in sequence]
    assert records[0]["quote"].endswith("determined by acts.") and records[0]["result"] == "the Understanding"
    assert records[5]["quote"] == "From Heat proceeds Water" and records[6]["quote"].startswith("from Water")
    assert records[5]["sentence"] == records[6]["sentence"] == (
        "From Heat proceeds Water, and\nfrom Water is produced the Earth.")
    assert "\n" in records[0]["quote"] and "\n" in records[3]["quote"]


def test_the_sequence_study_is_broad_and_proposes_no_answer(database):
    run = study_of(database, ORDER)
    report = origins_of(run)
    assert report["target"] is None and report["proposed"] == []
    assert all(r["role"] == "context" for r in report["records"])
    labels = [search["label"] for search in run["searches"]]
    assert labels[-1] == "origins"
    assert run["searches"][-1]["request"]["probe"] == SEQUENCE_PROBE
    focus = next(s for s in run["searches"] if s["label"] == "focus1")["request"]
    assert focus["probe"] == dict(anchors=SEQUENCE_PROBE["anchors"], cues=BROAD_CUES)
    assert run["searches"][-1]["request"]["work"] == "Mahabharata"
    from research_engine.viewer import render_study
    html = render_study(run)
    assert "No proposed answer" in html and "Proposed answer" not in html and "Proposed sequence" in html


def test_the_directed_study_still_proposes_space_beside_the_sequence(database):
    run = study_of(database, Q1)
    report, sequence = seven_links(run)
    assert "Space" in report["proposed"]
    assert report["records"][sequence[2]]["role"] == "proposal"
    assert report["records"][sequence[1]]["role"] == "context"


def test_sequences_equal_chains_of_the_selected_records(database):
    from research_engine import origin_sequence
    for question in (ORDER, Q1, Q0):
        run = study_of(database, question)
        assert run["analysis"]["origin_sequences"] == origin_sequence.chains(origins_of(run)["records"])


def test_q0_stays_undirected_and_unchanged(database):
    from research_engine import origin_intent, origin_query
    assert origin_intent.plan(Q0) == origin_query.plan(Q0)
    run = study_of(database, Q0)
    report = origins_of(run)
    assert report["target"] is None and report["proposed"] == []
    assert all(r["role"] == "context" for r in report["records"])
    assert run["searches"][-1]["label"] == "origins"
    assert run["searches"][-1]["request"]["probe"] == dict(anchors=["consciousness", "matter"],
                                                             cues=["proceeds", "arises", "produces"])


# --- review rows and details ------------------------------------------------------------------------------------

def test_review_rows_align_with_the_selected_records_and_start_unreviewed(database):
    run = study_of(database, Q1)
    records, rows = origins_of(run)["records"], run["analysis"]["origin_reviews"]
    assert len(rows) == len(records) > 0
    for record, row in zip(records, rows):
        assert row == dict(meaning_id=meaning(record), review_status="unreviewed", reviews=[])


def test_the_study_html_shows_sequence_reviews_and_pending_labels_with_per_study_links(database):
    from research_engine.viewer import render_study, section
    run = study_of(database, Q1)
    html = render_study(run)
    start = html.index("Origin evidence")
    part = html[start:html.index("Competing readings")]
    for label in ("Proposed answer", "Proposed sequence", "Meaning reviews", "Pending human review"):
        assert label in part
    assert part.index("Origin evidence") < part.index("Proposed sequence")
    assert "<ol" in part and 'href="#root-e' in part
    for _, _, _, origin, result, _ in LINKS:
        flat = " ".join(part.split())
        assert escape(origin) in flat and escape(result) in flat
    for row in run["analysis"]["origin_reviews"]:
        assert row["meaning_id"] in part
    assert "<script" not in html.lower()
    other = section(run, "f7")
    assert 'href="#f7-e' in other[other.index("Proposed sequence"):other.index("Competing readings")]


def test_a_legacy_report_without_the_new_keys_still_renders(database):
    from research_engine.viewer import render_study
    legacy = json.loads((ROOT / "examples" / "origin_baseline.json").read_text(encoding="utf-8"))
    html = render_study(legacy)
    assert "Meaning reviews" not in html and "Proposed sequence" not in html
    older = copy.deepcopy(json.loads(json.dumps(study_of(database, Q1))))
    for key in ("origin_sequences", "origin_reviews"):
        del older["analysis"][key]
    html = render_study(older)
    assert "Origin evidence" in html and "Meaning reviews" not in html


# --- human reviews on the real corpus ---------------------------------------------------------------------------

def test_confirmation_rejection_and_dispute_stay_separate_from_machine_proposals(database):
    from research_engine.viewer import render_study
    from research_engine.workflow import study
    base = study_of(database, Q1)
    report = origins_of(base)
    proceeds, produces = find(report, PROCEEDS), find(report, PRODUCES)
    wind = in_target(report, "From the Wind proceeds Heat.")
    note = '<script>alert("x")</script> & "quoted"'
    entries = [review(Q1, proceeds, "confirm", "Rhea", note=note), review(Q1, produces, "reject", "Rhea"),
               review(Q1, wind, "confirm", "Rhea"), review(Q1, wind, "reject", "Omar & Co", note="Direction unclear.")]
    run = study(database, Q1, reviews=entries)
    status = {row["meaning_id"]: row for row in run["analysis"]["origin_reviews"]}
    assert status[meaning(proceeds)]["review_status"] == "confirmed"
    assert status[meaning(produces)]["review_status"] == "rejected"
    assert status[meaning(wind)]["review_status"] == "disputed"
    assert [r["reviewer"] for r in status[meaning(wind)]["reviews"]] == ["Rhea", "Omar & Co"]
    assert status[meaning(proceeds)]["reviews"] == [entries[0]]
    unreviewed = [r for r in run["analysis"]["origin_reviews"] if r["review_status"] == "unreviewed"]
    assert len(unreviewed) == len(report["records"]) - 3
    assert machine_part(run) == machine_part(base)
    assert run["analysis"]["origins"] == base["analysis"]["origins"] and "Space" in report["proposed"]
    assert run["analysis"]["reviews"] == [] and run["analysis"]["checks"]["reviewed_judgments"] == 0
    html = render_study(run)
    assert escape(note) in html and "<script>alert" not in html
    assert escape("Omar & Co") in html and "Pending human review" in html and "disputed" in html


def test_a_stale_or_unknown_review_is_rejected(database):
    from research_engine.workflow import study
    record = find(origins_of(study_of(database, Q1)), PROCEEDS)
    with pytest.raises(ValueError, match=INVALID):
        study(database, Q1, reviews=[dict(review(Q1, record), meaning_id="0" * 64)])
    with pytest.raises(ValueError, match=INVALID):
        study(database, Q1, reviews=[dict(review(Q1, record), quote="From Consciousness proceeds Wind.")])
    with pytest.raises(ValueError, match=INVALID):
        study(database, Q1, reviews=[review(Q1, record), review(Q1, record, "reject")])


def test_a_review_for_another_question_is_ignored(database):
    from research_engine.workflow import study
    record = find(origins_of(study_of(database, Q1)), PROCEEDS)
    junk = dict(kind="origin", question="Another question?", meaning_id="nope", decision="maybe")
    run = study(database, Q1, reviews=[review("Another question?", record), junk])
    assert all(row["review_status"] == "unreviewed" for row in run["analysis"]["origin_reviews"])
    assert machine_part(run) == machine_part(study_of(database, Q1))


# --- CLI JSONL reviews and replay -------------------------------------------------------------------------------

def run_cli(*arguments):
    return subprocess.run([sys.executable, "-m", "research_engine", *arguments], cwd=ROOT, capture_output=True,
                          text=True, timeout=600)


def test_cli_reads_origin_reviews_from_jsonl_and_replay_checks_them(database, tmp_path):
    record = find(origins_of(study_of(database, Q1)), PROCEEDS)
    path = tmp_path / "reviews.jsonl"
    path.write_text("\n".join(json.dumps(item) for item in [
        review(Q1, record, note="Direction and wording match."), review(Q1, record, "reject", "Omar")]) + "\n",
        encoding="utf-8")
    result = run_cli("research", str(database), Q1, "--reviews", str(path))
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    rows = {row["meaning_id"]: row for row in payload["analysis"]["origin_reviews"]}
    assert rows[meaning(record)]["review_status"] == "disputed"
    assert [r["reviewer"] for r in rows[meaning(record)]["reviews"]] == ["Rhea", "Omar"]
    assert "Space" in payload["analysis"]["origins"]["proposed"]
    html = run_cli("research", str(database), Q1, "--reviews", str(path), "--html")
    assert html.returncode == 0 and "Meaning reviews" in html.stdout and "Direction and wording match." in html.stdout
    saved = tmp_path / "saved.json"
    saved.write_text(result.stdout, encoding="utf-8")
    same = run_cli("replay", str(database), str(saved), "--reviews", str(path))
    assert same.returncode == 0 and json.loads(same.stdout)["matched"] is True
    without = run_cli("replay", str(database), str(saved))
    assert without.returncode == 1 and "analysis" in json.loads(without.stdout)["changed_sections"]


def test_cli_rejects_an_invalid_origin_review(database, tmp_path):
    record = find(origins_of(study_of(database, Q1)), PROCEEDS)
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps(dict(review(Q1, record), decision="maybe")) + "\n", encoding="utf-8")
    result = run_cli("research", str(database), Q1, "--reviews", str(path))
    assert result.returncode == 2 and "Invalid origin review" in result.stderr


def test_replay_detects_changes_to_sequences_and_review_rows(database):
    from research_engine.notebook import replay_study
    saved = json.loads(json.dumps(study_of(database, Q1)))
    assert replay_study(database, saved) == dict(matched=True, changed_sections=[])
    for key in ("origin_sequences", "origin_reviews"):
        stripped = copy.deepcopy(saved)
        del stripped["analysis"][key]
        assert replay_study(database, stripped)["matched"] is False
    altered = copy.deepcopy(saved)
    altered["analysis"]["origin_sequences"] = []
    assert replay_study(database, altered)["matched"] is False
    altered = copy.deepcopy(saved)
    altered["analysis"]["origin_reviews"][0]["review_status"] = "confirmed"
    assert replay_study(database, altered)["matched"] is False


# --- exclusions and follow-ups on the real corpus ---------------------------------------------------------------

def test_an_exclusion_applies_to_the_supplemental_searches_and_removes_the_sequence(database):
    from research_engine.research import investigate
    run = investigate(database, ORDER, exclude=[TARGET])
    assert TARGET not in [item["passage"]["id"] for item in run["evidence"]]
    for search in run["searches"][1:]:
        assert search["request"]["exclude"] == [TARGET], search["label"]
    report = origins_of(run)
    assert all(r["passage_id"] != TARGET for r in report["records"])
    assert all(report["records"][i]["passage_id"] != TARGET for s in run["analysis"]["origin_sequences"] for i in s)
    assert len(run["analysis"]["origin_reviews"]) == len(report["records"])


def test_a_targeted_follow_up_skips_every_origin_feature(database):
    from research_engine.research import investigate
    run = investigate(database, Q1, targeted=dict(anchors=["consciousness"], cues=["arises"]))
    for key in ("origins", "origin_sequences", "origin_reviews"):
        assert key not in run["analysis"]
    assert not {"origins", "focus1", "focus2"} & {s["label"] for s in run["searches"]}


@pytest.mark.parametrize("question", [
    "What is the role of devotion in the Bhagavad Gita?",
    "What does the Mahabharata say about consciousness?",
])
def test_other_questions_have_no_origin_section(database, question):
    run = study_of(database, question)
    assert "origins" not in run["analysis"]
    assert "origins" not in [s["label"] for s in run["searches"]]
    from research_engine.viewer import render_study
    assert "Origin evidence" not in render_study(run) and "Meaning reviews" not in render_study(run)


def test_other_topical_questions_get_two_labelled_supplemental_searches(database):
    question = "What does the Mahabharata say about time and the growth of creatures?"
    run = study_of(database, question)
    labels = [s["label"] for s in run["searches"]]
    assert [label for label in labels if label.startswith("focus")] == ["focus1", "focus2"]
    assert labels[0] == "question" and "origins" not in labels
    assert labels.index("focus1") < labels.index("focus2")
    requests = {s["label"]: s["request"] for s in run["searches"]}
    assert requests["focus1"]["probe"] == dict(anchors=["time"], cues=["creatures"])
    assert requests["focus2"]["probe"] == dict(anchors=["growth"], cues=["creatures"])
    for label in ("focus1", "focus2"):
        assert requests[label]["query"] == question and requests[label]["limit"] == 5
        assert requests[label]["work"] == "Mahabharata" and "exclude" not in requests[label]
    ids = [item["passage"]["id"] for item in run["evidence"]]
    assert len(ids) == len(set(ids))
    for item in run["evidence"]:
        assert len(item["found_by"]) == len(set(item["found_by"]))


# --- an altered synthetic sequence ------------------------------------------------------------------------------

def test_an_altered_sequence_is_chained_within_one_speech_only(strange):
    run = strange_study(strange)
    report = origins_of(run)
    sequences = run["analysis"]["origin_sequences"]
    assert report["target"] is None and report["proposed"] == []
    assert sorted(tuple(nodes(report, s)) for s in sequences) == sorted(STRANGE_NODES)
    long_run = next(s for s in sequences if len(s) == 4)
    records = [report["records"][i] for i in long_run]
    assert {r["speaker"] for r in records} == {"Voss"} and all(r["flags"] == [] for r in records)
    assert [r["kind"] for r in records] == ["origin", "production", "origin", "production"]
    assert [r["predicate"] for r in records] == ["flows", "produces", "proceeds", "produced"]
    assert records[0]["result"] == "the Spark" and records[0]["quote"].endswith("determined by Wind.")
    assert records[2]["quote"] == "From Ember proceeds Frost" and records[3]["quote"] == "from Frost is produced the Salt."
    mira = [i for i, r in enumerate(report["records"]) if r["speaker"] == "Mira"]
    assert len(mira) == 1 and not any(mira[0] in s for s in sequences)
    assert report["records"][mira[0]]["origin"] == "Salt"
    assert run["searches"][-1]["label"] == "origins" and run["searches"][-1]["request"]["probe"] == SEQUENCE_PROBE


def test_the_altered_sequence_study_has_the_supplemental_probe_and_scope(strange):
    run = strange_study(strange)
    labels = [s["label"] for s in run["searches"]]
    assert labels[0] == "question" and labels[-1] == "origins" and "focus1" in labels and "focus2" not in labels
    for search in run["searches"][1:]:
        assert search["request"]["work"] == "Strange Sutra" and search["request"]["limit"] == 5, search["label"]
        assert search["request"]["query"] == STRANGE_ORDER
        assert "exclude" not in search["request"]
    focus = next(s for s in run["searches"] if s["label"] == "focus1")["request"]
    assert focus["probe"] == dict(anchors=SEQUENCE_PROBE["anchors"], cues=BROAD_CUES)
    ids = [item["passage"]["id"] for item in run["evidence"]]
    assert sorted(ids) == ["strange_sutra:10-10", "strange_sutra:5-6"]
    for item in run["evidence"]:
        assert len(item["found_by"]) == len(set(item["found_by"])) and "origins" in item["found_by"]


def test_an_explicit_work_scope_matches_the_named_scope(strange):
    named = strange_study(strange)
    explicit = strange_study(strange, work="Strange Sutra")
    assert origins_of(explicit) == origins_of(named)
    assert explicit["analysis"]["origin_sequences"] == named["analysis"]["origin_sequences"]
    assert explicit["searches"][-1]["request"]["work"] == "Strange Sutra"


def test_exclusions_remove_the_chain_from_the_altered_sequence(strange):
    from research_engine.research import investigate
    database, corpus = strange
    run = investigate(database, STRANGE_ORDER, corpus=corpus, exclude=["strange_sutra:5-6"])
    assert [item["passage"]["id"] for item in run["evidence"]] == ["strange_sutra:10-10"]
    report = origins_of(run)
    assert [tuple(nodes(report, s)) for s in run["analysis"]["origin_sequences"]] == [STRANGE_NODES[1]]
    for search in run["searches"][1:]:
        assert search["request"]["exclude"] == ["strange_sutra:5-6"]


def test_human_decisions_on_the_altered_sequence_leave_the_machine_result_alone(strange):
    from research_engine.viewer import render_study
    base = strange_study(strange)
    report = origins_of(base)
    first = report["records"][base["analysis"]["origin_sequences"][0][0]]
    second = next(r for r in report["records"] if r["speaker"] == "Mira")
    entries = [review(STRANGE_ORDER, first, "confirm", "Rhea"), review(STRANGE_ORDER, first, "reject", "Omar"),
               review(STRANGE_ORDER, second, "reject", "Rhea", note="<b>wrong speaker</b>")]
    run = strange_study(strange, reviews=entries)
    rows = {row["meaning_id"]: row["review_status"] for row in run["analysis"]["origin_reviews"]}
    assert rows[meaning(first)] == "disputed" and rows[meaning(second)] == "rejected"
    assert sum(1 for status in rows.values() if status == "unreviewed") == len(rows) - 2
    assert machine_part(run) == machine_part(base)
    html = render_study(run)
    assert escape("<b>wrong speaker</b>") in html and "<b>wrong speaker</b>" not in html
    for label in ("Proposed sequence", "Meaning reviews", "Pending human review"):
        assert label in html


def test_replay_with_the_same_reviews_matches_and_without_them_does_not(strange):
    from research_engine.notebook import replay_study
    database, corpus = strange
    base = strange_study(strange)
    record = origins_of(base)["records"][0]
    entries = [review(STRANGE_ORDER, record)]
    saved = json.loads(json.dumps(strange_study(strange, reviews=entries)))
    assert replay_study(database, saved, corpus=corpus, reviews=entries) == dict(matched=True, changed_sections=[])
    result = replay_study(database, saved, corpus=corpus)
    assert result["matched"] is False and "analysis" in result["changed_sections"]


# --- review validation, legacy controls and unknown kinds -------------------------------------------------------

def test_unsupported_questions_validate_matching_origin_reviews_against_nothing(strange):
    question = "How does the Strange Sutra describe the Spark?"
    ghost = dict(kind="origin", question=question, meaning_id="0" * 64, passage_id="strange_sutra:5-6", quote="q",
                 reviewer="Rhea", version="1", note="n", decision="confirm")
    with pytest.raises(ValueError, match=INVALID):
        strange_study(strange, question, reviews=[ghost])
    other = dict(ghost, question="Another question?", meaning_id="nope", decision="maybe")
    run = strange_study(strange, question, reviews=[other])
    assert "origins" not in run["analysis"]


def test_reading_and_origin_reviews_are_counted_separately(strange):
    base = strange_study(strange)
    evidence = base["evidence"][0]
    reading = dict(version="test", reviewer="fixture A", passage_id=evidence["passage"]["id"], reading="H1",
                   reading_text=base["plan"]["hypotheses"][0]["reading"], question=STRANGE_ORDER,
                   quote=evidence["quote"], relation="SUPPORTS", school="example", confidence=0.5,
                   note="Synthetic test fixture")
    record = origins_of(base)["records"][0]
    entries = [reading, review(STRANGE_ORDER, record)]
    run = strange_study(strange, reviews=entries)
    assert len(run["analysis"]["reviews"]) == 1 and run["analysis"]["reviews"][0]["reviewer"] == "fixture A"
    assert run["analysis"]["checks"]["reviewed_judgments"] == 1
    statuses = [row["review_status"] for row in run["analysis"]["origin_reviews"]]
    assert statuses.count("confirmed") == 1
    only_reading = strange_study(strange, reviews=[reading])
    assert all(row["review_status"] == "unreviewed" for row in only_reading["analysis"]["origin_reviews"])
    assert only_reading["analysis"]["reviews"] == run["analysis"]["reviews"]


def test_unknown_review_kinds_mention_origin_in_the_guidance(strange):
    with pytest.raises(ValueError, match=re.escape("Unknown review kind 'bogus' at entry 2")) as caught:
        strange_study(strange, reviews=[dict(kind="origin", question="x?"), dict(kind="bogus")])
    message = str(caught.value)
    assert "origin" in message.split("at entry 2", 1)[1] and "proposition" in message
    with pytest.raises(ValueError, match=re.escape("Review entry 1 must be an object")):
        strange_study(strange, reviews=["text"])


def test_legacy_controls_still_apply_with_the_new_features(strange):
    run = strange_study(strange, limit=1)
    assert run["request"]["limit"] == 1
    assert all(len(s["selected"]) <= 1 for s in run["searches"])
    assert run["request"]["follow"] == 0 and run["followups"] == []
    with pytest.raises(ValueError, match="Use 0–3 follow-up searches"):
        strange_study(strange, follow=4)
    run = strange_study(strange, reference="Section II")
    assert run["evidence"][0]["passage"]["id"] == "strange_sutra:10-10"
    assert not {"focus1", "focus2"} & {s["label"] for s in run["searches"]}


def test_follow_ups_skip_origin_features_when_targeted_and_ignore_reviews_for_other_questions(strange):
    base = strange_study(strange)
    record = origins_of(base)["records"][0]
    entries = [review(STRANGE_ORDER, record)]
    run = strange_study(strange, follow=3, reviews=entries)
    assert run["queue"] and run["followups"]
    assert run["analysis"]["origin_sequences"] and any(
        row["review_status"] == "confirmed" for row in run["analysis"]["origin_reviews"])
    for item, child in zip(run["queue"], run["followups"]):
        assert child["request"]["question"] == item["question"]
        if item.get("targeted"):
            for key in ("origins", "origin_sequences", "origin_reviews"):
                assert key not in child["analysis"]
            assert not {"origins", "focus1", "focus2"} & {s["label"] for s in child["searches"]}
        if "origin_reviews" in child["analysis"]:
            assert all(row["review_status"] == "unreviewed" for row in child["analysis"]["origin_reviews"])
    from research_engine.viewer import render_study
    html = render_study(run)
    assert html.count("Meaning reviews") >= 1 and "<script" not in html.lower()
