"""Milestone 1: question intent. Imports happen inside tests so the module may be a stub."""
import copy

import pytest

CUES = ["proceeds", "arises", "produces"]
BROAD_ANCHORS = ["unmanifest", "consciousness", "primordial matter"]
BROAD_CUES = ["proceeds", "flows", "produced"]
VERBS = ["comes", "springs", "flows", "emerges", "is born", "is produced"]


def plan(question):
    from research_engine import origin_intent
    return origin_intent.plan(question)


def directed(target):
    return dict(target=target, probe=dict(anchors=[target], cues=CUES))


def broad_sequence():
    return dict(target=None, probe=dict(anchors=BROAD_ANCHORS, cues=BROAD_CUES))


# --- legacy plans stay as they were -----------------------------------------------------------------------------

@pytest.mark.parametrize("question", [
    "What does the Mahabharata say arises from consciousness?",
    "What does the Mahabharata say proceeds from the Unmanifest?",
    "What arises from ember?",
    "what proceeds from river stone",
    "How do the texts describe the relationship between consciousness and matter?",
    "What arises from fire and water?",
])
def test_legacy_plans_are_returned_unchanged(question):
    from research_engine import origin_query
    assert plan(question) == origin_query.plan(question)
    assert plan(question) is not None


def test_the_legacy_directed_plan_has_the_documented_shape():
    assert plan("What does the Mahabharata say arises from consciousness?") == directed("consciousness")
    assert plan("What arises from ember?") == directed("ember")


def test_the_legacy_broad_comparison_stays_undirected():
    result = plan("How do the texts describe the relationship between consciousness and matter?")
    assert result["target"] is None
    assert result["probe"]["anchors"] == ["consciousness", "matter"]


# --- equivalent wording -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize("target", ["ember", "river mist", "cold grey river stone"])
def test_each_origin_verb_maps_to_the_arises_plan(verb, target):
    assert plan(f"What {verb} from {target}?") == directed(target)


@pytest.mark.parametrize("verb", VERBS)
def test_equivalent_questions_equal_the_legacy_question(verb):
    from research_engine import origin_query
    assert plan(f"what {verb} from quill dust") == origin_query.plan("what arises from quill dust")


@pytest.mark.parametrize("question,target", [
    ("What results from lantern oil?", "lantern oil"),
    ("what results from ember", "ember"),
    ("Which things arise from tidal salt?", "tidal salt"),
    ("which things arise from ember", "ember"),
])
def test_results_and_which_things_questions(question, target):
    assert plan(question) == directed(target)


@pytest.mark.parametrize("question", [
    "What does the Gita say springs from ember?",
    "what does the Ramayana say flows from ember",
    "What does the Rigveda say is born from ember?",
    "What does the Upanishads say emerges from ember?",
    "What does the Yoga Vasistha say is produced from ember?",
    "What does the Rig Veda say comes from ember?",
])
def test_the_what_does_work_say_form(question):
    assert plan(question) == directed("ember")


@pytest.mark.parametrize("question", [
    "According to the Mahabharata, what comes from ember?",
    "In the Mahabharata, what springs from ember?",
    "As per the Gita, what flows from ember?",
    "According to the Ramayana what emerges from ember?",
    "In Rigveda what is born from ember?",
    "According to the Rig Veda, which things arise from ember?",
    "According to the Yoga Vasistha, what arises from ember?",
])
def test_a_leading_work_attribution_is_removed(question):
    assert plan(question) == directed("ember")


@pytest.mark.parametrize("question", [
    "What comes from ember according to the Mahabharata?",
    "What springs from ember in the Mahabharata?",
    "What flows from ember as per the Gita?",
    "what is produced from ember in Ramayana",
    "What emerges from ember according to the Upanishads?",
    "What is born from ember as per the Yoga Sutras?",
    "Which things arise from ember in the Rig Veda?",
    "What arises from ember according to the Samkhya Karika?",
])
def test_a_trailing_work_attribution_is_removed(question):
    assert plan(question) == directed("ember")


def test_the_longest_alias_wins_over_a_shorter_prefix():
    assert plan("What flows from ember as per the Yoga Sutras?") == directed("ember")
    assert plan("What flows from ember in the Brahma Sutras?") == directed("ember")


def test_accents_case_and_spacing_are_normalised():
    assert plan("In the Mahābhārata, what springs from Prākṛti?") == directed("prakrti")
    assert plan("WHAT COMES FROM EMBER?") == directed("ember")
    assert plan("  What   flows   from   ember ??  ") == directed("ember")
    assert plan("What\nemerges from\tember") == directed("ember")


@pytest.mark.parametrize("target,count", [("ember", 1), ("one two", 2), ("one two three", 3), ("one two three four", 4)])
def test_one_to_four_target_words_are_accepted(target, count):
    assert plan(f"What springs from {target}?") == directed(target)
    assert len(target.split()) == count


@pytest.mark.parametrize("question", [
    "What springs from one two three four five?",
    "What flows from cold grey river stone mist",
    "which things arise from a b c d e f",
])
def test_five_or_more_target_words_are_rejected(question):
    assert plan(question) is None


# --- rejected targets -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("question", [
    "What comes from ember and ash?",
    "What flows from ember or ash?",
    "What springs from ember from ash?",
    "What emerges from ember of",
    "What is born from ember in",
    "Which things arise from ember and ash?",
    "What results from ember or stone",
    "What is produced from ember and",
])
def test_new_targets_with_conjunctions_or_trailing_prepositions_are_rejected(question):
    assert plan(question) is None


# --- reversed directions never become forward questions ---------------------------------------------------------

@pytest.mark.parametrize("question", [
    "What does ember arise from?",
    "What does ember come from?",
    "What is the source of ember?",
    "From what does ember spring?",
    "What does the Mahabharata say ember arises from?",
    "Where does ember come from according to the Gita?",
    "What does ember produce?",
    "What produces ember?",
    "What is ember born of?",
    "What is the origin of ember in the Mahabharata?",
])
def test_requests_for_the_source_of_x_are_not_reversed(question):
    assert plan(question) is None


# --- creation sequence ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("question", [
    "What is the creation sequence in the Mahabharata?",
    "What is the order of creation in the Mahabharata?",
    "Describe the creation sequence.",
    "According to the Gita, what is the order of creation?",
    "In the Rigveda, what is the creation sequence?",
    "What is the ORDER of Creation as per the Upanishads?",
    "Tell me the order of creation",
    "creation sequence",
])
def test_creation_sequence_questions_are_broad_and_undirected(question):
    assert plan(question) == broad_sequence()


def test_broad_results_are_fresh_objects():
    first = plan("What is the order of creation?")
    first["probe"]["anchors"].append("changed")
    first["probe"]["cues"].clear()
    assert plan("What is the order of creation?") == broad_sequence()


def test_directed_results_are_fresh_objects():
    first = plan("What flows from ember?")
    first["probe"]["anchors"].append("changed")
    assert plan("What flows from ember?") == directed("ember")


# --- invalid and unrelated input --------------------------------------------------------------------------------

@pytest.mark.parametrize("question", [None, 5, 1.5, b"What flows from ember?", ["What flows from ember?"], {}, (),
                                      True])
def test_nonstrings_give_none(question):
    assert plan(question) is None


@pytest.mark.parametrize("question", ["", " ", "\n\t", "?", "?!...", "—", "''", "..."])
def test_empty_and_wordless_input_gives_none(question):
    assert plan(question) is None


@pytest.mark.parametrize("question", [
    "What flows from",
    "What comes from?",
    "What is born from",
    "from ember",
    "flows from ember",
    "What from ember",
    "What flows ember",
    "What flows to ember?",
    "What is produced by ember?",
    "How tall is the lantern?",
    "What is the capital of Nepal?",
    "Does the Rigveda express uncertainty about creation?",
    "According to the Mahabharata,",
    "In the Gita",
])
def test_malformed_and_unrelated_questions_give_none(question):
    assert plan(question) is None


def test_attribution_alone_is_not_a_question():
    assert plan("according to the Mahabharata what") is None
    assert plan("in the Gita, what flows from") is None


def test_plan_is_deterministic_and_does_not_share_state():
    question = "In the Mahabharata, what comes from ember?"
    results = [plan(question) for _ in range(3)]
    assert results[0] == results[1] == results[2]
    assert results[0] is not results[1]
    assert question == "In the Mahabharata, what comes from ember?"


def test_plan_does_not_modify_a_shared_legacy_result():
    from research_engine import origin_query
    snapshot = copy.deepcopy(origin_query.plan("what arises from ember"))
    plan("what comes from ember")["probe"]["cues"].append("changed")
    assert origin_query.plan("what arises from ember") == snapshot
