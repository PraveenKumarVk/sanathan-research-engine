"""Unit tests for research_engine.fieldwork.extract with literal rows and a literal verifier."""
import copy

import pytest

from research_engine import fieldwork

RECORD_KEYS = {
    "version", "rule_id", "rule_version", "passage_id", "reference", "source_id", "edition", "attribution",
    "quote", "start", "end", "subject", "relation", "object", "polarity", "modality", "decision", "reason",
    "id", "checks", "reviews", "review_status", "analysis", "speaker",
}


class Verifier:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def check(self, row, quote):
        self.calls.append((row["id"], quote))
        if self.error:
            raise self.error
        return dict(quote_start=row["line_start"], quote_end=row["line_start"], transcription_match=True)


def make_row(text, **changes):
    row = dict(id="src:1-1", source_id="src", work="Work", collection="Mini", translator="Some Translator",
               edition="Some Edition", language="en", quality="digital_transcription",
               content_type="translation", reference="1.1", reference_granularity="verse", text=text,
               line_start=1, line_end=1, partition="chunks_text.jsonl", quality_flags=[])
    row.update(changes)
    return row


def run(text, **changes):
    row = make_row(text, **changes)
    verifier = Verifier()
    return fieldwork.extract(row, verifier), row, verifier


def summary(record):
    return (record["quote"], record["relation"], record["decision"], record["polarity"], record["modality"],
            record["subject"], record["object"])


def test_positive_simple_sentence_is_accepted_with_full_record():
    [record], row, verifier = run("Fire causes smoke.")
    assert set(record) == RECORD_KEYS
    assert (record["version"], record["rule_id"], record["rule_version"]) == (1, "clause-v1", 1)
    assert summary(record) == ("Fire causes smoke.", "CAUSES", "accept", "positive", "asserted", "Fire", "smoke")
    assert (record["start"], record["end"]) == (0, 18) and row["text"][0:18] == record["quote"]
    assert (record["passage_id"], record["reference"], record["source_id"]) == ("src:1-1", "1.1", "src")
    assert (record["edition"], record["attribution"]) == ("Some Edition", "Some Translator")
    assert record["analysis"] == dict(left="Fire", predicate="causes", right="smoke", relation="CAUSES",
                                      reverse=False, negative=False, simple=True)
    assert record["speaker"] is None
    assert record["reviews"] == [] and record["review_status"] == "unreviewed"
    assert record["checks"] == dict(quote_start=1, quote_end=1, transcription_match=True)
    assert isinstance(record["reason"], str) and record["reason"].strip()
    assert isinstance(record["id"], str) and len(record["id"]) == 64
    assert verifier.calls == [("src:1-1", "Fire causes smoke.")]


def test_reverse_cues_swap_subject_and_object():
    records, _, _ = run("Smoke is produced by fire. Ash is later than smoke.")
    assert [summary(r)[1:] for r in records] == [
        ("CAUSES", "accept", "positive", "asserted", "fire", "Smoke"),
        ("PRECEDES", "accept", "positive", "asserted", "smoke", "Ash")]
    assert [r["analysis"]["reverse"] for r in records] == [True, True]
    assert [r["analysis"]["left"] for r in records] == ["Smoke", "Ash"]


def test_part_of_and_cause_of_forms_are_accepted():
    records, _, _ = run("Atman is part of Brahman. Homa is the cause of clouds.")
    assert [(r["relation"], r["decision"], r["subject"], r["object"]) for r in records] == [
        ("PART_OF", "accept", "Atman", "Brahman"), ("CAUSES", "accept", "Homa", "clouds")]


@pytest.mark.parametrize("text", ["Rain does not cause drought.", "Rain is not the cause of drought.",
                                  "Rain does not produce drought.", "Drought is not produced by rain.",
                                  "Dusk is not later than dawn.", "The wheel is not part of the cart."])
def test_simple_negatives_are_rejected_with_null_arguments(text):
    [record], _, _ = run(text)
    assert (record["decision"], record["polarity"], record["modality"]) == ("reject", "negative", "asserted")
    assert record["subject"] is None and record["object"] is None
    assert record["analysis"]["negative"] is True and record["reason"].strip()


@pytest.mark.parametrize("text,modality", [
    ("Fire possibly causes smoke.", "uncertain"),
    ("Smoke if burnt causes ash.", "uncertain"),
    ("Fire according to Manu causes smoke.", "reported"),
    ("Fire causes smoke?", "questioned"),
    ("Fire possibly causes smoke?", "questioned"),
    ('"Fire causes smoke."', "reported"),
    ('"Fire possibly causes smoke."', "reported"),
])
def test_modality_priority_and_deferral(text, modality):
    [record], _, _ = run(text)
    assert (record["decision"], record["polarity"], record["modality"]) == ("defer", "unknown", modality)
    assert record["subject"] is None and record["object"] is None and record["reason"].strip()


def test_negative_with_non_asserted_modality_is_deferred_not_rejected():
    [record], _, _ = run("Rain possibly does not cause drought.")
    assert (record["decision"], record["polarity"], record["modality"]) == ("defer", "unknown", "uncertain")


def test_unclear_and_multiple_cues_are_deferred_but_asserted():
    records, _, _ = run("Fire and wind causes smoke. Fire causes smoke and smoke causes ash. Fire causes fire.")
    assert [(r["decision"], r["modality"], r["relation"]) for r in records] == [
        ("defer", "asserted", "CAUSES")] * 3
    assert [r["analysis"]["simple"] for r in records] == [False, False, False]
    assert all(r["subject"] is None and r["object"] is None and r["reason"].strip() for r in records)


def test_speaker_and_speech_deferral():
    [record], _, _ = run('Arjuna said, "Fire causes smoke."')
    assert record["speaker"] == "Arjuna"
    assert (record["decision"], record["modality"], record["relation"]) == ("defer", "reported", "CAUSES")
    assert record["quote"] == 'Arjuna said, "Fire causes smoke."' and (record["start"], record["end"]) == (0, 33)
    assert record["analysis"]["relation"] == "CAUSES" and record["analysis"]["left"] == "Fire"


def test_quotation_scope_spans_sentences_and_resets():
    records, _, _ = run('"Ash falls. Rain causes floods." Fire causes smoke.')
    assert [(r["quote"], r["decision"], r["modality"]) for r in records] == [
        ("Rain causes floods.\"", "defer", "reported"), ("Fire causes smoke.", "accept", "asserted")]
    assert records[0]["start"] == 12


def test_bracket_scope_spans_sentences_and_defers():
    records, _, _ = run("(Ash falls. Rain causes floods. Fire is hot.) Wind causes dust.")
    assert [(r["quote"], r["decision"], r["modality"]) for r in records] == [
        ("Rain causes floods.", "defer", "asserted"), ("Wind causes dust.", "accept", "asserted")]
    assert records[0]["analysis"]["simple"] is True and records[0]["reason"].strip()


@pytest.mark.parametrize("changes", [
    dict(quality_flags=["duplicate_reference"]),
    dict(content_type="translation_with_commentary", quality_flags=["mixed_or_secondary_content"]),
    dict(content_type="commentary"),
    dict(quality="ocr_unverified", partition="chunks_ocr.jsonl", quality_flags=["ocr_needs_scan_verification"]),
    dict(partition="chunks_noncommercial.jsonl"),
    dict(quality="other"),
])
def test_material_issues_defer_even_simple_positive_sentences(changes):
    [record], _, _ = run("Fire causes smoke.", **changes)
    assert (record["decision"], record["polarity"], record["modality"]) == ("defer", "unknown", "asserted")
    assert record["subject"] is None and record["object"] is None and record["reason"].strip()


def test_material_issue_also_defers_negatives():
    [record], _, _ = run("Rain does not cause drought.", quality_flags=["duplicate_reference"])
    assert (record["decision"], record["polarity"]) == ("defer", "unknown")


def test_alias_collisions_are_deferred_after_resolution():
    records, _, _ = run("Atman causes ātman. Krishna causes Kṛṣṇa. Krishna causes Rama. "
                        "Brahmā causes Brahman.")
    assert [(r["decision"], r["subject"], r["object"]) for r in records] == [
        ("defer", None, None), ("defer", None, None), ("accept", "Krishna", "Rama"),
        ("accept", "Brahmā", "Brahman")]
    assert records[0]["modality"] == "asserted" and records[0]["reason"].strip()


def test_no_matches_or_no_text_gives_empty_list():
    assert run("Fire is hot. Rain falls.")[0] == []
    assert run("")[0] == []
    assert run("   \n")[0] == []


def test_records_follow_span_order_and_have_exact_offsets():
    text = "7. Fire causes smoke. Rain does not cause drought.\n\nAsh is later than smoke. Dew falls."
    records, row, verifier = run(text)
    assert [(r["relation"], r["decision"]) for r in records] == [
        ("CAUSES", "accept"), ("CAUSES", "reject"), ("PRECEDES", "accept")]
    starts = [r["start"] for r in records]
    assert starts == sorted(starts) and len(set(starts)) == 3
    for record in records:
        assert text[record["start"]:record["end"]] == record["quote"]
        assert record["passage_id"] == row["id"]
    assert [call[1] for call in verifier.calls] == [r["quote"] for r in records]
    assert len({r["id"] for r in records}) == 3


def test_verification_errors_propagate():
    with pytest.raises(ValueError):
        fieldwork.extract(make_row("Fire causes smoke."), Verifier(ValueError("Unverified quotation")))
    # Passages without cues never reach the verifier.
    assert fieldwork.extract(make_row("Fire is hot."), Verifier(ValueError("boom"))) == []


def test_row_is_not_mutated_and_results_are_deterministic():
    row = make_row('Arjuna said, "Fire causes smoke." Rain causes floods.')
    before = copy.deepcopy(row)
    first = fieldwork.extract(row, Verifier())
    assert row == before
    assert fieldwork.extract(row, Verifier()) == first
    first[0]["reviews"].append("x")
    assert fieldwork.extract(row, Verifier())[0]["reviews"] == []
