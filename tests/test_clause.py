"""Unit tests for research_engine.clause.parse using literal sentences."""
import pytest

from research_engine import clause

KEYS = {"left", "predicate", "right", "relation", "reverse", "negative", "simple"}


def check(sentence, left, predicate, right, relation, reverse=False, negative=False, simple=True):
    result = clause.parse(sentence)
    assert result == dict(left=left, predicate=predicate, right=right, relation=relation,
                          reverse=reverse, negative=negative, simple=simple)
    assert set(result) == KEYS
    for key in ("reverse", "negative", "simple"):
        assert type(result[key]) is bool


@pytest.mark.parametrize("value", [None, 5, b"Fire causes smoke.", ["Fire causes smoke."], {"a": 1}, 1.5])
def test_non_strings_are_rejected(value):
    with pytest.raises(ValueError):
        clause.parse(value)


@pytest.mark.parametrize("sentence", ["", "   ", "\n\t ", "Fire is hot.", "Fire cause smoke.",
                                      "Fire miscauses smoke.", "Fire causesx smoke.", "Does fire cause smoke?",
                                      "Smoke is produced fire.", "Dusk is later noon."])
def test_blank_or_cueless_text_gives_none(sentence):
    assert clause.parse(sentence) is None


def test_active_causes():
    check("Fire causes smoke.", "Fire", "causes", "smoke", "CAUSES")


def test_produces_maps_to_causes():
    check("Fire produces smoke.", "Fire", "produces", "smoke", "CAUSES")


def test_negative_active_forms():
    check("Rain does not cause drought.", "Rain", "does not cause", "drought", "CAUSES", negative=True)
    check("Rain does not produce drought.", "Rain", "does not produce", "drought", "CAUSES", negative=True)


def test_cause_of_forms_are_grammatical_not_reversed():
    check("Homa is the cause of clouds.", "Homa", "is the cause of", "clouds", "CAUSES")
    check("Rain is not the cause of floods.", "Rain", "is not the cause of", "floods", "CAUSES", negative=True)


def test_passive_produced_by_is_reversed_but_keeps_grammatical_sides():
    check("Smoke is produced by fire.", "Smoke", "is produced by", "fire", "CAUSES", reverse=True)
    check("Smoke is not produced by fire.", "Smoke", "is not produced by", "fire", "CAUSES",
          reverse=True, negative=True)


def test_later_than_is_reversed_precedes():
    check("Dusk is later than noon.", "Dusk", "is later than", "noon", "PRECEDES", reverse=True)
    check("Dusk is not later than noon.", "Dusk", "is not later than", "noon", "PRECEDES",
          reverse=True, negative=True)


def test_part_of_forms_with_optional_article():
    check("Atman is part of Brahman.", "Atman", "is part of", "Brahman", "PART_OF")
    check("The wheel is a part of the cart.", "The wheel", "is a part of", "the cart", "PART_OF")
    check("The wheel is not a part of the cart.", "The wheel", "is not a part of", "the cart", "PART_OF",
          negative=True)
    check("The wheel is not part of the cart.", "The wheel", "is not part of", "the cart", "PART_OF",
          negative=True)


def test_predicate_is_verbatim_with_flexible_whitespace_and_case():
    check("Rain  does\nnot   cause drought.", "Rain", "does\nnot   cause", "drought", "CAUSES", negative=True)
    check("FIRE IS NOT THE CAUSE OF SMOKE.", "FIRE", "IS NOT THE CAUSE OF", "SMOKE", "CAUSES", negative=True)
    check("Fire CAUSES smoke.", "Fire", "CAUSES", "smoke", "CAUSES")
    check("Dusk Is  Later\tThan noon.", "Dusk", "Is  Later\tThan", "noon", "PRECEDES", reverse=True)


def test_sentence_trimming_quotes_and_final_punctuation():
    check("  Fire   causes   smoke.  ", "Fire", "causes", "smoke", "CAUSES")
    check('"Fire causes smoke."', "Fire", "causes", "smoke", "CAUSES")
    check("“Fire causes smoke.”", "Fire", "causes", "smoke", "CAUSES")
    check("Fire causes smoke!", "Fire", "causes", "smoke", "CAUSES")
    check("Fire causes smoke", "Fire", "causes", "smoke", "CAUSES")


def test_question_mark_is_trimmed_but_blocks_simple():
    result = clause.parse("Fire causes smoke?")
    assert (result["left"], result["right"], result["relation"]) == ("Fire", "smoke", "CAUSES")
    assert result["simple"] is False


def test_whole_words_only():
    assert clause.parse("Fire miscauses smoke.") is None
    assert clause.parse("Fire reproduces smoke.") is None
    assert clause.parse("The wheel is partial of the cart.") is None


def test_first_match_wins_and_multiple_matches_are_not_simple():
    result = clause.parse("Fire causes smoke and smoke causes ash.")
    assert (result["left"], result["predicate"], result["relation"]) == ("Fire", "causes", "CAUSES")
    assert result["simple"] is False
    result = clause.parse("Fire produces smoke. Smoke is later than ash.")
    assert (result["predicate"], result["relation"], result["reverse"]) == ("produces", "CAUSES", False)
    assert result["simple"] is False


def test_textual_order_beats_rule_order():
    result = clause.parse("Ash is later than smoke, but fire causes smoke.")
    assert (result["relation"], result["predicate"], result["left"]) == ("PRECEDES", "is later than", "Ash")
    assert result["reverse"] is True and result["simple"] is False


@pytest.mark.parametrize("sentence,left,right", [
    ("Fire possibly causes smoke.", "Fire possibly", "smoke"),       # hedge
    ("Smoke if burnt causes ash.", "Smoke if burnt", "ash"),          # conditional
    ("Fire according to Manu causes smoke.", "Fire according to Manu", "smoke"),  # reported
    ("Fire causes smoke maybe.", "Fire", "smoke maybe"),
])
def test_hedged_conditional_and_reported_sentences_are_not_simple(sentence, left, right):
    result = clause.parse(sentence)
    assert (result["left"], result["right"], result["relation"]) == (left, right, "CAUSES")
    assert result["simple"] is False


@pytest.mark.parametrize("sentence,left,right", [
    ("Fire and wind causes smoke.", "Fire and wind", "smoke"),
    ("Fire causes smoke, then ash.", "Fire", "smoke, then ash"),
    ("Fire causes the smoke of.", "Fire", "the smoke of"),
    ("Fire causes one two three four five six seven.", "Fire", "one two three four five six seven"),
    ("Fire causes smoke (some say).", "Fire", "smoke (some say)"),
    ("He causes smoke.", "He", "smoke"),
])
def test_unclear_arguments_are_not_simple_but_keep_grammatical_sides(sentence, left, right):
    result = clause.parse(sentence)
    assert (result["left"], result["right"]) == (left, right)
    assert result["simple"] is False


def test_identical_casefolded_arguments_are_not_simple():
    assert clause.parse("Fire causes FIRE.")["simple"] is False
    assert clause.parse("Smoke  Cloud causes smoke cloud.")["simple"] is False
    assert clause.parse("Fire causes fire smoke.")["simple"] is True


def test_reversed_unclear_keeps_grammatical_sides():
    result = clause.parse("Dusk and dawn is later than noon.")
    assert (result["left"], result["right"], result["reverse"], result["simple"]) == (
        "Dusk and dawn", "noon", True, False)


def test_sanskrit_words_and_hyphens_are_clear_arguments():
    check("Śiva is later than Kṛṣṇa.", "Śiva", "is later than", "Kṛṣṇa",
          "PRECEDES", reverse=True)
    check("Sun-light causes warm-air.", "Sun-light", "causes", "warm-air", "CAUSES")


def test_parse_is_deterministic_and_returns_fresh_dicts():
    first = clause.parse("Fire causes smoke.")
    first["left"] = "changed"
    assert clause.parse("Fire causes smoke.")["left"] == "Fire"
