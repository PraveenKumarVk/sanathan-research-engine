"""T2: clause.parse morphology, inverse constructions and new relations (literal sentences)."""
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


@pytest.mark.parametrize("sentence,predicate,negative", [
    ("Fire caused smoke.", "caused", False),
    ("Fire produced smoke.", "produced", False),
    ("Fire did not cause smoke.", "did not cause", True),
    ("Fire did not produce smoke.", "did not produce", True),
    ("Fire has caused smoke.", "has caused", False),
    ("Fire has produced smoke.", "has produced", False),
    ("Fire did   not\tcause smoke.", "did   not\tcause", True),
    ("Fire HAS  CAUSED smoke.", "HAS  CAUSED", False),
])
def test_new_causal_forward_forms(sentence, predicate, negative):
    check(sentence, "Fire", predicate, "smoke", "CAUSES", negative=negative)


@pytest.mark.parametrize("sentence,predicate,negative", [
    ("Smoke is caused by fire.", "is caused by", False),
    ("Smoke are caused by fire.", "are caused by", False),
    ("Smoke was caused by fire.", "was caused by", False),
    ("Smoke were caused by fire.", "were caused by", False),
    ("Smoke is not caused by fire.", "is not caused by", True),
    ("Smoke was not produced by fire.", "was not produced by", True),
    ("Smoke were produced by fire.", "were produced by", False),
    ("Smoke is  not   produced by fire.", "is  not   produced by", True),
    ("Smoke is produced by fire.", "is produced by", False),
])
def test_causal_reverse_passives(sentence, predicate, negative):
    check(sentence, "Smoke", predicate, "fire", "CAUSES", reverse=True, negative=negative)


@pytest.mark.parametrize("sentence,predicate,reverse,negative", [
    ("Dawn precedes noon.", "precedes", False, False),
    ("Dawn preceded noon.", "preceded", False, False),
    ("Dawn is earlier than noon.", "is earlier than", False, False),
    ("Dawn is not earlier than noon.", "is not earlier than", False, True),
    ("Dawn follows noon.", "follows", True, False),
    ("Dawn followed noon.", "followed", True, False),
    ("Dawn is preceded by noon.", "is preceded by", True, False),
    ("Dawn is not preceded by noon.", "is not preceded by", True, True),
    ("Dawn is later than noon.", "is later than", True, False),
    ("Dawn is  not  later   than noon.", "is  not  later   than", True, True),
])
def test_precedes_forms(sentence, predicate, reverse, negative):
    check(sentence, "Dawn", predicate, "noon", "PRECEDES", reverse=reverse, negative=negative)


@pytest.mark.parametrize("sentence,predicate,reverse,negative", [
    ("Jar contains water.", "contains", True, False),
    ("Jar contained water.", "contained", True, False),
    ("Jar is part of water.", "is part of", False, False),
    ("Jar is not a part of water.", "is not a part of", False, True),
])
def test_part_of_forms(sentence, predicate, reverse, negative):
    check(sentence, "Jar", predicate, "water", "PART_OF", reverse=reverse, negative=negative)


@pytest.mark.parametrize("sentence,predicate,relation,negative", [
    ("Fruit depends on seed.", "depends on", "DEPENDS_ON", False),
    ("Fruit depended on seed.", "depended on", "DEPENDS_ON", False),
    ("Fruit depends   on seed.", "depends   on", "DEPENDS_ON", False),
    ("Fruit is distinct from seed.", "is distinct from", "IS_DISTINCT_FROM", False),
    ("Fruit is not distinct from seed.", "is not distinct from", "IS_DISTINCT_FROM", True),
])
def test_new_relations_are_forward(sentence, predicate, relation, negative):
    check(sentence, "Fruit", predicate, "seed", relation, negative=negative)


def test_legacy_forms_are_unchanged():
    check("Fire causes smoke.", "Fire", "causes", "smoke", "CAUSES")
    check("Fire produces smoke.", "Fire", "produces", "smoke", "CAUSES")
    check("Rain does not cause drought.", "Rain", "does not cause", "drought", "CAUSES", negative=True)
    check("Fire is the cause of smoke.", "Fire", "is the cause of", "smoke", "CAUSES")
    check("Fire is not the cause of smoke.", "Fire", "is not the cause of", "smoke", "CAUSES", negative=True)


def test_direct_precedes_does_not_disturb_legacy_cause_of_overlap():
    check("Dawn precedes the dusk.", "Dawn", "precedes", "the dusk", "PRECEDES")
    check("Dusk is the cause of night.", "Dusk", "is the cause of", "night", "CAUSES")
    result = clause.parse("Dawn precedes noon and noon is the cause of heat.")
    assert result["relation"] == "PRECEDES" and result["predicate"] == "precedes"
    assert result["left"] == "Dawn" and result["simple"] is False


@pytest.mark.parametrize("sentence", [
    "Fire cause smoke.", "Fire produce smoke.", "Fire causesx smoke.", "Fire miscaused smoke.",
    "Fire precedesx noon.", "Fire proceeds noon.", "Fire dependson seed.", "Fire is distinctfrom seed.",
    "Fire is not distinct seed.", "Fire is earlier noon.", "Fire contain smoke.", "Fire follow noon.",
    "Fire is later noon.", "", "   ", "Fire is hot.",
])
def test_bare_or_partial_cues_stay_unmatched(sentence):
    assert clause.parse(sentence) is None


@pytest.mark.parametrize("sentence", [
    "Smoke is caused fire.", "Smoke was produced fire.", "Smoke is caused.", "Smoke were produced.",
    "Smoke is not caused fire.", "Fire has not caused smoke.", "Fire is not produced smoke.",
])
def test_passive_without_agent_or_negator_in_argument_is_never_simple(sentence):
    result = clause.parse(sentence)
    assert result is None or result["simple"] is False
    if result is not None:
        assert not (result["relation"] == "CAUSES" and result["reverse"] is False and result["simple"])


def test_negator_is_never_part_of_an_accepted_argument():
    for sentence in ("Fire did not caused smoke.", "Fire has not produced smoke.", "Fire is not caused smoke."):
        result = clause.parse(sentence)
        assert result is None or not result["simple"] or "not" not in (result["left"] + " " + result["right"]).split()


@pytest.mark.parametrize("sentence", [
    "Fire caused smoke and smoke caused haze.", "Fire precedes smoke and smoke precedes haze.",
    "Fire depends on air and water depends on earth.", "Fire has caused smoke and dust did not cause haze.",
    "Smoke is caused by fire and haze is caused by smoke.",
])
def test_multiple_cues_are_not_simple_and_earliest_cue_wins(sentence):
    result = clause.parse(sentence)
    assert result is not None and result["simple"] is False
    assert result["left"] == sentence.split()[0]


def test_earliest_cue_determines_relation():
    result = clause.parse("Fire precedes smoke and smoke depends on haze.")
    assert (result["relation"], result["predicate"]) == ("PRECEDES", "precedes")
    result = clause.parse("Fire depends on smoke and smoke precedes haze.")
    assert (result["relation"], result["predicate"]) == ("DEPENDS_ON", "depends on")


@pytest.mark.parametrize("sentence", [
    "Fire may have caused smoke.", "If fire caused smoke.", "Did fire cause smoke?", "Fire has caused smoke?",
    "Fire caused fire.", "Fire depends on Fire.", "Fire is distinct from fire.", "Fire caused.",
    "Fire precedes the.", "Some say fire caused smoke.", "Fire has produced two or more smokes.",
])
def test_guards_apply_to_new_cues(sentence):
    result = clause.parse(sentence)
    assert result is None or result["simple"] is False


def test_trimming_quotes_and_case():
    check("  Fire caused smoke.  ", "Fire", "caused", "smoke", "CAUSES")
    check("“Dawn precedes noon!”", "Dawn", "precedes", "noon", "PRECEDES")
    check("Dawn PRECEDES noon", "Dawn", "PRECEDES", "noon", "PRECEDES")
    check("Fruit Depends On seed...", "Fruit", "Depends On", "seed", "DEPENDS_ON")


@pytest.mark.parametrize("value", [None, 5, b"Fire caused smoke.", ["Fire caused smoke."], {}])
def test_non_strings_are_rejected(value):
    with pytest.raises(ValueError):
        clause.parse(value)


def test_longer_alternative_wins_over_embedded_shorter():
    result = clause.parse("Smoke is caused by fire.")
    assert result["predicate"] == "is caused by" and result["left"] == "Smoke"
    result = clause.parse("Dawn is not preceded by noon.")
    assert result["predicate"] == "is not preceded by" and result["left"] == "Dawn"


def test_parse_is_deterministic_and_returns_fresh_dicts():
    first = clause.parse("Fire has caused smoke.")
    first["left"] = "changed"
    assert clause.parse("Fire has caused smoke.")["left"] == "Fire"
