"""Behavior tests for research_engine.knowledge against a freshly built local index (no network)."""
import copy
from pathlib import Path
from unittest.mock import patch

import pytest

from research_engine.corpus import DEFAULT_CORPUS, build_index
from research_engine.knowledge import ingest, snapshot
from research_engine.research import fingerprint
from research_engine.workflow import study

QUESTION = "Does the Rigveda express uncertainty about creation?"
P6 = "rigveda_griffith_rayudu:13155-13155"
EMPTY = dict(claims=[], history=[], mentions=[], passages={})


class Env:
    def __init__(self, root):
        self.db = root / "index.db"
        build_index(self.db)
        self.base = self.run()
        self.prop = next(p for p in self.base["analysis"]["propositions"] if p["decision"] == "accept")

    def run(self, reviews=(), question=QUESTION, **options):
        options = dict(dict(work="Rigveda", limit=3, reference="10.129.6"), **options)
        with patch("socket.socket", side_effect=AssertionError("unexpected network call")):
            return study(self.db, question, reviews=list(reviews), **options)

    def review(self, decision="confirm", reviewer="Reviewer A", school=None, **over):
        item = dict(kind="proposition", question=QUESTION, proposition_id=self.prop["id"],
                    passage_id=self.prop["passage_id"], quote=self.prop["quote"], decision=decision,
                    reviewer=reviewer, version="r1", note="Synthetic test fixture")
        if school is not None:
            item["school"] = school
        item.update(over)
        return item

    def reviewed(self, *reviews, **options):
        return self.run(reviews, **options)

    def annotation(self, **over):
        item = dict(passage_id=P6, quote=self.prop["quote"], start=self.prop["start"],
                    subject=self.prop["subject"], object=self.prop["object"], relation="PRECEDES",
                    school="Samkhya", reviewer="Annotator", version="a1", note="Manual reading")
        item.update(over)
        return item

    def record_of(self, run):
        return next(p for p in run["analysis"]["propositions"] if p["id"] == self.prop["id"])


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    return Env(tmp_path_factory.mktemp("index"))


@pytest.fixture
def graph(tmp_path):
    return tmp_path / "graph.sqlite"


def passage_of(run, pid=P6):
    return next(item["passage"] for item in run["evidence"] if item["passage"]["id"] == pid)


def edge_for(env, run, school="", record=None, studies=None):
    record = record or env.record_of(run)
    return dict(id=env.prop["id"], subject="entity:this world's production", object="entity:the gods",
                relation="PRECEDES", source_id="rigveda_griffith_rayudu", school=school, work="Rigveda",
                passage_id=P6, record=record, studies=studies if studies is not None else [fingerprint(run)])


def expected_mentions(run):
    found = set()
    for each in [run] + run["followups"]:
        works = {item["passage"]["id"]: item["passage"]["work"] for item in each["evidence"]}
        for edge in each["analysis"]["graph"]["edges"]:
            if edge["relation"] == "MENTIONS":
                for pid in edge["evidence"]:
                    found.add((edge["target"], works[pid], pid))
    return [dict(concept=c, work=w, passage_id=p) for c, w, p in sorted(found)]


def version_key(edge):
    return fingerprint({k: v for k, v in edge.items() if k != "studies"})


# Basic persistence -------------------------------------------------------------------------------

def test_new_path_gives_empty_snapshot(graph):
    assert snapshot(graph) == EMPTY
    assert snapshot(graph) == EMPTY


def test_confirmed_study_is_stored_with_full_context(env, graph):
    run = env.reviewed(env.review(school="Advaita"))
    before = copy.deepcopy(run)
    assert ingest(graph, run) is None
    assert run == before
    snap = snapshot(graph)
    assert set(snap) == {"claims", "history", "mentions", "passages"}
    expected = edge_for(env, run, school="Advaita")
    assert expected["record"]["review_status"] == "confirmed"
    assert snap["claims"] == [expected]
    assert snap["history"] == [expected]
    assert snap["mentions"] == expected_mentions(run) != []
    assert snap["passages"][P6] == passage_of(run)
    assert {item["passage"]["id"] for item in run["evidence"]} <= set(snap["passages"])
    assert all(snap["passages"][item["passage"]["id"]] == item["passage"] for item in run["evidence"])


def test_unreviewed_study_has_history_and_mentions_but_no_claims(env, graph):
    run = env.base
    ingest(graph, run, ())
    snap = snapshot(graph)
    assert snap["claims"] == []
    assert snap["history"] == [edge_for(env, run)]
    assert snap["history"][0]["record"]["review_status"] == "unreviewed"
    assert snap["mentions"] == expected_mentions(run)
    assert P6 in snap["passages"]


def test_rejected_study_is_history_only(env, graph):
    run = env.reviewed(env.review("reject", school="Advaita"))
    ingest(graph, run)
    snap = snapshot(graph)
    assert snap["claims"] == []
    assert [e["record"]["review_status"] for e in snap["history"]] == ["rejected"]


def test_followup_evidence_is_imported_with_the_root(env, graph):
    run = env.reviewed(env.review(), follow=3)
    assert any(item["evidence"] for item in run["followups"])
    ingest(graph, run)
    snap = snapshot(graph)
    assert snap["mentions"] == expected_mentions(run)
    for each in [run] + run["followups"]:
        for item in each["evidence"]:
            assert snap["passages"][item["passage"]["id"]] == item["passage"]
    assert [c["studies"] for c in snap["claims"]] == [[fingerprint(run)]]


def test_study_without_evidence_has_nothing_to_store(env, graph):
    empty = env.run(question="zzznonsenseabc", work=None, reference=None, follow=3)
    assert empty["evidence"] == []
    ingest(graph, empty)
    assert snapshot(graph) == EMPTY
    stripped = copy.deepcopy(empty)
    stripped["analysis"].pop("propositions", None)
    ingest(graph, stripped)
    assert snapshot(graph)["claims"] == []


def test_reads_are_deterministic_and_return_fresh_objects(env, graph):
    ingest(graph, env.reviewed(env.review()))
    first, second = snapshot(graph), snapshot(graph)
    assert first == second
    first["claims"].clear()
    first["passages"].clear()
    assert snapshot(graph) == second


# Repeats and merging --------------------------------------------------------------------------------

def test_repeated_import_is_idempotent(env, graph):
    run = env.reviewed(env.review(school="Advaita"))
    ingest(graph, run)
    once = snapshot(graph)
    ingest(graph, copy.deepcopy(run))
    assert snapshot(graph) == once
    assert once["claims"][0]["studies"] == [fingerprint(run)]


def test_same_edge_from_different_studies_merges_sorted_study_ids(env, graph):
    first = env.reviewed(env.review(school="Advaita"))
    second = env.reviewed(env.review(school="Advaita"), follow=1)
    assert fingerprint(first) != fingerprint(second)
    ingest(graph, second)
    ingest(graph, first)
    snap = snapshot(graph)
    expected = sorted([fingerprint(first), fingerprint(second)])
    assert len(snap["history"]) == 1 and snap["history"][0]["studies"] == expected
    assert snap["claims"][0]["studies"] == expected


def test_two_reviewers_merge_into_one_claim_in_fingerprint_order(env, tmp_path):
    first = env.reviewed(env.review(reviewer="Reviewer A", school="Advaita", version="r1"))
    second = env.reviewed(env.review(reviewer="Reviewer B", school="Advaita", version="r2"))
    snaps = []
    for order, name in (((first, second), "ab"), ((second, first), "ba")):
        path = tmp_path / f"{name}.sqlite"
        for item in order:
            ingest(path, item)
        snaps.append(snapshot(path))
    assert snaps[0] == snaps[1]
    snap = snaps[0]
    assert len(snap["history"]) == 2
    assert [(e["id"], version_key(e)) for e in snap["history"]] == \
        sorted((e["id"], version_key(e)) for e in snap["history"])
    (claim,) = snap["claims"]
    reviews = [env.review(reviewer="Reviewer A", school="Advaita", version="r1"),
               env.review(reviewer="Reviewer B", school="Advaita", version="r2")]
    assert claim["record"]["reviews"] == sorted(reviews, key=fingerprint)
    assert claim["record"]["review_status"] == "confirmed"
    assert claim["school"] == "Advaita"
    assert claim["studies"] == sorted([fingerprint(first), fingerprint(second)])
    assert claim["id"] == env.prop["id"]


def test_unreviewed_copy_is_not_a_vote_but_study_is_kept(env, graph):
    unreviewed = env.base
    confirmed = env.reviewed(env.review(school="Advaita"))
    ingest(graph, unreviewed)
    ingest(graph, confirmed)
    snap = snapshot(graph)
    assert len(snap["history"]) == 2
    (claim,) = snap["claims"]
    assert claim["record"]["reviews"] == [env.review(school="Advaita")]
    assert claim["record"]["review_status"] == "confirmed"
    assert claim["studies"] == sorted([fingerprint(unreviewed), fingerprint(confirmed)])


# Conflicts ------------------------------------------------------------------------------------------

def test_confirmation_and_rejection_across_imports_emit_no_claim(env, graph):
    ingest(graph, env.reviewed(env.review(school="Advaita")))
    assert len(snapshot(graph)["claims"]) == 1
    ingest(graph, env.reviewed(env.review("reject", reviewer="Reviewer B", school="Advaita")))
    snap = snapshot(graph)
    assert snap["claims"] == []
    assert len(snap["history"]) == 2


def test_rejection_with_only_unreviewed_copies_emits_no_claim(env, graph):
    ingest(graph, env.base)
    ingest(graph, env.reviewed(env.review("reject")))
    assert snapshot(graph)["claims"] == []


def test_dispute_inside_one_study_emits_no_claim(env, graph):
    ingest(graph, env.reviewed(env.review(), env.review("reject", reviewer="Reviewer B")))
    snap = snapshot(graph)
    assert snap["claims"] == []
    assert snap["history"][0]["record"]["review_status"] == "disputed"


def test_different_schools_across_imports_emit_no_claim(env, graph):
    ingest(graph, env.reviewed(env.review(school="Advaita")))
    ingest(graph, env.reviewed(env.review(reviewer="Reviewer B", school="Dvaita")))
    snap = snapshot(graph)
    assert snap["claims"] == []
    assert sorted(e["school"] for e in snap["history"]) == ["Advaita", "Dvaita"]


def test_missing_school_in_one_version_takes_the_other_school(env, graph):
    ingest(graph, env.reviewed(env.review()))
    assert snapshot(graph)["claims"][0]["school"] == ""
    ingest(graph, env.reviewed(env.review(reviewer="Reviewer B", school="Advaita")))
    snap = snapshot(graph)
    assert [c["school"] for c in snap["claims"]] == ["Advaita"]
    assert sorted(e["school"] for e in snap["history"]) == ["", "Advaita"]


def test_two_schools_inside_one_study_fail_and_leave_history_intact(env, graph):
    ingest(graph, env.reviewed(env.review(school="Advaita")))
    before = snapshot(graph)
    bad = env.reviewed(env.review(school="Advaita"), env.review(reviewer="Reviewer B", school="Dvaita"))
    with pytest.raises(ValueError):
        ingest(graph, bad)
    assert snapshot(graph) == before


# Validation and rollback ----------------------------------------------------------------------------

def tamper_passage_text(run):
    run["evidence"][0]["passage"]["text"] += " extra"


def tamper_quote(run):
    run["analysis"]["propositions"][0]["quote"] = "A different sentence."


def tamper_id(run):
    run["analysis"]["propositions"][0]["id"] = "0" * 64


def tamper_status_to_unreviewed(run):
    run["analysis"]["propositions"][0]["review_status"] = "unreviewed"


def tamper_drop_reviews(run):
    run["analysis"]["propositions"][0]["reviews"] = []


def tamper_review_quote(run):
    run["analysis"]["propositions"][0]["reviews"][0]["quote"] = "Another quote."


def tamper_question(run):
    run["request"]["question"] = "A different question?"


def tamper_empty_propositions(run):
    run["analysis"]["propositions"] = []


def tamper_drop_last_proposition(run):
    run["analysis"]["propositions"] = run["analysis"]["propositions"][:-1]


def tamper_index(run):
    run["index"]["input_sha256"]["manifest.json"] = "0" * 64


@pytest.mark.parametrize("tamper", [
    tamper_passage_text, tamper_quote, tamper_id, tamper_status_to_unreviewed, tamper_drop_reviews,
    tamper_review_quote, tamper_question, tamper_empty_propositions, tamper_drop_last_proposition,
    tamper_index,
])
def test_stale_or_tampered_studies_are_rejected_without_changing_history(env, graph, tamper):
    good = env.reviewed(env.review(school="Advaita"))
    assert good["analysis"]["propositions"][0]["id"] == env.prop["id"]
    ingest(graph, good)
    before = snapshot(graph)
    bad = copy.deepcopy(good)
    tamper(bad)
    with pytest.raises(ValueError):
        ingest(graph, bad)
    assert snapshot(graph) == before


def test_failed_first_import_leaves_an_empty_graph(env, graph):
    bad = copy.deepcopy(env.reviewed(env.review()))
    tamper_quote(bad)
    with pytest.raises(ValueError):
        ingest(graph, bad)
    assert snapshot(graph) == EMPTY
    ingest(graph, env.reviewed(env.review()))
    assert len(snapshot(graph)["claims"]) == 1


def test_import_is_atomic_across_root_and_followups(env, graph):
    run = env.reviewed(env.review(), follow=3)
    bad = copy.deepcopy(run)
    target = next(c for c in bad["followups"] if c["evidence"])
    target["evidence"][0]["passage"]["text"] += " extra"
    with pytest.raises(ValueError):
        ingest(graph, bad)
    assert snapshot(graph) == EMPTY
    ingest(graph, run)
    assert len(snapshot(graph)["claims"]) == 1


@pytest.mark.parametrize("bad", [None, [], "study", 5, {}, {"kind": "research"}])
def test_malformed_study_is_rejected(graph, bad):
    with pytest.raises(ValueError):
        ingest(graph, bad)
    assert snapshot(graph) == EMPTY


def test_explicit_default_corpus_gives_the_same_result(env, tmp_path):
    run = env.reviewed(env.review(school="Advaita"))
    ingest(tmp_path / "a.sqlite", run)
    ingest(tmp_path / "b.sqlite", run, corpus=DEFAULT_CORPUS)
    ingest(tmp_path / "c.sqlite", run, [], corpus=Path(DEFAULT_CORPUS))
    assert snapshot(tmp_path / "a.sqlite") == snapshot(tmp_path / "b.sqlite") == snapshot(tmp_path / "c.sqlite")


# Annotations ----------------------------------------------------------------------------------------

def annotation_id(env, run, **over):
    row = passage_of(run)
    entry = env.annotation(**over)
    return fingerprint(dict(
        version=1, rule_id="manual", rule_version=1, passage_id=row["id"], reference=row["reference"],
        source_id=row["source_id"], edition=row["edition"], attribution=row["translator"],
        quote=entry["quote"], start=entry["start"], end=entry["start"] + len(entry["quote"]),
        subject=entry["subject"], relation="PRECEDES", object=entry["object"], polarity="positive",
        modality="asserted", decision="accept", reason="Attributed annotation"))


def test_annotation_becomes_a_confirmed_claim_with_its_own_study_link(env, graph):
    run = env.base
    note = env.annotation()
    ingest(graph, run, [note])
    snap = snapshot(graph)
    new_id = annotation_id(env, run)
    assert new_id != env.prop["id"]
    (claim,) = snap["claims"]
    assert claim["id"] == new_id
    assert (claim["school"], claim["work"], claim["passage_id"]) == ("Samkhya", "Rigveda", P6)
    assert claim["studies"] == [fingerprint(run)]
    record = claim["record"]
    assert (record["rule_id"], record["reason"], record["review_status"]) == \
        ("manual", "Attributed annotation", "confirmed")
    assert record["reviews"] == [dict(note, decision="confirm", proposition_id=new_id)]
    assert record["checks"] == env.prop["checks"]
    assert sorted(e["id"] for e in snap["history"]) == sorted([new_id, env.prop["id"]])


def test_annotation_sits_next_to_reviewed_extractor_claim_sorted_by_id(env, graph):
    run = env.reviewed(env.review(school="Advaita"))
    ingest(graph, run, (env.annotation(),))
    claims = snapshot(graph)["claims"]
    assert [c["id"] for c in claims] == sorted([env.prop["id"], annotation_id(env, run)])
    assert {c["school"] for c in claims} == {"Advaita", "Samkhya"}


def test_repeating_an_annotation_import_is_idempotent(env, graph):
    run = env.base
    ingest(graph, run, [env.annotation()])
    once = snapshot(graph)
    ingest(graph, run, [env.annotation()])
    assert snapshot(graph) == once


@pytest.mark.parametrize("over", [
    dict(passage_id="rigveda_griffith_rayudu:99999-99999"),   # not a selected passage
    dict(start=101),                                          # offsets do not match the text
    dict(start=-1),
    dict(relation="FOLLOWS"),
    dict(school="  "),
    dict(subject="Nowhere"),
    dict(subject="The Gods", object="The Gods"),
])
def test_invalid_annotations_fail_atomically(env, graph, over):
    good = env.reviewed(env.review(school="Advaita"))
    ingest(graph, good)
    before = snapshot(graph)
    with pytest.raises(ValueError):
        ingest(graph, env.base, [env.annotation(**over)])
    assert snapshot(graph) == before
    fresh = graph.with_name("fresh.sqlite")
    with pytest.raises(ValueError):
        ingest(fresh, env.base, [env.annotation(), env.annotation(**over)])
    assert snapshot(fresh) == EMPTY


def test_annotation_must_be_an_object(env, graph):
    with pytest.raises(ValueError):
        ingest(graph, env.base, ["not a dict"])
    assert snapshot(graph) == EMPTY


def test_annotation_can_accompany_a_study_with_followups(env, graph):
    follow = env.run(follow=3)
    ingest(graph, follow, [env.annotation()])
    snap = snapshot(graph)
    assert [c["id"] for c in snap["claims"]] == [annotation_id(env, follow)]
    assert snap["claims"][0]["studies"] == [fingerprint(follow)]
