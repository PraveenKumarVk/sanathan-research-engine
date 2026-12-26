"""T11: traces.trace appends three-step paths with evidence (literal edges and records)."""
import copy

import pytest

from research_engine import traces

QUOTES = {1: "Attraction grows into desire.", 2: "Desire flames to passion.", 3: "Passion breeds recklessness.",
          4: "Recklessness ruins memory."}


def make_record(i, subject, obj, relation="CAUSES", status="confirmed", effective_id=None, speaker=None):
    vote = dict(id=f"r{i}", quote=QUOTES[i], reviewer="Amy", school="Advaita", decision="confirm")
    effective = None if status != "confirmed" else dict(
        id=effective_id or f"e{i}", subject=subject, relation=relation, object=obj)
    return dict(id=f"r{i}", quote=QUOTES[i], reference=f"1.{i}", speaker=speaker, reviews=[vote],
                review_status=status, effective=effective, school="Advaita", decision="accept",
                subject=subject, object=obj, relation=relation, passage_id=f"p{i}")


def make_edge(i, subject, obj, relation="CAUSES", status="confirmed", passage=None):
    return dict(id=f"e{i}", original_id=f"r{i}", source_id="src", passage_id=passage or f"p{i}",
                relation=relation, review_status=status, school="Advaita", subject=subject, object=obj)


NAMES = ["entity:attraction", "entity:desire", "entity:passion", "entity:recklessness", "entity:ruin"]


def world(relation="CAUSES", n=3):
    edges = [make_edge(i, NAMES[i - 1], NAMES[i], relation) for i in range(1, n + 1)]
    records = [make_record(i, NAMES[i - 1], NAMES[i], relation) for i in range(1, n + 1)]
    return edges, records


def evidence(record):
    return dict(original_id=record["id"], quote=record["quote"], reference=record["reference"],
                speaker=record["speaker"], reviews=record["reviews"], effective=record["effective"])


def test_empty_edges_give_empty_list():
    assert traces.trace([], []) == []
    assert traces.trace([], [make_record(1, "a", "b")]) == []


def test_causal_chain_adds_causal_path_with_ordered_evidence():
    edges, records = world("CAUSES")
    out = traces.trace(edges, records)
    assert [p["steps"] for p in out] == [["e1"], ["e1", "e2", "e3"], ["e2"], ["e3"]]
    path = out[1]
    assert (path["relation"], path["subject"], path["object"]) == ("CAUSAL_PATH", NAMES[0], NAMES[3])
    assert path["passages"] == ["p1", "p2", "p3"] and path["source_id"] == "src" and path["school"] == "Advaita"
    assert path["evidence"] == [evidence(r) for r in records]
    assert all(p["relation"] == "CAUSES" for p in (out[0], out[2], out[3]))
    assert not any(p["relation"] == "CAUSES" and len(p["steps"]) > 1 for p in out)


def test_temporal_chain_gives_two_step_and_three_step_proofs_sorted_by_steps():
    edges, records = world("PRECEDES")
    out = traces.trace(edges, records)
    assert [p["steps"] for p in out] == [["e1"], ["e1", "e2"], ["e1", "e2", "e3"], ["e2"], ["e2", "e3"], ["e3"]]
    assert out[2]["relation"] == "PRECEDES" and out[2]["object"] == NAMES[3]
    assert [len(p["evidence"]) for p in out] == [len(p["steps"]) for p in out]
    assert out[2]["evidence"][1]["quote"] == QUOTES[2]


def test_combined_proofs_are_sorted_by_steps_even_with_unsorted_input():
    edges, records = world("CAUSES", 4)
    out = traces.trace(list(reversed(edges)), list(reversed(records)))
    got = [p["steps"] for p in out]
    assert got == sorted(got)
    assert ["e1", "e2", "e3"] in got and ["e2", "e3", "e4"] in got


def test_mixed_relation_chain_has_no_three_step_path():
    edges, records = world("CAUSES")
    edges[2]["relation"] = "PRECEDES"
    records[2]["effective"]["relation"] = "PRECEDES"
    out = traces.trace(edges, records)
    assert all(len(p["steps"]) < 3 for p in out)


def test_unconfirmed_edge_blocks_path_but_other_proofs_remain():
    edges, records = world("CAUSES")
    edges[1]["review_status"] = "disputed"
    records[1] = make_record(2, NAMES[1], NAMES[2], status="disputed")
    out = traces.trace(edges, records)
    assert [p["steps"] for p in out] == [["e1"], ["e3"]]


def test_duplicate_identical_edges_do_not_duplicate_paths():
    edges, records = world("CAUSES")
    out = traces.trace(edges + copy.deepcopy(edges), records)
    assert [p["steps"] for p in out].count(["e1", "e2", "e3"]) == 1
    assert out == traces.trace(edges, records)


def test_duplicate_proofs_via_alternative_paths_are_distinct():
    edges, records = world("CAUSES")
    edges.append(make_edge(5, NAMES[0], "entity:other"))
    edges.append(make_edge(6, "entity:other", NAMES[2]))
    records.append(make_record(4, NAMES[0], "entity:other"))
    records[-1]["id"] = "r5"
    records[-1]["effective"]["id"] = "e5"
    records.append(make_record(4, "entity:other", NAMES[2]))
    records[-1]["id"] = "r6"
    records[-1]["effective"]["id"] = "e6"
    edges[-2]["original_id"], edges[-1]["original_id"] = "r5", "r6"
    out = traces.trace(edges, records)
    paths = [p for p in out if p["relation"] == "CAUSAL_PATH"]
    assert [p["steps"] for p in paths] == [["e1", "e2", "e3"], ["e5", "e6", "e3"]]
    assert all(p["subject"] == NAMES[0] and p["object"] == NAMES[3] for p in paths)


def test_conflicting_duplicate_edge_ids_raise():
    edges, records = world("CAUSES")
    other = copy.deepcopy(edges[0])
    other["object"] = "entity:else"
    with pytest.raises(ValueError):
        traces.trace(edges + [other], records)


def test_unknown_relation_raises():
    edges, records = world("CAUSES")
    edges[0]["relation"] = "CAUSAL_PATH"
    with pytest.raises(ValueError):
        traces.trace(edges, records)


def test_evidence_inconsistencies_raise_for_path_steps():
    for mutate in (
        lambda e, r: r.pop(1),
        lambda e, r: r.__setitem__(1, make_record(2, NAMES[1], NAMES[2], status="unreviewed")),
        lambda e, r: r[1].__setitem__("effective", None),
        lambda e, r: r[2]["effective"].__setitem__("id", "other"),
        lambda e, r: e[1].__setitem__("original_id", "missing"),
    ):
        edges, records = world("CAUSES")
        mutate(edges, records)
        with pytest.raises(ValueError):
            traces.trace(edges, records)


def test_corrected_effective_id_is_the_step_id():
    edges, records = world("CAUSES")
    edges[1]["id"] = "corrected"
    records[1]["effective"]["id"] = "corrected"
    out = traces.trace(edges, records)
    assert ["e1", "corrected", "e3"] in [p["steps"] for p in out]
    path = [p for p in out if len(p["steps"]) == 3][0]
    assert path["evidence"][1]["original_id"] == "r2" and path["evidence"][1]["effective"]["id"] == "corrected"


def test_speaker_and_review_evidence_are_deep_copied():
    edges, records = world("CAUSES")
    records[0]["speaker"] = "Krishna"
    out = traces.trace(edges, records)
    path = [p for p in out if len(p["steps"]) == 3][0]
    assert path["evidence"][0]["speaker"] == "Krishna"
    path["evidence"][0]["reviews"][0]["school"] = "changed"
    path["evidence"][0]["effective"]["subject"] = "changed"
    assert records[0]["reviews"][0]["school"] == "Advaita" and records[0]["effective"]["subject"] == NAMES[0]


def test_inputs_are_not_mutated_and_output_is_deterministic():
    edges, records = world("CAUSES", 4)
    before = copy.deepcopy((edges, records))
    first = traces.trace(edges, records)
    assert (edges, records) == before
    assert first == traces.trace(copy.deepcopy(edges), copy.deepcopy(records))


def test_path_requires_three_distinct_passages():
    edges, records = world("CAUSES")
    edges[2]["passage_id"] = edges[0]["passage_id"]
    out = traces.trace(edges, records)
    assert all(len(p["steps"]) < 3 for p in out)
