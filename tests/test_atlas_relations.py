"""Tests for research_engine.relations using literal rows and a fake verifier."""
import copy
import json

import pytest

from research_engine import propositions, relations
from research_engine.corpus import digest

RIG = "rigveda_griffith_rayudu"
FIELDS = {"version", "rule_id", "rule_version", "passage_id", "reference", "source_id", "edition",
          "attribution", "quote", "start", "end", "subject", "relation", "object", "polarity",
          "modality", "decision", "reason", "id", "checks", "reviews", "review_status"}


class FakeVerifier:
    def __init__(self, error=None):
        self.calls, self.error = [], error

    def check(self, row, quote):
        self.calls.append(quote)
        if self.error:
            raise self.error
        assert quote in row["text"]
        return {"quote_start": 1, "quote_end": 1, "transcription_match": True, "echo": quote}


def make_row(text, source=RIG, **over):
    row = dict(id=source + ":1-1", source_id=source, work="Work", reference="1.1", edition="Ed 1900",
               translator="A. Translator", text=text, partition="chunks_text.jsonl",
               quality="digital_transcription", content_type="translation", quality_flags=[],
               line_start=1, line_end=1)
    row.update(over)
    return row


def run(text, source="mini_text", **over):
    return relations.extract(make_row(text, source, **over), FakeVerifier())


def identity(record):
    body = {k: v for k, v in record.items() if k not in ("id", "checks", "reviews", "review_status")}
    return digest(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def only(records, relation):
    found = [r for r in records if r["relation"] == relation]
    assert len(found) == 1
    return found[0]


# ---- the identity helper matches the pilot ----------------------------------------------------

def test_identity_helper_matches_pilot_records():
    pilot = propositions.extract_propositions(make_row("The Gods are later than this world's production."),
                                              FakeVerifier())
    assert pilot and all(r["id"] == identity(r) for r in pilot)


# ---- Rigveda temporal records are the pilot's, unchanged ---------------------------------------

RIG_TEXT = ("The Gods are later than this world's production. Who knows whence it came? "
            "Hymns are not later than the Gods. Was fire later than water? Or perhaps he knows not.")


def test_rigveda_temporal_records_equal_pilot_output():
    row = make_row(RIG_TEXT)
    pilot = propositions.extract_propositions(copy.deepcopy(row), FakeVerifier())
    got = [r for r in relations.extract(row, FakeVerifier()) if r["rule_id"] == "later-than"]
    assert pilot and got == pilot
    assert {r["decision"] for r in pilot} >= {"accept", "reject", "defer"}


def test_rigveda_row_without_new_cues_equals_pilot_exactly():
    row = make_row(RIG_TEXT)
    assert relations.extract(row, FakeVerifier()) == propositions.extract_propositions(row, FakeVerifier())


# ---- later-than extends to other sources -------------------------------------------------------

def swap_source(pilot_records, row, source):
    out = []
    for rec in pilot_records:
        rec = copy.deepcopy(rec)
        rec["source_id"] = source
        rec["passage_id"] = row["id"]
        rec["id"] = identity(rec)
        out.append(rec)
    return out


def test_other_sources_get_same_later_than_classification_and_direction():
    row = make_row(RIG_TEXT, "mini_text")
    expected = swap_source(propositions.extract_propositions(make_row(RIG_TEXT, id=row["id"]), FakeVerifier()),
                           row, "mini_text")
    got = relations.extract(row, FakeVerifier())
    assert expected and got == expected
    first = got[0]
    assert (first["subject"], first["relation"], first["object"]) == ("this world's production", "PRECEDES", "The Gods")
    assert first["rule_id"] == "later-than" and first["decision"] == "accept"
    assert first["source_id"] == "mini_text" and first["passage_id"] == row["id"]


def test_later_than_in_other_source_respects_material_issue():
    row = make_row("The Gods are later than this world.", "mini_text", quality_flags=["duplicate_reference"])
    (rec,) = relations.extract(row, FakeVerifier())
    assert rec["decision"] == "defer" and rec["subject"] is None and rec["object"] is None
    assert rec["reason"] == propositions._material_issue(row)


# ---- affirmative new relations -----------------------------------------------------------------

def test_causes_record_has_exact_fields_and_identity():
    row = make_row("Fire causes smoke.", "mini_text")
    verifier = FakeVerifier()
    (rec,) = relations.extract(row, verifier)
    assert set(rec) == FIELDS
    assert rec["version"] == 1 and rec["rule_id"] == "causes" and rec["rule_version"] == 1
    assert (rec["passage_id"], rec["reference"], rec["source_id"]) == (row["id"], "1.1", "mini_text")
    assert (rec["edition"], rec["attribution"]) == ("Ed 1900", "A. Translator")
    assert (rec["quote"], rec["start"], rec["end"]) == ("Fire causes smoke.", 0, 18)
    assert (rec["subject"], rec["relation"], rec["object"]) == ("Fire", "CAUSES", "smoke")
    assert (rec["polarity"], rec["modality"], rec["decision"]) == ("positive", "asserted", "accept")
    assert isinstance(rec["reason"], str) and rec["reason"].strip()
    assert rec["id"] == identity(rec)
    assert rec["checks"] == FakeVerifier().check(row, "Fire causes smoke.")
    assert rec["reviews"] == [] and rec["review_status"] == "unreviewed"
    assert verifier.calls == ["Fire causes smoke."]


def test_part_of_record():
    text = "  The wind is part of the storm."
    (rec,) = run(text)
    assert rec["rule_id"] == "part-of" and rec["rule_version"] == 1 and rec["relation"] == "PART_OF"
    assert (rec["subject"], rec["object"]) == ("The wind", "the storm")
    assert (rec["start"], rec["end"]) == (2, len(text)) and text[rec["start"]:rec["end"]] == rec["quote"]
    assert (rec["decision"], rec["polarity"], rec["modality"]) == ("accept", "positive", "asserted")
    assert rec["id"] == identity(rec)


@pytest.mark.parametrize("text,subject,obj", [
    ("FIRE CAUSES SMOKE.", "FIRE", "SMOKE"),
    ("Fire   causes\tsmoke.", "Fire", "smoke"),
    ("The old Fire causes the dark Smoke.", "The old Fire", "the dark Smoke"),
    ("The king's anger causes the war-drum's noise.", "The king's anger", "the war-drum's noise"),
    ("The ancient red river water bed causes floods.", "The ancient red river water bed", "floods"),
    ("Fire causes the ancient red river water bed.", "Fire", "the ancient red river water bed"),
])
def test_causes_arguments_preserve_case_articles_and_spacing_forms(text, subject, obj):
    (rec,) = run(text)
    assert (rec["decision"], rec["relation"], rec["subject"], rec["object"]) == ("accept", "CAUSES", subject, obj)


@pytest.mark.parametrize("text", ["The Wind IS  PART\nOF the Storm.", "the wind Is Part Of the storm."])
def test_part_of_is_case_insensitive_with_flexible_spaces(text):
    (rec,) = run(text)
    assert rec["decision"] == "accept" and rec["relation"] == "PART_OF"
    assert rec["subject"].lower() == "the wind" and rec["object"].lower() == "the storm"


def test_new_relations_also_apply_to_the_rigveda_source():
    (rec,) = run("Fire causes smoke.", RIG)
    assert rec["rule_id"] == "causes" and rec["decision"] == "accept" and rec["source_id"] == RIG


# ---- rejects -----------------------------------------------------------------------------------

@pytest.mark.parametrize("text,relation", [
    ("Fire does not cause smoke.", "CAUSES"), ("Fire DOES  NOT cause smoke.", "CAUSES"),
    ("The wind is not part of the storm.", "PART_OF"), ("The wind IS NOT  PART OF the storm.", "PART_OF"),
])
def test_direct_negations_are_rejected(text, relation):
    (rec,) = run(text)
    assert (rec["decision"], rec["polarity"], rec["modality"], rec["relation"]) == (
        "reject", "negative", "asserted", relation)
    assert rec["rule_id"] == {"CAUSES": "causes", "PART_OF": "part-of"}[relation]
    assert isinstance(rec["reason"], str) and rec["reason"].strip() and rec["id"] == identity(rec)


# ---- deferrals ---------------------------------------------------------------------------------

def deferred(text, relation, modality=None, **over):
    recs = run(text, **over)
    rec = only(recs, relation)
    assert rec["decision"] == "defer" and rec["polarity"] == "unknown"
    assert rec["subject"] is None and rec["object"] is None
    assert isinstance(rec["reason"], str) and rec["reason"].strip()
    assert rec["id"] == identity(rec) and rec["checks"]["echo"] == rec["quote"]
    if modality:
        assert rec["modality"] == modality
    return rec


@pytest.mark.parametrize("text", [
    "Fire causes smoke and ash.",                 # conjunction
    "Fire and wind causes smoke.",
    "Fire, which burns, causes smoke.",           # clause / comma
    "Fire causes smoke, ash.",
    "Fire causes smoke; ash follows.",            # ambiguous punctuation
    "Fire causes smoke: ash follows.",
    "Fire causes smoke - ash.",
    "Fire causes smoke when it rains.",           # clause
    "Fire burns and causes smoke.",
    "Fire causes fire.",                          # not distinct
    "Fire causes 5 floods.",                      # not letters
    "Fire causes smoke2.",
    "One two three four five six seven causes floods.",   # more than six words
    "Fire causes one two three four five six seven.",
    "Fire causes -smoke.",
])
def test_non_simple_causes_arguments_are_deferred(text):
    deferred(text, "CAUSES")


@pytest.mark.parametrize("text", [
    "The wind is part of the storm and the sky.",
    "The wind, a gust, is part of the storm.",
    "The wind is part of the wind.",
    "The wind is part of 3 storms.",
])
def test_non_simple_part_of_arguments_are_deferred(text):
    deferred(text, "PART_OF")


@pytest.mark.parametrize("text,modality", [
    ("Does fire cause smoke? Fire causes smoke?", "questioned"),
    ("Fire causes smoke?", "questioned"),
    ("Perhaps fire causes smoke.", "uncertain"),
    ("Fire possibly causes smoke.", "uncertain"),
    ("If fire is lit, fire causes smoke.", "uncertain"),
    ("Sages say fire causes smoke.", "reported"),
    ('"Fire causes smoke."', "reported"),
    ("Fire causes 'smoke'.", "reported"),
])
def test_questions_hedges_quotes_and_reports_are_deferred(text, modality):
    recs = [r for r in run(text) if r["relation"] == "CAUSES"]
    assert recs and all(r["decision"] == "defer" and r["subject"] is None for r in recs)
    assert recs[-1]["modality"] == modality
    assert all(r["polarity"] == "unknown" for r in recs)


@pytest.mark.parametrize("text", [
    "Perhaps fire does not cause smoke.",
    "Sages say fire does not cause smoke.",
    "Does fire not cause smoke? Fire does not cause smoke?",
])
def test_deferral_happens_before_polarity_is_decided(text):
    recs = [r for r in run(text) if r["relation"] == "CAUSES"]
    assert recs and all(r["decision"] == "defer" and r["polarity"] == "unknown" for r in recs)


def test_part_of_hedged_reported_and_questioned_defer():
    for text, modality in [("Perhaps the wind is part of the storm.", "uncertain"),
                           ("Priests claim the wind is part of the storm.", "reported"),
                           ("The wind is part of the storm?", "questioned"),
                           ("Perhaps the wind is not part of the storm.", "uncertain")]:
        deferred(text, "PART_OF", modality)


def test_quoted_context_carries_across_sentences():
    text = 'He began, "Rain falls. Fire causes smoke." Then he stopped.'
    recs = run(text)
    rec = only(recs, "CAUSES")
    assert rec["decision"] == "defer" and rec["modality"] == "reported"
    assert rec["quote"] == 'Fire causes smoke."' and text[rec["start"]:rec["end"]] == rec["quote"]


def test_bracketed_context_defers():
    rec = deferred("Fire (so they say) causes smoke.", "CAUSES")
    assert rec["quote"] == "Fire (so they say) causes smoke."


def test_repeated_cues_give_one_deferred_record():
    recs = run("Fire causes smoke causes ash.")
    assert len(recs) == 1 and recs[0]["relation"] == "CAUSES"
    assert recs[0]["decision"] == "defer" and recs[0]["subject"] is None and recs[0]["object"] is None


def test_trailing_space_does_not_change_the_quote():
    (rec,) = run("Fire causes smoke. ")
    assert rec["decision"] == "accept" and rec["quote"] == "Fire causes smoke."


def test_repeated_part_of_and_mixed_negation_defer():
    deferred("The wind is part of the storm is part of the sky.", "PART_OF")
    recs = run("Fire causes smoke and does not cause ash.")
    assert [r["relation"] for r in recs] == ["CAUSES"] and recs[0]["decision"] == "defer"


def test_mixed_cues_emit_one_deferred_record_per_relation_sorted_by_relation():
    text = "Fire causes smoke and the smoke is part of the sky."
    recs = run(text)
    assert [r["relation"] for r in recs] == ["CAUSES", "PART_OF"]
    assert all(r["decision"] == "defer" and r["subject"] is None and r["object"] is None for r in recs)
    assert {r["quote"] for r in recs} == {text} and {r["start"] for r in recs} == {0}
    assert len({r["id"] for r in recs}) == 2


def test_mixed_with_later_than_in_one_sentence_defers_all_and_sorts():
    text = "Fire causes smoke and the smoke is part of the sky and ash is later than fire."
    recs = run(text)
    assert [r["relation"] for r in recs] == ["CAUSES", "PART_OF", "PRECEDES"]
    assert all(r["decision"] == "defer" for r in recs)


@pytest.mark.parametrize("flags,over", [
    (["duplicate_reference"], {}),
    (["mixed_or_secondary_content"], {}),
    (["ocr_needs_scan_verification"], {}),
    ([], dict(content_type="translation_with_commentary")),
    ([], dict(partition="chunks_ocr.jsonl")),
    ([], dict(quality="ocr_unverified")),
])
def test_ineligible_material_defers_new_relations_with_pilot_reason(flags, over):
    row = make_row("Fire causes smoke. The wind is not part of the storm.", "mini_text",
                   quality_flags=flags, **over)
    recs = relations.extract(row, FakeVerifier())
    assert [r["relation"] for r in recs] == ["CAUSES", "PART_OF"]
    for rec in recs:
        assert (rec["decision"], rec["polarity"], rec["subject"], rec["object"]) == ("defer", "unknown", None, None)
        assert rec["reason"] == propositions._material_issue(row)
        assert rec["id"] == identity(rec)


# ---- ordering, offsets, empties and errors -----------------------------------------------------

def test_multiple_sentences_sorted_by_start_then_relation_with_exact_offsets():
    text = ("1. The wind is part of the storm. Fire causes smoke.  "
            "Ash is later than smoke. Rain falls. Fire does not cause ash.")
    recs = run(text)
    assert [(r["relation"], r["decision"]) for r in recs] == [
        ("PART_OF", "accept"), ("CAUSES", "accept"), ("PRECEDES", "accept"), ("CAUSES", "reject")]
    assert [r["start"] for r in recs] == sorted(r["start"] for r in recs)
    for rec in recs:
        assert text[rec["start"]:rec["end"]] == rec["quote"]
    assert recs[0]["quote"] == "The wind is part of the storm."
    assert (recs[2]["subject"], recs[2]["object"]) == ("smoke", "Ash")
    assert len({r["id"] for r in recs}) == 4


def test_same_sentence_ties_break_by_relation_name():
    recs = run("Fire causes smoke and ash is later than fire.")
    assert [r["relation"] for r in recs] == ["CAUSES", "PRECEDES"]


def test_identical_sentences_have_distinct_ids_through_offsets():
    recs = run("Fire causes smoke. Fire causes smoke.")
    assert len(recs) == 2 and recs[0]["id"] != recs[1]["id"] and recs[0]["start"] < recs[1]["start"]


def test_ids_are_deterministic_and_depend_on_source():
    assert run("Fire causes smoke.") == run("Fire causes smoke.")
    assert run("Fire causes smoke.")[0]["id"] != run("Fire causes smoke.", "other_text")[0]["id"]


@pytest.mark.parametrize("text", ["", "   ", "\n", "Rain falls. Fire burns.", "Fire cause smoke.",
                                  "Part of the storm is the wind."])
@pytest.mark.parametrize("source", [RIG, "mini_text"])
def test_no_cues_or_empty_text_gives_empty_list(text, source):
    verifier = FakeVerifier()
    assert relations.extract(make_row(text, source), verifier) == []
    assert verifier.calls == []


def test_verification_errors_propagate():
    row = make_row("Fire causes smoke.", "mini_text")
    with pytest.raises(ValueError, match="boom"):
        relations.extract(row, FakeVerifier(ValueError("boom")))
    with pytest.raises(KeyError):
        relations.extract(make_row("Fire causes smoke.", RIG), FakeVerifier(KeyError("k")))
    with pytest.raises(ValueError):
        relations.extract(make_row("Ash is later than smoke.", "mini_text"), FakeVerifier(ValueError("x")))


def test_input_row_is_not_mutated_and_result_is_fresh():
    row = make_row("Fire causes smoke. Ash is later than smoke.", "mini_text")
    snapshot = copy.deepcopy(row)
    out = relations.extract(row, FakeVerifier())
    out[0]["reviews"].append("x")
    assert row == snapshot
    assert relations.extract(row, FakeVerifier())[0]["reviews"] == []
