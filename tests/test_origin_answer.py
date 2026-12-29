"""Tests for research_engine.origin_answer.select using standalone records. No index, no network.

The module under test may not exist yet, so it is imported inside each test.
"""
import copy

import pytest


def select(target, records):
    from research_engine import origin_answer
    return origin_answer.select(target, records)


def record(origin, result, kind="origin", flags=None, **extra):
    """A minimal extraction record. Only the fields the selector reads are required."""
    base = dict(passage_id=f"src:{abs(hash((origin, result, kind))) % 9000 + 1}-1", source_id="src",
                quote=f"From {origin} proceeds {result}.", predicate="proceeds", origin=origin, result=result,
                kind=kind, speaker=None, speech=None, flags=list(flags or []))
    base.update(extra)
    return base


def roles(report):
    return [(r["role"], r["interpretation"]) for r in report["records"]]


def test_empty_records_return_the_bare_report():
    assert select("consciousness", []) == dict(target="consciousness", proposed=[], records=[])
    assert select(None, []) == dict(target=None, proposed=[], records=[])


def test_report_has_exactly_target_proposed_and_records():
    report = select("consciousness", [record("Consciousness", "Space")])
    assert set(report) == {"target", "proposed", "records"}
    assert report["target"] == "consciousness"
    assert report["proposed"] == ["Space"]


def test_matching_origin_proposes_the_result_with_original_spelling():
    report = select("consciousness", [record("Consciousness", "Space")])
    assert report["proposed"] == ["Space"]
    assert roles(report) == [("proposal", "unresolved")]


def test_direction_matters_only_the_origin_may_match_the_target():
    report = select("consciousness", [record("Space", "Consciousness"), record("The Understanding", "Consciousness")])
    assert report["proposed"] == []
    assert roles(report) == [("context", "unresolved")] * 2


@pytest.mark.parametrize("origin", ["CONSCIOUSNESS", "consciousness", "  Consciousness  ", "Consciousness,",
                                    "Consciousness", "consciousness."])
def test_origin_matches_the_target_after_normalization(origin):
    report = select("consciousness", [record(origin, "Space")])
    assert report["proposed"] == ["Space"]
    assert report["records"][0]["role"] == "proposal"


def test_accents_and_case_normalize_on_both_sides():
    report = select("Brahmā", [record("BRAHMA", "Creation")])
    assert report["proposed"] == ["Creation"]


@pytest.mark.parametrize("origin", ["the consciousness", "Consciousness and matter", "Consciousnesses", "Conscious"])
def test_origin_must_equal_the_target_exactly_not_contain_it(origin):
    report = select("consciousness", [record(origin, "Space")])
    assert report["proposed"] == []
    assert report["records"][0]["role"] == "context"


def test_multiword_target_matches_across_spacing_and_punctuation():
    report = select("primordial matter", [record("Primordial\nMatter", "Existences"),
                                          record("primordial  matter,", "Wind")])
    assert report["proposed"] == ["Existences", "Wind"]


def test_duplicates_are_removed_by_normalization_in_first_seen_order_and_all_records_stay():
    records = [record("Consciousness", "Space"), record("consciousness", "Wind"), record("Consciousness", "space."),
               record("Consciousness", " SPACE "), record("Consciousness", "Wind!"), record("Consciousness", "Heat")]
    report = select("consciousness", records)
    assert report["proposed"] == ["Space", "Wind", "Heat"]
    assert len(report["records"]) == 6
    assert [r["role"] for r in report["records"]] == ["proposal"] * 6
    assert [r["result"] for r in report["records"]] == [r["result"] for r in records]


def test_first_normalized_occurrence_is_skipped_when_flagged_and_a_later_one_is_used():
    records = [record("Consciousness", "Space", flags=["question"]), record("Consciousness", "space")]
    report = select("consciousness", records)
    assert report["proposed"] == ["space"]
    assert [r["role"] for r in report["records"]] == ["context", "proposal"]


@pytest.mark.parametrize("flag", ["question", "objection", "negative", "uncertain", "ambiguous", "ineligible"])
def test_any_flag_blocks_a_proposal_but_keeps_the_record(flag):
    report = select("consciousness", [record("Consciousness", "Space", flags=[flag])])
    assert report["proposed"] == []
    assert roles(report) == [("context", "unresolved")]
    assert report["records"][0]["flags"] == [flag]


def test_combined_flags_block_a_proposal():
    flags = ["question", "negative", "uncertain"]
    report = select("consciousness", [record("Consciousness", "Space", flags=flags)])
    assert report["proposed"] == [] and report["records"][0]["role"] == "context"
    assert report["records"][0]["flags"] == flags


def test_production_records_are_wording_and_never_proposals():
    report = select("fire", [record("Fire", "Light", kind="production")])
    assert report["proposed"] == []
    assert roles(report) == [("context", "wording")]


def test_origin_kind_is_unresolved_and_every_other_kind_is_wording():
    report = select("fire", [record("Fire", "Light", kind="origin"), record("Fire", "Heat", kind="production"),
                             record("Fire", "Smoke", kind="other")])
    assert [r["interpretation"] for r in report["records"]] == ["unresolved", "wording", "wording"]
    assert [r["role"] for r in report["records"]] == ["proposal", "context", "context"]
    assert report["proposed"] == ["Light"]


@pytest.mark.parametrize("target", [None, ""])
def test_falsy_target_abstains_but_still_labels_records(target):
    report = select(target, [record("Consciousness", "Space"), record("Fire", "Light", kind="production")])
    assert report["target"] == target
    assert report["proposed"] == []
    assert roles(report) == [("context", "unresolved"), ("context", "wording")]


@pytest.mark.parametrize("result", ["", "   ", "...", "\n", "—", "?!"])
def test_empty_normalized_result_is_not_a_proposal(result):
    report = select("consciousness", [record("Consciousness", result)])
    assert report["proposed"] == []
    assert report["records"][0]["role"] == "context"


@pytest.mark.parametrize("result", ["Consciousness", "consciousness.", "CONSCIOUSNESS", " consciousness "])
def test_result_equal_to_the_target_is_excluded(result):
    report = select("consciousness", [record("Consciousness", result)])
    assert report["proposed"] == []
    assert report["records"][0]["role"] == "context"


def test_no_match_is_an_abstention_with_every_record_kept():
    records = [record("Space", "Wind"), record("Wind", "Heat"), record("Fire", "Light", kind="production")]
    report = select("consciousness", records)
    assert report["proposed"] == []
    assert len(report["records"]) == 3
    assert all(r["role"] == "context" for r in report["records"])


def test_records_keep_input_order_and_every_original_field():
    records = [record("Space", "Wind", speaker="A", start=3, end=9, checks=dict(quote_start=5)),
               record("Consciousness", "Space", speaker="B", speech=dict(start=1, end=2, cue="B said", line=4)),
               record("Fire", "Light", kind="production", flags=["negative"])]
    original = copy.deepcopy(records)
    report = select("consciousness", records)
    for out, source in zip(report["records"], original):
        assert {k: v for k, v in out.items() if k not in ("role", "interpretation")} == source
        assert set(out) - set(source) == {"role", "interpretation"}


def test_inputs_are_not_modified_and_outputs_are_copies():
    records = [record("Consciousness", "Space", speech=dict(start=1, end=2, cue=None, line=None)),
               record("Space", "Wind", flags=["objection"])]
    snapshot = copy.deepcopy(records)
    report = select("consciousness", records)
    assert records == snapshot
    assert all("role" not in r and "interpretation" not in r for r in records)
    assert report["records"][0] is not records[0]
    report["records"][0]["speech"]["cue"] = "changed"
    report["records"][0]["flags"].append("x")
    report["proposed"].append("Extra")
    assert records == snapshot
    assert select("consciousness", records)["proposed"] == ["Space"]


def test_empty_records_do_not_alias_the_input_list():
    records = []
    report = select("consciousness", records)
    report["records"].append("x")
    report["proposed"].append("y")
    assert records == []
    assert select("consciousness", records) == dict(target="consciousness", proposed=[], records=[])


def test_no_record_confers_reviewer_approval():
    report = select("consciousness", [record("Consciousness", "Space")])
    extra = set(report["records"][0]) - set(record("Consciousness", "Space"))
    assert extra == {"role", "interpretation"}
    assert report["records"][0]["interpretation"] != "approved"
    assert "review_status" not in report["records"][0] and "reviews" not in report["records"][0]


def test_roles_are_only_proposal_or_context_and_interpretations_only_unresolved_or_wording():
    records = [record(o, r, kind=k, flags=f) for o in ("Consciousness", "Space") for r in ("Wind", "")
               for k in ("origin", "production") for f in ([], ["negative"])]
    report = select("consciousness", records)
    assert {r["role"] for r in report["records"]} == {"proposal", "context"}
    assert {r["interpretation"] for r in report["records"]} == {"unresolved", "wording"}
    # Only unflagged origin records with a nonempty result qualify.
    assert [r["role"] for r in report["records"]].count("proposal") == 1
    assert report["proposed"] == ["Wind"]


def test_select_is_deterministic():
    records = [record("Consciousness", "Space"), record("Consciousness", "Wind")]
    assert select("consciousness", records) == select("consciousness", records)
