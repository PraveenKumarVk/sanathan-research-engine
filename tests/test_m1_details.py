"""Milestone 1: escaped HTML for proposed sequences and meaning reviews."""
import copy
import hashlib
import json
from html import escape

import pytest


def render(analysis, links):
    from research_engine import origin_details
    return origin_details.render(analysis, links)


class Links:
    """A links callable that records every call and returns recognisable markup."""

    def __init__(self):
        self.calls = []

    def __call__(self, ids):
        self.calls.append(ids)
        return "".join(f'<a class="ref" href="#root-{pid}">LINK[{pid}]</a>' for pid in ids)


def meaning_id(seed):
    return hashlib.sha256(json.dumps(seed).encode()).hexdigest()


def record(origin, result, passage="mini:1-2", predicate="proceeds", kind="origin", speaker="Kavi",
           quote=None, number=0):
    text = quote if quote is not None else f"From {origin} {predicate} {result}."
    return dict(passage_id=passage, source_id="mini", work="Mini", reference="Section 1", edition="E", translator="T",
                quote=text, start=number * 50, end=number * 50 + len(text), sentence=text, predicate=predicate,
                origin=origin, result=result, kind=kind, speaker=speaker, speech=None, flags=[],
                checks=dict(quote_start=1, quote_end=1, source_sha256="0" * 64, transcription_match=True),
                role="context", interpretation="unresolved")


def judgment(reviewer="Rhea", decision="confirm", version="1", note="Direction matches the source."):
    return dict(kind="origin", question="Q?", meaning_id="x", passage_id="p", quote="q", reviewer=reviewer,
                version=version, note=note, decision=decision)


def row(target, status="unreviewed", reviews=()):
    return dict(meaning_id=meaning_id([target["quote"], target["start"]]), review_status=status,
                reviews=list(reviews))


def analysis_for(records, rows, sequences=()):
    return dict(origins=dict(target=None, proposed=[], records=records), origin_sequences=[list(s) for s in sequences],
                origin_reviews=rows)


def sections(html):
    """Return the HTML after 'Proposed sequence' and the part from 'Meaning reviews' on."""
    sequence = html.index("Proposed sequence") if "Proposed sequence" in html else None
    reviews = html.index("Meaning reviews")
    if sequence is None:
        return "", html[reviews:]
    if sequence < reviews:
        return html[sequence:reviews], html[reviews:]
    return html[sequence:], html[reviews:sequence]


@pytest.fixture()
def chain():
    records = [record("Ash", "Dust", number=0), record("Dust", "Clay", number=1, predicate="flows"),
               record("Clay", "Brick", number=2, kind="production", predicate="produces", passage="mini:3-4")]
    rows = [row(r) for r in records]
    return records, rows


# --- missing and empty input -----------------------------------------------------------------------------------

@pytest.mark.parametrize("analysis", [
    {}, dict(origins=None), dict(origin_reviews=[]), dict(origins=dict(target=None, proposed=[], records=[]),
                                                          origin_reviews=[]),
    dict(origins=dict(target=None, proposed=[], records=[record("A", "B")])),
    dict(origin_reviews=[dict(meaning_id="x", review_status="unreviewed", reviews=[])]),
    dict(origins=None, origin_reviews=[dict(meaning_id="x", review_status="unreviewed", reviews=[])]),
    dict(origins=dict(target=None, proposed=[], records=[record("A", "B")]), origin_reviews=None),
    dict(origin_sequences=[[0, 1]]),
])
def test_missing_or_empty_reviews_or_origins_give_empty_html(analysis):
    links = Links()
    assert render(analysis, links) == ""
    assert links.calls == []


def test_an_older_report_without_the_new_keys_renders_nothing(chain):
    records, _ = chain
    older = dict(origins=dict(target="ash", proposed=["Dust"], records=records), conclusion="x", readings=[])
    assert render(older, Links()) == ""


# --- structure --------------------------------------------------------------------------------------------------

def test_the_three_labels_and_a_string_result(chain):
    records, rows = chain
    html = render(analysis_for(records, rows, [[0, 1, 2]]), Links())
    assert isinstance(html, str)
    for label in ("Proposed sequence", "Meaning reviews", "Pending human review"):
        assert label in html


def test_each_sequence_is_an_ordered_list_with_steps_in_chain_order():
    records = [record("Ash", "Dust", number=0), record("Dust", "Clay", number=1), record("Clay", "Brick", number=2),
               record("Moss", "Fern", number=3), record("Fern", "Reed", number=4)]
    rows = [row(r) for r in records]
    html = render(analysis_for(records, rows, [[0, 1, 2], [3, 4]]), Links())
    sequence, _ = sections(html)
    assert sequence.count("<ol") == 2
    first_list, second_list = sequence.split("<ol")[1], sequence.split("<ol")[2]
    for text in (first_list,):
        positions = [text.index(f"{r['origin']}") for r in records[:3]]
        assert positions == sorted(positions)
    assert "Moss" in second_list and "Reed" in second_list and "Moss" not in first_list
    assert first_list.index("Dust") < first_list.index("Clay") < first_list.index("Brick")


def test_every_step_shows_origin_predicate_result_status_and_link():
    records = [record("Ash", "Dust", number=0, predicate="flows", passage="mini:1-2"),
               record("Dust", "Clay", number=1, predicate="produces", kind="production", passage="mini:3-4")]
    rows = [row(records[0], "confirmed", [judgment()]), row(records[1], "disputed",
                                                           [judgment(), judgment("Omar", "reject")])]
    links = Links()
    html = render(analysis_for(records, rows, [[0, 1]]), links)
    sequence, _ = sections(html)
    for target, state in zip(records, ("confirmed", "disputed")):
        for value in (target["origin"], target["predicate"], target["result"], state):
            assert escape(value) in sequence
    assert links(["mini:1-2"]) in sequence and links(["mini:3-4"]) in sequence


def test_a_sequence_can_list_steps_in_the_given_order_not_sorted():
    records = [record("Ash", "Dust", number=0), record("Dust", "Clay", number=1)]
    html = render(analysis_for(records, [row(r) for r in records], [[1, 0]]), Links())
    sequence, _ = sections(html)
    assert sequence.index("Clay") < sequence.index("Ash")


def test_each_record_appears_once_in_order_in_the_meaning_reviews(chain):
    records, rows = chain
    html = render(analysis_for(records, rows, [[0, 1, 2]]), Links())
    _, reviews = sections(html)
    positions = []
    for target, item in zip(records, rows):
        assert reviews.count(item["meaning_id"]) == 1
        assert reviews.count(escape(target["quote"])) == 1
        positions.append(reviews.index(item["meaning_id"]))
    assert positions == sorted(positions)


def test_meaning_reviews_show_every_documented_field_of_a_record():
    target = record("Ash", "Dust", number=0, speaker="Kavi", quote='From Ash\nproceeds "Dust".')
    item = row(target, "confirmed", [judgment()])
    links = Links()
    html = render(analysis_for([target], [item]), links)
    _, reviews = sections(html)
    for value in ("Ash", "proceeds", "Dust", "Kavi", item["meaning_id"], "confirmed"):
        assert escape(value) in reviews
    assert escape(target["quote"]) in reviews
    assert links([target["passage_id"]]) in reviews


def test_meaning_reviews_render_without_any_sequences(chain):
    records, rows = chain
    html = render(analysis_for(records, rows, []), Links())
    assert "Meaning reviews" in html and all(item["meaning_id"] in html for item in rows)


def test_records_outside_any_sequence_still_get_a_meaning_review_entry(chain):
    records, rows = chain
    html = render(analysis_for(records, rows, [[0, 1]]), Links())
    _, reviews = sections(html)
    assert all(item["meaning_id"] in reviews for item in rows)


# --- judgments --------------------------------------------------------------------------------------------------

def test_every_judgment_shows_reviewer_version_decision_and_note():
    target = record("Ash", "Dust")
    first = judgment("Rhea", "confirm", "3", "Wording matches the printed source.")
    second = judgment("Omar", "reject", "1", "The speaker is not named in the passage.")
    html = render(analysis_for([target], [row(target, "disputed", [first, second])]), Links())
    _, reviews = sections(html)
    for item in (first, second):
        for key in ("reviewer", "version", "decision", "note"):
            assert escape(item[key]) in reviews
    assert reviews.index("Rhea") < reviews.index("Omar")
    assert "disputed" in reviews


def test_competing_judgments_stay_visible_in_input_order():
    target = record("Ash", "Dust")
    judgments = [judgment("Rhea", "confirm", "1", "first note"), judgment("Omar", "reject", "1", "second note"),
                 judgment("Rhea", "reject", "2", "third note")]
    html = render(analysis_for([target], [row(target, "disputed", judgments)]), Links())
    _, reviews = sections(html)
    positions = [reviews.index(note) for note in ("first note", "second note", "third note")]
    assert positions == sorted(positions)


def test_unreviewed_records_are_marked_pending_and_reviewed_ones_are_not():
    records = [record("Ash", "Dust", number=0), record("Dust", "Clay", number=1)]
    reviewed_only = [row(records[0], "confirmed", [judgment()]), row(records[1], "rejected",
                                                                     [judgment(decision="reject")])]
    assert "Pending human review" not in render(analysis_for(records, reviewed_only), Links())
    mixed = [row(records[0], "confirmed", [judgment()]), row(records[1])]
    html = render(analysis_for(records, mixed), Links())
    assert "Pending human review" in html


def test_every_unreviewed_record_is_labelled():
    records = [record("Ash", "Dust", number=0), record("Dust", "Clay", number=1), record("Clay", "Brick", number=2)]
    html = render(analysis_for(records, [row(r) for r in records]), Links())
    assert html.count("Pending human review") >= 3


def test_statuses_confirmed_rejected_and_disputed_are_all_shown():
    records = [record("Ash", "Dust", number=0), record("Dust", "Clay", number=1), record("Clay", "Brick", number=2)]
    rows = [row(records[0], "confirmed", [judgment()]), row(records[1], "rejected", [judgment(decision="reject")]),
            row(records[2], "disputed", [judgment(), judgment("Omar", "reject")])]
    html = render(analysis_for(records, rows), Links())
    for status in ("confirmed", "rejected", "disputed"):
        assert status in html


# --- escaping and trusted markup --------------------------------------------------------------------------------

def test_every_dynamic_value_is_escaped():
    nasty = '<script>alert("x")</script> & <b>'
    target = record(nasty + "A", nasty + "B", predicate="<i>flows</i>", speaker=nasty + "S", passage="mini:1-2",
                    quote=f'{nasty} "q" \'r\'')
    target["start"] = 0
    note = judgment(nasty + "R", "confirm", nasty + "V", nasty + "N")
    item = dict(meaning_id=nasty + "ID", review_status=nasty + "status", reviews=[note])
    html = render(analysis_for([target], [item], []), Links())
    assert "<script>alert" not in html
    for value in (nasty + "A", nasty + "B", "<i>flows</i>", nasty + "S", target["quote"], nasty + "R", nasty + "V",
                  nasty + "N", nasty + "ID", nasty + "status"):
        assert escape(value) in html
        assert value not in html


def test_escaping_applies_in_sequences_too():
    nasty = "<img src=x onerror=1>"
    records = [record(nasty, "Dust", number=0), record("Dust", nasty + "2", number=1)]
    html = render(analysis_for(records, [row(r) for r in records], [[0, 1]]), Links())
    assert nasty not in html and escape(nasty) in html


def test_only_the_links_callable_produces_markup():
    records = [record("Ash", "Dust", number=0)]
    links = Links()
    html = render(analysis_for(records, [row(records[0])], []), links)
    assert links(["mini:1-2"]) in html


def test_links_are_called_with_a_one_item_list_of_the_passage_id():
    records = [record("Ash", "Dust", passage="mini:1-2", number=0), record("Dust", "Clay", passage="mini:3-4", number=1)]
    links = Links()
    render(analysis_for(records, [row(r) for r in records], [[0, 1]]), links)
    assert links.calls and all(isinstance(call, list) and len(call) == 1 for call in links.calls)
    assert {call[0] for call in links.calls} == {"mini:1-2", "mini:3-4"}


def test_link_markup_returned_by_links_is_not_escaped():
    records = [record("Ash", "Dust", number=0)]
    html = render(analysis_for(records, [row(records[0])]), lambda ids: '<a href="#x">MARK</a>')
    assert '<a href="#x">MARK</a>' in html


def test_a_none_speaker_does_not_break_rendering():
    target = record("Ash", "Dust", speaker=None)
    html = render(analysis_for([target], [row(target)]), Links())
    assert "Meaning reviews" in html


# --- no mutation and no claims ----------------------------------------------------------------------------------

def test_the_analysis_is_not_modified(chain):
    records, rows = chain
    analysis = analysis_for(records, rows, [[0, 1, 2]])
    snapshot = copy.deepcopy(analysis)
    render(analysis, Links())
    assert analysis == snapshot


def test_rendering_is_deterministic(chain):
    records, rows = chain
    analysis = analysis_for(records, rows, [[0, 1, 2]])
    assert render(analysis, Links()) == render(analysis, Links())


def test_machine_proposals_are_not_presented_as_human_validation():
    target = record("Ash", "Dust")
    analysis = analysis_for([target], [row(target)])
    analysis["origins"]["proposed"] = ["Dust"]
    html = render(analysis, Links())
    assert "Pending human review" in html
