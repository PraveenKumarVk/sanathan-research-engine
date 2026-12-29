"""Tests for research_engine.origin_html.render with synthetic reports and a link callback.

The module under test may not exist yet, so it is imported inside each test.
"""
import copy
import re
from html import escape

import pytest

PROCEEDS_NOTE = "The meaning of ‘proceeds from’ remains unresolved. This wording does not establish causation."
GENERAL_NOTE = "The relationship remains unresolved. This wording does not establish causation."


def make_links():
    calls = []

    def links(ids):
        calls.append(ids)
        return '<a class="ref" href="#root-e' + str(len(calls)) + '">[' + ",".join(ids) + "]</a>"

    links.calls = calls
    return links


def make_record(**changes):
    record = dict(
        passage_id="src_one:10-20", source_id="src_one", work="Work One", reference="Book 1, Section 2",
        edition="Edition 1883", translator="Some Translator", quote="From Fire proceeds Light.",
        start=120, end=145, sentence="From Fire proceeds Light.", predicate="proceeds", origin="Fire",
        result="Light", kind="origin", speaker=None, speech=None, flags=[],
        checks=dict(quote_start=14, quote_end=14, source_sha256="0" * 64, transcription_match=True),
        role="context", interpretation="unresolved",
    )
    record.update(changes)
    return record


def make_report(records=(), proposed=(), target="fire"):
    return dict(target=target, proposed=list(proposed), records=[copy.deepcopy(r) for r in records])


def render(report, links=None):
    from research_engine import origin_html
    return origin_html.render(report, links or make_links())


def test_none_report_gives_empty_string_and_never_calls_links():
    links = make_links()
    assert render(None, links) == ""
    assert links.calls == []


def test_report_starts_with_the_origin_evidence_heading():
    html = render(make_report())
    assert isinstance(html, str)
    assert re.match(r"\s*<h2[^>]*>\s*Origin evidence\s*</h2>", html)


def test_empty_report_shows_heading_and_no_answer_message_only():
    links = make_links()
    html = render(make_report(), links)
    assert "Origin evidence" in html and "No proposed answer" in html
    assert "Proposed answer" not in html
    assert "<article" not in html
    assert links.calls == []


def test_records_without_a_proposal_show_no_proposed_answer():
    html = render(make_report([make_record()]))
    assert "No proposed answer" in html and "Proposed answer" not in html
    assert "<article" in html


def test_proposed_values_are_comma_separated_and_escaped():
    record = make_record(role="proposal")
    html = render(make_report([record], proposed=["Light", "<b>Heat</b>", 'Smoke & "Ash"']))
    assert "Proposed answer" in html and "No proposed answer" not in html
    assert escape("Light") + ", " + escape("<b>Heat</b>") + ", " + escape('Smoke & "Ash"') in html
    assert "<b>Heat</b>" not in html


def test_one_article_per_record_in_order_with_a_link_per_passage_id():
    first = make_record(passage_id="src_one:10-20", quote="From Fire proceeds Light.", sentence="From Fire proceeds Light.")
    second = make_record(passage_id="src_two:30-40", quote="Fire produces Heat.", sentence="Fire produces Heat.",
                         predicate="produces", kind="production", interpretation="wording", result="Heat")
    third = make_record(passage_id="src_one:10-20", quote="From Heat arises Smoke.", sentence="From Heat arises Smoke.",
                        predicate="arises", origin="Heat", result="Smoke")
    links = make_links()
    html = render(make_report([first, second, third]), links)
    assert len(re.findall(r"<article\b", html)) == 3
    assert links.calls.count(["src_one:10-20"]) == 2 and links.calls.count(["src_two:30-40"]) == 1
    assert all(isinstance(call, list) and len(call) == 1 for call in links.calls)
    assert html.index("From Fire proceeds Light.") < html.index("Fire produces Heat.") < html.index("From Heat arises Smoke.")


def test_link_callback_output_is_inserted_as_trusted_html():
    def links(ids):
        return '<a class="ref" href="#root-e9">[9]</a>'

    html = render(make_report([make_record()]), links)
    assert '<a class="ref" href="#root-e9">[9]</a>' in html


def test_link_receives_the_raw_passage_id_while_the_page_shows_it_escaped():
    record = make_record(passage_id='src<&>"1:1-2')
    calls = []

    def links(ids):
        calls.append(ids)
        return "<a>link</a>"

    html = render(make_report([record]), links)
    assert calls == [['src<&>"1:1-2']]
    assert escape('src<&>"1:1-2') in html
    assert "<&>" not in html


def test_every_dynamic_value_is_escaped():
    evil = lambda name: f'<i data-x="{name}">&\'{name}\'</i>'
    record = make_record(
        passage_id=evil("pid"), source_id=evil("sid"), work=evil("work"), reference=evil("ref"), edition=evil("ed"),
        translator=evil("tr"), quote=evil("quote"), sentence=evil("sentence") + " more", predicate=evil("pred"),
        origin=evil("origin"), result=evil("result"), speaker=evil("speaker"), role=evil("role"),
        interpretation=evil("interp"), flags=[evil("flag1"), evil("flag2")],
        speech=dict(start=3, end=9, cue=evil("cue"), line=2),
    )
    html = render(make_report([record], proposed=[evil("proposed")], target=evil("target")), lambda ids: "<a>link</a>")
    for name in ("pid", "sid", "work", "ref", "ed", "tr", "quote", "sentence", "pred", "origin", "result",
                 "speaker", "role", "flag1", "flag2", "cue", "proposed"):
        assert escape(evil(name)) in html, name
        assert evil(name) not in html, name
    assert "<i " not in html


def test_source_details_and_character_positions_are_shown():
    record = make_record(start=7391, end=7432, checks=dict(quote_start=88123, quote_end=88124,
                                                           source_sha256="f" * 64, transcription_match=True))
    html = render(make_report([record]), lambda ids: "<a>link</a>")
    for value in ("Work One", "Book 1, Section 2", "Some Translator", "Edition 1883", "src_one", "src_one:10-20",
                  "7391", "7432", "88123", "88124"):
        assert value in html, value


def test_unknown_speaker_and_speech_are_labelled_unknown():
    html = render(make_report([make_record(speaker=None, speech=None)]))
    assert "Speaker" in html and "Unknown" in html


def test_named_speaker_and_speech_details_are_shown():
    speech = dict(start=5201, end=5290, cue="Narada said", line=45589)
    html = render(make_report([make_record(speaker="Narada", speech=speech)]))
    assert "Speaker" in html and "Narada" in html
    for value in ("Narada said", "45589", "5201", "5290"):
        assert value in html, value
    assert "Unknown" not in html


def test_missing_speech_values_display_unknown_each_time():
    speech = dict(start=5201, end=None, cue=None, line=None)
    html = render(make_report([make_record(speaker=None, speech=speech)]))
    # Speaker, cue, line and end are all missing.
    assert html.count("Unknown") >= 4
    assert "5201" in html


def test_quote_sits_in_a_pre_wrap_blockquote_with_exact_whitespace():
    quote = "The Understanding\nproduces  Consciousness.\n\tFrom   it."
    html = render(make_report([make_record(quote=quote, sentence=quote)]))
    assert re.search(r"<blockquote[^>]*white-space:\s*pre-wrap", html)
    assert escape(quote) in html
    assert "The Understanding produces Consciousness" not in html
    # An identical sentence is not repeated.
    assert html.count(escape(quote)) == 1


def test_a_different_sentence_is_shown_in_addition_to_the_quote():
    record = make_record(quote="From Fire proceeds Light", sentence="From Fire proceeds Light, and from Light proceeds Colour.")
    html = render(make_report([record]))
    assert "From Fire proceeds Light" in html
    assert escape("From Fire proceeds Light, and from Light proceeds Colour.") in html


def test_origin_predicate_result_role_and_every_flag_are_shown():
    record = make_record(origin="Mist-Origin", predicate="arises", result="Cloud-Result", role="context",
                         flags=["question", "objection", "negative", "uncertain", "ambiguous", "ineligible"])
    html = render(make_report([record]))
    for value in ("Mist-Origin", "arises", "Cloud-Result", "context", "question", "objection", "negative",
                  "uncertain", "ambiguous", "ineligible"):
        assert value in html, value


def test_role_proposal_is_shown_for_proposals():
    html = render(make_report([make_record(role="proposal")], proposed=["Light"]))
    assert "proposal" in html


@pytest.mark.parametrize("predicate", ["proceeds", "proceed", "Proceeds", "PROCEEDS", "Proceeding"])
def test_unresolved_proceed_records_get_the_proceeds_note(predicate):
    html = render(make_report([make_record(predicate=predicate, interpretation="unresolved")]))
    assert PROCEEDS_NOTE in html
    assert GENERAL_NOTE not in html
    assert "unresolved" in html and "does not establish causation" in html


@pytest.mark.parametrize("predicate", ["arises", "arise", "Arises", "reproceeds", ""])
def test_other_unresolved_records_get_the_general_note(predicate):
    html = render(make_report([make_record(predicate=predicate, interpretation="unresolved")]))
    assert GENERAL_NOTE in html
    assert PROCEEDS_NOTE not in html
    assert "does not establish causation" in html


def test_notes_follow_each_records_own_predicate():
    records = [make_record(predicate="proceeds", passage_id="a:1-1"), make_record(predicate="arises", passage_id="b:1-1")]
    html = render(make_report(records))
    assert html.count(PROCEEDS_NOTE) == 1 and html.count(GENERAL_NOTE) == 1
    assert html.index(PROCEEDS_NOTE) < html.index(GENERAL_NOTE)


def test_production_records_are_labelled_wording_only_without_an_unresolved_note():
    record = make_record(kind="production", predicate="produces", interpretation="wording",
                         quote="Fire produces Light.", sentence="Fire produces Light.")
    html = render(make_report([record]))
    assert "wording only" in html.lower()
    assert PROCEEDS_NOTE not in html and GENERAL_NOTE not in html
    assert "remains unresolved" not in html


def test_report_is_not_modified():
    report = make_report([make_record(speech=dict(start=1, end=2, cue="X said", line=3), speaker="X",
                                      flags=["negative"])], proposed=["Light"])
    snapshot = copy.deepcopy(report)
    render(report)
    assert report == snapshot


def test_render_is_deterministic():
    report = make_report([make_record(), make_record(passage_id="b:1-1")], proposed=["Light"])
    assert render(report) == render(report)


def test_all_origin_evidence_has_unresolved_language_when_records_exist():
    html = render(make_report([make_record(predicate="arises")], proposed=["Light"]))
    assert "unresolved" in html and "does not establish causation" in html


def test_no_script_or_external_references_are_added():
    html = render(make_report([make_record()], proposed=["Light"]))
    assert "<script" not in html.lower() and "http://" not in html and "https://" not in html
