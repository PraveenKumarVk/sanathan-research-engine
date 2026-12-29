"""clause-v2 grammar: real Rigveda and Ganguli excerpts plus editorial and temporal controls."""
import json
from pathlib import Path

import pytest

from research_engine import clause, fieldwork, speech
from research_engine.corpus import digest
from research_engine.verify import Verifier

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "hindu_scriptures_v1"
RIG_NIGHT = "rigveda_griffith_rayudu:3058-3058"
RIG_GODS = "rigveda_griffith_rayudu:13155-13155"
GANGULI_V3 = "mahabharata_ganguli_v3:45641-45668"
GANGULI_V4_A = "mahabharata_ganguli_v4:9468-9493"
GANGULI_V4_B = "mahabharata_ganguli_v4:9490-9516"
GANGULI_V2 = "mahabharata_ganguli_v2:36752-36800"
NIGHT = "Night closely followed Savitar's dominion."
GODS = "The Gods are later than this world's production."
UNDERSTANDING = "The Understanding\nproduces Consciousness."
SPACE = "From Consciousness proceeds Space."
# clause-v1 IDs that the grammar change must leave untouched.
DRINK_IDS = {
    GANGULI_V4_A: "c2284d519f659baefb0480683e0fae6cf3645eaf476ada04b15b26f2d3be3e48",
    GANGULI_V4_B: "013d4affee2f5077967351474c2c9a901786e8b43569cf11a07b9e6b0067a31b",
}
DEW_ID = "d02393d31877f107ad59b319ca8ea68dffa54a394d8066299981f1b680442ccc"


@pytest.fixture(scope="module")
def verifier():
    raw = (CORPUS / "manifest.json").read_bytes()
    return Verifier(CORPUS, {"input_sha256": {"manifest.json": digest(raw)}})


@pytest.fixture(scope="module")
def rows():
    wanted = {RIG_NIGHT, RIG_GODS, GANGULI_V3, GANGULI_V4_A, GANGULI_V4_B, GANGULI_V2}
    found = {}
    with (CORPUS / "chunks_text.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["id"] in wanted:
                found[row["id"]] = dict(row, partition="chunks_text.jsonl", quality_flags=[])
    assert set(found) == wanted
    return found


class Literal:
    def check(self, row, quote):
        return dict(quote_start=row["line_start"], quote_end=row["line_start"], transcription_match=True)


def literal(text):
    return dict(id="src:1-1", source_id="src", work="Work", collection="Mini", translator="Some Translator",
                edition="Some Edition", language="en", quality="digital_transcription", content_type="translation",
                reference="1.1", reference_granularity="verse", text=text, line_start=1, line_end=1,
                partition="chunks_text.jsonl", quality_flags=[])


def extract(text):
    return fieldwork.extract(literal(text), Literal())


def only(records, quote):
    found = [record for record in records if record["quote"] == quote]
    assert len(found) == 1, [record["quote"] for record in records]
    return found[0]


def assert_exact(row, record):
    assert row["text"][record["start"]:record["end"]] == record["quote"]
    assert record["checks"]["transcription_match"] is True
    assert (record["source_id"], record["edition"], record["attribution"]) == (
        row["source_id"], row["edition"], row["translator"])


def not_accepted(records):
    return [record for record in records if record["decision"] == "accept"] == []


# ------------------------------------------------------------------ clause.parse

def test_parse_recognises_are_later_than_as_a_reversed_precedes():
    analysis = clause.parse(GODS)
    assert (analysis["left"], analysis["right"]) == ("The Gods", "this world's production")
    assert (analysis["relation"], analysis["reverse"], analysis["negative"]) == ("PRECEDES", True, False)
    assert analysis["simple"] is True


@pytest.mark.parametrize("sentence", [
    "The Gods are not later than this world's production.",
    "Fire and Wind are not later than the world.",
])
def test_parse_marks_are_not_later_than_negative(sentence):
    analysis = clause.parse(sentence)
    assert analysis is not None and analysis["negative"] is True and analysis["relation"] == "PRECEDES"


@pytest.mark.parametrize("sentence", [
    "The Gods are no later than this world's production.",
    "Are the Gods later than this world's production?",
    "The Gods are later than this world's production, perhaps.",
])
def test_parse_never_reports_guarded_are_later_than_sentences_as_simple_positive(sentence):
    analysis = clause.parse(sentence)
    assert analysis is None or analysis["simple"] is False or analysis["negative"] is True


def test_parse_removes_closely_from_the_entity_and_keeps_the_verb():
    analysis = clause.parse(NIGHT)
    assert (analysis["left"], analysis["right"]) == ("Night", "Savitar's dominion")
    assert (analysis["relation"], analysis["reverse"]) == ("PRECEDES", True)
    assert "followed" in analysis["predicate"].casefold()


@pytest.mark.parametrize(("sentence", "subject", "predicate", "obj"), [
    (SPACE, "Consciousness", "proceeds", "Space"),
    ("From Water is produced the Earth.", "Water", "is produced", "the Earth"),
])
def test_parse_marks_origin_clauses_as_emanations(sentence, subject, predicate, obj):
    analysis = clause.parse(sentence)
    assert analysis is not None and analysis["relation"] == "DEPENDS_ON"
    assert (analysis["left"], analysis["predicate"], analysis["right"]) == (subject, predicate, obj)
    assert analysis["kind"] == "emanation" and analysis["reverse"] is False


# ------------------------------------------------------------------ real excerpts

def test_rigveda_3058_night_closely_followed_drops_closely_and_reverses_order(rows, verifier):
    row = rows[RIG_NIGHT]
    record = only(fieldwork.extract(row, verifier), NIGHT)
    assert (record["subject"], record["relation"], record["object"]) == ("Savitar's dominion", "PRECEDES", "Night")
    assert record["decision"] == "accept" and record["polarity"] == "positive"
    assert record["analysis"]["left"] == "Night" and record["analysis"]["reverse"] is True
    assert record["start"] == row["text"].index(NIGHT) and record["end"] == record["start"] + len(NIGHT)
    assert record["checks"]["quote_start"] == record["checks"]["quote_end"] == 3058
    assert record["rule_id"] == "clause-v2"
    assert_exact(row, record)


def test_rigveda_13155_recovers_gods_later_than_production_and_keeps_the_questions_in_context(rows, verifier):
    row = rows[RIG_GODS]
    records = fieldwork.extract(row, verifier)
    [record] = records
    assert record["quote"] == GODS
    assert (record["subject"], record["relation"], record["object"]) == ("this world's production", "PRECEDES", "The Gods")
    assert (record["decision"], record["polarity"], record["modality"]) == ("accept", "positive", "asserted")
    assert record["start"] == row["text"].index(GODS)
    assert record["checks"]["quote_start"] == record["checks"]["quote_end"] == 13155
    assert record["rule_id"] == "clause-v2"
    assert_exact(row, record)
    # The surrounding questions stay in the passage and are analysed as questions, never as claims.
    sentences = speech.contexts(row["text"])
    assert [("?" in item["quote"]) for item in sentences] == [True, False, True]
    assert sentences[1]["quote"] == GODS
    assert row["text"].count("?") == 2


def test_rigveda_13155_questions_alone_yield_no_records(verifier):
    text = "Who verily knows and who can here declare it, whence it was born? Who knows then whence it first came into being?"
    assert extract(text) == []


def test_ganguli_v3_understanding_produces_consciousness_across_the_line_break(rows, verifier):
    row = rows[GANGULI_V3]
    record = only(fieldwork.extract(row, verifier), UNDERSTANDING)
    assert (record["subject"], record["relation"], record["object"]) == ("The Understanding", "CAUSES", "Consciousness")
    assert record["decision"] == "accept"
    assert (record["checks"]["quote_start"], record["checks"]["quote_end"]) == (45647, 45648)
    assert record["start"] == row["text"].index(UNDERSTANDING)
    assert_exact(row, record)


@pytest.mark.parametrize(("quote", "subject", "obj", "lines"), [
    (SPACE, "Consciousness", "Space", (45648, 45648)),
    ("From Space\nproceeds Wind.", "Space", "Wind", (45648, 45649)),
    ("From the Wind proceeds Heat.", "the Wind", "Heat", (45649, 45649)),
    ("From Heat proceeds Water", "Heat", "Water", (45649, 45649)),
    ("from Water is produced the Earth.", "Water", "the Earth", (45650, 45650)),
])
def test_ganguli_v3_emanations_are_deferred_with_verbatim_arguments(rows, verifier, quote, subject, obj, lines):
    row = rows[GANGULI_V3]
    records = fieldwork.extract(row, verifier)
    record = only(records, quote)
    assert record["relation"] == "DEPENDS_ON" and record["decision"] == "defer"
    assert (record["subject"], record["object"]) == (subject, obj)
    assert record["polarity"] == "unknown" and record["reason"].strip()
    assert (record["analysis"]["left"], record["analysis"]["right"]) == (subject, obj)
    assert record["analysis"]["relation"] == "DEPENDS_ON"
    assert record["analysis"]["kind"] == "emanation"
    assert record["start"] == row["text"].index(quote)
    assert (record["checks"]["quote_start"], record["checks"]["quote_end"]) == lines
    assert record["rule_id"] == "clause-v3"
    assert_exact(row, record)
    # Both sentences stay available to a reviewer, side by side.
    assert only(records, UNDERSTANDING)["decision"] == "accept"


def test_ganguli_v3_builds_no_automatic_causal_chain(rows, verifier):
    from research_engine import adjudication, reach, traces

    passages = {GANGULI_V3: rows[GANGULI_V3]}
    records = fieldwork.extract_all(passages, verifier)
    assert not [record for record in records if record["relation"] == "DEPENDS_ON" and record["decision"] == "accept"]
    assert all("link" not in record for record in records)
    accepted = [record for record in records if record["decision"] == "accept"]
    assert [(r["subject"], r["relation"], r["object"]) for r in accepted
            if "Space" in (r["subject"], r["object"]) or r["subject"] == "Consciousness"] == []
    assert any((r["subject"], r["relation"], r["object"]) == ("The Understanding", "CAUSES", "Consciousness")
               for r in accepted)
    cause = only(records, UNDERSTANDING)
    reviewed = adjudication.apply(records, [dict(
        id=cause["id"], quote=cause["quote"], reviewer="Amy", school="Samkhya", decision="confirm",
    )])
    edges = reach.measure(passages, reviewed, scanned=1)["edges"]
    assert [edge["original_id"] for edge in edges] == [cause["id"]]
    assert [proof["steps"] for proof in traces.trace(edges, reviewed)] == [[cause["id"]]]


def test_ganguli_v2_asiatic_society_misprint_sentence_is_skipped(rows, verifier):
    row = rows[GANGULI_V2]
    records = fieldwork.extract(row, verifier)
    assert [record for record in records if "misprint" in record["quote"]] == []
    assert all(record["quote"] != "" for record in records)
    for record in records:
        assert_exact(row, record)


@pytest.mark.parametrize("pid", [GANGULI_V4_A, GANGULI_V4_B])
def test_unaffected_ganguli_v4_ids_and_rule_ids_are_stable(rows, verifier, pid):
    row = rows[pid]
    record = only(fieldwork.extract(row, verifier), "A gift of drink produces eternal happiness.")
    assert record["id"] == DRINK_IDS[pid]
    assert record["rule_id"] == "clause-v1" and record["rule_version"] == 1
    assert (record["subject"], record["relation"], record["object"]) == ("A gift of drink", "CAUSES", "eternal happiness")
    assert record["checks"]["quote_start"] == record["checks"]["quote_end"] == 9492


# ------------------------------------------------------------------ editorial control

@pytest.mark.parametrize("text", [
    "The Asiatic Society's edition contains a misprint.",
    "The Asiatic\nSociety's edition contains a misprint.",
    "The Asiatic  \n  Society's edition contains a misprint.",
    "Fire causes smoke. The Asiatic Society's edition contains a misprint.",
])
def test_editorial_misprint_sentences_are_skipped_across_whitespace(text):
    records = extract(text)
    assert [record for record in records if "misprint" in record["quote"]] == []
    assert [record["quote"] for record in records if "misprint" not in record["quote"]] == (
        ["Fire causes smoke."] if text.startswith("Fire") else [])


def test_skipped_misprint_sentence_breaks_pronoun_continuity():
    linked = extract("Fire causes smoke. It causes haze.")
    assert only(linked, "It causes haze.")["link"]["kind"] == "pronoun"
    broken = extract("Fire causes smoke. The Asiatic Society's edition contains a misprint. It causes haze.")
    assert [record["quote"] for record in broken] == ["Fire causes smoke.", "It causes haze."]
    assert "link" not in only(broken, "It causes haze.")
    assert only(broken, "It causes haze.")["decision"] == "defer"


# ------------------------------------------------------------------ temporal controls

@pytest.mark.parametrize("text, quote", [
    ("adjective of Brahma. K. T. Telang follows Sankara.", "Telang follows Sankara."),
    ("Telang follows Sankara.", "Telang follows Sankara."),
    ("Bhima followed the example.", "Bhima followed the example."),
])
def test_ambiguous_follows_and_followed_are_deferred_without_effective_arguments(text, quote):
    record = only(extract(text), quote)
    assert record["decision"] == "defer"
    assert record["subject"] is None and record["object"] is None
    assert record["polarity"] == "unknown" and record["reason"].strip()
    assert record["analysis"]["left"] and record["analysis"]["right"]


def test_death_follows_birth_stays_accepted_as_birth_precedes_death():
    record = only(extract("Death follows birth."), "Death follows birth.")
    assert (record["subject"], record["relation"], record["object"]) == ("birth", "PRECEDES", "Death")
    assert record["decision"] == "accept" and record["polarity"] == "positive"


def test_night_closely_followed_literal_matches_the_real_excerpt_rules():
    record = only(extract(NIGHT), NIGHT)
    assert (record["subject"], record["relation"], record["object"]) == ("Savitar's dominion", "PRECEDES", "Night")
    assert "closely" not in (record["subject"], record["object"], record["analysis"]["left"])


def test_gods_are_later_than_literal_is_accepted_and_negation_guards_hold():
    record = only(extract(GODS), GODS)
    assert (record["subject"], record["relation"], record["object"]) == ("this world's production", "PRECEDES", "The Gods")

    negated = only(extract("The Gods are not later than this world's production."),
                   "The Gods are not later than this world's production.")
    assert negated["decision"] == "reject" and negated["polarity"] == "negative"
    assert negated["subject"] is None and negated["object"] is None


@pytest.mark.parametrize("text", [
    "The Gods are no later than this world's production.",
    "Are the Gods later than this world's production?",
    "The Gods are later than smoke and wind.",
    "The Gods are later than this world's production, it is said.",
    "Arjuna said, \"The Gods are later than this world's production.\"",
    "The Gods are later than this world's production or perhaps the sky.",
])
def test_complex_negated_questioned_or_reported_are_never_positive_claims(text):
    assert not_accepted(extract(text))


# ------------------------------------------------------------------ stable IDs and cache version

def test_unaffected_literal_sentences_keep_their_clause_v1_ids():
    [record] = extract("Dew causes mist.")
    assert record["id"] == DEW_ID and record["rule_id"] == "clause-v1"


def test_extraction_cache_version_is_bumped_so_old_raw_records_are_invalidated():
    from research_engine import field_store

    assert field_store._EXTRACTION_VERSION > 1


# ================================================================== clause-v4 development tests
# These tests are written before the implementation of coordination, editorial notes and objections.

from research_engine import adjudication, coordination, editorial, field_store, reach, traces  # noqa: E402

NOTE_REASON = "Translator commentary requires separate review."
FIRE_ID = "cca2c29869e25cb6376b3b1c34e5d232ff154341273b87feefcd0071af922956"
SAID_IDS = {
    "Arjuna said, “Fire causes smoke.”": "2ec2ad43c1604a2badb430a02fae57c35318e79844bb106750cb2d322891c6b8",
    "Rain causes floods.": "dc0fa92a6ac17fd378b065a8a69051efa4ba171d529bfb7e58045e440ca84002",
}
OBJECTION_RAIN_ID = "71a5b14ea3076d801ed27730d6765716a8e6cd230e58afb14995389e30150fc5"
UNDERSTANDING_ID = "773337d9cc8995e7915bd1808d116d03dadb263720395eb8fb7ffcbbde28277c"
SPACE_ID = "9278cbf83889e5e41af77f26eb4f0f008965d1c603cb08b8f4cc14c358d4f97b"


def slices(text, pairs):
    return [text[start:end] for start, end in pairs]


def make_row(pid, text, line, **fields):
    return dict(literal(text), id=pid, line_start=line, line_end=line, **fields)


# ------------------------------------------------------------------ coordination.spans (isolated)

@pytest.mark.parametrize(("text", "expected"), [
    ("Fire causes smoke; ash causes haze.", ["Fire causes smoke", "ash causes haze."]),
    ("Fire causes smoke; and ash causes haze.", ["Fire causes smoke", "ash causes haze."]),
    ("Fire causes smoke, and smoke causes ash.", ["Fire causes smoke", "smoke causes ash."]),
    ("FIRE causes smoke; AND ash causes haze.", ["FIRE causes smoke", "ash causes haze."]),
    ("Fire causes smoke;\nand\nash causes haze.", ["Fire causes smoke", "ash causes haze."]),
    ("Fire causes smoke,\n  AnD\tsmoke causes ash.", ["Fire causes smoke", "smoke causes ash."]),
    ("  Fire causes smoke ;  ash causes haze.  ", ["Fire causes smoke", "ash causes haze."]),
    ("Fire causes smoke;ash causes haze.", ["Fire causes smoke", "ash causes haze."]),
    ("Fire causes smoke; ash causes haze", ["Fire causes smoke", "ash causes haze"]),
    ("Fire does not cause smoke; ash causes haze.", ["Fire does not cause smoke", "ash causes haze."]),
    ("Fire causes smoke; ash does not cause haze.", ["Fire causes smoke", "ash does not cause haze."]),
])
def test_coordination_helper_returns_trimmed_verbatim_spans(text, expected):
    pairs = coordination.spans(text)
    assert len(pairs) == 2 and all(isinstance(pair, tuple) and len(pair) == 2 for pair in pairs)
    assert slices(text, pairs) == expected
    (first_start, first_end), (second_start, second_end) = pairs
    assert 0 <= first_start < first_end < second_start < second_end <= len(text)
    # Only the separator lies between the spans, and neither span contains it.
    separator = text[first_end:second_start].strip().strip(",;").strip().casefold()
    assert separator in ("", "and")


def test_coordination_helper_reports_exact_half_open_offsets():
    assert coordination.spans("Fire causes smoke, and smoke causes ash.") == [(0, 17), (23, 40)]
    assert coordination.spans("Fire causes smoke;\nand\nash causes haze.") == [(0, 17), (23, 39)]
    assert coordination.spans("  Fire causes smoke ;  ash causes haze.  ") == [(2, 19), (23, 39)]
    assert coordination.spans("Fire causes smoke;ash causes haze.") == [(0, 17), (18, 34)]


def test_coordination_helper_uses_positions_not_repeated_text():
    text = "Fire causes smoke; Fire causes smoke."
    assert coordination.spans(text) == [(0, 17), (19, 37)]
    assert slices(text, coordination.spans(text)) == ["Fire causes smoke", "Fire causes smoke."]


def test_coordination_helper_keeps_reverse_direction_clauses():
    text = "Wind precedes rain; rain follows fog."
    assert slices(text, coordination.spans(text)) == ["Wind precedes rain", "rain follows fog."]
    assert coordination.spans(text) == [(0, 18), (20, 37)]


@pytest.mark.parametrize("text", [
    "",
    "   \n\t",
    "Fire causes smoke;",
    "; ash causes haze.",
    "Fire causes smoke; and",
    "Fire causes smoke, and",
    "Fire causes smoke; and .",
    "Fire causes smoke; ash causes",
    "Fire causes smoke; ash and",
    "Fire causes smoke; ash.",
    "Fire causes smoke and ash causes haze.",
    "Fire causes smoke, ash causes haze.",
    "Fire causes smoke, and, ash causes haze.",
    "Fire causes smoke; ash causes haze; dew causes mist.",
    "Fire causes smoke; and ash causes haze, and dew causes mist.",
    "Fire causes smoke, and ash causes haze; dew causes mist.",
    "Fire causes smoke. Ash causes haze.",
    "Fire causes smoke",
])
def test_coordination_helper_rejects_empty_incomplete_bare_and_and_multiple_joins(text):
    assert coordination.spans(text) == []


@pytest.mark.parametrize("text", [
    "\"Fire causes smoke; ash causes haze.\"",
    "“Fire causes smoke; ash causes haze.”",
    "Fire causes smoke; “ash causes haze.”",
    "Fire causes smoke; ash causes “haze”.",
    "(Fire causes smoke; ash causes haze.)",
    "Fire causes smoke; [ash causes haze].",
    "Fire causes smoke; ash causes {haze}.",
    "Fire causes smoke; ash causes haze?",
    "Does fire cause smoke? Fire causes smoke; ash causes haze.",
    "Fire causes smoke; perhaps ash causes haze.",
    "Fire probably causes smoke; ash causes haze.",
    "If fire burns, fire causes smoke; ash causes haze.",
    "Fire causes smoke; unless wet, ash causes haze.",
    "Fire causes smoke; ash causes haze, it is said.",
    "Arjuna said fire causes smoke; ash causes haze.",
    "Arjuna says: fire causes smoke; ash causes haze.",
    "Fire causes smoke; ash causes haze, according to Bhima.",
    "Bhima claims fire causes smoke; ash causes haze.",
    "Fire causes smoke; it causes haze.",
    "It causes smoke; ash causes haze.",
    "Fire causes smoke; ash causes it.",
    "Fire causes smoke; this causes haze.",
    "Fire causes smoke; they cause haze.",
    "From Water is produced the Earth; fire causes smoke.",
    "Fire causes smoke; from Water is produced the Earth.",
    "Fire causes smoke, and from Consciousness proceeds Space.",
    "The Asiatic Society's edition contains a misprint; fire causes smoke.",
])
def test_coordination_helper_excludes_quotation_bracket_question_hedge_conditional_reporting_pronoun_and_emanation(text):
    assert coordination.spans(text) == []


def test_coordination_helper_requires_each_side_to_be_a_simple_clause():
    assert coordination.spans("Fire causes smoke; ash causes haze and dew.") == []
    assert coordination.spans("Fire causes smoke; ash is the cause of the haze of the world and sky.") == []
    assert coordination.spans("Fire causes smoke and haze; ash causes dew.") == []


# ------------------------------------------------------------------ editorial.is_note (isolated)

@pytest.mark.parametrize("text", [
    "K.P. Singha follows the commentator.",
    "Vanchate is preceded by kamena understood.",
    "The whole of this Section contains many such sentences.",
    "Singha follows the commentator.",
    "k.p. singha FOLLOWS THE COMMENTATOR.",
    "K.P. Singha follows\nthe   commentator.",
    "K.P.\tSingha  follows \n the\ncommentator",
    "VANCHATE IS PRECEDED BY KAMENA UNDERSTOOD.",
    "vanchate is  preceded\nby\tkamena   understood",
    "Gopala is preceded by dhatu understood.",
    "the whole of this section contains many such sentences",
    "The whole of this\nSECTION   contains MANY such\nsentences.",
    "This Section contains many such sentences.",
])
def test_editorial_helper_recognises_translator_commentary_across_whitespace_and_case(text):
    assert editorial.is_note(text) is True


@pytest.mark.parametrize("text", [
    "",
    "   ",
    "\n\t ",
    "Death follows birth.",
    "Night closely followed Savitar's dominion.",
    "Telang follows Sankara.",
    "Bhima followed the commentator's example.",
    "Night is preceded by day.",
    "Vanchate is preceded by kamena.",
    "Vanchate is preceded by the kamena understood.",
    "Vanchate is preceded by kamena well understood.",
    "Vanchate is preceded by 3 understood.",
    "Understood is preceded by kamena.",
    "The Section contains sentences.",
    "The whole of this Section contains many sentences.",
    "A Section contains one such sentence.",
    "The commentator follows Singha.",
    "Fire causes smoke.",
])
def test_editorial_helper_leaves_ordinary_statements_alone(text):
    assert editorial.is_note(text) is False


def test_editorial_helper_does_not_key_on_names_or_locations():
    assert editorial.is_note("Anyone follows the commentator.") is True
    assert editorial.is_note("Rama is preceded by sita understood.") is True
    assert editorial.is_note("Singha follows Sankara.") is False
    assert editorial.is_note("Singha follows the commentators.") is False


# ------------------------------------------------------------------ speech.contexts objection cues (isolated)

def test_objection_context_named_objected_is_a_deferred_reported_prefix():
    text = "Arjuna objected, “Fire causes smoke.” Rain causes floods."
    first, second = speech.contexts(text)
    assert set(first) == {"start", "end", "quote", "speaker", "quoted", "grouped", "body"}
    assert (first["start"], first["end"]) == (0, 37)
    assert first["quote"] == "Arjuna objected, “Fire causes smoke.”"
    assert (first["speaker"], first["quoted"], first["grouped"]) == ("Arjuna", True, False)
    assert first["body"] == "Fire causes smoke.”"
    assert (second["start"], second["end"], second["quote"]) == (38, 57, "Rain causes floods.")
    assert (second["speaker"], second["quoted"], second["body"]) == (None, False, "Rain causes floods.")


def test_objection_context_present_tense_objects_matches_with_a_colon():
    first, second = speech.contexts("Arjuna objects: “Fire causes smoke.” Rain causes floods.")
    assert (first["speaker"], first["quoted"], first["body"]) == ("Arjuna", True, "Fire causes smoke.”")
    assert (first["start"], first["end"]) == (0, 36)
    assert (second["speaker"], second["quoted"]) == (None, False)


@pytest.mark.parametrize("verb", ["objected", "objects", "OBJECTED", "Objects"])
def test_objection_context_verb_is_case_insensitive(verb):
    [context] = speech.contexts(f"Arjuna {verb}, “Fire causes smoke.”")
    assert context["speaker"] == "Arjuna" and context["quoted"] is True
    assert context["body"] == "Fire causes smoke.”"


@pytest.mark.parametrize("verb", ["said", "says", "spake", "replied", "answered", "asked", "spoke"])
def test_objection_context_existing_speech_verbs_are_unchanged(verb):
    [context] = speech.contexts(f"Arjuna {verb}, “Fire causes smoke.”")
    assert context["speaker"] == "Arjuna" and context["body"] == "Fire causes smoke.”"


@pytest.mark.parametrize("pronoun", ["He", "She", "It", "They", "Someone", "Who", "I"])
def test_objection_context_anonymous_pronoun_speaker_stays_unresolved(pronoun):
    text = f"{pronoun} objected, “Fire causes smoke.” Rain causes floods."
    first, second = speech.contexts(text)
    assert first["speaker"] is None and first["quoted"] is True
    assert first["body"] == first["quote"] == f"{pronoun} objected, “Fire causes smoke.”"
    assert second["speaker"] is None and second["quoted"] is False


def test_objection_context_carries_the_speaker_until_the_quotation_closes_then_resets():
    first, second, third = speech.contexts(
        "Arjuna objected, “Fire causes smoke. Rain causes floods.” Dew causes mist.")
    assert [(c["speaker"], c["quoted"]) for c in (first, second, third)] == [
        ("Arjuna", True), ("Arjuna", True), (None, False)]
    assert first["body"] == "Fire causes smoke."
    assert second["quote"] == "Rain causes floods.”" and second["body"] == "Rain causes floods.”"
    assert (third["start"], third["end"]) == (58, 74)


def test_objection_context_nested_attribution_stays_unresolved():
    first, second, third = speech.contexts(
        "Arjuna objected, “Bhima said, “Fire causes smoke.” Rain causes floods.” Dew causes mist.")
    assert (first["speaker"], first["quoted"]) == (None, True)
    assert first["quote"] == "Arjuna objected, “Bhima said, “Fire causes smoke.”"
    assert first["body"] == "Bhima said, “Fire causes smoke.”"
    assert (second["speaker"], second["quoted"]) == ("Arjuna", True)
    assert (third["speaker"], third["quoted"]) == (None, False)


def test_objection_context_without_a_quotation_still_names_the_objector():
    [context] = speech.contexts("Arjuna objected that fire causes smoke.")
    assert context["speaker"] == "Arjuna" and context["quoted"] is True
    assert context["body"] == "that fire causes smoke."


def test_objection_context_keeps_original_offsets_and_error_contract():
    text = "Dew causes mist.  Arjuna objected, “Fire\ncauses smoke.” Rain causes floods."
    contexts = speech.contexts(text)
    assert all(text[c["start"]:c["end"]] == c["quote"] for c in contexts)
    assert contexts[1]["speaker"] == "Arjuna"
    assert speech.contexts("") == []
    for value in (None, 3, b"x", ["Arjuna objected"]):
        with pytest.raises(ValueError, match="text must be a string"):
            speech.contexts(value)


# ------------------------------------------------------------------ clause.parse editorial cues

@pytest.mark.parametrize("sentence", [
    "K.P. Singha follows the commentator.",
    "Singha follows the commentator.",
    "Vanchate is preceded by kamena understood.",
    "The whole of this Section contains many such sentences.",
])
def test_editorial_cues_stay_parseable_but_are_never_simple(sentence):
    analysis = clause.parse(sentence)
    assert analysis is not None and analysis["simple"] is False
    assert analysis["left"].strip() and analysis["right"].strip() and analysis["relation"]


def test_editorial_parse_leaves_ordinary_sentences_simple():
    assert clause.parse("Death follows birth.")["simple"] is True
    assert clause.parse("Vanchate is preceded by Kamena.")["simple"] is True
    assert clause.parse("Fire causes smoke.")["simple"] is True


# ------------------------------------------------------------------ extraction: coordination

def test_extract_splits_two_clauses_into_two_accepted_records_with_a_shared_link():
    text = "Fire causes smoke, and smoke causes ash."
    records = extract(text)
    assert [record["quote"] for record in records] == ["Fire causes smoke", "smoke causes ash."]
    first, second = records
    assert [(r["start"], r["end"]) for r in records] == [(0, 17), (23, 40)]
    assert [(r["subject"], r["relation"], r["object"]) for r in records] == [
        ("Fire", "CAUSES", "smoke"), ("smoke", "CAUSES", "ash")]
    for record in records:
        assert (record["decision"], record["polarity"], record["modality"]) == ("accept", "positive", "asserted")
        assert (record["rule_id"], record["rule_version"]) == ("clause-v4", 4)
        assert_exact(literal(text), record)
        assert record["analysis"]["simple"] is True and record["speaker"] is None
    assert first["id"] != second["id"]
    assert "link" not in first
    assert second["link"]["kind"] == "shared" and second["link"]["previous_id"] == first["id"]
    assert second["link"]["subject"] == "smoke"


@pytest.mark.parametrize(("text", "quotes"), [
    ("Fire causes smoke; ash causes haze.", ["Fire causes smoke", "ash causes haze."]),
    ("Fire causes smoke; and ash causes haze.", ["Fire causes smoke", "ash causes haze."]),
    ("Fire causes smoke;\nand\nash causes haze.", ["Fire causes smoke", "ash causes haze."]),
    ("FIRE causes smoke, AND ash causes haze.", ["FIRE causes smoke", "ash causes haze."]),
])
def test_extract_coordination_separator_variants_yield_verbatim_clause_quotes(text, quotes):
    records = extract(text)
    assert [record["quote"] for record in records] == quotes
    assert [record["decision"] for record in records] == ["accept", "accept"]
    assert [record["rule_id"] for record in records] == ["clause-v4", "clause-v4"]
    for record in records:
        assert_exact(literal(text), record)
    assert "link" not in records[1]


def test_extract_coordination_uses_absolute_offsets_with_repeated_text_and_neighbours():
    text = "Fire causes smoke; Fire causes smoke. Dew causes mist."
    records = extract(text)
    assert [(r["quote"], r["start"], r["end"]) for r in records] == [
        ("Fire causes smoke", 0, 17), ("Fire causes smoke.", 19, 37), ("Dew causes mist.", 38, 54)]
    assert [r["rule_id"] for r in records] == ["clause-v4", "clause-v4", "clause-v1"]
    # The repeated clause is a different record at a different offset, never merged by value.
    assert len({r["id"] for r in records}) == 3


def test_extract_coordination_inside_a_longer_passage_keeps_neighbouring_ids_and_order():
    text = "Dew causes mist. Fire causes smoke; ash causes haze. Dew causes mist."
    records = extract(text)
    assert [(r["quote"], r["start"], r["end"]) for r in records] == [
        ("Dew causes mist.", 0, 16), ("Fire causes smoke", 17, 34),
        ("ash causes haze.", 36, 52), ("Dew causes mist.", 53, 69)]
    assert records[0]["id"] == DEW_ID and records[0]["rule_id"] == "clause-v1"
    assert records[3]["rule_id"] == "clause-v1" and records[3]["id"] != DEW_ID
    assert [r["rule_id"] for r in records[1:3]] == ["clause-v4", "clause-v4"]
    assert records == extract(text)


def test_extract_reverse_clause_is_classified_independently_and_keeps_its_shared_link():
    records = extract("Dawn precedes noon; dusk follows noon.")
    assert [r["quote"] for r in records] == ["Dawn precedes noon", "dusk follows noon."]
    first, second = records
    assert (first["subject"], first["relation"], first["object"]) == ("Dawn", "PRECEDES", "noon")
    assert (second["subject"], second["relation"], second["object"]) == ("noon", "PRECEDES", "dusk")
    assert first["analysis"]["reverse"] is False and second["analysis"]["reverse"] is True
    assert [r["decision"] for r in records] == ["accept", "accept"]
    assert second["link"]["kind"] == "shared" and second["link"]["previous_id"] == first["id"]


def test_extract_explicit_negation_rejects_only_its_own_clause():
    records = extract("Fire causes smoke; ash does not cause haze.")
    assert [r["quote"] for r in records] == ["Fire causes smoke", "ash does not cause haze."]
    positive, negative = records
    assert (positive["decision"], positive["polarity"]) == ("accept", "positive")
    assert (positive["subject"], positive["object"]) == ("Fire", "smoke")
    assert (negative["decision"], negative["polarity"], negative["modality"]) == ("reject", "negative", "asserted")
    assert negative["subject"] is None and negative["object"] is None
    assert negative["analysis"]["negative"] is True and negative["analysis"]["left"] == "ash"
    assert [r["rule_id"] for r in records] == ["clause-v4", "clause-v4"]
    assert "link" not in negative

    first_negated = extract("Fire does not cause smoke; and ash causes haze.")
    assert [r["decision"] for r in first_negated] == ["reject", "accept"]
    assert first_negated[0]["subject"] is None and first_negated[1]["subject"] == "ash"
    assert "link" not in first_negated[1]


def test_extract_only_the_final_accepted_clause_is_passed_to_the_next_sentence():
    records = extract("Fire causes smoke; ash causes haze. It causes mist.")
    assert [r["quote"] for r in records] == ["Fire causes smoke", "ash causes haze.", "It causes mist."]
    last = records[2]
    assert last["link"]["kind"] == "pronoun" and last["link"]["previous_id"] == records[1]["id"]
    assert (last["subject"], last["object"], last["decision"]) == ("haze", "mist", "accept")
    assert last["rule_id"] == "clause-v1"

    rejected = extract("Fire causes smoke; ash does not cause haze. It causes mist.")
    assert [r["decision"] for r in rejected] == ["accept", "reject", "defer"]
    assert "link" not in rejected[2] and rejected[2]["subject"] is None


def test_extract_split_links_carry_across_sentences_and_clauses():
    first, second, third = extract("Dew causes mist. Mist causes rain; rain causes floods.")
    assert [r["quote"] for r in (first, second, third)] == [
        "Dew causes mist.", "Mist causes rain", "rain causes floods."]
    assert first["id"] == DEW_ID
    assert second["link"]["kind"] == "shared" and second["link"]["previous_id"] == first["id"]
    assert third["link"]["kind"] == "shared" and third["link"]["previous_id"] == second["id"]
    assert [r["rule_id"] for r in (first, second, third)] == ["clause-v1", "clause-v4", "clause-v4"]


@pytest.mark.parametrize("text", [
    "Fire causes smoke and ash causes haze.",
    "Fire causes smoke, ash causes haze.",
    "Fire causes smoke; ash causes haze; dew causes mist.",
    "Fire causes smoke; it causes haze.",
    "Fire causes smoke; ash causes it.",
    "Fire causes smoke; ash causes haze?",
    "Fire causes smoke; perhaps ash causes haze.",
    "If fire burns, fire causes smoke; ash causes haze.",
    "Fire causes smoke; ash causes haze, it is said.",
    "(Fire causes smoke; ash causes haze.)",
    "Fire causes smoke; [ash causes haze].",
    "Arjuna said, “Fire causes smoke; ash causes haze.”",
    "Arjuna said fire causes smoke; ash causes haze.",
    "Fire causes smoke; from Water is produced the Earth.",
    "The Asiatic Society's edition contains a misprint; fire causes smoke.",
])
def test_extract_unsafe_coordination_never_promotes_a_fragment(text):
    records = extract(text)
    assert not_accepted(records)
    # Whole-sentence handling: no record may cover only part of the sentence.
    assert all(record["quote"] == text for record in records) or records == []
    for record in records:
        assert record["rule_id"] != "clause-v4"
        assert record["subject"] is None and record["object"] is None
        assert_exact(literal(text), record)


def test_extract_unsafe_coordination_keeps_whole_sentence_modality():
    [question] = extract("Fire causes smoke; ash causes haze?")
    assert question["modality"] == "questioned" and question["decision"] == "defer"
    [hedged] = extract("Fire causes smoke; perhaps ash causes haze.")
    assert hedged["modality"] == "uncertain"
    [grouped] = extract("(Fire causes smoke; ash causes haze.)")
    assert grouped["decision"] == "defer" and grouped["quote"] == "(Fire causes smoke; ash causes haze.)"
    [reported] = extract("Arjuna said, “Fire causes smoke; ash causes haze.”")
    assert (reported["modality"], reported["speaker"]) == ("reported", "Arjuna")


def test_extract_never_splits_across_carried_speech():
    text = "Arjuna objected, “Fire causes smoke. Rain causes floods; dew causes mist.” Dew causes mist."
    records = extract(text)
    assert [r["quote"] for r in records] == [
        "Arjuna objected, “Fire causes smoke.", "Rain causes floods; dew causes mist.”", "Dew causes mist."]
    assert [r["decision"] for r in records] == ["defer", "defer", "accept"]
    assert [r["speaker"] for r in records] == ["Arjuna", "Arjuna", None]
    assert [r["modality"] for r in records] == ["reported", "reported", "asserted"]


def test_extract_coordination_keeps_the_prior_misprint_suppression():
    records = extract("The Asiatic Society's edition contains a misprint; fire causes smoke.")
    assert records == []
    broken = extract("Fire causes smoke; ash causes haze. The Asiatic Society's edition contains a misprint. "
                     "It causes mist.")
    assert [r["quote"] for r in broken] == ["Fire causes smoke", "ash causes haze.", "It causes mist."]
    assert "link" not in broken[2] and broken[2]["decision"] == "defer"


def test_extract_coordination_respects_material_issues_and_the_verifier():
    row = make_row("src:1-1", "Fire causes smoke; ash causes haze.", 1, quality_flags=["duplicate_reference"])
    records = fieldwork.extract(row, Literal())
    assert not_accepted(records)
    assert all(record["subject"] is None and record["object"] is None for record in records)
    for record in records:
        assert row["text"][record["start"]:record["end"]] == record["quote"]
        assert record["checks"]["transcription_match"] is True


def test_extract_coordination_extraction_is_deterministic_and_stably_ordered():
    text = "Dew causes mist. Fire causes smoke, and smoke causes ash. Wind precedes rain; rain follows fog."
    first = extract(text)
    assert first == extract(text)
    assert [r["start"] for r in first] == sorted(r["start"] for r in first)
    assert [r["quote"] for r in first] == [
        "Dew causes mist.", "Fire causes smoke", "smoke causes ash.", "Wind precedes rain", "rain follows fog."]
    assert len({r["id"] for r in first}) == 5


def test_extract_passage_returns_the_final_accepted_clause_as_the_tail():
    row = literal("Fire causes smoke; ash causes haze.")
    records, tail = fieldwork.extract_passage(row, Literal())
    assert tail is records[1] and tail["quote"] == "ash causes haze."
    records, tail = fieldwork.extract_passage(literal("Fire causes smoke; ash does not cause haze."), Literal())
    assert tail is None

    previous = fieldwork.extract(literal("Wind causes fire."), Literal())[0]
    records, tail = fieldwork.extract_passage(literal("Fire causes smoke; ash causes haze."), Literal(), previous)
    assert records[0]["link"]["kind"] == "shared" and records[0]["link"]["previous_id"] == previous["id"]
    assert tail is records[1]


# ------------------------------------------------------------------ extraction: editorial notes

@pytest.mark.parametrize(("text", "quote"), [
    ("K.P. Singha follows the commentator.", "Singha follows the commentator."),
    ("Vanchate is preceded by kamena understood.", "Vanchate is preceded by kamena understood."),
    ("The whole of this Section contains many such sentences.",
     "The whole of this Section contains many such sentences."),
    ("vanchate IS preceded by\nkamena   UNDERSTOOD.", "vanchate IS preceded by\nkamena   UNDERSTOOD."),
])
def test_extract_editorial_notes_defer_with_a_translator_commentary_reason(text, quote):
    records = extract(text)
    record = only(records, quote)
    assert record["decision"] == "defer" and record["reason"] == NOTE_REASON
    assert record["subject"] is None and record["object"] is None
    assert record["polarity"] == "unknown" and record["modality"] == "asserted"
    assert record["analysis"]["simple"] is False
    assert record["analysis"]["left"].strip() and record["analysis"]["right"].strip()
    assert (record["rule_id"], record["rule_version"]) == ("clause-v4", 4)
    assert record["start"] == text.index(quote) and record["end"] == record["start"] + len(quote)
    assert_exact(literal(text), record)
    assert not_accepted(records)


def test_extract_editorial_notes_break_pronoun_continuity():
    for note in ("K.P. Singha follows the commentator.", "Vanchate is preceded by kamena understood.",
                 "The whole of this Section contains many such sentences."):
        records = extract(f"Fire causes smoke. {note} It causes haze.")
        after = only(records, "It causes haze.")
        assert "link" not in after and after["decision"] == "defer" and after["subject"] is None
        assert only(records, "Fire causes smoke.")["decision"] == "accept"
        assert [r["decision"] for r in records].count("accept") == 1


def test_extract_editorial_notes_do_not_affect_ordinary_sentences():
    record = only(extract("Death follows birth."), "Death follows birth.")
    assert record["decision"] == "accept" and record["rule_id"] == "clause-v1"
    assert record["reason"] != NOTE_REASON
    record = only(extract("Vanchate is preceded by Kamena."), "Vanchate is preceded by Kamena.")
    assert record["decision"] == "accept" and record["rule_id"] == "clause-v1"


def test_extract_editorial_note_inside_coordination_is_never_split():
    text = "Singha follows the commentator; fire causes smoke."
    records = extract(text)
    assert not_accepted(records)
    assert all(record["quote"] == text for record in records)
    text = "Fire causes smoke; Vanchate is preceded by kamena understood."
    records = extract(text)
    assert not_accepted(records) and all(record["quote"] == text for record in records)


# ------------------------------------------------------------------ extraction: objections

def test_extract_named_objection_is_deferred_as_reported_then_the_next_statement_is_accepted():
    text = "Arjuna objected, “Fire causes smoke.” Rain causes floods."
    objection, statement = extract(text)
    assert objection["quote"] == "Arjuna objected, “Fire causes smoke.”"
    assert (objection["start"], objection["end"]) == (0, 37)
    assert (objection["decision"], objection["modality"], objection["polarity"]) == ("defer", "reported", "unknown")
    assert objection["subject"] is None and objection["object"] is None
    assert objection["speaker"] == "Arjuna" and objection["analysis"]["left"] == "Fire"
    assert (objection["rule_id"], objection["rule_version"]) == ("clause-v4", 4)
    assert_exact(literal(text), objection)
    assert (statement["quote"], statement["start"], statement["end"]) == ("Rain causes floods.", 38, 57)
    assert (statement["decision"], statement["modality"], statement["speaker"]) == ("accept", "asserted", None)
    assert (statement["subject"], statement["relation"], statement["object"]) == ("Rain", "CAUSES", "floods")
    assert "link" not in statement
    assert statement["id"] == OBJECTION_RAIN_ID and statement["rule_id"] == "clause-v1"


@pytest.mark.parametrize("text", [
    "Arjuna objects: “Fire causes smoke.” Rain causes floods.",
    "Arjuna OBJECTED, “Fire causes smoke.” Rain causes floods.",
    "He objected, “Fire causes smoke.” Rain causes floods.",
    "They objected, “Fire causes smoke.” Rain causes floods.",
])
def test_extract_objection_variants_are_never_accepted_and_use_clause_v4(text):
    objection, statement = extract(text)
    assert (objection["decision"], objection["modality"]) == ("defer", "reported")
    assert objection["subject"] is None and objection["object"] is None
    assert (objection["rule_id"], objection["rule_version"]) == ("clause-v4", 4)
    assert statement["decision"] == "accept" and statement["quote"] == "Rain causes floods."
    assert statement["rule_id"] == "clause-v1"
    assert_exact(literal(text), objection)


def test_extract_anonymous_pronoun_objection_has_no_speaker_and_no_link():
    objection, statement = extract("He objected, “Fire causes smoke.” It causes haze.")
    assert objection["speaker"] is None and objection["decision"] == "defer"
    assert statement["decision"] == "defer" and statement["subject"] is None
    assert "link" not in statement


def test_extract_unattributed_objection_reporting_is_not_a_simple_assertion():
    for text in ("He objected that fire causes smoke.", "Arjuna objected that fire causes smoke.",
                 "Arjuna objects that fire causes smoke."):
        records = extract(text)
        assert not_accepted(records)
        assert [record["quote"] for record in records] == [text]
        assert records[0]["modality"] == "reported" and records[0]["subject"] is None


def test_extract_objection_questions_stay_questioned_and_negations_stay_deferred():
    [question] = extract("Arjuna objected, “Fire causes smoke?”")
    assert (question["decision"], question["modality"], question["speaker"]) == ("defer", "questioned", "Arjuna")
    assert question["subject"] is None and question["rule_id"] == "clause-v4"

    negated, statement = extract("Arjuna objected, “Fire does not cause smoke.” Rain causes floods.")
    assert (negated["decision"], negated["modality"], negated["polarity"]) == ("defer", "reported", "unknown")
    assert negated["subject"] is None and negated["object"] is None and negated["speaker"] == "Arjuna"
    assert statement["decision"] == "accept"


def test_extract_objection_carry_and_reset_keep_the_speaker_until_the_quotation_closes():
    records = extract("Arjuna objected, “Fire causes smoke. Rain causes floods.” Dew causes mist.")
    assert [r["quote"] for r in records] == [
        "Arjuna objected, “Fire causes smoke.", "Rain causes floods.”", "Dew causes mist."]
    assert [r["speaker"] for r in records] == ["Arjuna", "Arjuna", None]
    assert [r["decision"] for r in records] == ["defer", "defer", "accept"]
    assert [r["modality"] for r in records] == ["reported", "reported", "asserted"]
    assert records[0]["rule_id"] == "clause-v4"
    assert "link" not in records[2] and records[2]["rule_id"] == "clause-v1"


def test_extract_nested_objection_attribution_stays_unresolved():
    records = extract("Arjuna objected, “Bhima said, “Fire causes smoke.” Rain causes floods.” Dew causes mist.")
    assert [r["quote"] for r in records] == [
        "Arjuna objected, “Bhima said, “Fire causes smoke.”", "Rain causes floods.”", "Dew causes mist."]
    assert [r["speaker"] for r in records] == [None, "Arjuna", None]
    assert [r["decision"] for r in records] == ["defer", "defer", "accept"]
    assert [r["modality"] for r in records] == ["reported", "reported", "asserted"]


def test_extract_objection_breaks_pronoun_continuity_from_a_prior_statement():
    records = extract("Fire causes smoke. Arjuna objected, “Fire causes smoke.” It causes haze.")
    assert [r["decision"] for r in records] == ["accept", "defer", "defer"]
    assert "link" not in records[2] and records[2]["subject"] is None


def test_extract_existing_said_attribution_keeps_its_ids_and_rule_version():
    records = extract("Arjuna said, “Fire causes smoke.” Rain causes floods.")
    assert [r["quote"] for r in records] == list(SAID_IDS)
    assert [r["id"] for r in records] == list(SAID_IDS.values())
    assert [r["rule_id"] for r in records] == ["clause-v1", "clause-v1"]
    assert [r["rule_version"] for r in records] == [1, 1]
    assert extract("Fire causes smoke.")[0]["id"] == FIRE_ID


# ------------------------------------------------------------------ extraction: real excerpt controls

def test_ganguli_v3_consciousness_is_the_explicit_source_of_deferred_space_without_a_pronoun_link(rows, verifier):
    row = rows[GANGULI_V3]
    records = fieldwork.extract(row, verifier)
    understanding = only(records, UNDERSTANDING)
    space = only(records, SPACE)
    assert (understanding["subject"], understanding["relation"], understanding["object"]) == (
        "The Understanding", "CAUSES", "Consciousness")
    assert understanding["decision"] == "accept" and understanding["id"] == UNDERSTANDING_ID
    assert (space["subject"], space["relation"], space["object"]) == ("Consciousness", "DEPENDS_ON", "Space")
    assert space["decision"] == "defer" and space["polarity"] == "unknown"
    assert (space["analysis"]["left"], space["analysis"]["right"]) == ("Consciousness", "Space")
    assert space["analysis"]["kind"] == "emanation" and space["analysis"]["reverse"] is False
    assert "link" not in space and "link" not in understanding
    assert space["id"] == SPACE_ID and (space["rule_id"], space["rule_version"]) == ("clause-v3", 3)
    assert space["start"] == row["text"].index(SPACE)
    assert [r["start"] for r in records] == sorted(r["start"] for r in records)
    assert all("link" not in r for r in records)
    assert not [r for r in records if r["rule_id"] == "clause-v4"]


def test_ganguli_v3_emanation_sentences_are_never_coordinated_or_marked_editorial(rows, verifier):
    row = rows[GANGULI_V3]
    for sentence in speech.contexts(row["text"]):
        if sentence["quote"].casefold().startswith("from"):
            assert coordination.spans(sentence["quote"]) == []
    records = fieldwork.extract(row, verifier)
    emanations = [r for r in records if r["analysis"].get("kind") == "emanation"]
    assert len(emanations) == 5 and all(r["decision"] == "defer" and r["reason"] != NOTE_REASON for r in emanations)


def test_real_rigveda_and_misprint_controls_gain_no_clause_v4_records(rows, verifier):
    for pid in (RIG_NIGHT, RIG_GODS, GANGULI_V2, GANGULI_V4_A, GANGULI_V4_B):
        records = fieldwork.extract(rows[pid], verifier)
        assert not [r for r in records if r["rule_id"] == "clause-v4"], pid
        assert not [r for r in records if r["reason"] == NOTE_REASON], pid
        assert [r["start"] for r in records] == sorted(r["start"] for r in records)
        for record in records:
            assert_exact(rows[pid], record)


# ------------------------------------------------------------------ store cache (temporary SQLite, synthetic rows)

CACHE_PASSAGES = {
    "src:1-1": make_row("src:1-1", "Dew causes mist. Fire causes smoke, and smoke causes ash.", 1),
    "src:2-2": make_row("src:2-2", "Ash causes soot.", 2),
    "src:3-3": make_row("src:3-3", "Arjuna objected, “Fire causes smoke.” Rain causes floods.", 3),
}


def run_session(path, passages, save=False):
    with field_store.session(path, passages, Literal()) as state:
        records, votes = list(state.records), list(state.votes)
        if save:
            state.save(state.votes)
    return records, votes


class Counter:
    def __init__(self, monkeypatch):
        self.calls = []
        original = fieldwork.extract_passage

        def counted(row, verifier, previous=None):
            self.calls.append(row["id"])
            return original(row, verifier, previous)

        monkeypatch.setattr(fieldwork, "extract_passage", counted)


def test_extraction_cache_version_is_three_without_a_schema_change():
    assert field_store._EXTRACTION_VERSION == 3
    assert field_store._SCHEMA_VERSION == 1


def test_cache_cold_and_warm_replay_are_deterministic_and_match_fresh_extraction(tmp_path, monkeypatch):
    path = tmp_path / "atlas.sqlite"
    fresh = fieldwork.extract_all(CACHE_PASSAGES, Literal())
    quotes = [record["quote"] for record in fresh]
    assert "Fire causes smoke" in quotes and "smoke causes ash." in quotes

    counter = Counter(monkeypatch)
    cold, _ = run_session(path, CACHE_PASSAGES, save=True)
    assert sorted(counter.calls) == sorted(CACHE_PASSAGES)
    assert cold == fresh

    counter.calls.clear()
    warm, _ = run_session(path, CACHE_PASSAGES)
    assert counter.calls == []
    assert warm == cold == fresh
    assert [r["id"] for r in warm] == [r["id"] for r in fresh]

    again, _ = run_session(path, CACHE_PASSAGES)
    assert again == warm and counter.calls == []


def test_cache_replays_clause_v4_splits_with_their_shared_links(tmp_path):
    path = tmp_path / "atlas.sqlite"
    run_session(path, CACHE_PASSAGES, save=True)
    warm, _ = run_session(path, CACHE_PASSAGES)
    split = [r for r in warm if r["rule_id"] == "clause-v4"]
    objection = only(warm, "Arjuna objected, “Fire causes smoke.”")
    assert [r["quote"] for r in split if r["passage_id"] == "src:1-1"] == ["Fire causes smoke", "smoke causes ash."]
    first, second = (r for r in split if r["passage_id"] == "src:1-1")
    assert second["link"]["kind"] == "shared" and second["link"]["previous_id"] == first["id"]
    assert "link" not in first
    assert objection["rule_version"] == 4 and objection["decision"] == "defer"
    assert only(warm, "smoke causes ash.")["rule_version"] == 4
    assert only(warm, "Ash causes soot.")["link"]["previous_id"] == second["id"]


def test_cache_version_refresh_re_extracts_but_retains_votes_for_unchanged_evidence(tmp_path, monkeypatch):
    path = tmp_path / "atlas.sqlite"
    passages = {"src:1-1": make_row("src:1-1", "Fire causes smoke.", 1),
                "src:2-2": make_row("src:2-2", "Wind precedes rain.", 2)}
    assert field_store._EXTRACTION_VERSION == 3
    monkeypatch.setattr(field_store, "_EXTRACTION_VERSION", 2)
    with field_store.session(path, passages, Literal()) as state:
        target = only(state.records, "Fire causes smoke.")
        other = only(state.records, "Wind precedes rain.")
        vote = dict(id=target["id"], quote=target["quote"], reviewer="Amy", school="Samkhya", decision="confirm")
        state.save([vote])
    monkeypatch.undo()
    assert field_store._EXTRACTION_VERSION == 3

    counter = Counter(monkeypatch)
    with field_store.session(path, passages, Literal()) as state:
        assert sorted(counter.calls) == sorted(passages)
        assert state.votes == [vote]
        assert only(state.records, "Fire causes smoke.")["id"] == target["id"] == FIRE_ID
        assert only(state.records, "Wind precedes rain.")["id"] == other["id"]
        assert only(state.records, "Fire causes smoke.")["review_status"] == "unreviewed"
        state.save(state.votes)

    counter.calls.clear()
    with field_store.session(path, passages, Literal()) as state:
        assert counter.calls == [] and state.votes == [vote]


def test_cache_drops_a_vote_when_the_antecedent_evidence_changes(tmp_path):
    path = tmp_path / "atlas.sqlite"
    first = make_row("src:1-1", "Fire causes smoke.", 1)
    second = make_row("src:2-2", "Smoke causes soot.", 2)
    passages = {first["id"]: first, second["id"]: second}
    with field_store.session(path, passages, Literal()) as state:
        target = only(state.records, "Smoke causes soot.")
        assert target["link"]["kind"] == "shared"
        vote = dict(id=target["id"], quote=target["quote"], reviewer="Amy", school="Samkhya", decision="confirm")
        state.save([vote])

    with field_store.session(path, passages, Literal()) as state:
        assert state.votes == [vote]

    changed = dict(passages, **{"src:1-1": make_row("src:1-1", "Wind causes smoke.", 1)})
    with field_store.session(path, changed, Literal()) as state:
        again = only(state.records, "Smoke causes soot.")
        assert again["id"] == target["id"] and again["link"]["previous_id"] != target["link"]["previous_id"]
        assert state.votes == []

    # An edit to an unrelated later passage leaves the vote alone.
    unrelated = dict(passages, **{"src:3-3": make_row("src:3-3", "Dew causes mist.", 3)})
    with field_store.session(path, unrelated, Literal()) as state:
        assert state.votes == [vote]


def test_cache_does_not_auto_confirm_and_keeps_votes_off_split_records(tmp_path):
    path = tmp_path / "atlas.sqlite"
    run_session(path, CACHE_PASSAGES, save=True)
    records, votes = run_session(path, CACHE_PASSAGES)
    assert votes == []
    assert all(record["reviews"] == [] and record["review_status"] == "unreviewed" for record in records)


# ------------------------------------------------------------------ reasoning pipeline (synthetic chain)

CHAIN = {
    "src:1-1": make_row("src:1-1", "Dawn precedes noon.", 1),
    "src:2-2": make_row("src:2-2", "Noon precedes dusk.", 2),
}


def chain_votes(records, decisions):
    return [dict(id=only(records, quote)["id"], quote=quote, reviewer=reviewer, school="Samkhya", decision=decision)
            for quote, reviewer, decision in decisions]


def chain_proofs(records, votes):
    reviewed = adjudication.apply(records, votes)
    edges = reach.measure(CHAIN, reviewed, scanned=len(CHAIN))["edges"]
    return reviewed, edges, traces.trace(edges, reviewed)


def test_reasoning_chain_has_no_proof_before_any_vote_and_never_auto_confirms():
    records = fieldwork.extract_all(CHAIN, Literal())
    assert [(r["subject"], r["relation"], r["object"], r["decision"]) for r in records] == [
        ("Dawn", "PRECEDES", "noon", "accept"), ("Noon", "PRECEDES", "dusk", "accept")]
    assert all(r["review_status"] == "unreviewed" and r["reviews"] == [] for r in records)
    reviewed, edges, proofs = chain_proofs(records, [])
    assert edges == [] and proofs == []
    assert all(r["review_status"] == "unreviewed" and r["effective"] is None for r in reviewed)


def test_reasoning_chain_gains_a_multi_step_proof_after_fixture_confirmations():
    records = fieldwork.extract_all(CHAIN, Literal())
    votes = chain_votes(records, [("Dawn precedes noon.", "Amy", "confirm")])
    _, edges, proofs = chain_proofs(records, votes)
    assert len(edges) == 1 and [len(proof["steps"]) for proof in proofs] == [1]

    votes = chain_votes(records, [("Dawn precedes noon.", "Amy", "confirm"), ("Noon precedes dusk.", "Amy", "confirm")])
    reviewed, edges, proofs = chain_proofs(records, votes)
    assert [r["review_status"] for r in reviewed] == ["confirmed", "confirmed"]
    assert {edge["school"] for edge in edges} == {"Samkhya"} and {edge["source_id"] for edge in edges} == {"src"}
    [chain] = [proof for proof in proofs if len(proof["steps"]) == 2]
    first, second = records
    assert chain["steps"] == [first["id"], second["id"]]
    assert chain["passages"] == ["src:1-1", "src:2-2"]
    assert (chain["relation"], chain["school"], chain["source_id"]) == ("PRECEDES", "Samkhya", "src")
    assert chain["subject"] != chain["object"]
    assert [item["quote"] for item in chain["evidence"]] == ["Dawn precedes noon.", "Noon precedes dusk."]
    assert [item["original_id"] for item in chain["evidence"]] == [first["id"], second["id"]]
    assert len({item["original_id"] for item in chain["evidence"]}) == 2
    assert [item["reference"] for item in chain["evidence"]] == ["1.1", "1.1"]
    assert all(item["reviews"][0]["reviewer"] == "Amy" for item in chain["evidence"])


def test_reasoning_chain_proof_is_withdrawn_when_a_premise_is_disputed():
    records = fieldwork.extract_all(CHAIN, Literal())
    confirmed = [("Dawn precedes noon.", "Amy", "confirm"), ("Noon precedes dusk.", "Amy", "confirm")]
    assert [len(p["steps"]) for p in chain_proofs(records, chain_votes(records, confirmed))[2]].count(2) == 1

    disputed = chain_votes(records, confirmed + [("Noon precedes dusk.", "Ben", "reject")])
    reviewed, edges, proofs = chain_proofs(records, disputed)
    assert [r["review_status"] for r in reviewed] == ["confirmed", "disputed"]
    assert reviewed[1]["effective"] is None
    assert [len(proof["steps"]) for proof in proofs] == [1]
    assert proofs[0]["steps"] == [records[0]["id"]]
    assert [edge["original_id"] for edge in edges] == [records[0]["id"]]


def test_reasoning_chain_survives_a_store_round_trip_without_fabricating_votes(tmp_path):
    path = tmp_path / "atlas.sqlite"
    with field_store.session(path, CHAIN, Literal()) as state:
        raw = list(state.records)
        votes = chain_votes(raw, [("Dawn precedes noon.", "Amy", "confirm"), ("Noon precedes dusk.", "Amy", "confirm")])
        assert state.votes == []
        state.save(votes)
    with field_store.session(path, CHAIN, Literal()) as state:
        assert state.votes == votes and state.records == raw
        _, _, proofs = chain_proofs(state.records, state.votes)
    assert [len(proof["steps"]) for proof in proofs].count(2) == 1
