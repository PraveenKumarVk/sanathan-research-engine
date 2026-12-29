"""Deferred-record corrections: interview, adjudication, CLI replay, store, proofs and dashboard export.

Every review, proof input and rating here is synthetic; none of it is a scholarly result."""
import copy
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from research_engine import corpus as corpus_module
from research_engine.corpus import build_index

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ["id", "source_id", "work", "collection", "translator", "edition", "language", "quality",
            "source_file", "source_url", "license", "reference", "reference_granularity", "content_type",
            "text", "text_sha256", "line_start", "line_end", "chunk_index", "word_count"]
LINES = ["Fire causes smoke.", "Rain possibly causes floods.", "Wind causes dust."]
F1, F2, F3 = "mini_fix:1-1", "mini_fix:2-2", "mini_fix:3-3"
RAIN = "Rain possibly causes floods."


def sha(data):
    return hashlib.sha256(data).hexdigest()


def change_id(rid, subject, relation, obj):
    return sha(json.dumps([rid, subject, relation, obj], ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def correction(subject, relation, obj):
    return dict(subject=subject, relation=relation, object=obj)


def vote(record, reviewer="Amy", school="Advaita", decision="confirm", **extra):
    return dict(id=record["id"], quote=record["quote"], reviewer=reviewer, school=school, decision=decision, **extra)


# ---------------------------------------------------------------------- synthetic records

def deferred(rid, pid, quote, relation="PRECEDES", source="src", reason="The sentence qualifies the relation with a condition or hedge.",
             left="left-term", right="right-term"):
    return dict(
        id=rid, passage_id=pid, source_id=source, reference="1." + pid, quote=quote, start=0, end=len(quote), subject=None,
        relation=relation, object=None, decision="defer", polarity="unknown", modality="uncertain", reason=reason,
        speaker=None, reviews=[], review_status="unreviewed", rule_id="clause-v1", rule_version=1, version=1,
        edition="Ed", attribution="Tr",
        analysis=dict(left=left, predicate="perhaps precedes", right=right, relation=relation, reverse=False,
                      negative=False, simple=False),
        checks=dict(quote_start=1, quote_end=1, transcription_match=True))


def accepted(rid, pid, quote, subject, obj, relation="CAUSES", source="src"):
    item = deferred(rid, pid, quote, relation, source, reason="The sentence directly affirms the relation.",
                    left=subject, right=obj)
    item.update(decision="accept", polarity="positive", modality="asserted", subject=subject, object=obj)
    return item


def rejected(rid, pid, quote, left, right, relation="PRECEDES", source="src"):
    item = deferred(rid, pid, quote, relation, source, reason="The sentence directly negates the relation.", left=left, right=right)
    item.update(decision="reject", polarity="negative", modality="asserted")
    item["analysis"]["negative"] = True
    return item


def passages_for(records, preamble="Preamble sentence. "):
    return {r["passage_id"]: dict(id=r["passage_id"], source_id=r["source_id"], text=preamble + r["quote"] + " Epilogue sentence.")
            for r in records}


def adjudicate(records, votes):
    from research_engine import adjudication

    return adjudication.apply(records, votes)


def chain():
    return [deferred("d1", "p1", "Alpha perhaps precedes Beta."), deferred("d2", "p2", "Beta perhaps precedes Gamma."),
            deferred("d3", "p3", "Gamma perhaps precedes Delta.")]


def chain_votes(reviewer="Amy", school="Advaita", records=None):
    records = records or chain()
    triples = [("Alpha", "Beta"), ("Beta", "Gamma"), ("Gamma", "Delta")]
    return [vote(r, reviewer, school, correction=correction(a, "PRECEDES", b)) for r, (a, b) in zip(records, triples)]


def pipeline(records, votes):
    from research_engine import challenges, reach, traces

    applied = adjudicate(records, votes)
    passages = {r["passage_id"]: dict(source_id=r["source_id"]) for r in records}
    measured = reach.measure(passages, applied, len(passages))
    proofs = traces.trace(measured["edges"], applied)
    return applied, measured, proofs, challenges.search(proofs, applied)


# ---------------------------------------------------------------------- adjudication.apply

def test_deferred_record_with_a_valid_correction_is_confirmed_with_a_derived_effective_id():
    [record] = [deferred("d1", "p1", "Alpha perhaps precedes Beta.")]
    review = vote(record, correction=correction("Alpha", "PRECEDES", "Beta"))
    [result] = adjudicate([record], [review])
    assert result["decision"] == "defer" and result["subject"] is None and result["object"] is None
    assert result["id"] == "d1" and result["reviews"] == [review]
    assert (result["review_status"], result["school"]) == ("confirmed", "Advaita")
    assert result["effective"] == dict(subject="Alpha", relation="PRECEDES", object="Beta",
                                       id=change_id("d1", "Alpha", "PRECEDES", "Beta"))


def test_deferred_correction_may_change_the_relation():
    record = deferred("d1", "p1", "Alpha perhaps causes Beta.", relation="CAUSES")
    [result] = adjudicate([record], [vote(record, correction=correction("Alpha", "PART_OF", "Beta"))])
    assert result["effective"]["relation"] == "PART_OF"
    assert result["effective"]["id"] == change_id("d1", "Alpha", "PART_OF", "Beta")


@pytest.mark.parametrize("make", [
    lambda rec: vote(rec),
    lambda rec: vote(rec, decision="reject"),
    lambda rec: vote(rec, decision="reject", correction=correction("Alpha", "PRECEDES", "Beta")),
    lambda rec: vote(rec, correction=None),
    lambda rec: vote(rec, correction={}),
    lambda rec: vote(rec, correction=[("Alpha", "PRECEDES", "Beta")]),
    lambda rec: vote(rec, correction=correction("Alpha", "NEAR", "Beta")),
    lambda rec: vote(rec, correction=correction("Alpha", "precedes", "Beta")),
    lambda rec: vote(rec, correction=correction("Alpha", "PRECEDES", "Alpha")),
    lambda rec: vote(rec, correction=correction("Alpha", "PRECEDES", "alpha")),
    lambda rec: vote(rec, correction=correction("Gamma", "PRECEDES", "Beta")),
    lambda rec: vote(rec, correction=correction("Alpha", "PRECEDES", "Beta ")),
    lambda rec: vote(rec, correction=correction("", "PRECEDES", "Beta")),
    lambda rec: vote(rec, correction=correction("  ", "PRECEDES", "Beta")),
    lambda rec: vote(rec, correction=correction("Alpha", "PRECEDES", 7)),
    lambda rec: vote(rec, correction=dict(subject="Alpha", relation="PRECEDES")),
    lambda rec: vote(rec, correction=dict(subject="Alpha", relation="PRECEDES", object="Beta", extra="x")),
])
def test_deferred_records_accept_only_fully_validated_corrections(make):
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    with pytest.raises(ValueError):
        adjudicate([record], [make(record)])


def test_judgments_reviewed_stays_strict_for_deferred_records():
    from research_engine import judgments

    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    with pytest.raises(ValueError):
        judgments.reviewed([record], [vote(record, correction=correction("Alpha", "PRECEDES", "Beta"))])
    with pytest.raises(ValueError):
        judgments.reviewed([record], [vote(record)])
    assert judgments.reviewed([record], [])[0]["review_status"] == "unreviewed"


def test_rejected_records_and_unknown_ids_still_cannot_be_voted_on():
    negative = rejected("r1", "p1", "Alpha does not precede Beta.", "Alpha", "Beta")
    with pytest.raises(ValueError):
        adjudicate([negative], [vote(negative, correction=correction("Alpha", "PRECEDES", "Beta"))])
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    with pytest.raises(ValueError):
        adjudicate([record], [dict(vote(record, correction=correction("Alpha", "PRECEDES", "Beta")), id="missing")])
    with pytest.raises(ValueError):
        adjudicate([record], [dict(vote(record, correction=correction("Alpha", "PRECEDES", "Beta")), quote="Alpha perhaps")])


def test_two_reviewers_agreeing_on_a_deferred_correction_confirm_it_once():
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    votes = [vote(record, "Amy", correction=correction("Alpha", "PRECEDES", "Beta")),
             vote(record, "Bob", correction=correction("Alpha", "PRECEDES", "Beta"))]
    [result] = adjudicate([record], votes)
    assert result["review_status"] == "confirmed" and len(result["reviews"]) == 2
    assert result["effective"]["id"] == change_id("d1", "Alpha", "PRECEDES", "Beta")


def test_disagreeing_corrected_triples_dispute_the_record_and_remove_its_effective_triple():
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    votes = [vote(record, "Amy", correction=correction("Alpha", "PRECEDES", "Beta")),
             vote(record, "Bob", correction=correction("Beta", "PRECEDES", "Alpha"))]
    [result] = adjudicate([record], votes)
    assert result["review_status"] == "disputed" and result["effective"] is None
    assert [r["reviewer"] for r in result["reviews"]] == ["Amy", "Bob"]


def test_a_bare_confirmation_cannot_join_a_deferred_correction():
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    votes = [vote(record, "Amy", correction=correction("Alpha", "PRECEDES", "Beta")), vote(record, "Bob")]
    with pytest.raises(ValueError):
        adjudicate([record], votes)


def test_duplicate_reviewer_and_conflicting_school_on_a_deferred_record_are_rejected():
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    fix = correction("Alpha", "PRECEDES", "Beta")
    with pytest.raises(ValueError):
        adjudicate([record], [vote(record, "Amy", correction=fix), vote(record, "Amy", correction=fix)])
    with pytest.raises(ValueError):
        adjudicate([record], [vote(record, "Amy", "Advaita", correction=fix), vote(record, "Bob", "Samkhya", correction=fix)])


def test_accepted_record_behaviour_is_unchanged_and_inputs_are_never_mutated():
    fire = accepted("a1", "p1", "Fire causes smoke.", "Fire", "smoke")
    record = deferred("d1", "p2", "Alpha perhaps precedes Beta.")
    records = [fire, record]
    votes = [vote(fire), vote(record, correction=correction("Alpha", "PRECEDES", "Beta"))]
    before = copy.deepcopy((records, votes))
    result = adjudicate(records, votes)
    assert (records, votes) == before
    assert result[0]["effective"] == dict(subject="Fire", relation="CAUSES", object="smoke", id="a1")
    assert result[1]["effective"]["id"] == change_id("d1", "Alpha", "PRECEDES", "Beta")
    with pytest.raises(ValueError):
        adjudicate([fire], [vote(fire, decision="reject", correction=correction("Fire", "CAUSES", "smoke"))])


# ---------------------------------------------------------------------- interview.review

def review(records, stdin, votes=(), reviewer="Amy", school="Advaita", deferred_too=True, passages=None):
    from research_engine import interview

    out = io.StringIO()
    kwargs = dict(review_deferred=True) if deferred_too else {}
    result = interview.review(records, passages or passages_for(records), list(votes), reviewer, school, io.StringIO(stdin), out, **kwargs)
    return result, out.getvalue()


def test_deferred_records_are_not_offered_unless_requested():
    records = [deferred("d1", "p1", "Alpha perhaps precedes Beta."), accepted("a1", "p2", "Fire causes smoke.", "Fire", "smoke")]
    votes, out = review(records, "confirm\n", deferred_too=False)
    assert "Alpha perhaps" not in out and "Fire causes smoke." in out
    assert [v["id"] for v in votes] == ["a1"]
    votes, out = review(records[:1], "correct\n", deferred_too=False)
    assert votes == [] and out == ""
    from research_engine import interview

    assert interview.review(records[:1], passages_for(records), [], "Amy", "Advaita", io.StringIO(""), io.StringIO(),
                            review_deferred=False) == []


def test_review_deferred_is_keyword_only():
    from research_engine import interview

    records = [deferred("d1", "p1", "Alpha perhaps precedes Beta.")]
    with pytest.raises(TypeError):
        interview.review(records, passages_for(records), [], "Amy", "Advaita", io.StringIO(""), io.StringIO(), True)


def test_deferred_offer_shows_wording_reason_context_and_analysis():
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.", reason="Reason-for-deferral-xyz",
                      left="analysis-left-term", right="analysis-right-term")
    votes, out = review([record], "skip\n")
    assert votes == []
    for needle in ("d1", "Alpha perhaps precedes Beta.", "Reason-for-deferral-xyz", "Preamble sentence.",
                   "Epilogue sentence.", "analysis-left-term", "analysis-right-term"):
        assert needle in out, needle


def test_correct_creates_a_confirmation_vote_with_the_correction():
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    votes, out = review([record], "correct\nAlpha\nPRECEDES\nBeta\n")
    assert votes == [dict(id="d1", quote="Alpha perhaps precedes Beta.", reviewer="Amy", school="Advaita",
                          decision="confirm", correction=correction("Alpha", "PRECEDES", "Beta"))]
    assert adjudicate([record], votes)[0]["review_status"] == "confirmed"


def test_bare_confirm_and_reject_are_refused_with_an_error_and_retried():
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    votes, out = review([record], "confirm\nreject\nnonsense\ncorrect\nAlpha\nPRECEDES\nBeta\n")
    assert len(votes) == 1 and "correction" in votes[0]
    assert out.count("Error") >= 3


def test_invalid_corrections_are_reported_and_the_reviewer_can_retry_or_skip():
    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    stdin = "correct\nHail\nPRECEDES\nBeta\ncorrect\nAlpha\nNEAR\nBeta\ncorrect\nAlpha\nPRECEDES\nAlpha\ncorrect\nAlpha\nPRECEDES\nBeta\n"
    votes, out = review([record], stdin)
    assert out.count("Error") >= 3
    assert [v["correction"] for v in votes] == [correction("Alpha", "PRECEDES", "Beta")]
    votes, out = review([record], "correct\nHail\nPRECEDES\nBeta\nskip\n")
    assert votes == [] and "Error" in out


def test_skip_quit_and_eof_stop_without_inventing_votes():
    records = [deferred("d1", "p1", "Alpha perhaps precedes Beta."), deferred("d2", "p2", "Beta perhaps precedes Gamma."),
               deferred("d3", "p3", "Gamma perhaps precedes Delta.")]
    votes, out = review(records, "skip\nquit\n")
    assert votes == [] and "Alpha perhaps" in out and "Beta perhaps" in out and "Gamma perhaps" not in out
    votes, out = review(records, "")
    assert votes == [] and "Alpha perhaps" in out and "Beta perhaps" not in out
    votes, out = review(records, "correct\nAlpha\n")
    assert votes == [] and "Beta perhaps" not in out
    prior = [vote(records[0], "Zed", correction=correction("Alpha", "PRECEDES", "Beta"))]
    votes, _ = review(records, "quit\n", votes=prior)
    assert votes == prior


def test_a_reviewer_is_not_offered_a_deferred_record_they_already_corrected():
    records = [deferred("d1", "p1", "Alpha perhaps precedes Beta."), deferred("d2", "p2", "Beta perhaps precedes Gamma.")]
    prior = [vote(records[0], "Amy", correction=correction("Alpha", "PRECEDES", "Beta"))]
    votes, out = review(records, "correct\nBeta\nPRECEDES\nGamma\n", votes=prior)
    assert "Alpha perhaps" not in out and len(votes) == 2 and votes[0] == prior[0]
    other, out = review(records, "skip\nskip\n", votes=prior, reviewer="Bob")
    assert "Alpha perhaps" in out and other == prior


def test_accepted_records_keep_their_commands_when_deferred_review_is_on():
    records = [accepted("a1", "p1", "Fire causes smoke.", "Fire", "smoke"), deferred("d1", "p2", "Alpha perhaps precedes Beta.")]
    votes, out = review(records, "confirm\ncorrect\nAlpha\nPRECEDES\nBeta\n")
    assert [(v["id"], v["decision"]) for v in votes] == [("a1", "confirm"), ("d1", "confirm")]
    assert "correction" not in votes[0] and "correction" in votes[1]


def test_empty_queue_returns_the_votes_unchanged():
    from research_engine import interview

    fire = accepted("a1", "p1", "Fire causes smoke.", "Fire", "smoke")
    done = [vote(fire, "Amy")]
    for flag in (False, True):
        assert interview.review([], {}, [], "Amy", "Advaita", io.StringIO(""), io.StringIO(), review_deferred=flag) == []
        out = io.StringIO()
        # Everything is already reviewed by Amy, so there is nothing to offer and no input is read.
        assert interview.review([fire], passages_for([fire]), done, "Amy", "Advaita", io.StringIO("quit\n"), out,
                                review_deferred=flag) == done
        assert out.getvalue() == ""
    only_deferred = [deferred("d1", "p1", "Alpha perhaps precedes Beta.")]
    assert interview.review(only_deferred, passages_for(only_deferred), [], "Amy", "Advaita", io.StringIO("correct\n"),
                            io.StringIO(), review_deferred=False) == []


def test_invalid_reviewer_school_or_passage_still_fail_with_deferred_review():
    from research_engine import interview

    record = deferred("d1", "p1", "Alpha perhaps precedes Beta.")
    ok = passages_for([record])
    for reviewer, school in (("", "S"), (" ", "S"), ("A", ""), ("A", None), (None, "S")):
        with pytest.raises(ValueError):
            interview.review([record], ok, [], reviewer, school, io.StringIO(""), io.StringIO(), review_deferred=True)
    for bad in ({}, {"p1": None}, {"p1": dict(text=None)}, [], None):
        with pytest.raises(ValueError):
            interview.review([record], bad, [], "Amy", "Advaita", io.StringIO("skip\n"), io.StringIO(), review_deferred=True)


# ---------------------------------------------------------------------- proofs from synthetic corrections

def triples(proofs):
    return sorted((p["subject"], p["object"], len(p["steps"])) for p in proofs)


FULL_CHAIN = sorted([
    ("entity:alpha", "entity:beta", 1), ("entity:beta", "entity:gamma", 1), ("entity:gamma", "entity:delta", 1),
    ("entity:alpha", "entity:gamma", 2), ("entity:beta", "entity:delta", 2), ("entity:alpha", "entity:delta", 3)])


def test_corrected_deferred_records_compose_into_permitted_precedes_chains_with_cited_premises():
    records = chain()
    applied, measured, proofs, _ = pipeline(records, chain_votes())
    assert [e["original_id"] for e in measured["edges"]] == ["d1", "d2", "d3"]
    assert [e["id"] for e in measured["edges"]] == [change_id(r["id"], a, "PRECEDES", b) for r, (a, b) in zip(
        records, [("Alpha", "Beta"), ("Beta", "Gamma"), ("Gamma", "Delta")])]
    assert triples(proofs) == FULL_CHAIN
    assert {p["relation"] for p in proofs} == {"PRECEDES"}
    three = next(p for p in proofs if len(p["steps"]) == 3)
    assert three["passages"] == ["p1", "p2", "p3"] and three["school"] == "Advaita" and three["source_id"] == "src"
    assert [item["original_id"] for item in three["evidence"]] == ["d1", "d2", "d3"]
    assert [item["quote"] for item in three["evidence"]] == [r["quote"] for r in records]
    assert [item["effective"]["id"] for item in three["evidence"]] == three["steps"]
    assert [item["reviews"][0]["correction"]["object"] for item in three["evidence"]] == ["Beta", "Gamma", "Delta"]
    assert all(item["reviews"][0]["school"] == "Advaita" for item in three["evidence"])
    assert applied[0]["decision"] == "defer"


@pytest.mark.parametrize("variant", ["same-passage", "other-school", "other-source", "unreviewed-middle"])
def test_existing_proof_constraints_still_block_composition(variant):
    records = chain()
    votes = chain_votes()
    if variant == "same-passage":
        for record in records:
            record["passage_id"] = "p1"
    elif variant == "other-school":
        votes[1] = vote(records[1], "Bob", "Samkhya", correction=correction("Beta", "PRECEDES", "Gamma"))
    elif variant == "other-source":
        records[1]["source_id"] = "other"
    else:
        votes.pop(1)
    _, measured, proofs, _ = pipeline(records, votes)
    assert all(len(p["steps"]) == 1 for p in proofs)
    assert len(proofs) == len(measured["edges"]) == (2 if variant == "unreviewed-middle" else 3)


def test_disagreeing_corrections_remove_the_edge_and_every_dependent_conclusion():
    records = chain()
    votes = chain_votes() + [vote(records[1], "Bob", correction=correction("Gamma", "PRECEDES", "Beta"))]
    applied, measured, proofs, hypotheses = pipeline(records, votes)
    assert applied[1]["review_status"] == "disputed" and applied[1]["effective"] is None
    assert [e["original_id"] for e in measured["edges"]] == ["d1", "d3"]
    assert triples(proofs) == [("entity:alpha", "entity:beta", 1), ("entity:gamma", "entity:delta", 1)]
    assert len(hypotheses) == 2
    # Withdrawing the dissent restores the whole chain.
    _, _, restored, _ = pipeline(records, votes[:3])
    assert triples(restored) == FULL_CHAIN


def test_conflicting_leads_and_counterevidence_reach_the_challenge_search():
    records = chain() + [
        deferred("d4", "p4", "Beta perhaps precedes Alpha."),
        rejected("r5", "p5", "Alpha does not precede Beta.", "Alpha", "Beta"),
    ]
    votes = chain_votes(records=records[:3]) + [vote(records[3], correction=correction("Beta", "PRECEDES", "Alpha"))]
    _, _, proofs, hypotheses = pipeline(records, votes)
    lead = next(h for h in hypotheses if (h["lead"]["subject"], h["lead"]["object"]) == ("entity:alpha", "entity:beta"))
    assert lead["lead"]["relation"] == "PRECEDES"
    assert lead["assessment"]["status"] == "contested"
    assert [p["steps"] for p in lead["assessment"]["alternatives"]] == [[change_id("d4", "Beta", "PRECEDES", "Alpha")]]
    assert lead["negative_leads"] == ["r5"]
    reverse = next(h for h in hypotheses if (h["lead"]["subject"], h["lead"]["object"]) == ("entity:beta", "entity:alpha"))
    assert reverse["assessment"]["status"] == "contested" and reverse["negative_leads"] == []
    assert any(len(p["steps"]) == 3 for p in proofs)


# ---------------------------------------------------------------------- SQLite persistence and withdrawal

class Literal:
    def check(self, row, quote):
        return dict(quote_start=row["line_start"], quote_end=row["line_start"], transcription_match=True)


def store_passages():
    rows = {}
    for number, text in enumerate(LINES[:2], 1):
        pid = "src:%d-%d" % (number, number)
        rows[pid] = dict(id=pid, source_id="src", work="Work", collection="Mini", translator="Tr", edition="Ed",
                         language="en", quality="digital_transcription", content_type="translation",
                         reference="1.%d" % number, reference_granularity="section", text=text, line_start=number,
                         line_end=number, partition="chunks_text.jsonl", quality_flags=[])
    return rows


def test_store_persists_corrections_and_supports_dispute_withdrawal(tmp_path):
    from research_engine import field_store

    path = tmp_path / "field.db"
    passages = store_passages()
    with field_store.session(path, passages, Literal()) as state:
        rain = next(r for r in state.records if r["quote"] == RAIN)
        assert rain["decision"] == "defer" and state.votes == []
        amy = vote(rain, "Amy", correction=correction("Rain", "CAUSES", "floods"))
        bob = vote(rain, "Bob", correction=correction("Rain", "PART_OF", "floods"))
        assert adjudicate(state.records, [amy, bob])[1]["review_status"] == "disputed"
        state.save([amy, bob])
    assert path.read_bytes()[:16] == b"SQLite format 3\x00"

    with field_store.session(path, passages, Literal()) as state:
        assert state.votes == [amy, bob]
        assert [r["review_status"] for r in adjudicate(state.records, state.votes)] == ["unreviewed", "disputed"]
        state.save([amy])

    with field_store.session(path, passages, Literal()) as state:
        assert state.votes == [amy]
        result = adjudicate(state.records, state.votes)[1]
        assert result["review_status"] == "confirmed"
        assert result["effective"]["id"] == change_id(rain["id"], "Rain", "CAUSES", "floods")
        state.save([])

    with field_store.session(path, passages, Literal()) as state:
        assert state.votes == []
        assert adjudicate(state.records, state.votes)[1]["review_status"] == "unreviewed"


def test_store_rejects_an_invalid_deferred_correction_without_writing(tmp_path):
    from research_engine import field_store

    path = tmp_path / "field.db"
    passages = store_passages()
    with field_store.session(path, passages, Literal()) as state:
        rain = next(r for r in state.records if r["quote"] == RAIN)
        state.save([vote(rain, correction=correction("Rain", "CAUSES", "floods"))])
    before = path.read_bytes()
    with pytest.raises(ValueError):
        with field_store.session(path, passages, Literal()) as state:
            state.save([vote(rain, correction=correction("Hail", "CAUSES", "floods"))])
    assert path.read_bytes() == before
    with field_store.session(path, passages, Literal()) as state:
        assert len(state.votes) == 1 and state.votes[0]["correction"]["subject"] == "Rain"


# ---------------------------------------------------------------------- CLI over a miniature corpus

def write_corpus(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "sources").mkdir(exist_ok=True)
    data = ("\n".join(LINES) + "\n").encode("utf-8")
    (root / "sources" / "mini_fix.txt").write_bytes(data)
    manifest = [dict(source_id="mini_fix", work="Mini Fix", collection="Mini", translator="Test Translator", edition="Test Edition",
                     language="en", source_url="https://example.invalid/mini_fix", license="Test license",
                     quality="digital_transcription", source_file="sources/mini_fix.txt", content_type="translation",
                     source_sha256=sha(data), source_line_count=len(LINES))]
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (root / "schema.json").write_text(json.dumps({"type": "object", "required": REQUIRED}), encoding="utf-8")
    rows = []
    for number, text in enumerate(LINES, 1):
        rows.append(dict(id="mini_fix:%d-%d" % (number, number), source_id="mini_fix", work="Mini Fix", collection="Mini",
                         translator="Test Translator", edition="Test Edition", language="en", quality="digital_transcription",
                         source_file="sources/mini_fix.txt", source_url="https://example.invalid/mini_fix", license="Test license",
                         reference="Section %d" % number, reference_granularity="section", content_type="translation",
                         text=text, text_sha256=sha(text.encode()), line_start=number, line_end=number, chunk_index=number,
                         word_count=len(text.split())))
    for name in corpus_module.PARTITIONS:
        items = rows if name == "chunks_text.jsonl" else []
        (root / name).write_text("".join(json.dumps(row) + "\n" for row in items), encoding="utf-8")


def run(*args, stdin=None):
    env = dict(os.environ, PYTHONHASHSEED="random")
    return subprocess.run([sys.executable, "-m", "research_engine.field_atlas"] + [str(arg) for arg in args], cwd=ROOT,
                          input=None if stdin is None else stdin.encode("utf-8"), capture_output=True, env=env, timeout=180)


def parsed(proc):
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


def assert_clean_failure(proc):
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 2, (proc.returncode, err)
    assert proc.stdout == b""
    assert err.strip() and "Traceback" not in err and len(err.strip().splitlines()) <= 6


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def fix(tmp_path_factory):
    base = tmp_path_factory.mktemp("fix")
    root, database = base / "corpus", base / "index.db"
    write_corpus(root)
    build_index(database, root)
    plain = run(database, "--corpus", root)
    result = parsed(plain)
    records = {r["quote"]: r for r in result["graph"]["records"]}
    (base / "work").mkdir()
    index = result["graph"]["index"]
    digest = sha(json.dumps(index, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return dict(base=base, root=root, db=database, work=base / "work", plain=plain, result=result, digest=digest,
                fire=records["Fire causes smoke."], rain=records[RAIN], wind=records["Wind causes dust."])


def args_for(fix, **files):
    args = [fix["db"], "--corpus", fix["root"]]
    for name, value in files.items():
        args += ["--" + name, value]
    return args


def prompted(proc):
    """IDs of the records the interview offered, in order (prompts end without newlines, so search the stream)."""
    return re.findall(r"Record ([0-9a-f]{64}) \(", proc.stderr.decode("utf-8"))


def rain_vote(fix, reviewer="Amy", school="Advaita", fix_triple=("Rain", "CAUSES", "floods")):
    return vote(fix["rain"], reviewer, school, correction=correction(*fix_triple))


def votes_file(fix, name, votes):
    return write_json(fix["work"] / name, votes)


def reserve_file(fix, name, groups):
    return write_json(fix["work"] / name, dict(index_sha256=fix["digest"], groups=groups))


def test_plain_run_defers_the_hedged_sentence_and_offers_no_edge(fix):
    assert fix["rain"]["decision"] == "defer" and fix["rain"]["subject"] is None
    assert fix["result"]["graph"]["edges"] == []


@pytest.mark.parametrize("extra", [[], ["--reviewer", "Amy"], ["--school", "Advaita"], ["--reviewer", " ", "--school", "Advaita"],
                                   ["--reviewer", "Amy", "--school", ""]])
def test_review_deferred_requires_nonblank_reviewer_and_school(fix, extra):
    assert_clean_failure(run(*args_for(fix), "--review-deferred", *extra, stdin="skip\n"))


def test_default_interview_never_offers_deferred_records(fix):
    proc = run(*args_for(fix), "--reviewer", "Amy", "--school", "Advaita", stdin="skip\n" * 5)
    assert parsed(proc)["votes"] == []
    shown = prompted(proc)
    assert shown == [fix["fire"]["id"], fix["wind"]["id"]]


def test_review_deferred_offers_the_deferred_record_and_records_the_correction(fix):
    stdin = "skip\ncorrect\nRain\nCAUSES\nfloods\nskip\n"
    proc = run(*args_for(fix), "--reviewer", "Amy", "--school", "Advaita", "--review-deferred", stdin=stdin)
    result = parsed(proc)
    assert prompted(proc) == [fix["fire"]["id"], fix["rain"]["id"], fix["wind"]["id"]]
    err = proc.stderr.decode("utf-8")
    assert RAIN in err and fix["rain"]["reason"] in err
    expected = rain_vote(fix)
    assert result["votes"] == [expected]
    record = next(r for r in result["graph"]["records"] if r["id"] == fix["rain"]["id"])
    assert (record["decision"], record["subject"], record["object"]) == ("defer", None, None)
    assert record["review_status"] == "confirmed" and record["reviews"] == [expected]
    assert record["effective"] == dict(subject="Rain", relation="CAUSES", object="floods",
                                       id=change_id(fix["rain"]["id"], "Rain", "CAUSES", "floods"))
    [edge] = result["graph"]["edges"]
    assert (edge["original_id"], edge["id"], edge["relation"]) == (fix["rain"]["id"], record["effective"]["id"], "CAUSES")
    total = result["graph"]["coverage"]["total"]
    assert (total["reviewed"], total["confirmed"], total["relations"]) == (1, 1, {"CAUSES": 1})


def test_review_deferred_retries_invalid_entries_then_accepts_eof(fix):
    stdin = "skip\nconfirm\nreject\ncorrect\nHail\nCAUSES\nfloods\ncorrect\nRain\nCAUSES\nfloods\n"
    proc = run(*args_for(fix), "--reviewer", "Amy", "--school", "Advaita", "--review-deferred", stdin=stdin)
    result = parsed(proc)
    assert result["votes"] == [rain_vote(fix)]
    assert proc.stderr.decode("utf-8").count("Error") >= 3
    short = run(*args_for(fix), "--reviewer", "Amy", "--school", "Advaita", "--review-deferred", stdin="skip\ncorrect\nRain\n")
    assert parsed(short)["votes"] == []


def test_replaying_the_correction_from_a_votes_file_matches_the_interview_exactly(fix):
    stdin = "skip\ncorrect\nRain\nCAUSES\nfloods\nskip\n"
    interviewed = run(*args_for(fix), "--reviewer", "Amy", "--school", "Advaita", "--review-deferred", stdin=stdin)
    replay = run(*args_for(fix, votes=votes_file(fix, "amy.json", [rain_vote(fix)])))
    assert interviewed.returncode == replay.returncode == 0
    assert interviewed.stdout == replay.stdout


@pytest.mark.parametrize("name, make", [
    ("bare-confirm", lambda rec: vote(rec)),
    ("bare-reject", lambda rec: vote(rec, decision="reject")),
    ("reject-with-correction", lambda rec: vote(rec, decision="reject", correction=correction("Rain", "CAUSES", "floods"))),
    ("bad-relation", lambda rec: vote(rec, correction=correction("Rain", "NEAR", "floods"))),
    ("not-verbatim", lambda rec: vote(rec, correction=correction("Hail", "CAUSES", "floods"))),
    ("same-arguments", lambda rec: vote(rec, correction=correction("Rain", "CAUSES", "Rain"))),
    ("missing-key", lambda rec: vote(rec, correction=dict(subject="Rain", relation="CAUSES"))),
    ("extra-key", lambda rec: vote(rec, correction=dict(subject="Rain", relation="CAUSES", object="floods", note="x"))),
    ("blank", lambda rec: vote(rec, correction=correction(" ", "CAUSES", "floods"))),
    ("wrong-quote", lambda rec: dict(vote(rec, correction=correction("Rain", "CAUSES", "floods")), quote="Rain possibly")),
])
def test_malformed_deferred_votes_fail_cleanly(fix, name, make):
    assert_clean_failure(run(*args_for(fix, votes=votes_file(fix, "bad-%s.json" % name, [make(fix["rain"])]))))


def test_malformed_vote_leaves_the_store_untouched(fix, tmp_path):
    store = tmp_path / "field.db"
    good = votes_file(fix, "good-store.json", [rain_vote(fix)])
    assert run(*args_for(fix, store=store, votes=good)).returncode == 0
    before = store.read_bytes()
    bad = votes_file(fix, "bad-store.json", [vote(fix["wind"], "Amy"), vote(fix["rain"], "Bob")])
    assert_clean_failure(run(*args_for(fix, store=store, votes=bad)))
    assert store.read_bytes() == before


def test_disagreeing_corrections_dispute_the_record_through_the_cli(fix):
    votes = [rain_vote(fix, "Amy"), rain_vote(fix, "Bob", fix_triple=("Rain", "PART_OF", "floods"))]
    result = parsed(run(*args_for(fix, votes=votes_file(fix, "dispute.json", votes))))
    record = next(r for r in result["graph"]["records"] if r["id"] == fix["rain"]["id"])
    assert record["review_status"] == "disputed" and record["effective"] is None
    assert result["graph"]["edges"] == [] and result["proofs"] == [] and result["hypotheses"] == []
    total = result["graph"]["coverage"]["total"]
    assert (total["reviewed"], total["confirmed"], total["relations"]) == (1, 0, {})
    assert result["votes"] == votes


def test_full_history_survives_interview_store_and_warm_replay(fix, tmp_path):
    store = tmp_path / "field.db"
    amy = rain_vote(fix, "Amy")
    first = parsed(run(*args_for(fix, store=store, votes=votes_file(fix, "amy-history.json", [amy]))))
    assert first["votes"] == [amy]
    bob_input = "skip\ncorrect\nRain\nCAUSES\nfloods\nskip\n"
    second_proc = run(*args_for(fix, store=store), "--reviewer", "Bob", "--school", "Advaita", "--review-deferred", stdin=bob_input)
    second = parsed(second_proc)
    bob = rain_vote(fix, "Bob")
    assert second["votes"] == [amy, bob]
    record = next(r for r in second["graph"]["records"] if r["id"] == fix["rain"]["id"])
    assert [r["reviewer"] for r in record["reviews"]] == ["Amy", "Bob"] and record["review_status"] == "confirmed"
    assert len(second["graph"]["edges"]) == 1
    warm = run(*args_for(fix, store=store))
    assert warm.returncode == 0 and warm.stdout == second_proc.stdout


def test_deferred_records_in_reserved_passages_are_refused_and_never_offered(fix):
    reserve = reserve_file(fix, "reserve-rain.json", [[F2]])
    votes = votes_file(fix, "reserved-vote.json", [rain_vote(fix)])
    assert_clean_failure(run(*args_for(fix, reserve=reserve, votes=votes)))
    proc = run(*args_for(fix, reserve=reserve), "--reviewer", "Amy", "--school", "Advaita", "--review-deferred", stdin="skip\n" * 5)
    result = parsed(proc)
    assert prompted(proc) == [fix["fire"]["id"], fix["wind"]["id"]]
    assert result["votes"] == []


def test_heldout_passages_also_block_deferred_corrections(fix):
    heldout = write_json(fix["work"] / "heldout-rain.json", [fix["rain"]["id"]])
    votes = votes_file(fix, "heldout-vote.json", [rain_vote(fix)])
    assert_clean_failure(run(*args_for(fix, heldout=heldout, votes=votes)))


# ---------------------------------------------------------------------- dashboard export and CLI reimport

HARNESS = textwrap.dedent("""
    const {JSDOM, VirtualConsole} = require('jsdom');
    const fs = require('fs');
    const input = JSON.parse(fs.readFileSync(0, 'utf8'));
    const errors = [];
    const vc = new VirtualConsole();
    vc.on('jsdomError', e => errors.push(String(e && e.message || e)));
    vc.on('error', e => errors.push(String(e)));
    const dom = new JSDOM(input.html, {runScripts: 'dangerously', virtualConsole: vc, url: 'http://localhost/', pretendToBeVisual: true});
    const w = dom.window, d = w.document;
    const blobs = [];
    w.URL.createObjectURL = b => { blobs.push(b); return 'blob:fake'; };
    w.URL.revokeObjectURL = () => {};
    w.HTMLAnchorElement.prototype.click = function () { blobs.push(this.href && this.href.startsWith('data:') ? this.href : null); };
    function fromData(h) {
      const parts = h.split(','); const meta = parts.shift(); const body = parts.join(',');
      return /;base64/.test(meta) ? Buffer.from(body, 'base64').toString('utf8') : decodeURIComponent(body);
    }
    const out = {errors, blobIsBlob: null};
    function text(el) { return (el.textContent || '').trim(); }
    function buttons(re) { return [...d.querySelectorAll('button, [role=button], input[type=button]')].filter(b => re.test(text(b) || b.value || '')); }
    out.confirmButtons = buttons(/^confirm\\b/i).length;
    out.rejectButtons = buttons(/^reject\\b/i).length;
    function field(re) {
      return [...d.querySelectorAll('input, select, textarea')].find(el => {
        const lab = el.id ? d.querySelector('label[for="' + el.id + '"]') : null;
        return re.test([el.id, el.name, el.getAttribute('aria-label'), el.placeholder, lab && lab.textContent].join(' '));
      });
    }
    function fire(el, name) { el.dispatchEvent(new w.Event(name, {bubbles: true})); }
    function setField(re, value) { const el = field(re); el.value = value; fire(el, 'input'); fire(el, 'change'); }
    async function readBlob(b) {
      return await new Promise((res, rej) => { const r = new w.FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsText(b); });
    }
    (async () => {
      if (input.stage) {
        setField(/reviewer/i, input.stage.reviewer);
        setField(/school/i, input.stage.school);
        const target = input.stage.quote;
        const holders = [...d.querySelectorAll('#records *')].filter(el => el.textContent.includes(target));
        const small = holders.sort((x, y) => x.textContent.length - y.textContent.length)[0];
        if (small) { small.click && small.click(); fire(small, 'click'); }
        function ownerLen(b) {
          let el = b.parentElement;
          while (el && el !== d.body) { if (el.textContent.includes(target)) return el.textContent.length; el = el.parentElement; }
          return Infinity;
        }
        const wanted = buttons(new RegExp('^' + input.stage.decision, 'i')).filter(b => ownerLen(b) < Infinity)
          .sort((x, y) => ownerLen(x) - ownerLen(y));
        out.stageButtons = wanted.length;
        if (wanted.length) { wanted[0].click(); }
        const exp = d.getElementById('export-votes');
        const trigger = exp && (exp.matches('button, [role=button]') ? exp : exp.querySelector('button, [role=button], a'));
        if (trigger) { trigger.click(); }
        const real = blobs.filter(Boolean);
        out.downloads = real.length;
        const last = real[real.length - 1];
        out.blobIsBlob = last && typeof last !== 'string' ? last instanceof w.Blob : false;
        out.exported = !real.length ? null : (typeof last === 'string' ? fromData(last) : await readBlob(last));
      }
      process.stdout.write(JSON.stringify(out));
    })();
""")


def jsdom_run(tmp_path, html, stage=None):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not available")
    probe = subprocess.run([node, "-e", "require('jsdom')"], capture_output=True, text=True, cwd=tmp_path)
    if probe.returncode != 0:
        pytest.skip("jsdom is not installed; set NODE_PATH to a jsdom 25 installation")
    script = tmp_path / "harness.js"
    script.write_text(HARNESS, encoding="utf-8")
    proc = subprocess.run([node, str(script)], input=json.dumps(dict(html=html, stage=stage)), capture_output=True,
                          text=True, cwd=tmp_path, timeout=90)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_dashboard_vote_export_uses_a_real_blob_and_reimports_through_the_cli(fix, tmp_path):
    prior = vote(fix["wind"], "Amy", "Advaita")
    page = tmp_path / "page.html"
    first = run(*args_for(fix, html=page, votes=votes_file(fix, "prior-wind.json", [prior])))
    assert first.returncode == 0
    stage = dict(reviewer="Cara", school="Advaita", quote="Fire causes smoke.", decision="confirm")
    out = jsdom_run(tmp_path, page.read_text(encoding="utf-8"), stage)
    assert out["errors"] == []
    assert out["stageButtons"] >= 1 and out["downloads"] == 1 and out["blobIsBlob"] is True
    exported = json.loads(out["exported"])
    new = vote(fix["fire"], "Cara", "Advaita")
    assert exported == [prior, new]

    reimported = run(*args_for(fix, votes=votes_file(fix, "exported.json", exported)))
    result = parsed(reimported)
    assert result["votes"] == exported
    assert sorted(e["original_id"] for e in result["graph"]["edges"]) == sorted([fix["fire"]["id"], fix["wind"]["id"]])
    expected = run(*args_for(fix, votes=votes_file(fix, "expected.json", [prior, new])))
    assert reimported.stdout == expected.stdout


def test_dashboard_offers_decision_controls_only_for_unreserved_accepted_records(fix, tmp_path):
    open_page, closed_page = tmp_path / "open.html", tmp_path / "closed.html"
    assert run(*args_for(fix, html=open_page)).returncode == 0
    open_out = jsdom_run(tmp_path, open_page.read_text(encoding="utf-8"))
    assert open_out["errors"] == []
    assert open_out["confirmButtons"] == 2 and open_out["rejectButtons"] == 2

    reserve = reserve_file(fix, "reserve-all.json", [[F1], [F2], [F3]])
    assert run(*args_for(fix, html=closed_page, reserve=reserve)).returncode == 0
    closed_out = jsdom_run(tmp_path, closed_page.read_text(encoding="utf-8"))
    assert closed_out["errors"] == []
    assert closed_out["confirmButtons"] == 0 and closed_out["rejectButtons"] == 0

    partial = tmp_path / "partial.html"
    assert run(*args_for(fix, html=partial, reserve=reserve_file(fix, "reserve-one.json", [[F1]]))).returncode == 0
    partial_out = jsdom_run(tmp_path, partial.read_text(encoding="utf-8"))
    assert partial_out["confirmButtons"] == 1
