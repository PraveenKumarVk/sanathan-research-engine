"""Milestone 1: supplemental search probes. Intent dicts are passed directly."""
import copy
import re

import pytest

DIRECTED_CUES = ["flows", "springs", "emerges", "born", "produced", "proceed", "arise"]
BROAD_CUES = ["flows", "springs", "proceeds", "produces", "unmanifest", "prakriti"]
LEGACY_CUES = ["proceeds", "arises", "produces"]
DROPPED = ["texts", "text", "according", "discuss", "relate", "relationship", "between", "lasts", "long", "also",
           "while"]


def probes(question, intent=None):
    from research_engine import origin_probes
    return origin_probes.probes(question, intent)


def directed(target):
    return dict(target=target, probe=dict(anchors=[target], cues=LEGACY_CUES))


def broad(*anchors):
    return dict(target=None, probe=dict(anchors=list(anchors), cues=LEGACY_CUES))


def pair(anchor, cue):
    return dict(anchors=[anchor], cues=[cue])


# --- intents ----------------------------------------------------------------------------------------------------

def test_a_directed_intent_gives_one_probe_with_the_origin_verbs():
    assert probes("What flows from ember?", directed("ember")) == [dict(anchors=["ember"], cues=DIRECTED_CUES)]


def test_a_directed_probe_uses_the_exact_target_not_the_question_words():
    assert probes("Tell me everything about lanterns", directed("river mist")) == [
        dict(anchors=["river mist"], cues=DIRECTED_CUES)]


def test_a_broad_intent_gives_one_probe_with_a_copy_of_its_anchors():
    intent = broad("quartz", "tide pool")
    result = probes("What is the order of creation?", intent)
    assert result == [dict(anchors=["quartz", "tide pool"], cues=BROAD_CUES)]
    result[0]["anchors"].append("changed")
    assert intent["probe"]["anchors"] == ["quartz", "tide pool"]


def test_the_sequence_intent_gets_the_broad_cues():
    intent = dict(target=None, probe=dict(anchors=["unmanifest", "consciousness", "primordial matter"],
                                          cues=["proceeds", "flows", "produced"]))
    assert probes("What is the creation sequence?", intent) == [
        dict(anchors=["unmanifest", "consciousness", "primordial matter"], cues=BROAD_CUES)]


def test_intents_are_not_modified():
    intent = directed("ember")
    snapshot = copy.deepcopy(intent)
    probes("What flows from ember?", intent)
    broken = broad("quartz")
    other = copy.deepcopy(broken)
    probes("What is the order of creation?", broken)
    assert intent == snapshot and broken == other


def test_results_use_fresh_dicts_and_lists():
    first = probes("What flows from ember?", directed("ember"))
    first[0]["cues"].append("changed")
    first[0]["anchors"].clear()
    first.append("junk")
    assert probes("What flows from ember?", directed("ember")) == [dict(anchors=["ember"], cues=DIRECTED_CUES)]
    again = probes("lanterns glow brighter", None)
    again[0]["cues"].append("changed")
    assert probes("lanterns glow brighter", None)[0]["cues"] == ["brighter"]


# --- empty cases ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("question", [None, 5, 1.5, b"lanterns glow", ["lanterns", "glow"], {}, (), "", "   ",
                                      "\n\t"])
def test_nonstrings_and_blank_text_give_no_probes(question):
    assert probes(question, None) == []
    assert probes(question, directed("ember")) == []
    assert probes(question, broad("quartz")) == []


@pytest.mark.parametrize("question", ["?!", "...", "—"])
def test_wordless_text_gives_no_topical_probes(question):
    assert probes(question, None) == []


@pytest.mark.parametrize("question", [
    "lanterns",
    "What is it?",
    "How do the texts discuss it?",
    "What does the Mahabharata say about lanterns?",
    "In the Bhagavad Gita, what about rivers?",
    "texts also relate between while long",
    "lanterns lanterns lanterns",
])
def test_fewer_than_two_content_words_give_no_probes(question):
    assert probes(question, None) == []


# --- topical questions ------------------------------------------------------------------------------------------

def test_two_content_words_give_one_pair():
    assert probes("What does the Mahabharata say about lanterns and rivers?", None) == [pair("lanterns", "rivers")]


def test_three_or_more_words_pair_the_first_and_second_with_the_last():
    assert probes("lanterns glow brighter", None) == [pair("lanterns", "brighter"), pair("glow", "brighter")]


def test_at_most_six_words_are_used_and_the_last_is_the_sixth():
    result = probes("Why do lanterns glow brighter beside quiet rivers harbor winds every night?", None)
    assert result == [pair("lanterns", "rivers"), pair("glow", "rivers")]


def test_exactly_six_and_seven_words_use_the_sixth_as_last():
    assert probes("alpha beta gamma delta epsilon zeta", None) == [pair("alpha", "zeta"), pair("beta", "zeta")]
    assert probes("alpha beta gamma delta epsilon zeta eta", None) == [pair("alpha", "zeta"), pair("beta", "zeta")]


def test_there_are_never_more_than_two_probes_without_an_intent():
    for count in range(0, 12):
        words = [f"word{chr(97 + i)}" for i in range(count)]
        assert len(probes(" ".join(words), None)) <= 2


def test_distinct_words_keep_input_order():
    assert probes("lanterns glow lanterns glow rivers lanterns", None) == [pair("lanterns", "rivers"),
                                                                            pair("glow", "rivers")]
    assert probes("lanterns glow lanterns glow", None) == [pair("lanterns", "glow")]


def test_stop_words_are_dropped():
    assert probes("Why do lanterns glow brighter beside quiet rivers?", None) == [pair("lanterns", "rivers"),
                                                                                  pair("glow", "rivers")]
    assert probes("how is the lantern in the harbor", None) == [pair("lantern", "harbor")]


def test_the_search_stop_words_come_from_retrieval():
    from research_engine.retrieval import STOP_WORDS
    words = sorted(STOP_WORDS)
    assert probes(" ".join(words) + " quartz tide", None) == [pair("quartz", "tide")]


@pytest.mark.parametrize("word", DROPPED)
def test_listed_filler_words_are_dropped(word):
    assert probes(f"quartz {word} tide", None) == [pair("quartz", "tide")]


def test_filler_words_do_not_count_toward_the_word_total():
    assert probes("How do the texts discuss lanterns while rivers also glow?", None) == [pair("lanterns", "glow"),
                                                                                         pair("rivers", "glow")]


@pytest.mark.parametrize("question,expected", [
    ("In the Bhagavad Gita, how do lanterns glow?", [pair("lanterns", "glow")]),
    ("What does the Mahabharata say about quartz and tides?", [pair("quartz", "tides")]),
    ("How do lanterns glow in the Rig Veda?", [pair("lanterns", "glow")]),
    ("Lanterns glow according to the Yoga Vasistha", [pair("lanterns", "glow")]),
    ("Do the Upanishads mention lanterns glowing?", [pair("mention", "glowing"), pair("lanterns", "glowing")]),
])
def test_work_aliases_are_removed_by_whole_phrase(question, expected):
    assert probes(question, None) == expected


def test_the_longest_alias_is_removed_whole():
    # 'bhagavad gita' must go whole. Removing only 'gita' would leave 'bhagavad' behind.
    assert probes("bhagavad gita lanterns glow", None) == [pair("lanterns", "glow")]
    assert probes("yoga sutras lanterns glow", None) == [pair("lanterns", "glow")]
    assert probes("rig veda lanterns glow", None) == [pair("lanterns", "glow")]


def test_a_word_that_only_contains_an_alias_is_kept():
    assert probes("gitanjali lanterns", None) == [pair("gitanjali", "lanterns")]


def test_words_are_normalised_and_plain():
    assert probes("Why do Prākṛti lanterns GLOW?", None) == [pair("prakrti", "glow"), pair("lanterns", "glow")]


def test_query_syntax_is_never_emitted():
    result = probes('What about "fire" AND NEAR(ember, ash) OR stone* -smoke ^x:y?', None)
    plain = re.compile(r"[^\W_]+(?: [^\W_]+)*")
    for item in result:
        assert set(item) == {"anchors", "cues"}
        for word in item["anchors"] + item["cues"]:
            assert plain.fullmatch(word) and word == word.lower()
    assert result[0]["anchors"] == ["fire"]


def test_probe_terms_pass_the_search_term_check():
    for item in probes("Why do Prākṛti lanterns glow brighter?", None) + probes("x", directed("river mist")):
        for group in (item["anchors"], item["cues"]):
            assert group and all(isinstance(w, str) and re.fullmatch(r"[\w ]+", w) for w in group)


def test_probes_are_deterministic():
    first = probes("Why do lanterns glow brighter beside quiet rivers?", None)
    assert first == probes("Why do lanterns glow brighter beside quiet rivers?", None)
    assert first is not probes("Why do lanterns glow brighter beside quiet rivers?", None)


def test_an_intent_overrides_topical_words():
    assert len(probes("Why do lanterns glow brighter beside quiet rivers?", directed("ember"))) == 1
    assert len(probes("Why do lanterns glow brighter beside quiet rivers?", broad("quartz"))) == 1
