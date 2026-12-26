"""T4: speech.contexts supports replied, answered, asked and spoke (literal passages)."""
import pytest

from research_engine import propositions, speech

VERBS = ["replied", "answered", "asked", "spoke"]


def spans(text):
    return list(propositions._sentence_spans(text))


@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize("sep", [", ", " ", ": ", ":\n"])
def test_quoted_speech_with_new_verbs_sets_speaker_and_strips_prefix(verb, sep):
    text = f'Arjuna {verb}{sep}"Fire causes smoke."'
    [item] = speech.contexts(text)
    assert (item["start"], item["end"], item["quote"]) == (0, len(text), text)
    assert item["speaker"] == "Arjuna"
    assert item["quoted"] is True and item["grouped"] is False
    assert item["body"] == 'Fire causes smoke."'


@pytest.mark.parametrize("verb", ["Replied", "ANSWERED", "Asked", "SPOKE"])
def test_new_verbs_are_case_insensitive(verb):
    [item] = speech.contexts(f'Arjuna {verb}, "Fire causes smoke."')
    assert item["speaker"] == "Arjuna" and item["body"] == 'Fire causes smoke."'


@pytest.mark.parametrize("verb", VERBS)
def test_curly_quotes(verb):
    [item] = speech.contexts(f"Krishna {verb}: “Fire causes smoke.”")
    assert (item["speaker"], item["quoted"], item["body"]) == ("Krishna", True, "Fire causes smoke.”")


@pytest.mark.parametrize("verb", VERBS)
def test_unquoted_name_verb_colon_text(verb):
    text = f"Arjuna {verb}: Fire causes smoke."
    [item] = speech.contexts(text)
    assert item["speaker"] == "Arjuna" and item["quoted"] is True
    assert item["body"] == "Fire causes smoke."
    assert (item["start"], item["end"], item["quote"]) == (0, len(text), text)


@pytest.mark.parametrize("verb", VERBS)
def test_speaker_covers_following_sentences_until_closure(verb):
    text = f'Arjuna {verb}, "Fire causes smoke. Rain causes floods." Then he left. Ash falls.'
    items = speech.contexts(text)
    assert [(i["speaker"], i["quoted"]) for i in items] == [
        ("Arjuna", True), ("Arjuna", True), (None, False), (None, False)]
    assert [(i["start"], i["end"]) for i in items] == spans(text)
    assert items[0]["body"] == "Fire causes smoke."


@pytest.mark.parametrize("verb", VERBS)
def test_unclosed_quote_runs_to_passage_end_and_does_not_leak(verb):
    items = speech.contexts(f'Arjuna {verb}, "Fire causes smoke. Rain causes floods.')
    assert [(i["speaker"], i["quoted"]) for i in items] == [("Arjuna", True)] * 2
    [after] = speech.contexts("Rain causes floods.")
    assert (after["speaker"], after["quoted"]) == (None, False)


@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize("pronoun", ["He", "She", "They", "it", "Someone", "Who", "arjuna", "The sage"])
def test_anonymous_pronouns_and_non_names_have_no_speaker(verb, pronoun):
    [item] = speech.contexts(f'{pronoun} {verb}, "Fire causes smoke."')
    assert item["speaker"] is None and item["quoted"] is True


@pytest.mark.parametrize("verb", VERBS)
def test_nested_speech_is_ambiguous(verb):
    text = f'Arjuna {verb}, “Krishna {verb}, ‘Fire causes smoke.’”'
    [item] = speech.contexts(text)
    assert item["speaker"] is None and item["quoted"] is True and item["quote"] == text


@pytest.mark.parametrize("v1,v2", [("replied", "asked"), ("answered", "spoke"), ("said", "replied")])
def test_competing_speakers_in_one_sentence_are_ambiguous(v1, v2):
    text = f"Arjuna {v1}: Fire causes smoke and Krishna {v2}: rain causes floods."
    [item] = speech.contexts(text)
    assert item["speaker"] is None
    [single] = speech.contexts(f"Arjuna {v1}: Fire causes smoke.")
    assert single["speaker"] == "Arjuna"


def test_closing_quote_resets_speaker_for_new_cue():
    text = 'Arjuna replied, "Fire causes smoke." Krishna answered, "Rain causes floods." Ash falls.'
    items = speech.contexts(text)
    assert [(i["speaker"], i["quoted"]) for i in items] == [("Arjuna", True), ("Krishna", True), (None, False)]
    assert [(i["start"], i["end"]) for i in items] == spans(text)


def test_asked_question_stays_attributed_and_unmodified():
    text = 'Arjuna asked, "Does fire cause smoke?"'
    [item] = speech.contexts(text)
    assert item["speaker"] == "Arjuna" and item["body"] == 'Does fire cause smoke?"'


def test_non_cue_words_are_not_speech_verbs():
    for word in ("replies", "askedx", "spoken", "answer", "ask", "speak"):
        [item] = speech.contexts(f'Arjuna {word}, "Fire causes smoke."')
        assert item["speaker"] is None, word


def test_legacy_verbs_still_work():
    for verb in ("said", "says", "spake"):
        [item] = speech.contexts(f'Arjuna {verb}, "Fire causes smoke."')
        assert item["speaker"] == "Arjuna" and item["body"] == 'Fire causes smoke."'


@pytest.mark.parametrize("value", [None, 5, b"x", ["x"], {}])
def test_non_strings_are_rejected(value):
    with pytest.raises(ValueError):
        speech.contexts(value)


@pytest.mark.parametrize("text", ["", "  ", "\n\t"])
def test_blank_gives_empty_list(text):
    assert speech.contexts(text) == []


def test_exact_spans_and_keys_with_new_verb():
    text = '12. Arjuna spoke, "Fire causes smoke."\n\nRain causes floods.'
    items = speech.contexts(text)
    assert [(i["start"], i["end"]) for i in items] == spans(text)
    assert items[0]["speaker"] == "Arjuna" and items[0]["quoted"] is True
    for item in items:
        assert text[item["start"]:item["end"]] == item["quote"]
        assert set(item) == {"start", "end", "quote", "speaker", "quoted", "grouped", "body"}
