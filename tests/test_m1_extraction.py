"""Milestone 1: origin_text.extract with dependency parsing, passive and inverted clauses, and include_agents.

Literal sources and the literal verifier from the existing origin text tests are reused. Every sentence is synthetic.
"""
import copy
import inspect
import re

import pytest

from tests.test_origin_text import (FLAG_ORDER, RECORD_KEYS, FakeVerifier, FullTextOnly, make_case, make_row,
                                    summary)

OPENERS = "\"'“‘«"
CLOSERS = "\"'”’»"
MODES = [False, True]


def extract(row, verifier, **options):
    from research_engine import origin_text
    return origin_text.extract(row, verifier, **options)


def run(lines, include_agents=False, first=None, last=None, **changes):
    """Extract from literal lines and check the invariants every record must satisfy."""
    row, verifier, source = make_case(lines, first, last, **changes)
    before = copy.deepcopy(row)
    records = extract(row, verifier, include_agents=include_agents)
    assert row == before, "extract modified the row"
    positions = []
    for record in records:
        assert set(record) == RECORD_KEYS
        assert row["text"][record["start"]:record["end"]] == record["quote"]
        assert record["quote"] in record["sentence"] and record["sentence"] in row["text"]
        assert record["kind"] in ("production", "origin")
        assert record["flags"] == sorted(set(record["flags"]), key=FLAG_ORDER.index)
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
    return records, row, verifier, source


def one(text, include_agents=False, **changes):
    records, *_ = run([text], include_agents, **changes)
    assert len(records) == 1, [r["quote"] for r in records]
    return records[0]


# --- the keyword and the legacy contract ------------------------------------------------------------------------

def test_include_agents_is_a_keyword_only_option_that_defaults_to_false():
    from research_engine import origin_text
    parameter = inspect.signature(origin_text.extract).parameters["include_agents"]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY and parameter.default is False
    row, verifier, _ = make_case(["Silt produces Tide."])
    with pytest.raises(TypeError):
        origin_text.extract(row, verifier, True)


@pytest.mark.parametrize("include_agents", MODES)
def test_the_existing_record_is_unchanged_in_both_modes(include_agents):
    record = one("Fire produces Light.", include_agents)
    assert record == dict(
        passage_id="mini:1-1", source_id="mini", work="Mini Work", reference="Section 1", edition="Some Edition",
        translator="Some Translator", quote="Fire produces Light.", start=0, end=20, sentence="Fire produces Light.",
        predicate="produces", origin="Fire", result="Light", kind="production", speaker=None, speech=None, flags=[],
        checks=dict(quote_start=1, quote_end=1, source_sha256="0" * 64, transcription_match=True))


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text,origin,predicate,result", [
    ("From Water arises Mist.", "Water", "arises", "Mist"),
    ("Mist proceeds from Water.", "Water", "proceeds", "Mist"),
    ("From the Wind proceeds Heat.", "the Wind", "proceeds", "Heat"),
])
def test_existing_origin_wording_is_unchanged_in_both_modes(include_agents, text, origin, predicate, result):
    record = one(text, include_agents)
    assert summary(record) == ("origin", origin, predicate, result, [])
    assert record["quote"] == record["sentence"] == text and (record["start"], record["end"]) == (0, len(text))


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text", ["Fire causes Smoke.", "Fire is bright.", "Nothing proceeds.", "Fire produces.",
                                  "From Fire.", "Water arises from.", "Mist arises Water.", "From Fire Light.",
                                  "He asked about Fire.", "Silt consumes Tide.", "Tide descends from Silt.",
                                  "Tide is produced.", "From Silt is produced."])
def test_unsupported_and_incomplete_wording_still_gives_no_records(include_agents, text):
    assert run([text], include_agents)[0] == []


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("row", [None, "Fire produces Light.", 5, {}, {"id": "x"}, {"text": None}, {"text": 5},
                                 {"text": b"Fire produces Light."}])
def test_invalid_rows_keep_the_documented_error(include_agents, row):
    with pytest.raises(ValueError, match=re.escape("row must be a passage dict with text")):
        extract(row, FakeVerifier({}), include_agents=include_agents)


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text", ["", " ", "\n\n", "\t \n "])
def test_empty_text_gives_an_empty_list_without_verification(include_agents, text):
    row = make_row(text, 1, 1)
    verifier = FakeVerifier({}, error=AssertionError("blank text must not be verified"))
    assert extract(row, verifier, include_agents=include_agents) == []
    assert verifier.calls == []


# --- passive wording and include_agents -------------------------------------------------------------------------

@pytest.mark.parametrize("text,origin,predicate,result", [
    ("Quill is produced by Marrow.", "Marrow", "produced", "Quill"),
    ("Quills are produced by Marrows.", "Marrows", "produced", "Quills"),
    ("The Quill was produced by the Marrow.", "the Marrow", "produced", "The Quill"),
    ("By Marrow is produced Quill.", "Marrow", "produced", "Quill"),
    ("By the Marrow were produced the Quills.", "the Marrow", "produced", "the Quills"),
])
def test_by_passives_need_include_agents(text, origin, predicate, result):
    assert run([text], False)[0] == []
    record = one(text, True)
    assert summary(record) == ("production", origin, predicate, result, [])
    assert record["quote"] == record["sentence"] == text


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text,origin,predicate,result", [
    ("Quill is produced from Marrow.", "Marrow", "produced", "Quill"),
    ("Quills were produced from the Marrow.", "the Marrow", "produced", "Quills"),
    ("From Marrow is produced Quill.", "Marrow", "produced", "Quill"),
    ("From the Marrow were produced the Quills.", "the Marrow", "produced", "the Quills"),
    ("From the Marrows were produced Quills.", "the Marrows", "produced", "Quills"),
])
def test_produced_from_and_inverted_production_are_always_allowed(include_agents, text, origin, predicate, result):
    record = one(text, include_agents)
    assert summary(record) == ("production", origin, predicate, result, [])
    assert record["quote"] == record["sentence"] == text


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text,origin,predicate,result", [
    ("Quill was born from Marrow.", "Marrow", "born", "Quill"),
    ("Quills are born from Marrow.", "Marrow", "born", "Quills"),
    ("From Marrow was born the Quill.", "Marrow", "born", "the Quill"),
    ("From the Marrow were born the Quills.", "the Marrow", "born", "the Quills"),
    ("Quill flows from Marrow.", "Marrow", "flows", "Quill"),
    ("Quills flowed from the Marrow.", "the Marrow", "flowed", "Quills"),
    ("Quill springs from Marrow.", "Marrow", "springs", "Quill"),
    ("Quill sprang from Marrow.", "Marrow", "sprang", "Quill"),
    ("Quill emerges from Marrow.", "Marrow", "emerges", "Quill"),
    ("Quills emerged from Marrow.", "Marrow", "emerged", "Quills"),
    ("Quill proceeded from Marrow.", "Marrow", "proceeded", "Quill"),
    ("Quill arose from Marrow.", "Marrow", "arose", "Quill"),
    ("From Marrow flows Quill.", "Marrow", "flows", "Quill"),
    ("From Marrow sprang the Quill.", "Marrow", "sprang", "the Quill"),
    ("From the Marrow emerge the Quills.", "the Marrow", "emerge", "the Quills"),
    ("From Marrow Quill springs.", "Marrow", "springs", "Quill"),
    ("From the Marrow the Quills emerge.", "the Marrow", "emerge", "the Quills"),
    ("From Marrow, flows Quill.", "Marrow", "flows", "Quill"),
])
def test_origin_wording_with_new_verbs_and_orders_is_an_origin(include_agents, text, origin, predicate, result):
    record = one(text, include_agents)
    assert summary(record) == ("origin", origin, predicate, result, [])
    assert record["quote"] == record["sentence"] == text


def test_a_passage_mixes_old_and_new_wording_in_source_order():
    text = "Marrow produces Quill. Tide is produced by Silt. Ash springs from Log. By Dew is produced Mist."
    plain = run([text], False)[0]
    agents = run([text], True)[0]
    assert [summary(r)[:4] for r in plain] == [("production", "Marrow", "produces", "Quill"),
                                              ("origin", "Log", "springs", "Ash")]
    assert [summary(r)[:4] for r in agents] == [("production", "Marrow", "produces", "Quill"),
                                               ("production", "Silt", "produced", "Tide"),
                                               ("origin", "Log", "springs", "Ash"),
                                               ("production", "Dew", "produced", "Mist")]
    for record in agents:
        assert record["quote"] == text[record["start"]:record["end"]] and record["sentence"] == record["quote"]
    assert [r["start"] for r in agents] == [text.index(q) for q in
                                            ("Marrow produces", "Tide is", "Ash springs", "By Dew")]
    assert [r for r in agents if r["predicate"] in ("produces", "springs")] == plain


# --- a trailing participial modifier ----------------------------------------------------------------------------

@pytest.mark.parametrize("include_agents", MODES)
def test_a_determined_by_modifier_stays_in_the_quote_but_not_in_the_result(include_agents):
    text = "From Ember flows the Mind determined by Acts."
    record = one(text, include_agents)
    assert summary(record) == ("origin", "Ember", "flows", "the Mind", [])
    assert record["quote"] == text and "determined by Acts" in record["quote"]


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text,kind,origin,predicate,result", [
    ("From Cinder flows the Spark determined by Wind.", "origin", "Cinder", "flows", "the Spark"),
    ("From Cinder is produced the Spark determined by Wind.", "production", "Cinder", "produced", "the Spark"),
    ("From the Cinder springs a Spark determined by the Wind.", "origin", "the Cinder", "springs", "a Spark"),
])
def test_the_modifier_is_never_a_second_predicate_or_an_agent(include_agents, text, kind, origin, predicate, result):
    record = one(text, include_agents)
    assert summary(record) == (kind, origin, predicate, result, [])
    assert record["quote"] == text


def test_the_modifier_sentence_between_other_sentences_keeps_exact_offsets():
    text = "Dawn is quiet. From Ember flows the Mind determined by Acts. Dusk falls."
    records, *_ = run([text], False)
    quote = "From Ember flows the Mind determined by Acts."
    assert [(r["quote"], r["start"], r["end"]) for r in records] == [(quote, text.index(quote),
                                                                       text.index(quote) + len(quote))]


# --- coordinated clauses ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("joiner", [", and ", "; ", "; and "])
def test_two_clauses_ending_in_an_inverted_passive_production(include_agents, joiner):
    first, second = "Smoke springs from Ember", "from Ash is produced Dust."
    text = first + joiner + second
    records, *_ = run([text], include_agents)
    assert [r["quote"] for r in records] == [first, second]
    assert [summary(r) for r in records] == [("origin", "Ember", "springs", "Smoke", []),
                                             ("production", "Ash", "produced", "Dust", [])]
    assert [(r["start"], r["end"]) for r in records] == [(0, len(first)), (text.index(second), len(text))]
    assert all(r["sentence"] == text for r in records)


def test_an_inverted_by_passive_second_clause_needs_include_agents():
    text = "Smoke springs from Ember, and by Ash is produced Dust."
    records, *_ = run([text], True)
    assert [r["quote"] for r in records] == ["Smoke springs from Ember", "by Ash is produced Dust."]
    assert [summary(r)[:4] for r in records] == [("origin", "Ember", "springs", "Smoke"),
                                                ("production", "Ash", "produced", "Dust")]


def test_a_modifier_inside_the_first_of_two_clauses():
    text = "From Ember flows the Mind determined by Acts, and from the Mind is produced the Wind."
    records, *_ = run([text], False)
    assert [r["quote"] for r in records] == ["From Ember flows the Mind determined by Acts",
                                            "from the Mind is produced the Wind."]
    assert [summary(r) for r in records] == [("origin", "Ember", "flows", "the Mind", []),
                                             ("production", "the Mind", "produced", "the Wind", [])]


def test_a_chain_of_old_and_new_clauses_gives_one_record_per_clause():
    text = ("From Cinder flows the Spark determined by Wind. The Spark produces Ember. From Ember proceeds Frost, "
            "and from Frost is produced the Salt.")
    records, *_ = run([text], False)
    assert [summary(r)[:4] for r in records] == [
        ("origin", "Cinder", "flows", "the Spark"), ("production", "The Spark", "produces", "Ember"),
        ("origin", "Ember", "proceeds", "Frost"), ("production", "Frost", "produced", "the Salt")]
    assert all(r["flags"] == [] for r in records)
    assert records[2]["quote"] == "From Ember proceeds Frost" and records[3]["quote"] == "from Frost is produced the Salt."
    assert records[2]["sentence"] == records[3]["sentence"] == "From Ember proceeds Frost, and from Frost is produced the Salt."


def test_a_by_passive_in_the_first_clause_appears_only_with_include_agents():
    text = "Tide is produced by Silt, and Dust springs from Mud."
    records, *_ = run([text], True)
    assert [r["quote"] for r in records] == ["Tide is produced by Silt", "Dust springs from Mud."]


# --- local negation, uncertainty and questions -------------------------------------------------------------------

@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text,kind,origin,predicate,result", [
    ("Tide does not spring from Silt.", "origin", "Silt", "spring", "Tide"),
    ("Tide did not arise from Silt.", "origin", "Silt", "arise", "Tide"),
    ("Tide never springs from Silt.", "origin", "Silt", "springs", "Tide"),
    ("From Silt does not flow Tide.", "origin", "Silt", "flow", "Tide"),
    ("From Silt is not produced Tide.", "production", "Silt", "produced", "Tide"),
    ("Tide is not produced from Silt.", "production", "Silt", "produced", "Tide"),
    ("Silt does not produce Tide.", "production", "Silt", "produce", "Tide"),
])
def test_negation_is_flagged_and_never_dropped(include_agents, text, kind, origin, predicate, result):
    assert summary(one(text, include_agents)) == (kind, origin, predicate, result, ["negative"])


def test_negation_in_one_clause_does_not_leak_into_the_other():
    records, *_ = run(["Smoke does not spring from Ember, and from Ash is produced Dust."], False)
    assert [r["flags"] for r in records] == [["negative"], []]
    records, *_ = run(["Smoke springs from Ember, and from Ash is not produced Dust."], False)
    assert [r["flags"] for r in records] == [[], ["negative"]]
    records, *_ = run(["Smoke springs from Ember; from Ash flows Dust."], False)
    assert [r["flags"] for r in records] == [[], []]


def test_a_negative_by_passive_is_flagged_with_include_agents():
    assert summary(one("Tide is not produced by Silt.", True)) == ("production", "Silt", "produced", "Tide", ["negative"])


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text", ["Perhaps Tide springs from Silt.", "Perhaps from Silt is produced Tide.",
                                  "Perhaps from Silt flows the Tide determined by Acts."])
def test_qualified_wording_is_uncertain_and_keeps_the_qualifier_in_the_quote(include_agents, text):
    record = one(text, include_agents)
    assert record["flags"] == ["uncertain"]
    assert record["quote"] == record["sentence"] == text


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text", ["From Silt flows Tide?", "Tide springs from Silt?", "From Silt is produced Tide?"])
def test_questioned_wording_is_flagged_as_a_question(include_agents, text):
    records, *_ = run([text], include_agents)
    assert all("question" in r["flags"] for r in records)
    assert len(records) == 1


@pytest.mark.parametrize("include_agents", MODES)
def test_an_interrogative_never_becomes_an_unflagged_record(include_agents):
    records, *_ = run(["Does Tide spring from Silt? Does Silt produce Tide?"], include_agents)
    assert all("question" in r["flags"] for r in records)


# --- speakers and speech ----------------------------------------------------------------------------------------

def test_new_wording_inside_named_speech_has_a_speaker_and_a_speech_record():
    text = 'Kavi said, "From Silt flows the Tide determined by Acts. Ash springs from Log."'
    records, _, _, source = run([text], False)
    assert [r["speaker"] for r in records] == ["Kavi", "Kavi"]
    assert all(r["flags"] == [] for r in records)
    speech = records[0]["speech"]
    assert speech == records[1]["speech"] and speech["cue"].startswith("Kavi said")
    assert speech["start"] == source.index('"') and speech["end"] == len(source)


def test_by_passives_inside_speech_follow_include_agents():
    text = 'Kavi said, "From Silt flows Tide. Ash is produced by Log."'
    plain = run([text], False)[0]
    assert [summary(r)[:4] for r in plain] == [("origin", "Silt", "flows", "Tide")]
    records, *_ = run([text], True)
    assert [summary(r)[:4] for r in records] == [("origin", "Silt", "flows", "Tide"),
                                                ("production", "Log", "produced", "Ash")]
    assert [r["speaker"] for r in records] == ["Kavi", "Kavi"]
    assert records[0]["speech"] == records[1]["speech"] and records[0]["speech"] is not None


def test_a_speaker_does_not_carry_past_the_closing_mark_for_new_wording():
    text = 'Kavi said, "From Silt flows Tide." Ash springs from Log.'
    first, second = run([text], False)[0]
    assert first["speaker"] == "Kavi" and first["speech"] is not None
    assert second["speaker"] is None and second["speech"] is None and second["flags"] == []


def test_objections_in_speech_are_flagged_for_new_wording():
    record = one('Dhira objected, "Tide does not spring from Silt."')
    assert record["speaker"] == "Dhira" and record["flags"] == ["objection", "negative"]
    record = one('Dhira objected, "From Silt is produced Tide."', True)
    assert record["flags"] == ["objection"]


def test_an_indirect_report_names_the_speaker_without_speech_and_is_ambiguous():
    record = one("Kavi said that from Silt flows Tide.")
    assert record["speaker"] == "Kavi" and record["speech"] is None and record["flags"] == ["ambiguous"]
    assert summary(record)[:4] == ("origin", "Silt", "flows", "Tide")
    record = one("Kavi said that Tide is produced by Silt.", True)
    assert record["speaker"] == "Kavi" and record["flags"] == ["ambiguous"]


# --- source lines, offsets and repeats --------------------------------------------------------------------------

def test_a_clause_across_two_lines_reports_both_source_lines():
    lines = ["TITLE", "", "SECTION I", "", "Embers glow. From Ash", "is produced Dust. Tide ends."]
    records, row, *_ = run(lines, False, first=5, last=6)
    assert len(records) == 1
    record = records[0]
    assert record["quote"] == "From Ash\nis produced Dust."
    assert (record["checks"]["quote_start"], record["checks"]["quote_end"]) == (5, 6)
    assert summary(record) == ("production", "Ash", "produced", "Dust", [])
    assert row["text"][record["start"]:record["end"]] == record["quote"]


def test_two_coordinated_clauses_on_two_lines_have_their_own_lines():
    lines = ["Header.", "Smoke springs from Ember, and", "from Ash is produced Dust.", "Trailer."]
    records, *_ = run(lines, False, first=2, last=3)
    assert [r["quote"] for r in records] == ["Smoke springs from Ember", "from Ash is produced Dust."]
    assert [(r["checks"]["quote_start"], r["checks"]["quote_end"]) for r in records] == [(2, 2), (3, 3)]


@pytest.mark.parametrize("text", ["From Silt flows Tide. From Silt flows Tide.",
                                  "Tide is produced from Silt. Tide is produced from Silt.",
                                  "Ash springs from Log. Ash springs from Log."])
def test_exact_repeated_spans_give_one_record_per_occurrence(text):
    sentence = text[:len(text) // 2]
    records, *_ = run([text], False)
    assert len(records) == 2 and records[0]["quote"] == records[1]["quote"]
    assert [(r["start"], r["end"]) for r in records] == [(0, len(sentence.rstrip())),
                                                         (len(sentence.rstrip()) + 1, len(text))]


def test_duplicate_wording_on_different_lines_reports_each_occurrences_own_lines():
    lines = ["From Silt flows Tide.", "From Silt flows Tide.", "Ash springs from Log.", "From Silt flows Tide."]
    records, *_ = run(lines, False)
    assert [(r["checks"]["quote_start"], r["checks"]["quote_end"]) for r in records] == [(1, 1), (2, 2), (3, 3), (4, 4)]
    assert len({(r["start"], r["end"]) for r in records}) == 4


def test_line_numbers_follow_the_passage_start_for_new_wording():
    lines = ["Header.", "", "Fire is bright.", "From Silt flows Tide.", "Ash springs from Log.", "Trailer."]
    records, *_ = run(lines, False, first=3, last=5)
    assert [(r["checks"]["quote_start"], r["checks"]["quote_end"]) for r in records] == [(4, 4), (5, 5)]


# --- verification -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("include_agents", MODES)
def test_verification_errors_propagate_unchanged(include_agents):
    class Boom(Exception):
        pass

    row = make_row("From Silt flows Tide.", 1, 1)
    with pytest.raises(Boom):
        extract(row, FakeVerifier({"mini": ["From Silt flows Tide."]}, error=Boom("no")), include_agents=include_agents)
    with pytest.raises(ValueError, match="Source changed"):
        extract(row, FakeVerifier({"mini": ["x"]}, error=ValueError("Source changed for mini")),
                include_agents=include_agents)


@pytest.mark.parametrize("include_agents", MODES)
def test_text_that_differs_from_the_source_fails_verification(include_agents):
    row = make_row("Tide is produced from Silt.", 1, 1)
    with pytest.raises(ValueError, match="Unverified"):
        extract(row, FakeVerifier({"mini": ["Tide is produced from Dust."]}), include_agents=include_agents)


@pytest.mark.parametrize("text", ["Smoke springs from Ember; from Ash is produced Dust.",
                                  "From Silt flows Tide. Ash springs from Log."])
def test_each_new_quote_is_verified_not_only_the_whole_passage(text):
    row = make_row(text, 1, 1)
    with pytest.raises(ValueError):
        extract(row, FullTextOnly({"mini": [text]}), include_agents=True)


def test_the_passage_text_is_verified_first_for_new_wording():
    row, verifier, _ = make_case(["From Silt flows Tide."])
    assert verifier.sources == {}
    extract(row, verifier, include_agents=True)
    assert verifier.calls[0] == (row["id"], row["text"])


# --- unsafe wording ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("text", ["From it flows Tide.", "Tide springs from it.", "It springs from Silt.",
                                  "From Silt flows them.", "Tide is produced from them.", "From it is produced Tide."])
def test_pronoun_arguments_are_flagged_ambiguous_and_never_guessed(include_agents, text):
    record = one(text, include_agents)
    assert "ambiguous" in record["flags"]


def test_a_pronoun_agent_is_flagged_ambiguous():
    assert "ambiguous" in one("Tide is produced by it.", True)["flags"]


@pytest.mark.parametrize("include_agents", MODES)
def test_three_clauses_are_never_split_into_clean_records(include_agents):
    text = "Silt produces Tide, and Ash springs from Log, and Dust flows from Mud."
    records, *_ = run([text], include_agents)
    assert all("ambiguous" in r["flags"] for r in records)


@pytest.mark.parametrize("include_agents", MODES)
@pytest.mark.parametrize("changes", [dict(content_type="commentary"), dict(quality_flags=["duplicate_reference"]),
                                     dict(partition="chunks_ocr.jsonl"), dict(quality="ocr_unverified")])
def test_ineligible_material_is_flagged_for_new_wording(include_agents, changes):
    for text in ("From Silt flows Tide.", "Tide is produced from Silt."):
        assert one(text, include_agents, **changes)["flags"] == ["ineligible"]
    assert one("Tide is produced by Silt.", True, **changes)["flags"] == ["ineligible"]


@pytest.mark.parametrize("include_agents", MODES)
def test_eligible_new_wording_has_no_flags(include_agents):
    assert one("From Silt flows Tide.", include_agents)["flags"] == []


# --- answers keep their meaning ---------------------------------------------------------------------------------

def test_production_wording_is_never_promoted_to_a_proposal():
    from research_engine import origin_answer
    text = "From Silt is produced Tide. From Silt flows Dust. Mud is produced by Silt."
    records, *_ = run([text], True)
    report = origin_answer.select("silt", records)
    assert report["proposed"] == ["Dust"]
    roles = {r["result"]: r["role"] for r in report["records"]}
    assert roles == {"Tide": "context", "Dust": "proposal", "Mud": "context"}


def test_select_is_unchanged_for_records_from_both_modes():
    from research_engine import origin_answer
    records, *_ = run(["Ash springs from Log. Tide is produced by Silt."], True)
    assert origin_answer.select("log", records)["proposed"] == ["Ash"]


# --- purity -----------------------------------------------------------------------------------------------------

def test_results_are_fresh_dicts_on_every_call():
    row, verifier, _ = make_case(['Kavi said, "From Silt flows Tide determined by Acts."'])
    first = extract(row, verifier, include_agents=True)
    second = extract(row, verifier, include_agents=True)
    assert first == second and first is not second and first[0] is not second[0]
    first[0]["flags"].append("negative")
    first[0]["checks"]["quote_start"] = 99
    first[0]["speech"]["cue"] = "changed"
    assert extract(row, verifier, include_agents=True) == second
