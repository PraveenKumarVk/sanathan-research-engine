"""Milestone 1: development scoring on tiny synthetic cases."""
import copy
import re

import pytest

MISMATCH = re.escape("Development cases do not align")
ZERO = dict(found=0, expected=0, counter_found=0, counter_expected=0, duplicates=0, abstentions=0)
ROW_KEYS = {"id", "ids", "proposed", "gained", "lost", "missing", "found", "expected", "counter_found",
            "counter_expected", "duplicates", "abstentions"}


def score(cases, runs, previous):
    from research_engine import origin_metrics
    return origin_metrics.score(cases, runs, previous)


def case(identifier, question, expected=(), counter=()):
    return dict(id=identifier, topic="t", question=question, expected_ids=list(expected), alternatives=[],
                counter_ids=list(counter), uncertainty="u", status="provisional")


def run(question, ids, proposed=None, origins=True):
    analysis = {}
    if origins:
        analysis["origins"] = dict(target="t", proposed=[] if proposed is None else list(proposed), records=[])
    return dict(request=dict(question=question, limit=5, work=None, reference=None, follow=0),
                evidence=[dict(passage=dict(id=pid, work="W"), quote="q", found_by=["question"]) for pid in ids],
                analysis=analysis)


def before(identifier, ids):
    return dict(id=identifier, conclusion="c", ids=list(ids), proposed=[], clauses={})


# --- empty input ------------------------------------------------------------------------------------------------

def test_empty_aligned_inputs_give_empty_rows_and_six_zero_totals():
    assert score([], [], []) == dict(cases=[], totals=ZERO)


def test_the_totals_have_exactly_the_six_documented_keys():
    result = score([case("A1", "q1")], [run("q1", [])], [before("A1", [])])
    assert set(result) == {"cases", "totals"} and set(result["totals"]) == set(ZERO)


# --- one case, every field --------------------------------------------------------------------------------------

def test_one_case_reports_every_field():
    cases = [case("A1", "Q one?", expected=["e1", "e2", "e3"], counter=["c1"])]
    runs = [run("Q one?", ["e2", "e1", "e1", "c1", "z9"], proposed=["Space"])]
    previous = [before("A1", ["e1", "x1", "e3"])]
    result = score(cases, runs, previous)
    assert result["cases"] == [dict(
        id="A1", ids=["e2", "e1", "e1", "c1", "z9"], proposed=["Space"], gained=["e2"], lost=["e3"],
        missing=["e3"], found=2, expected=3, counter_found=1, counter_expected=1, duplicates=1, abstentions=0)]
    assert result["totals"] == dict(found=2, expected=3, counter_found=1, counter_expected=1, duplicates=1,
                                    abstentions=0)
    assert set(result["cases"][0]) == ROW_KEYS


def test_ids_follow_the_evidence_order_not_the_label_order():
    cases = [case("A1", "q", expected=["e1", "e2"])]
    result = score(cases, [run("q", ["e2", "z", "e1"])], [before("A1", [])])
    assert result["cases"][0]["ids"] == ["e2", "z", "e1"]


def test_gained_lost_and_missing_follow_label_order():
    cases = [case("A1", "q", expected=["e3", "e1", "e2", "e4"])]
    previous = [before("A1", ["e4", "e2"])]
    result = score(cases, [run("q", ["e1", "e2", "e3"])], previous)
    row = result["cases"][0]
    assert row["gained"] == ["e3", "e1"] and row["lost"] == ["e4"] and row["missing"] == ["e4"]
    result = score(cases, [run("q", ["e2", "e1", "e3"])], [before("A1", [])])
    assert result["cases"][0]["gained"] == ["e3", "e1", "e2"] and result["cases"][0]["missing"] == ["e4"]


def test_a_hit_in_both_runs_is_neither_gained_nor_lost():
    cases = [case("A1", "q", expected=["e1"])]
    row = score(cases, [run("q", ["e1"])], [before("A1", ["e1"])])["cases"][0]
    assert (row["gained"], row["lost"], row["missing"], row["found"]) == ([], [], [], 1)


def test_missing_covers_every_currently_absent_expected_id():
    cases = [case("A1", "q", expected=["e1", "e2", "e3"])]
    row = score(cases, [run("q", ["e2"])], [before("A1", ["e3"])])["cases"][0]
    assert row["missing"] == ["e1", "e3"] and row["lost"] == ["e3"] and row["gained"] == ["e2"]


def test_only_expected_ids_decide_gains_and_losses():
    cases = [case("A1", "q", expected=["e1"], counter=["c1"])]
    row = score(cases, [run("q", ["c1", "z"])], [before("A1", ["e1", "y"])])["cases"][0]
    assert row["gained"] == [] and row["lost"] == ["e1"] and row["counter_found"] == 1 and row["found"] == 0


def test_found_counts_distinct_expected_hits_and_duplicates_count_repeats():
    cases = [case("A1", "q", expected=["e1", "e2"], counter=["c1"])]
    row = score(cases, [run("q", ["e1", "e1", "e1", "c1", "c1", "z"])], [before("A1", [])])["cases"][0]
    assert (row["found"], row["expected"], row["counter_found"], row["counter_expected"], row["duplicates"]) == (
        1, 2, 1, 1, 3)


def test_counter_hits_are_separate_from_expected_hits():
    cases = [case("A1", "q", expected=["e1"], counter=["c1", "c2"])]
    row = score(cases, [run("q", ["c1", "c2"])], [before("A1", [])])["cases"][0]
    assert (row["found"], row["counter_found"], row["counter_expected"]) == (0, 2, 2)


def test_expected_and_counter_expected_are_label_list_lengths():
    cases = [case("A1", "q", expected=["e1", "e2", "e3", "e4"], counter=["c1", "c2", "c3"])]
    row = score(cases, [run("q", [])], [before("A1", [])])["cases"][0]
    assert (row["expected"], row["counter_expected"], row["found"], row["counter_found"]) == (4, 3, 0, 0)


# --- abstentions and proposals ----------------------------------------------------------------------------------

def test_an_empty_proposal_counts_as_an_abstention():
    row = score([case("A1", "q")], [run("q", [], proposed=[])], [before("A1", [])])["cases"][0]
    assert row["proposed"] == [] and row["abstentions"] == 1


def test_a_nonempty_proposal_is_not_an_abstention_and_is_copied():
    runs = [run("q", [], proposed=["Space", "Wind"])]
    row = score([case("A1", "q")], runs, [before("A1", [])])["cases"][0]
    assert row["proposed"] == ["Space", "Wind"] and row["abstentions"] == 0
    row["proposed"].append("changed")
    assert runs[0]["analysis"]["origins"]["proposed"] == ["Space", "Wind"]


def test_a_missing_origins_section_gives_an_empty_proposal_and_an_abstention():
    row = score([case("A1", "q")], [run("q", [], origins=False)], [before("A1", [])])["cases"][0]
    assert row["proposed"] == [] and row["abstentions"] == 1


# --- several cases and totals -----------------------------------------------------------------------------------

def test_totals_sum_the_six_counts_in_case_order():
    cases = [case("A1", "q1", expected=["e1", "e2"], counter=["c1"]), case("A2", "q2"),
             case("A3", "q3", expected=["f1"], counter=["d1", "d2"])]
    runs = [run("q1", ["e1", "e1", "c1"], proposed=["Space"]), run("q2", [], origins=False),
            run("q3", ["f1", "d1", "d2", "d2"], proposed=["Wind"])]
    previous = [before("A1", ["e2"]), before("A2", []), before("A3", [])]
    result = score(cases, runs, previous)
    assert [row["id"] for row in result["cases"]] == ["A1", "A2", "A3"]
    assert result["totals"] == dict(found=2, expected=3, counter_found=3, counter_expected=3, duplicates=2,
                                    abstentions=1)
    for key, value in result["totals"].items():
        assert value == sum(row[key] for row in result["cases"]) and type(value) is int


def test_a_case_with_no_labels_and_no_evidence_is_all_zero_except_the_abstention():
    row = score([case("A1", "q")], [run("q", [])], [before("A1", [])])["cases"][0]
    assert row == dict(id="A1", ids=[], proposed=[], gained=[], lost=[], missing=[], found=0, expected=0,
                       counter_found=0, counter_expected=0, duplicates=0, abstentions=1)


def test_the_previous_snapshot_may_carry_extra_fields():
    previous = [dict(before("A1", ["e1"]), anything="x", clauses={"e1": []})]
    row = score([case("A1", "q", expected=["e1"])], [run("q", ["e1"])], previous)["cases"][0]
    assert row["lost"] == [] and row["found"] == 1


# --- alignment --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cases,runs,previous", [
    ([case("A1", "q")], [], [before("A1", [])]),
    ([case("A1", "q")], [run("q", [])], []),
    ([], [run("q", [])], [before("A1", [])]),
    ([case("A1", "q"), case("A2", "r")], [run("q", [])], [before("A1", []), before("A2", [])]),
    ([case("A1", "q")], [run("q", []), run("r", [])], [before("A1", [])]),
    ([case("A1", "q")], [run("q", [])], [before("A1", []), before("A2", [])]),
])
def test_unequal_lengths_are_rejected(cases, runs, previous):
    with pytest.raises(ValueError, match=MISMATCH):
        score(cases, runs, previous)


def test_a_previous_id_that_differs_is_rejected():
    with pytest.raises(ValueError, match=MISMATCH):
        score([case("A1", "q")], [run("q", [])], [before("B1", [])])


def test_a_study_question_that_differs_is_rejected():
    with pytest.raises(ValueError, match=MISMATCH):
        score([case("A1", "q")], [run("other", [])], [before("A1", [])])


def test_the_question_must_match_exactly():
    with pytest.raises(ValueError, match=MISMATCH):
        score([case("A1", "What flows?")], [run("what flows?", [])], [before("A1", [])])


def test_a_swapped_order_is_rejected():
    cases = [case("A1", "q"), case("A2", "r")]
    previous = [before("A1", []), before("A2", [])]
    with pytest.raises(ValueError, match=MISMATCH):
        score(cases, [run("r", []), run("q", [])], previous)
    with pytest.raises(ValueError, match=MISMATCH):
        score(cases, [run("q", []), run("r", [])], list(reversed(previous)))


def test_the_error_message_is_exact():
    with pytest.raises(ValueError) as caught:
        score([case("A1", "q")], [], [])
    assert str(caught.value) == "Development cases do not align"


def test_a_late_mismatch_gives_no_partial_result():
    cases = [case("A1", "q"), case("A2", "r")]
    with pytest.raises(ValueError, match=MISMATCH):
        score(cases, [run("q", []), run("x", [])], [before("A1", []), before("A2", [])])


# --- purity -----------------------------------------------------------------------------------------------------

def test_inputs_are_not_modified_and_results_are_fresh():
    cases = [case("A1", "q", expected=["e1", "e2"], counter=["c1"])]
    runs = [run("q", ["e1", "c1", "e1"], proposed=["Space"])]
    previous = [before("A1", ["e2"])]
    snapshot = copy.deepcopy((cases, runs, previous))
    first = score(cases, runs, previous)
    first["cases"][0]["ids"].append("junk")
    first["cases"][0]["gained"].clear()
    first["totals"]["found"] = 99
    assert (cases, runs, previous) == snapshot
    again = score(cases, runs, previous)
    assert again["cases"][0]["ids"] == ["e1", "c1", "e1"] and again["totals"]["found"] == 1


def test_the_result_is_json_serialisable_and_deterministic():
    import json
    cases = [case("A1", "q", expected=["e1"])]
    args = (cases, [run("q", ["e1"], proposed=["Space"])], [before("A1", [])])
    assert json.dumps(score(*args), sort_keys=True) == json.dumps(score(*args), sort_keys=True)
