"""Tests for research_engine.origin_query.plan. Pure functions only. No index, no network.

The module under test may not exist yet, so it is imported inside each test.
"""
import json
import re

import pytest

Q0 = "How do the texts describe the relationship between consciousness and matter?"
Q1 = "What does the Mahabharata say arises from consciousness?"
CUES = ["proceeds", "arises", "produces"]
BROAD = dict(target=None, probe=dict(anchors=["consciousness", "matter"], cues=CUES))


def plan(question):
    from research_engine import origin_query
    return origin_query.plan(question)


def targeted(target):
    return dict(target=target, probe=dict(anchors=[target], cues=CUES))


def test_q1_gives_consciousness_target_and_sole_anchor():
    assert plan(Q1) == targeted("consciousness")


def test_q0_gives_broad_comparison_without_target():
    assert plan(Q0) == BROAD


def test_result_has_exactly_the_documented_keys():
    result = plan(Q1)
    assert set(result) == {"target", "probe"}
    assert set(result["probe"]) == {"anchors", "cues"}
    assert isinstance(result["probe"]["anchors"], list)
    assert isinstance(result["probe"]["cues"], list)


@pytest.mark.parametrize("question,target", [
    ("What does the Mahabharata say proceeds from space?", "space"),
    ("What does the Mahabharata say arises from space?", "space"),
    ("What does the Bhagavad Gita say proceeds from the Unmanifest?", "the unmanifest"),
    ("What does Valmiki's Ramayana say arises from desire?", "desire"),
    ("What arises from consciousness?", "consciousness"),
    ("What proceeds from the great cosmic egg?", "the great cosmic egg"),
    ("What does the Rigveda say arises from primordial matter?", "primordial matter"),
])
def test_arises_and_proceeds_forms_use_the_term_as_target_and_sole_anchor(question, target):
    assert plan(question) == targeted(target)


@pytest.mark.parametrize("question", [
    "WHAT DOES THE MAHABHARATA SAY ARISES FROM CONSCIOUSNESS?",
    "what does the mahabharata say arises from consciousness",
    "  What does the Mahabharata say arises from consciousness???  ",
    "What does the Mahabharata say, arises from consciousness?",
    "What does the Mahābhārata say arises from consciousness?",
    "What does the Mahabharata say arises from Consciousness!",
    "What does the\tMahabharata\nsay arises   from consciousness?",
])
def test_case_punctuation_accents_and_whitespace_do_not_change_the_plan(question):
    assert plan(question) == targeted("consciousness")


@pytest.mark.parametrize("question", [
    "How are awareness and matter related?",
    "Is consciousness different from material things?",
    "HOW DO CONSCIOUSNESS AND MATTER RELATE???",
    "What is the link between conscious beings and matter?",
    "Does matter depend on awareness?",
])
def test_alternate_terms_for_both_concepts_give_a_broad_plan(question):
    assert plan(question) == BROAD


def test_term_of_four_words_is_accepted_and_five_words_fall_back_to_the_concept_test():
    assert plan("What arises from the very great egg?") == targeted("the very great egg")
    # Five words cannot be a target. Only the concept test can still apply.
    assert plan("What arises from the very great golden egg?") is None
    assert plan("What arises from consciousness and also material things?") == BROAD


@pytest.mark.parametrize("question", [
    "What does the Mahabharata say about consciousness?",
    "What does the Mahabharata say about matter?",
    "How do the texts describe consciousness?",
    "What does the Mahabharata say arises from?",
    "What does the Mahabharata say arise from consciousness?",
    "What does the Mahabharata say comes from consciousness?",
    "What does the Mahabharata say produces consciousness?",
    "Where does consciousness arise?",
    "Consciousness arises from what?",
    "What is the capital of France?",
    "Does the Rigveda express uncertainty about creation?",
])
def test_other_questions_give_none(question):
    assert plan(question) is None


@pytest.mark.parametrize("value", [None, 5, 1.5, True, b"What arises from consciousness?", ["What arises from fire?"],
                                   ("What arises from fire?",), {}, {"question": Q1}, object()])
def test_nonstrings_give_none(value):
    assert plan(value) is None


@pytest.mark.parametrize("value", ["", " ", "   ", "\n", "\t \n", "?", "...", "—", "!?"])
def test_blank_or_wordless_strings_give_none(value):
    assert plan(value) is None


def test_fullmatch_means_extra_words_before_or_after_the_form_are_rejected():
    assert plan("Please tell me what arises from consciousness") is None
    assert plan("What does the Mahabharata say arises from consciousness in dreams or sleep") is None
    assert plan("And what arises from consciousness?") is None


@pytest.mark.parametrize("question", [
    'What arises from consciousness" OR "matter',
    "What arises from consciousness OR matter",
    "What arises from fire*",
    "What arises from NEAR(fire, light)",
    "What arises from fire; DROP TABLE passages",
    "What arises from fire -light",
    "What arises from col:fire",
])
def test_probe_words_are_plain_words_that_run_search_accepts(question):
    result = plan(question)
    if result is None:
        return
    for group in (result["probe"]["anchors"], result["probe"]["cues"]):
        assert group
        for word in group:
            assert isinstance(word, str) and re.fullmatch(r"[\w ]+", word)
            assert word == word.lower() and word == word.strip()
    assert result["target"] == " ".join(result["target"].split())
    assert result["probe"]["anchors"] == [result["target"]]


def test_plan_never_contains_a_passage_id_or_a_work_name_from_the_question():
    for question in (Q0, Q1, "What does the Bhagavad Gita say proceeds from space?"):
        text = json.dumps(plan(question))
        assert "_" not in text and not re.search(r"\d+-\d+", text)
        assert "mahabharata" not in text.lower() and "gita" not in text.lower()


def test_each_call_returns_fresh_equal_objects():
    first, second = plan(Q1), plan(Q1)
    assert first == second and first is not second
    first["probe"]["anchors"].append("mutated")
    first["probe"]["cues"].clear()
    assert plan(Q1) == targeted("consciousness")
    broad = plan(Q0)
    broad["probe"]["anchors"].reverse()
    assert plan(Q0) == BROAD


def test_plan_does_not_modify_a_string_argument_or_depend_on_state():
    question = Q1
    plan(question)
    assert question == "What does the Mahabharata say arises from consciousness?"
    assert plan(Q0) == BROAD and plan(Q1) == targeted("consciousness") and plan(Q0) == BROAD


def test_exact_safe_probe_is_accepted_by_run_search_validation(tmp_path):
    """Build a one-passage index and let retrieval validate and run the planned probe."""
    import hashlib
    import sqlite3

    from research_engine.retrieval import run_search

    database = tmp_path / "probe.db"
    text = "From Fire arises Light."
    connection = sqlite3.connect(database)
    metadata = json.dumps(dict(passages=1))
    connection.execute("CREATE TABLE index_metadata (metadata TEXT NOT NULL)")
    connection.execute("INSERT INTO index_metadata VALUES (?)", (metadata,))
    connection.execute("""CREATE TABLE passages (id TEXT PRIMARY KEY, source_id TEXT NOT NULL, work TEXT NOT NULL,
        reference TEXT NOT NULL, line_start INTEGER NOT NULL, line_end INTEGER NOT NULL,
        partition TEXT NOT NULL, record TEXT NOT NULL)""")
    connection.execute("CREATE VIRTUAL TABLE passage_search USING fts5(id UNINDEXED, work, reference, text, "
                       "tokenize='porter unicode61')")
    row = dict(id="mini:1-1", source_id="mini", work="Mini", reference="1", line_start=1, line_end=1, text=text,
               reference_granularity="section", content_type="translation", quality="digital_transcription",
               text_sha256=hashlib.sha256(text.encode()).hexdigest())
    connection.execute("INSERT INTO passages VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (row["id"], "mini", "Mini", "1", 1, 1, "chunks_text.jsonl", json.dumps(row)))
    connection.execute("INSERT INTO passage_search VALUES (?, ?, ?, ?)", (row["id"], "Mini", "1", text))
    connection.commit()
    connection.close()

    probe = plan("What does the Mini say arises from fire?")["probe"]
    result = run_search(database, "What does the Mini say arises from fire?", limit=5, probe=probe)
    assert [hit["passage"]["id"] for hit in result["results"]] == ["mini:1-1"]
    assert result["request"]["probe"] == probe
    assert result["steps"][0]["expression"] == '("fire") AND ("proceeds" OR "arises" OR "produces")'
