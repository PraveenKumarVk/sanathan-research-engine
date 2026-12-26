"""Unit tests for research_engine.speech.contexts using literal passages."""
import pytest

from research_engine import propositions, speech

KEYS = {"start", "end", "quote", "speaker", "quoted", "grouped", "body"}


def spans(text):
    return list(propositions._sentence_spans(text))


def summary(items):
    return [(i["quote"], i["speaker"], i["quoted"], i["grouped"]) for i in items]


@pytest.mark.parametrize("value", [None, 5, b"Fire causes smoke.", ["Fire causes smoke."], {}])
def test_non_strings_are_rejected(value):
    with pytest.raises(ValueError):
        speech.contexts(value)


@pytest.mark.parametrize("text", ["", "   ", "\n\n\t"])
def test_blank_gives_empty_list(text):
    assert speech.contexts(text) == []


def test_plain_sentences_have_exact_offsets_and_default_flags():
    text = "12. Fire causes smoke.\n\nRain causes floods."
    items = speech.contexts(text)
    assert [set(i) for i in items] == [KEYS, KEYS]
    assert [(i["start"], i["end"]) for i in items] == spans(text) == [
        (4, 22), (24, len(text))]
    for item in items:
        assert text[item["start"]:item["end"]] == item["quote"] == item["body"]
        assert (item["speaker"], item["quoted"], item["grouped"]) == (None, False, False)
    assert [i["quote"] for i in items] == ["Fire causes smoke.", "Rain causes floods."]


@pytest.mark.parametrize("text,speaker,body", [
    ('Arjuna said, "Fire causes smoke."', "Arjuna", 'Fire causes smoke."'),
    ('Arjuna said "Fire causes smoke."', "Arjuna", 'Fire causes smoke."'),
    ('Arjuna says: "Fire causes smoke."', "Arjuna", 'Fire causes smoke."'),
    ('Arjuna SPAKE, "Fire causes smoke."', "Arjuna", 'Fire causes smoke."'),
    ('Arjuna Said: “Fire causes smoke.”', "Arjuna", 'Fire causes smoke.”'),
    ("Arjuna said:\n\"Fire causes smoke.\"", "Arjuna", 'Fire causes smoke."'),
    ("Krishna said, ‘Fire causes smoke.’", "Krishna", "Fire causes smoke.’"),
])
def test_explicit_attribution_sets_speaker_and_strips_only_the_prefix_from_body(text, speaker, body):
    [item] = speech.contexts(text)
    assert (item["start"], item["end"], item["quote"]) == (0, len(text), text)
    assert item["speaker"] == speaker
    assert item["quoted"] is True and item["grouped"] is False
    assert item["body"] == body


def test_attribution_covers_following_sentences_until_the_quotation_closes():
    text = 'Arjuna said, "Fire causes smoke. Rain causes floods." Then he left. Ash falls.'
    items = speech.contexts(text)
    assert [i["quote"] for i in items] == [
        'Arjuna said, "Fire causes smoke.', 'Rain causes floods."', "Then he left.", "Ash falls."]
    assert [(i["speaker"], i["quoted"]) for i in items] == [
        ("Arjuna", True), ("Arjuna", True), (None, False), (None, False)]
    assert items[0]["body"] == "Fire causes smoke."
    assert items[1]["body"] == items[1]["quote"]
    assert [(i["start"], i["end"]) for i in items] == spans(text)


def test_unclosed_quotation_stays_attributed_to_the_end_of_the_passage():
    items = speech.contexts('Arjuna said, "Fire causes smoke. Rain causes floods. Ash falls.')
    assert [(i["speaker"], i["quoted"]) for i in items] == [("Arjuna", True)] * 3


def test_no_state_is_carried_between_passages():
    assert [i["speaker"] for i in speech.contexts('Arjuna said, "Fire causes smoke.')] == ["Arjuna"]
    [item] = speech.contexts("Rain causes floods.")
    assert (item["speaker"], item["quoted"], item["grouped"]) == (None, False, False)
    assert speech.contexts('Arjuna said, "Fire causes smoke.') == speech.contexts('Arjuna said, "Fire causes smoke.')


def test_anonymous_speech_has_null_speaker_and_scope_resets():
    text = '"Fire causes smoke." Rain causes floods.'
    items = speech.contexts(text)
    assert summary(items) == [('"Fire causes smoke."', None, True, False), ("Rain causes floods.", None, False, False)]
    assert items[0]["body"] == items[0]["quote"]
    [item] = speech.contexts('"Fire causes smoke," the sage replied.')
    assert (item["speaker"], item["quoted"], item["body"]) == (None, True, item["quote"])


def test_quoted_scope_carries_across_sentences_without_speaker():
    items = speech.contexts('"Ash falls. Rain causes floods." Fire causes smoke.')
    assert [(i["quoted"], i["speaker"]) for i in items] == [(True, None), (True, None), (False, None)]


@pytest.mark.parametrize("text", [
    'He said, "Fire causes smoke."', 'She says: "Fire causes smoke."', 'They spake, "Fire causes smoke."',
    'it said, "Fire causes smoke."', 'arjuna said, "Fire causes smoke."', 'The sage said, "Fire causes smoke."',
])
def test_pronouns_and_non_names_never_give_a_speaker(text):
    [item] = speech.contexts(text)
    assert item["speaker"] is None and item["quoted"] is True and item["quote"] == text


def test_nested_attribution_gives_null_speaker():
    text = 'Arjuna said, “Krishna said, ‘Fire causes smoke.’”'
    [item] = speech.contexts(text)
    assert item["speaker"] is None and item["quoted"] is True and item["quote"] == text


def test_no_author_is_inferred_from_a_later_name():
    items = speech.contexts('"Fire causes smoke." Arjuna listened.')
    assert [i["speaker"] for i in items] == [None, None]


def test_apostrophes_are_not_quotations():
    items = speech.contexts("Rama's bow causes smoke. The sages' fire causes ash. It isn't so.")
    assert [(i["quoted"], i["speaker"]) for i in items] == [(False, None)] * 3


def test_brackets_group_across_sentences_and_reset():
    text = "Fire (it is said) causes smoke. Ash falls (thus. Rain causes floods) here. Wind blows."
    items = speech.contexts(text)
    assert [i["grouped"] for i in items] == [True, True, True, False]
    assert [i["quoted"] for i in items] == [False] * 4
    assert [(i["start"], i["end"]) for i in items] == spans(text)
    items = speech.contexts("(Ash falls. Rain causes floods. Fire burns.) Wind blows.")
    assert [i["grouped"] for i in items] == [True, True, True, False]


def test_quoted_and_grouped_flags_are_independent():
    [item] = speech.contexts('"Fire (so they say) causes smoke."')
    assert (item["quoted"], item["grouped"], item["speaker"]) == (True, True, None)


def test_offsets_are_exact_for_every_context():
    text = ('1. Arjuna said, "Fire causes smoke. Rain causes floods." Then he left.\n\n'
            '2) (Ash falls.) “Wind blows.” Last one')
    items = speech.contexts(text)
    assert [(i["start"], i["end"]) for i in items] == spans(text)
    for item in items:
        assert text[item["start"]:item["end"]] == item["quote"]
        assert item["body"] in item["quote"]
    assert items[-1]["quote"] == "Last one"


def test_result_is_fresh_and_deterministic():
    text = 'Arjuna said, "Fire causes smoke."'
    first = speech.contexts(text)
    first[0]["speaker"] = "changed"
    assert speech.contexts(text)[0]["speaker"] == "Arjuna"
