"""groups.components: same-provenance transitive line-range overlap, with synthetic literal passages."""
import copy
import random

import pytest

PROVENANCE = dict(source_id="src", work="Work", edition="Ed", translator="Tr")


def row(pid, start, end, **changes):
    item = dict(id=pid, line_start=start, line_end=end, **PROVENANCE)
    item.update(changes)
    return item


def components(passages):
    from research_engine import groups

    return groups.components(passages)


def mapping(*rows):
    return {item["id"]: item for item in rows}


def test_empty_input_returns_empty_mapping():
    assert components({}) == {}


def test_every_pid_is_mapped_and_a_lone_row_is_its_own_singleton():
    result = components(mapping(row("a", 1, 3)))
    assert result == {"a": ("a",)}
    assert isinstance(result["a"], tuple)


def test_overlapping_ranges_share_one_sorted_tuple_including_self():
    result = components(mapping(row("b", 2, 6), row("a", 5, 9)))
    assert result == {"a": ("a", "b"), "b": ("a", "b")}


def test_tuple_is_sorted_by_pid_not_by_line_order():
    result = components(mapping(row("z", 1, 5), row("a", 5, 9), row("m", 9, 10)))
    assert result == dict.fromkeys("zam", ("a", "m", "z"))


def test_touching_ranges_that_share_a_line_join():
    assert components(mapping(row("a", 1, 3), row("b", 3, 5))) == dict.fromkeys("ab", ("a", "b"))


def test_adjacent_ranges_never_join():
    result = components(mapping(row("a", 1, 3), row("b", 4, 6)))
    assert result == {"a": ("a",), "b": ("b",)}


def test_transitive_chain_joins_but_stops_at_the_first_gap_and_adjacency():
    rows = mapping(row("a", 1, 3), row("b", 3, 5), row("c", 5, 7), row("d", 8, 9), row("e", 11, 12))
    result = components(rows)
    assert result["a"] == result["b"] == result["c"] == ("a", "b", "c")
    assert result["d"] == ("d",) and result["e"] == ("e",)


def test_nested_ranges_use_the_running_maximum_end():
    rows = mapping(row("a", 1, 10), row("b", 2, 3), row("c", 5, 6), row("d", 10, 12), row("e", 13, 14))
    result = components(rows)
    assert result["a"] == result["b"] == result["c"] == result["d"] == ("a", "b", "c", "d")
    assert result["e"] == ("e",)


def test_a_range_nested_in_a_long_range_does_not_close_the_component():
    rows = mapping(row("a", 1, 100), row("b", 2, 3), row("c", 50, 60), row("d", 99, 101))
    assert set(components(rows).values()) == {("a", "b", "c", "d")}


def test_identical_ranges_join():
    assert components(mapping(row("a", 4, 4), row("b", 4, 4))) == dict.fromkeys("ab", ("a", "b"))


def test_input_order_is_irrelevant():
    rows = [row("p%d" % n, start, end) for n, (start, end) in enumerate(
        [(1, 4), (3, 8), (8, 9), (11, 11), (12, 20), (13, 14), (30, 31), (31, 31)])]
    expected = components(mapping(*rows))
    assert expected["p0"] == ("p0", "p1", "p2")
    assert expected["p3"] == ("p3",) and expected["p4"] == expected["p5"] == ("p4", "p5")
    assert expected["p6"] == expected["p7"] == ("p6", "p7")
    generator = random.Random(7)
    for _ in range(10):
        shuffled = rows[:]
        generator.shuffle(shuffled)
        result = components(mapping(*shuffled))
        assert result == expected
        assert sorted(result) == sorted(expected)


@pytest.mark.parametrize("field", ["source_id", "work", "edition", "translator"])
def test_overlap_across_different_provenance_never_joins(field):
    result = components(mapping(row("a", 1, 5), row("b", 3, 8, **{field: "Other"}), row("c", 4, 6)))
    assert result["a"] == result["c"] == ("a", "c")
    assert result["b"] == ("b",)


@pytest.mark.parametrize("bad", [
    dict(source_id=None), dict(source_id=""), dict(source_id="   "), dict(source_id=7),
    dict(work=None), dict(work=" "), dict(edition=""), dict(edition=["Ed"]), dict(translator=" \t"),
    dict(line_start=None), dict(line_start="1"), dict(line_start=1.0), dict(line_start=True),
    dict(line_end=None), dict(line_end="5"), dict(line_end=5.0), dict(line_end=True),
    dict(line_start=0), dict(line_start=-3), dict(line_start=6, line_end=5),
])
def test_invalid_provenance_or_bounds_yield_singletons_and_never_join_valid_rows(bad):
    rows = mapping(row("a", 1, 5), row("bad", 2, 5, **bad), row("c", 4, 9))
    result = components(rows)
    assert result["bad"] == ("bad",)
    assert result["a"] == result["c"] == ("a", "c")


@pytest.mark.parametrize("field", ["source_id", "work", "edition", "translator", "line_start", "line_end"])
def test_missing_field_yields_singleton(field):
    broken = row("bad", 1, 5)
    del broken[field]
    result = components(mapping(row("a", 1, 5), broken))
    assert result == {"a": ("a",), "bad": ("bad",)}


def test_two_invalid_rows_with_identical_ranges_stay_separate():
    result = components(mapping(row("x", 1, 5, work=""), row("y", 1, 5, work="")))
    assert result == {"x": ("x",), "y": ("y",)}


def test_rows_are_not_mutated_and_result_is_independent_of_them():
    rows = mapping(row("a", 1, 5), row("b", 5, 6), row("c", 0, 2), row("d", 9, 9, work=""))
    before = copy.deepcopy(rows)
    components(rows)
    assert rows == before
    assert list(rows) == list(before)
