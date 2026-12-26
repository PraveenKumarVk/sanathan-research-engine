"""Unit tests for research_engine.panel.report with literal records and ratings."""
import copy

import pytest

from research_engine import panel

PACKET_KEYS = {"id", "quote", "source_id", "passage_id", "reference", "edition", "attribution", "subject",
               "relation", "object"}
ZERO = dict(total=0, agreements=0, excluded=0, tp=0, fp=0, fn=0, precision=None, recall=None)


def make_record(rid, pid, relation, decision="accept", reviews=()):
    return dict(id=rid, passage_id=pid, source_id="src", reference="ref " + rid, edition="Ed",
                attribution="Tr", quote="Quote " + rid + ".", subject="S" + rid, relation=relation,
                object="O" + rid, decision=decision, polarity="positive", modality="asserted",
                reviews=list(reviews), review_status="unreviewed", school="", effective=None, start=0, end=5)


REVIEW = dict(id="x", quote="q", reviewer="Amy", school="Advaita", decision="confirm")
RECORDS = [
    make_record("h1", "p1", "CAUSES"),
    make_record("h2", "p2", "PRECEDES"),
    make_record("h3", "p3", "CAUSES", decision="defer"),
    make_record("o1", "p4", "PART_OF", reviews=[REVIEW]),            # unrelated reviewed passage is fine
]
HELDOUT = ["h1", "h2", "h3"]


def ratings(labels, reviewers=("Cy", "Di")):
    return [dict(id=rid, reviewer=reviewer, label=label, note="note")
            for rid, pair in labels.items() for reviewer, label in zip(reviewers, pair)]


AGREE = ratings({"h1": ("valid", "valid"), "h2": ("invalid", "invalid"), "h3": ("valid", "valid")})


def test_without_ratings_only_the_blind_packet_is_returned():
    result = panel.report(RECORDS, HELDOUT)
    assert set(result) == {"packet", "overall", "by_relation"}
    assert result["overall"] is None and result["by_relation"] is None
    assert [item["id"] for item in result["packet"]] == HELDOUT
    assert all(set(item) == PACKET_KEYS for item in result["packet"])
    assert result["packet"][2] == dict(id="h3", quote="Quote h3.", source_id="src", passage_id="p3",
                                       reference="ref h3", edition="Ed", attribution="Tr", subject="Sh3",
                                       relation="CAUSES", object="Oh3")
    assert panel.report(RECORDS, HELDOUT, None)["overall"] is None


def test_packet_follows_heldout_order():
    result = panel.report(RECORDS, ["h3", "h1"])
    assert [item["id"] for item in result["packet"]] == ["h3", "h1"]


def test_overall_and_per_relation_scores():
    result = panel.report(RECORDS, HELDOUT, AGREE)
    assert result["overall"] == dict(total=3, agreements=3, excluded=0, tp=1, fp=1, fn=1,
                                     precision=0.5, recall=0.5)
    assert list(result["by_relation"]) == ["CAUSES", "PRECEDES"]
    assert result["by_relation"]["CAUSES"] == dict(total=2, agreements=2, excluded=0, tp=1, fp=0, fn=1,
                                                    precision=1.0, recall=0.5)
    assert result["by_relation"]["PRECEDES"] == dict(total=1, agreements=1, excluded=0, tp=0, fp=1, fn=0,
                                                      precision=0.0, recall=None)


def test_only_observed_packet_relations_appear_and_are_sorted():
    result = panel.report(RECORDS, ["h2", "h1"], ratings({"h2": ("valid", "valid"), "h1": ("valid", "valid")}))
    assert list(result["by_relation"]) == ["CAUSES", "PRECEDES"]
    result = panel.report(RECORDS, ["h2"], ratings({"h2": ("valid", "valid")}))
    assert list(result["by_relation"]) == ["PRECEDES"]
    assert result["by_relation"]["PRECEDES"] == result["overall"]
    assert "PART_OF" not in panel.report(RECORDS, HELDOUT, AGREE)["by_relation"]


def test_blind_scoring_excludes_disagreement_and_unsure_without_dropping_totals():
    labels = {"h1": ("valid", "invalid"), "h2": ("unsure", "unsure"), "h3": ("valid", "valid")}
    result = panel.report(RECORDS, HELDOUT, ratings(labels))
    assert result["overall"] == dict(total=3, agreements=2, excluded=2, tp=0, fp=0, fn=1,
                                     precision=None, recall=0.0)
    assert result["by_relation"]["CAUSES"] == dict(total=2, agreements=1, excluded=1, tp=0, fp=0, fn=1,
                                                    precision=None, recall=0.0)
    assert result["by_relation"]["PRECEDES"] == dict(total=1, agreements=1, excluded=1, tp=0, fp=0, fn=0,
                                                      precision=None, recall=None)


def test_empty_selection_with_empty_ratings_is_a_zero_case():
    assert panel.report(RECORDS, [], []) == dict(packet=[], overall=ZERO, by_relation={})
    assert panel.report([], [], []) == dict(packet=[], overall=ZERO, by_relation={})
    assert panel.report(RECORDS, [])["packet"] == []


@pytest.mark.parametrize("heldout", [["missing"], ["h1", "h1"], "h1", None, [1], ["h1", None]])
def test_packet_errors_propagate(heldout):
    with pytest.raises(ValueError):
        panel.report(RECORDS, heldout)
    with pytest.raises(ValueError):
        panel.report(RECORDS, heldout, [])


def test_reviews_anywhere_in_a_selected_passage_are_rejected():
    sibling = make_record("h1b", "p1", "PART_OF", reviews=[REVIEW])
    with pytest.raises(ValueError):
        panel.report(RECORDS + [sibling], HELDOUT)
    with pytest.raises(ValueError):
        panel.report(RECORDS + [sibling], ["h1"], [])
    # A different selected passage is unaffected by an unrelated reviewed passage.
    assert panel.report(RECORDS + [sibling], ["h2"])["packet"][0]["id"] == "h2"


def test_a_reviewed_heldout_record_is_rejected_even_without_ratings():
    records = [make_record("h1", "p1", "CAUSES", reviews=[REVIEW])]
    with pytest.raises(ValueError):
        panel.report(records, ["h1"])


@pytest.mark.parametrize("bad", [
    AGREE[:-1],                                                     # incomplete pair
    [],                                                             # no ratings for a nonempty packet
    AGREE + [dict(AGREE[0], reviewer="Ev")],                        # third reviewer / duplicate item rater
    [dict(r, label="maybe") for r in AGREE],
    [dict(r, id="outside") for r in AGREE],
    [dict(r, note=" ") for r in AGREE],
    ["not a dict"],
    ratings({"h1": ("valid", "valid"), "h2": ("valid", "valid"), "h3": ("valid", "valid")}, ("Cy", "Cy")),
])
def test_score_validation_is_preserved(bad):
    with pytest.raises(ValueError):
        panel.report(RECORDS, HELDOUT, bad)


def test_reviewer_pair_must_match_across_items_in_every_breakdown():
    mixed = ratings({"h1": ("valid", "valid"), "h2": ("valid", "valid")}) + [
        dict(id="h3", reviewer="Cy", label="valid", note="n"), dict(id="h3", reviewer="Zed", label="valid", note="n")]
    with pytest.raises(ValueError):
        panel.report(RECORDS, HELDOUT, mixed)


def test_inputs_are_not_mutated_and_output_is_fresh():
    records, heldout, rate = copy.deepcopy(RECORDS), list(HELDOUT), copy.deepcopy(AGREE)
    result = panel.report(records, heldout, rate)
    assert (records, heldout, rate) == (RECORDS, HELDOUT, AGREE)
    result["packet"][0]["quote"] = "changed"
    assert panel.report(records, heldout, rate)["packet"][0]["quote"] == "Quote h1."
