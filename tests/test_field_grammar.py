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
