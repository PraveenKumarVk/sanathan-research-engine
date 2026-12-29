"""Tests for research_engine.origin_text.extract with literal sources and a literal verifier.

The verifier mimics research_engine.verify.Verifier: check(row, quote) verifies the text against the source lines,
fills verifier.sources[source_id] with the source's line list on first use, and reports the lines of the FIRST
occurrence of the quote. Speech offsets are absolute character offsets in "\\n".join(source lines).

The module under test may not exist yet, so it is imported inside each test.
"""
import copy
import re

import pytest

RECORD_KEYS = {"passage_id", "source_id", "work", "reference", "edition", "translator", "quote", "start", "end",
               "sentence", "predicate", "origin", "result", "kind", "speaker", "speech", "flags", "checks"}
FLAG_ORDER = ["question", "objection", "negative", "uncertain", "ambiguous", "ineligible"]
OPENERS = "\"'“‘«"
CLOSERS = "\"'”’»"


class FakeVerifier:
    def __init__(self, truth, error=None):
        self.truth = {key: list(value) for key, value in truth.items()}
        self.sources = {}
        self.calls = []
        self.error = error

    def check(self, row, quote):
        self.calls.append((row["id"], quote))
        if self.error is not None:
            raise self.error
        lines = self.truth[row["source_id"]]
        self.sources.setdefault(row["source_id"], lines)
        start, end = row["line_start"], row["line_end"]
        original = "\n".join(lines[start - 1:end])
        if original.strip() != row["text"] or not quote.strip() or quote not in row["text"]:
            raise ValueError(f"Unverified quotation for {row['id']}")
        first = start + original[:original.index(quote)].count("\n")
        return dict(quote_start=first, quote_end=first + quote.count("\n"), source_sha256="0" * 64,
                    transcription_match=True)


class FullTextOnly(FakeVerifier):
    """Accepts only the full passage text. Any shorter quotation fails verification."""

    def check(self, row, quote):
        if self.calls and quote != row["text"]:
            self.calls.append((row["id"], quote))
            raise ValueError("Unverified quotation")
        return super().check(row, quote)


def make_row(text, first, last, **changes):
    row = dict(id=f"mini:{first}-{last}", source_id="mini", work="Mini Work", collection="Mini",
               translator="Some Translator", edition="Some Edition", language="en",
               quality="digital_transcription", content_type="translation", reference="Section 1",
               reference_granularity="section", text=text, line_start=first, line_end=last,
               partition="chunks_text.jsonl", quality_flags=[])
    row.update(changes)
    return row


def make_case(lines, first=None, last=None, **changes):
    first = first or 1
    last = last or len(lines)
    text = "\n".join(lines[first - 1:last]).strip()
    return make_row(text, first, last, **changes), FakeVerifier({"mini": lines}), "\n".join(lines)


def extract(row, verifier):
    from research_engine import origin_text
    return origin_text.extract(row, verifier)


def run(lines, first=None, last=None, **changes):
    """Extract from a passage of literal lines and check the invariants every record must satisfy."""
    row, verifier, source = make_case(lines, first, last, **changes)
    before = copy.deepcopy(row)
    records = extract(row, verifier)
    assert row == before, "extract modified the row"
    assert isinstance(records, list)
    positions = []
    for record in records:
        assert set(record) == RECORD_KEYS
        assert row["text"][record["start"]:record["end"]] == record["quote"]
        assert record["quote"] in record["sentence"] and record["sentence"] in row["text"]
        assert record["kind"] in ("production", "origin")
        assert isinstance(record["flags"], list)
        assert record["flags"] == sorted(set(record["flags"]), key=FLAG_ORDER.index)
        for key in ("passage_id", "source_id", "work", "reference", "edition", "translator"):
            assert record[key] == (row["id"] if key == "passage_id" else row[key])
        assert set(record["checks"]) == {"quote_start", "quote_end", "source_sha256", "transcription_match"}
        assert record["checks"]["transcription_match"] is True
        speech = record["speech"]
        if speech is not None:
            assert set(speech) == {"start", "end", "cue", "line"}
            assert source[speech["start"]] in OPENERS
            if speech["end"] is not None:
                assert source[speech["end"] - 1] in CLOSERS
        positions.append((record["start"], record["end"]))
    assert positions == sorted(positions), "records must follow source order"
    if records:
        assert verifier.calls[0] == (row["id"], row["text"])
        assert {quote for _, quote in verifier.calls} >= {r["quote"] for r in records}
        assert verifier.sources["mini"] == lines
    return records, row, verifier, source


def summary(record):
    return record["kind"], record["origin"], record["predicate"], record["result"], record["flags"]


# --- input validation -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("row", [None, "Fire produces Light.", ["Fire produces Light."], 5, 1.5, (), {}, {"id": "x"},
                                 {"text": None}, {"text": 5}, {"text": b"Fire produces Light."},
                                 {"text": ["Fire produces Light."]}])
def test_invalid_rows_raise_the_documented_error(row):
    with pytest.raises(ValueError, match=re.escape("row must be a passage dict with text")):
        extract(row, FakeVerifier({}))


@pytest.mark.parametrize("text", ["", " ", "\n\n", "\t \n "])
def test_blank_text_gives_an_empty_list_without_verification(text):
    row = make_row(text, 1, 1)
    verifier = FakeVerifier({}, error=AssertionError("blank text must not be verified"))
    assert extract(row, verifier) == []
    assert verifier.calls == []


@pytest.mark.parametrize("text", ["Fire causes Smoke.", "Light is produced by Fire.", "Fire is bright.", "Nothing proceeds.",
                                  "Fire produces.", "From Fire.", "Water arises from.", "Mist arises Water.",
                                  "From Fire Light.", "He asked about Fire."])
def test_unsupported_forms_give_an_empty_list(text):
    records, *_ = run([text])
    assert records == []


def test_verification_errors_propagate_unchanged():
    class Boom(Exception):
        pass

    row = make_row("From Water arises Mist.", 1, 1)
    with pytest.raises(Boom):
        extract(row, FakeVerifier({"mini": ["From Water arises Mist."]}, error=Boom("no")))
    with pytest.raises(ValueError, match="Source changed"):
        extract(row, FakeVerifier({"mini": ["x"]}, error=ValueError("Source changed for mini")))


def test_text_that_differs_from_the_source_fails_verification():
    row = make_row("From Water arises Mist.", 1, 1)
    with pytest.raises(ValueError, match="Unverified"):
        extract(row, FakeVerifier({"mini": ["From Water arises Smoke."]}))


def test_each_quote_is_verified_not_only_the_whole_passage():
    row = make_row("Fire produces Light; from Light proceeds Colour.", 1, 1)
    with pytest.raises(ValueError):
        extract(row, FullTextOnly({"mini": [row["text"]]}))


def test_the_passage_text_is_verified_before_the_sources_are_read():
    row, verifier, _ = make_case(["From Water arises Mist."])
    assert verifier.sources == {}
    extract(row, verifier)
    assert verifier.calls[0] == (row["id"], row["text"])
    assert verifier.sources["mini"] == ["From Water arises Mist."]


# --- the supported relationships --------------------------------------------------------------------------------

def test_production_record_has_every_field():
    [record], row, verifier, _ = run(["Fire produces Light."])
    assert record == dict(
        passage_id="mini:1-1", source_id="mini", work="Mini Work", reference="Section 1", edition="Some Edition",
        translator="Some Translator", quote="Fire produces Light.", start=0, end=20, sentence="Fire produces Light.",
        predicate="produces", origin="Fire", result="Light", kind="production", speaker=None, speech=None, flags=[],
        checks=dict(quote_start=1, quote_end=1, source_sha256="0" * 64, transcription_match=True))


@pytest.mark.parametrize("text,origin,predicate,result", [
    ("From Water arises Mist.", "Water", "arises", "Mist"),
    ("From Water proceeds Mist.", "Water", "proceeds", "Mist"),
    ("Mist arises from Water.", "Water", "arises", "Mist"),
    ("Mist proceeds from Water.", "Water", "proceeds", "Mist"),
    ("From the Wind proceeds Heat.", "the Wind", "proceeds", "Heat"),
    ("From Consciousness proceeds Space.", "Consciousness", "proceeds", "Space"),
    ("Heat arises from the Wind.", "the Wind", "arises", "Heat"),
])
def test_origin_wording_in_both_word_orders_keeps_source_first_direction(text, origin, predicate, result):
    [record], *_ = run([text])
    assert summary(record) == ("origin", origin, predicate, result, [])
    assert record["quote"] == record["sentence"] == text
    assert (record["start"], record["end"]) == (0, len(text))


def test_new_subjects_and_a_leading_determiner_are_kept_verbatim():
    [record], *_ = run(["The Understanding produces Consciousness."])
    assert summary(record) == ("production", "The Understanding", "produces", "Consciousness", [])
    [record], *_ = run(["Brahma produces Time."])
    assert summary(record) == ("production", "Brahma", "produces", "Time", [])


@pytest.mark.parametrize("text,kind,origin,predicate,result", [
    ("FROM WATER ARISES MIST.", "origin", "WATER", "ARISES", "MIST"),
    ("from water Proceeds mist.", "origin", "water", "Proceeds", "mist"),
    ("MIST ARISES FROM WATER.", "origin", "WATER", "ARISES", "MIST"),
    ("Fire PRODUCES Light.", "production", "Fire", "PRODUCES", "Light"),
])
def test_matching_ignores_case_but_strings_stay_exact(text, kind, origin, predicate, result):
    [record], *_ = run([text])
    assert summary(record) == (kind, origin, predicate, result, [])
    assert record["quote"] == text


def test_whitespace_including_newlines_may_separate_the_tokens_and_is_kept_in_the_quote():
    text = "From  Water\n  proceeds\tMist."
    [record], *_ = run([text.split("\n")[0], text.split("\n")[1]])
    assert summary(record) == ("origin", "Water", "proceeds", "Mist", [])
    assert record["quote"] == text
    assert (record["checks"]["quote_start"], record["checks"]["quote_end"]) == (1, 2)


def test_multiline_production_quote_reports_both_source_lines():
    [record], *_ = run(["The Understanding", "produces Consciousness."])
    assert record["quote"] == "The Understanding\nproduces Consciousness."
    assert (record["checks"]["quote_start"], record["checks"]["quote_end"]) == (1, 2)
    assert (record["origin"], record["predicate"], record["result"]) == ("The Understanding", "produces", "Consciousness")


def test_only_produces_is_production_and_proceeds_or_arises_are_origin():
    records, *_ = run(["Fire produces Light. From Light proceeds Colour. From Colour arises Sight."])
    assert [(r["kind"], r["predicate"]) for r in records] == [
        ("production", "produces"), ("origin", "proceeds"), ("origin", "arises")]


def test_unsupported_sentences_between_supported_ones_are_skipped_with_exact_offsets():
    text = "Fire is bright. From Water arises Mist. It is cold. Fire produces Light."
    records, row, *_ = run([text])
    assert [r["quote"] for r in records] == ["From Water arises Mist.", "Fire produces Light."]
    expected = ["From Water arises Mist.", "Fire produces Light."]
    assert [(r["start"], r["end"]) for r in records] == [(text.index(q), text.index(q) + len(q)) for q in expected]


def test_repeated_wording_on_one_line_gives_each_occurrence_its_own_offsets():
    text = "From Water arises Mist. From Water arises Mist."
    records, *_ = run([text])
    assert [(r["start"], r["end"]) for r in records] == [(0, 23), (24, 47)]
    assert [r["quote"] for r in records] == ["From Water arises Mist."] * 2


def test_duplicate_wording_on_different_lines_reports_each_occurrences_own_lines():
    lines = ["From Water arises Mist.", "From Water arises Mist.", "Fire produces Light.", "From Water arises Mist."]
    records, *_ = run(lines)
    assert [(r["start"], r["end"]) for r in records] == [(0, 23), (24, 47), (48, 68), (69, 92)]
    assert [(r["checks"]["quote_start"], r["checks"]["quote_end"]) for r in records] == [(1, 1), (2, 2), (3, 3), (4, 4)]


def test_line_numbers_follow_the_passage_start_not_the_first_source_line():
    lines = ["Header.", "", "Fire is bright.", "From Water arises Mist.", "Fire produces Light.", "Trailer."]
    records, *_ = run(lines, first=3, last=5)
    assert [(r["checks"]["quote_start"], r["checks"]["quote_end"]) for r in records] == [(4, 4), (5, 5)]
    assert records[0]["passage_id"] == "mini:3-5"


def test_leading_whitespace_in_the_source_is_accounted_for_in_absolute_speech_positions():
    lines = ["Header line.", "   ", "    Narada said, \"From Water arises Mist.\""]
    records, row, _, source = run(lines, first=2, last=3)
    [record] = records
    assert row["text"].startswith("Narada") and (record["start"], record["end"]) == (0, len(row["text"]))
    opener = source.index('"')
    assert record["speech"]["start"] == opener
    assert record["speech"]["end"] == source.rindex('"') + 1
    assert record["speech"]["line"] == 3
    assert record["checks"]["quote_start"] == 3


# --- coordination -----------------------------------------------------------------------------------------------

def test_comma_plus_and_splits_clauses_and_keeps_punctuation_only_on_the_final_one():
    text = "Fire produces Light, and from Light proceeds Colour."
    records, *_ = run([text])
    first, second = records
    assert [r["quote"] for r in records] == ["Fire produces Light", "from Light proceeds Colour."]
    assert [r["sentence"] for r in records] == [text, text]
    assert summary(first) == ("production", "Fire", "produces", "Light", [])
    assert summary(second) == ("origin", "Light", "proceeds", "Colour", [])
    assert (first["start"], first["end"]) == (0, 19)
    assert (second["start"], second["end"]) == (25, len(text))
    assert text[first["end"]:second["start"]] == ", and "


def test_semicolon_splits_clauses_and_omits_separator_and_spaces():
    text = "From Fire arises Smoke;  from Smoke proceeds Cloud."
    records, *_ = run([text])
    assert [r["quote"] for r in records] == ["From Fire arises Smoke", "from Smoke proceeds Cloud."]
    assert [(r["origin"], r["result"]) for r in records] == [("Fire", "Smoke"), ("Smoke", "Cloud")]
    for record in records:
        assert record["quote"] == record["quote"].strip() and record["sentence"] == text


def test_split_clauses_on_different_lines_report_their_own_lines():
    lines = ["Fire produces Light,", "and from Light proceeds Colour."]
    records, *_ = run(lines)
    assert [r["quote"] for r in records] == ["Fire produces Light", "from Light proceeds Colour."]
    assert [(r["checks"]["quote_start"], r["checks"]["quote_end"]) for r in records] == [(1, 1), (2, 2)]


def test_negation_stays_local_to_its_clause():
    records, *_ = run(["Fire does not produce Light; from Light proceeds Colour."])
    assert [r["quote"] for r in records] == ["Fire does not produce Light", "from Light proceeds Colour."]
    assert [r["flags"] for r in records] == [["negative"], []]
    assert records[0]["predicate"] == "produce"

    records, *_ = run(["From Fire arises Smoke, and Cloud does not arise from Smoke."])
    assert [r["flags"] for r in records] == [[], ["negative"]]
    assert (records[1]["origin"], records[1]["result"]) == ("Smoke", "Cloud")


def test_an_enclosing_objection_applies_to_every_clause_in_its_scope():
    records, *_ = run(['Vyasa objected, "Fire produces Light, and from Light proceeds Colour."'])
    assert len(records) == 2
    assert "Fire produces Light" in records[0]["quote"] and "from Light proceeds Colour." in records[1]["quote"]
    assert [(r["origin"], r["predicate"], r["result"]) for r in records] == [
        ("Fire", "produces", "Light"), ("Light", "proceeds", "Colour")]
    assert [r["flags"] for r in records] == [["objection"], ["objection"]]
    assert [r["speaker"] for r in records] == ["Vyasa", "Vyasa"]
    assert records[0]["speech"] == records[1]["speech"] and records[0]["speech"] is not None


def test_three_clauses_are_either_omitted_or_flagged_ambiguous():
    records, *_ = run(["Fire produces Light, and Water arises from Mist, and Mist proceeds from Fire."])
    assert all("ambiguous" in r["flags"] for r in records)


# --- questions, negatives, hedges and combined flags ------------------------------------------------------------

@pytest.mark.parametrize("text,origin,predicate,result", [
    ("Does Mist arise from Water?", "Water", "arise", "Mist"),
    ("From Water proceeds Mist?", "Water", "proceeds", "Mist"),
    ("Does Mist proceed from Water?", "Water", "proceed", "Mist"),
])
def test_questions_keep_direction_and_the_bare_verb_token(text, origin, predicate, result):
    [record], *_ = run([text])
    assert summary(record) == ("origin", origin, predicate, result, ["question"])
    assert record["quote"] == record["sentence"] == text


@pytest.mark.parametrize("text,kind,origin,predicate,result", [
    ("Mist does not arise from Water.", "origin", "Water", "arise", "Mist"),
    ("Mist does not proceed from Water.", "origin", "Water", "proceed", "Mist"),
    ("Fire does not produce Light.", "production", "Fire", "produce", "Light"),
])
def test_explicit_negatives_keep_direction(text, kind, origin, predicate, result):
    [record], *_ = run([text])
    assert summary(record) == (kind, origin, predicate, result, ["negative"])
    assert record["quote"] == text


@pytest.mark.parametrize("text,origin,result", [
    ("Perhaps Mist arises from Water.", "Water", "Mist"),
    ("Perhaps from Water arises Mist.", "Water", "Mist"),
    ("If Mist arises from Water.", "Water", "Mist"),
])
def test_hedges_and_conditions_are_uncertain_and_the_whole_sentence_is_the_quote(text, origin, result):
    [record], *_ = run([text])
    assert (record["origin"], record["result"], record["flags"]) == (origin, result, ["uncertain"])
    assert record["quote"] == record["sentence"] == text


def test_if_with_a_production_clause_is_uncertain():
    [record], *_ = run(["If Fire produces Light."])
    assert summary(record) == ("production", "Fire", "produces", "Light", ["uncertain"])


def test_flags_coexist_in_the_documented_order():
    [record], *_ = run(["Perhaps Mist does not arise from Water?"])
    assert record["flags"] == ["question", "negative", "uncertain"]
    [record], *_ = run(["If Fire does not produce Light."])
    assert record["flags"] == ["negative", "uncertain"]


def test_all_flags_keep_their_order_inside_named_speech_on_an_ineligible_row():
    lines = ['Vyasa objected, "Perhaps Mist does not arise from Water?"']
    [record], *_ = run(lines, content_type="commentary")
    assert record["flags"] == ["question", "objection", "negative", "uncertain", "ineligible"]
    assert record["speaker"] == "Vyasa"
    assert (record["origin"], record["predicate"], record["result"]) == ("Water", "arise", "Mist")


# --- ineligible material ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("changes", [
    dict(content_type="commentary"),
    dict(quality_flags=["duplicate_reference"]),
    dict(quality_flags=["mixed_or_secondary_content"]),
    dict(quality_flags=["ocr_needs_scan_verification"]),
    dict(partition="chunks_ocr.jsonl"),
    dict(quality="ocr_unverified"),
    dict(partition="chunks_noncommercial.jsonl"),
])
def test_ineligible_material_is_flagged_but_still_extracted(changes):
    [record], *_ = run(["From Water arises Mist."], **changes)
    assert record["flags"] == ["ineligible"]
    assert summary(record)[:4] == ("origin", "Water", "arises", "Mist")


def test_eligible_material_has_no_flags():
    [record], *_ = run(["From Water arises Mist."])
    assert record["flags"] == []


# --- speech and speakers ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("opener,closer", [('"', '"'), ("“", "”"), ("'", "'")])
@pytest.mark.parametrize("verb", ["said", "replied"])
def test_named_direct_speech_is_eligible_and_records_speaker_and_speech_bounds(opener, closer, verb):
    text = f"Narada {verb}, {opener}From Water arises Mist.{closer}"
    [record], _, _, source = run(["Prologue.", text])
    assert record["speaker"] == "Narada"
    assert record["flags"] == []
    assert record["quote"] == record["sentence"] == text
    speech = record["speech"]
    assert speech["cue"].startswith("Narada") and speech["cue"].endswith(verb)
    assert speech["line"] == 2
    assert source[speech["start"]] == opener and source[speech["end"] - 1] == closer
    assert source[speech["start"] + 1:speech["end"] - 1] == "From Water arises Mist."
    assert (record["checks"]["quote_start"], record["checks"]["quote_end"]) == (2, 2)


def test_asked_and_objected_cues_set_question_and_objection_flags():
    [record], *_ = run(['Narada asked, "Does Mist arise from Water?"'])
    assert (record["speaker"], record["flags"]) == ("Narada", ["question"])
    assert record["speech"]["cue"].endswith("asked")
    [record], *_ = run(['Vyasa objected, "From Water arises Mist."'])
    assert (record["speaker"], record["flags"]) == ("Vyasa", ["objection"])
    assert record["speech"]["cue"].endswith("objected")


def test_quoted_objection_with_negation_flags_both():
    [record], *_ = run(['Dhira objected, "Mist does not arise from Water."'])
    assert (record["origin"], record["predicate"], record["result"]) == ("Water", "arise", "Mist")
    assert record["flags"] == ["objection", "negative"]
    assert record["kind"] == "origin" and set(record) == RECORD_KEYS


def test_hedge_inside_named_speech_is_kept():
    [record], *_ = run(['Narada said, "Perhaps Mist arises from Water."'])
    assert (record["speaker"], record["flags"]) == ("Narada", ["uncertain"])


def test_an_explicit_role_is_a_speaker_like_a_name():
    [record], *_ = run(['The preceptor said, "From Water arises Mist."'])
    assert "preceptor" in record["speaker"].lower()
    assert record["flags"] == []
    assert "preceptor" in record["speech"]["cue"].lower() and record["speech"]["cue"].endswith("said")


def test_anonymous_quotation_has_no_speaker_or_cue_and_is_ambiguous():
    lines = ["A voice came.", '"From Water arises Mist."', "The voice ended."]
    [record], _, _, source = run(lines)
    assert record["speaker"] is None
    assert record["flags"] == ["ambiguous"]
    speech = record["speech"]
    assert speech["cue"] is None and speech["line"] is None
    assert source[speech["start"]:speech["end"]] == '"From Water arises Mist."'


def test_unclosed_speech_has_no_end_and_is_ambiguous():
    lines = ['Narada said, "From Water arises Mist.']
    [record], _, _, source = run(lines)
    assert record["speech"]["end"] is None
    assert record["speech"]["start"] == source.index('"')
    assert "ambiguous" in record["flags"]


def test_indirect_report_names_the_speaker_without_speech_and_is_ambiguous():
    text = "Narada said that from Water arises Mist."
    [record], *_ = run([text])
    assert record["speaker"] == "Narada" and record["speech"] is None
    assert record["flags"] == ["ambiguous"]
    assert (record["kind"], record["origin"], record["predicate"], record["result"]) == ("origin", "Water", "arises", "Mist")
    assert record["quote"] == record["sentence"] == text


def test_a_speaker_does_not_carry_past_the_closing_mark():
    text = 'Narada said, "From Water arises Mist." Fire produces Light.'
    first, second = run([text])[0]
    assert first["speaker"] == "Narada" and first["speech"] is not None
    assert second["speaker"] is None and second["speech"] is None
    assert second["flags"] == []
    assert second["quote"] == "Fire produces Light."


def test_a_new_cue_changes_the_speaker():
    text = 'Narada said, "From Water arises Mist." Vyasa replied, "Fire produces Light."'
    first, second = run([text])[0]
    assert (first["speaker"], second["speaker"]) == ("Narada", "Vyasa")
    assert first["speech"]["start"] < first["speech"]["end"] <= second["speech"]["start"]
    assert first["speech"]["cue"].startswith("Narada") and second["speech"]["cue"].startswith("Vyasa")
    assert [r["flags"] for r in (first, second)] == [[], []]


def test_apostrophes_do_not_close_speech_and_both_sentences_share_one_speech():
    text = 'Narada said, "Nara\'s fire produces Light. From Water arises Mist."'
    first, second = run([text])[0]
    assert (first["speaker"], second["speaker"]) == ("Narada", "Narada")
    assert first["speech"] == second["speech"] and first["speech"]["end"] is not None
    assert (first["origin"], second["origin"]) == ("Nara's fire", "Water")
    assert [first["flags"], second["flags"]] == [[], []]


def test_a_possessive_plural_apostrophe_is_not_speech():
    [record], *_ = run(["The sages' fire produces Light."])
    assert (record["origin"], record["speaker"], record["speech"], record["flags"]) == (
        "The sages' fire", None, None, [])


def test_plain_narration_needs_no_flag_and_has_no_speaker():
    [record], *_ = run(["From Water arises Mist."])
    assert (record["speaker"], record["speech"], record["flags"]) == (None, None, [])


def test_speech_is_tracked_beyond_the_passage_edges():
    lines = ['Narada said, "Listen.', "    From Water arises Mist.", 'Fire produces Light."', "Then he left."]
    [record], row, _, source = run(lines, first=2, last=2)
    assert record["speaker"] == "Narada" and record["flags"] == []
    speech = record["speech"]
    assert speech["line"] == 1
    assert speech["start"] == source.index('"')
    assert speech["end"] == source.index('Light."') + len('Light."')
    assert record["checks"]["quote_start"] == 2 and row["text"] == "From Water arises Mist."


def test_unclosed_speech_before_the_passage_marks_it_ambiguous_when_the_section_continues():
    lines = ['Narada said, "Listen.', "From Water arises Mist.", "Fire produces Light."]
    [record], *_ = run(lines, first=2, last=2)
    assert record["speaker"] == "Narada"
    assert record["speech"]["end"] is None and "ambiguous" in record["flags"]


def test_speech_does_not_cross_a_section_heading():
    lines = ['Narada said, "Listen.', "", "SECTION II", "", "From Water arises Mist."]
    [record], *_ = run(lines, first=5, last=5)
    assert record["speaker"] is None and record["speech"] is None and record["flags"] == []


def test_speech_that_closes_before_the_passage_does_not_apply():
    lines = ['Narada said, "Listen."', "", "From Water arises Mist."]
    [record], *_ = run(lines, first=3, last=3)
    assert record["speaker"] is None and record["speech"] is None and record["flags"] == []


def test_ambiguous_pronoun_arguments_are_never_guessed():
    for text in ("From it proceeds Space.", "It produces Light.", "Fire produces it.", "Mist arises from them."):
        records, *_ = run([text])
        assert all("ambiguous" in r["flags"] for r in records), text


# --- freshness and immutability ---------------------------------------------------------------------------------

def test_results_are_fresh_dicts_on_every_call():
    row, verifier, _ = make_case(['Narada said, "From Water arises Mist."'])
    first = extract(row, verifier)
    second = extract(row, verifier)
    assert first == second and first is not second and first[0] is not second[0]
    first[0]["flags"].append("negative")
    first[0]["checks"]["quote_start"] = 99
    first[0]["speech"]["cue"] = "changed"
    first[0]["quote"] = "changed"
    assert extract(row, verifier) == second


def test_extract_does_not_modify_the_row_or_the_verifier_sources():
    lines = ["Header.", "From Water arises Mist; Fire produces Light.", "Tail."]
    row, verifier, _ = make_case(lines, 2, 2)
    snapshot = copy.deepcopy(row)
    extract(row, verifier)
    assert row == snapshot
    assert verifier.sources["mini"] == lines
