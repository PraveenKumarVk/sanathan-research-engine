"""python3 -m research_engine.field_validation RUN RESERVE RATINGS MISSED over synthetic JSON files in tmp_path."""
import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INDEX = dict(passages=4, tokenizer="synthetic", input_sha256={"manifest.json": "0" * 64})
PACKET_FIELDS = ("id", "quote", "source_id", "passage_id", "reference", "edition", "attribution", "subject",
                 "relation", "object")


def passage(pid, start, end, **changes):
    row = dict(id=pid, source_id="src", work="Work", edition="Ed", translator="Tr", line_start=start, line_end=end,
               reference="1." + pid, text="text " + pid, quality_flags=[])
    row.update(changes)
    return row


def record(rid, pid, relation="CAUSES", decision="accept", **changes):
    item = dict(id=rid, passage_id=pid, source_id="src", work="Work", reference="1." + pid, edition="Ed",
                attribution="Tr", quote="Quote " + rid, subject="S" + rid if decision == "accept" else None,
                relation=relation, object="O" + rid if decision == "accept" else None, decision=decision,
                reviews=[], review_status="unreviewed", school="")
    item.update(changes)
    return item


def packet_item(item):
    return {field: item[field] for field in PACKET_FIELDS}


def digest(index):
    return hashlib.sha256(json.dumps(index, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def rate(rid, first, second):
    return [dict(id=rid, reviewer=name, label=label, note="note " + rid) for name, label in (("Ann", first), ("Ben", second))]


def scenario():
    """pA and pB overlap (one component), pC is outside the sample; rows rA1/rB1/rB2 are the candidates."""
    passages = {p["id"]: p for p in (passage("pA", 1, 3), passage("pB", 3, 5), passage("pC", 10, 10))}
    records = [record("rA1", "pA", "CAUSES"), record("rB1", "pB", "PRECEDES", decision="defer"),
               record("rB2", "pB", "PART_OF"), record("rC1", "pC", "CAUSES")]
    candidates = [records[1], records[0], records[2]]
    run = dict(graph=dict(index=INDEX, passages=passages, records=records),
               evaluation=dict(packet=[packet_item(item) for item in candidates]))
    reserve = dict(index_sha256=digest(INDEX), groups=[["pA", "pB"]])
    ratings = rate("rA1", "valid", "valid") + rate("rB1", "invalid", "invalid") + rate("rB2", "valid", "unsure")
    missed = [dict(id="m1", work="Work", relation="CAUSES")]
    return run, reserve, ratings, missed


def tally(**changes):
    base = dict(total=0, agreements=0, excluded=0, tp=0, fp=0, fn=0, precision=None, recall=None,
                abstentions=0, unsure=0, missed=0)
    base.update(changes)
    return base


EXPECTED = dict(
    overall=tally(total=3, agreements=2, excluded=1, tp=1, fn=1, precision=1.0, recall=0.5, abstentions=1,
                  unsure=1, missed=1),
    by_work=dict(Work=tally(total=3, agreements=2, excluded=1, tp=1, fn=1, precision=1.0, recall=0.5,
                            abstentions=1, unsure=1, missed=1)),
    by_relation=dict(
        CAUSES=tally(total=1, agreements=1, tp=1, fn=1, precision=1.0, recall=0.5, missed=1),
        PART_OF=tally(total=1, excluded=1, unsure=1),
        PRECEDES=tally(total=1, agreements=1, abstentions=1),
    ),
)


def write(directory, run, reserve, ratings, missed):
    paths = []
    for name, value in (("run", run), ("reserve", reserve), ("ratings", ratings), ("missed", missed)):
        path = directory / (name + ".json")
        path.write_text(json.dumps(value), encoding="utf-8")
        paths.append(path)
    return paths


def cli(*paths):
    env = dict(os.environ, PYTHONHASHSEED="random")
    return subprocess.run([sys.executable, "-m", "research_engine.field_validation", *map(str, paths)], cwd=ROOT,
                          capture_output=True, env=env, timeout=120)


def sorted_keys(text):
    def hook(pairs):
        keys = [key for key, _ in pairs]
        assert keys == sorted(keys), keys
        return dict(pairs)
    return json.loads(text, object_pairs_hook=hook)


def run_ok(tmp_path, run, reserve, ratings, missed):
    paths = write(tmp_path, run, reserve, ratings, missed)
    proc = cli(*paths)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    assert proc.stderr == b""
    return sorted_keys(proc.stdout.decode("utf-8")), proc


def assert_clean_failure(proc):
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 2, (proc.returncode, err)
    assert proc.stdout == b""
    assert err.strip() and "Traceback" not in err


def run_bad(tmp_path, run, reserve, ratings, missed):
    return cli(*write(tmp_path, run, reserve, ratings, missed))


# ------------------------------------------------------------------ success paths

def test_minimal_run_prints_field_metrics_summary_as_sorted_json(tmp_path):
    scores, proc = run_ok(tmp_path, *scenario())
    assert scores == EXPECTED
    assert proc.stdout.endswith(b"\n") or proc.stdout.endswith(b"}")
    assert proc.stdout.count(b"\n") <= 1


def test_output_equals_field_metrics_summarize_for_the_packet_order(tmp_path):
    from research_engine import field_metrics

    run, reserve, ratings, missed = scenario()
    ids = [item["id"] for item in run["evaluation"]["packet"]]
    expected = field_metrics.summarize(run["graph"]["records"], ids, ratings, missed)
    scores, _ = run_ok(tmp_path, run, reserve, ratings, missed)
    assert scores == json.loads(json.dumps(expected))


def test_packet_order_does_not_change_the_scores(tmp_path):
    run, reserve, ratings, missed = scenario()
    run["evaluation"]["packet"].reverse()
    scores, _ = run_ok(tmp_path, run, reserve, ratings, missed)
    assert scores == EXPECTED


def test_run_files_are_read_only_and_output_is_deterministic(tmp_path):
    paths = write(tmp_path, *scenario())
    before = [path.read_bytes() for path in paths]
    first, second = cli(*paths), cli(*paths)
    assert first.returncode == second.returncode == 0
    assert first.stdout == second.stdout
    assert [path.read_bytes() for path in paths] == before


def test_extra_packet_free_misses_only_raise_fn_and_group_counts(tmp_path):
    run, reserve, ratings, missed = scenario()
    missed = missed + [dict(id="m2", work="Other Work", relation="DEPENDS_ON")]
    scores, _ = run_ok(tmp_path, run, reserve, ratings, missed)
    assert scores["overall"]["missed"] == 2 and scores["overall"]["fn"] == 2
    assert scores["overall"]["recall"] == pytest.approx(1 / 3)
    assert list(scores["by_work"]) == ["Other Work", "Work"]
    assert scores["by_relation"]["DEPENDS_ON"] == tally(fn=1, recall=0.0, missed=1)
    assert scores["by_work"]["Other Work"] == tally(fn=1, recall=0.0, missed=1)


def test_empty_selection_and_packet_are_valid(tmp_path):
    run, reserve, ratings, missed = scenario()
    run["evaluation"]["packet"] = []
    reserve["groups"] = []
    scores, _ = run_ok(tmp_path, run, reserve, [], [])
    assert scores == dict(overall=tally(), by_relation={}, by_work={})


def test_zero_matches_in_reserved_passages_still_scores_agreed_misses(tmp_path):
    run, reserve, ratings, missed = scenario()
    run["graph"]["records"] = [item for item in run["graph"]["records"] if item["passage_id"] == "pC"]
    run["evaluation"]["packet"] = []
    missed = [dict(id="m1", work="Work", relation="CAUSES"), dict(id="m2", work="Work", relation="PART_OF")]
    scores, _ = run_ok(tmp_path, run, reserve, [], missed)
    assert scores["overall"] == tally(fn=2, recall=0.0, missed=2)
    assert list(scores["by_relation"]) == ["CAUSES", "PART_OF"]
    assert scores["by_work"] == dict(Work=tally(fn=2, recall=0.0, missed=2))


def test_reserved_group_may_be_a_singleton_and_several_groups_are_accepted(tmp_path):
    run, reserve, ratings, missed = scenario()
    reserve["groups"] = [["pA", "pB"], ["pC"]]
    run["evaluation"]["packet"] = [packet_item(item) for item in run["graph"]["records"]]
    ratings = ratings + rate("rC1", "invalid", "invalid")
    scores, _ = run_ok(tmp_path, run, reserve, ratings, missed)
    assert scores["overall"]["total"] == 4 and scores["overall"]["fp"] == 1


# ------------------------------------------------------------------ incomplete selection and outside sample

def test_a_group_that_omits_part_of_its_component_is_rejected(tmp_path):
    run, reserve, ratings, missed = scenario()
    reserve["groups"] = [["pA"]]
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


def test_a_group_that_merges_distinct_components_is_rejected(tmp_path):
    run, reserve, ratings, missed = scenario()
    reserve["groups"] = [["pA", "pB", "pC"]]
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


@pytest.mark.parametrize("groups", [[["pB", "pA"]], [[]], [["pA", "pB"], ["pA", "pB"]], [["pA", "pA", "pB"]],
                                   [["pA", "pB"], ["pB"]], [["pA", "pB", "unknown"]], [["unknown"]], [["pA", 7]],
                                   ["pA"], "pA", {"pA": "pB"}, None])
def test_invalid_group_shapes_are_rejected(tmp_path, groups):
    run, reserve, ratings, missed = scenario()
    reserve["groups"] = groups
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


def test_packet_item_outside_the_reserved_groups_is_rejected(tmp_path):
    run, reserve, ratings, missed = scenario()
    run["evaluation"]["packet"].append(packet_item(run["graph"]["records"][3]))
    ratings = ratings + rate("rC1", "valid", "valid")
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


def test_packet_missing_a_reserved_candidate_is_rejected(tmp_path):
    run, reserve, ratings, missed = scenario()
    del run["evaluation"]["packet"][0]
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


def test_packet_repeating_a_candidate_is_rejected(tmp_path):
    run, reserve, ratings, missed = scenario()
    run["evaluation"]["packet"].append(run["evaluation"]["packet"][0])
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


def test_reviewed_records_inside_the_sample_are_rejected(tmp_path):
    run, reserve, ratings, missed = scenario()
    run["graph"]["records"][0]["reviews"] = [dict(id="rA1", quote="Quote rA1", reviewer="X", school="S", decision="confirm")]
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


def test_packet_that_differs_from_panel_report_is_rejected(tmp_path):
    run, reserve, ratings, missed = scenario()
    run["evaluation"]["packet"][0]["quote"] = "Edited after the fact"
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))
    run, reserve, ratings, missed = scenario()
    run["evaluation"]["packet"][1]["extra"] = "field"
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


def test_reserve_digest_must_match_the_canonical_graph_index(tmp_path):
    run, reserve, ratings, missed = scenario()
    reserve["index_sha256"] = "f" * 64
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))
    run, reserve, ratings, missed = scenario()
    run["graph"]["index"] = dict(INDEX, passages=5)
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


def test_digest_uses_sorted_compact_utf8_without_ascii_escaping(tmp_path):
    run, reserve, ratings, missed = scenario()
    run["graph"]["index"] = {"zeta": "Kṛṣṇa — Śiva", "alpha": [1, {"b": 2, "a": 1}]}
    reserve["index_sha256"] = digest(run["graph"]["index"])
    scores, _ = run_ok(tmp_path, run, reserve, ratings, missed)
    assert scores == EXPECTED
    reserve["index_sha256"] = hashlib.sha256(json.dumps(run["graph"]["index"]).encode()).hexdigest()
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


# ------------------------------------------------------------------ invalid inputs

@pytest.mark.parametrize("mutate", [
    lambda run, reserve, ratings, missed: ratings.append(dict(id="rC1", reviewer="Ann", label="valid", note="n")),
    lambda run, reserve, ratings, missed: ratings.pop(),
    lambda run, reserve, ratings, missed: ratings.append(dict(id="rA1", reviewer="Ann", label="valid", note="dup")),
    lambda run, reserve, ratings, missed: ratings.__setitem__(0, dict(ratings[0], label="maybe")),
    lambda run, reserve, ratings, missed: ratings.__setitem__(0, dict(ratings[0], note=" ")),
    lambda run, reserve, ratings, missed: ratings.__setitem__(0, "not a rating"),
    lambda run, reserve, ratings, missed: missed.append(dict(id="m1", work="W", relation="PART_OF")),
    lambda run, reserve, ratings, missed: missed.append(dict(id="rA1", work="Work", relation="CAUSES")),
    lambda run, reserve, ratings, missed: missed.append(dict(id="rC1", work="Work", relation="CAUSES")),
    lambda run, reserve, ratings, missed: missed.append(dict(id=" ", work="Work", relation="CAUSES")),
    lambda run, reserve, ratings, missed: missed.append(dict(id="m9", work="", relation="CAUSES")),
    lambda run, reserve, ratings, missed: missed.append(dict(id="m9", work="Work", relation=3)),
    lambda run, reserve, ratings, missed: missed.append(dict(id="m9", work="Work")),
    lambda run, reserve, ratings, missed: missed.append(dict(id="m9", work="Work", relation="CAUSES", extra=1)),
    lambda run, reserve, ratings, missed: missed.append("m9"),
])
def test_invalid_ratings_or_misses_exit_two(tmp_path, mutate):
    run, reserve, ratings, missed = scenario()
    mutate(run, reserve, ratings, missed)
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))


@pytest.mark.parametrize("which, value", [
    (0, []), (0, "text"), (0, None), (0, dict(graph=None, evaluation=None)), (0, dict(graph={}, evaluation={})),
    (0, dict(evaluation=dict(packet=[]))),
    (1, []), (1, dict(index_sha256="a" * 64)), (1, dict(groups=[])), (1, None), (1, "reserve"),
    (2, dict(id="x")), (2, "ratings"), (2, None),
    (3, dict(id="x")), (3, "missed"), (3, None),
])
def test_wrong_json_shapes_exit_two(tmp_path, which, value):
    values = list(scenario())
    values[which] = value
    assert_clean_failure(cli(*write(tmp_path, *values)))


def test_run_without_evaluation_packet_or_graph_pieces_exits_two(tmp_path):
    for broken in (lambda run: run.pop("evaluation"), lambda run: run["graph"].pop("records"),
                   lambda run: run["graph"].pop("passages"), lambda run: run["graph"].pop("index"),
                   lambda run: run["evaluation"].pop("packet"),
                   lambda run: run["graph"]["passages"]["pA"].pop("source_id")):
        run, reserve, ratings, missed = scenario()
        broken(run)
        directory = tmp_path / ("case%d" % len(list(tmp_path.iterdir())))
        directory.mkdir()
        proc = cli(*write(directory, run, reserve, ratings, missed))
        assert proc.returncode == 2 and proc.stdout == b"" and proc.stderr.strip(), proc.stderr


def test_missing_provenance_in_a_passage_makes_it_a_singleton_not_an_error(tmp_path):
    run, reserve, ratings, missed = scenario()
    run["graph"]["passages"]["pB"]["edition"] = ""
    # pB is now a singleton, so the stated pA+pB group is incomplete.
    assert_clean_failure(run_bad(tmp_path, run, reserve, ratings, missed))
    reserve["groups"] = [["pA"], ["pB"]]
    scores, _ = run_ok(tmp_path, run, reserve, ratings, missed)
    assert scores == EXPECTED


def test_invalid_json_and_missing_or_unreadable_files_exit_two(tmp_path):
    paths = write(tmp_path, *scenario())
    paths[0].write_text("{not json", encoding="utf-8")
    assert_clean_failure(cli(*paths))
    paths = write(tmp_path, *scenario())
    paths[2].write_bytes(b"\xff\xfe\x00 not utf-8")
    assert_clean_failure(cli(*paths))
    paths = write(tmp_path, *scenario())
    paths[3].unlink()
    assert_clean_failure(cli(*paths))
    paths = write(tmp_path, *scenario())
    paths[1] = tmp_path
    assert_clean_failure(cli(*paths))


@pytest.mark.parametrize("count", [0, 1, 3, 5])
def test_wrong_number_of_arguments_exits_two_with_empty_stdout(tmp_path, count):
    paths = write(tmp_path, *scenario())
    proc = cli(*(paths * 2)[:count])
    assert proc.returncode == 2 and proc.stdout == b"" and proc.stderr.strip()


def test_inputs_are_not_modified_on_failure(tmp_path):
    run, reserve, ratings, missed = scenario()
    reserve["groups"] = [["pA"]]
    paths = write(tmp_path, run, reserve, ratings, missed)
    before = [path.read_bytes() for path in paths]
    assert_clean_failure(cli(*paths))
    assert [path.read_bytes() for path in paths] == before
    assert sorted(path.name for path in tmp_path.iterdir()) == ["missed.json", "ratings.json", "reserve.json", "run.json"]
