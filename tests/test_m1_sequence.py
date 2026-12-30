"""Milestone 1: chains of consecutive origin and production records, built from synthetic record dicts."""
import copy

import pytest

SPEECH = dict(start=10, end=500, cue="Kavi said", line=3)


def chains(records):
    from research_engine import origin_sequence
    return origin_sequence.chains(records)


def rec(origin, result, start, end=None, *, kind="origin", flags=(), passage="p:1-9", source="src",
        speaker="Kavi", speech="same", predicate="proceeds"):
    return dict(passage_id=passage, source_id=source, work="W", reference="R", edition="E", translator="T",
                quote=f"{origin}>{result}", start=start, end=start + 10 if end is None else end,
                sentence=f"{origin}>{result}", predicate=predicate, origin=origin, result=result, kind=kind,
                speaker=speaker, speech=copy.deepcopy(SPEECH) if speech == "same" else speech, flags=list(flags),
                checks={})


def line(*pairs, **options):
    """Records A>B, B>C, ... at consecutive, non-overlapping offsets."""
    return [rec(a, b, 20 * i, 20 * i + 15, **options) for i, (a, b) in enumerate(pairs)]


# --- empty and trivial input ------------------------------------------------------------------------------------

def test_no_records_give_no_chains():
    assert chains([]) == []


def test_a_single_link_is_not_a_chain():
    assert chains(line(("Ash", "Dust"))) == []


def test_two_unrelated_links_are_not_a_chain():
    assert chains(line(("Ash", "Dust"), ("Log", "Smoke"))) == []


# --- basic runs -------------------------------------------------------------------------------------------------

def test_consecutive_links_form_a_chain_of_zero_based_indices():
    assert chains(line(("Ash", "Dust"), ("Dust", "Clay"), ("Clay", "Brick"))) == [[0, 1, 2]]


def test_two_links_are_the_minimum_chain():
    assert chains(line(("Ash", "Dust"), ("Dust", "Clay"))) == [[0, 1]]


def test_production_and_origin_links_chain_together():
    records = [rec("Ash", "Dust", 0, 10, kind="origin"), rec("Dust", "Clay", 20, 30, kind="production",
                                                              predicate="produces"),
               rec("Clay", "Brick", 40, 50, kind="origin")]
    assert chains(records) == [[0, 1, 2]]


def test_indices_refer_to_input_positions_when_other_records_are_skipped_before_and_after():
    junk = rec("X", "X", 0, 5)
    records = [junk] + line(("Ash", "Dust"), ("Dust", "Clay")) + [rec("Q", "Z", 900, 910, kind="other")]
    assert chains(records) == [[1, 2]]


def test_touching_records_chain_when_the_previous_end_equals_the_next_start():
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 10, 20)]
    assert chains(records) == [[0, 1]]


def test_overlapping_records_do_not_chain():
    records = [rec("Ash", "Dust", 0, 11), rec("Dust", "Clay", 10, 20)]
    assert chains(records) == []


def test_records_out_of_offset_order_do_not_chain():
    records = [rec("Ash", "Dust", 50, 60), rec("Dust", "Clay", 0, 10)]
    assert chains(records) == []


# --- comparison keys --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("result,origin", [
    ("the Dust", "Dust"), ("Dust", "the Dust"), ("A Dust", "dust"), ("an Ember", "Ember"), ("The DUST", "the dust"),
    ("Dust", "DUST"), ("  Dust  ", "Dust"), ("Dust!", "Dust"), ("the Café", "Cafe"), ("Dust,", "the   Dust"),
])
def test_arguments_are_compared_after_normalising_and_removing_one_leading_article(result, origin):
    records = [rec("Ash", result, 0, 10), rec(origin, "Clay", 20, 30)]
    assert chains(records) == [[0, 1]]


@pytest.mark.parametrize("result,origin", [("the the Dust", "Dust"), ("Dust", "an the Dust"), ("the Dust", "Duster"),
                                           ("Dust", "Dust Bowl"), ("Dust", "Clay")])
def test_only_one_article_is_removed_and_nothing_else_is_fuzzy(result, origin):
    records = [rec("Ash", result, 0, 10), rec(origin, "Clay", 20, 30)]
    assert chains(records) == []


def test_articles_inside_a_name_are_kept():
    records = [rec("Ash", "Theodust", 0, 10), rec("Dust", "Clay", 20, 30)]
    assert chains(records) == []


def test_the_original_wording_is_never_altered():
    records = line(("Ash", "the Dust"), ("Dust", "an Ember"), ("ember", "Clay"))
    snapshot = copy.deepcopy(records)
    assert chains(records) == [[0, 1, 2]]
    assert records == snapshot


# --- flags, empty keys, self-links and kinds --------------------------------------------------------------------

@pytest.mark.parametrize("flag", ["question", "objection", "negative", "uncertain", "ambiguous", "ineligible"])
def test_a_flagged_record_ends_the_run_and_is_skipped(flag):
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30), rec("Clay", "Brick", 40, 50, flags=[flag]),
               rec("Brick", "Glass", 60, 70), rec("Glass", "Lens", 80, 90)]
    assert chains(records) == [[0, 1], [3, 4]]


def test_a_flagged_record_in_the_middle_breaks_a_chain_even_when_names_would_continue():
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30, flags=["negative"]),
               rec("Clay", "Brick", 40, 50)]
    assert chains(records) == []


def test_a_single_flagged_record_never_joins_either_side():
    records = [rec("Ash", "Dust", 0, 10, flags=["ambiguous"]), rec("Dust", "Clay", 20, 30),
               rec("Clay", "Brick", 40, 50)]
    assert chains(records) == [[1, 2]]


@pytest.mark.parametrize("origin,result", [("", "Clay"), ("Dust", ""), ("   ", "Clay"), ("the", "Clay"),
                                           ("Dust", "an"), ("Dust", "?!")])
def test_an_empty_key_ends_the_run_and_is_skipped(origin, result):
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30), rec(origin, result, 40, 50),
               rec("Clay", "Brick", 60, 70), rec("Brick", "Glass", 80, 90)]
    assert chains(records) == [[0, 1], [3, 4]]


def test_a_self_link_ends_the_run_and_is_skipped():
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30), rec("Clay", "the Clay", 40, 50),
               rec("Clay", "Brick", 60, 70), rec("Brick", "Glass", 80, 90)]
    assert chains(records) == [[0, 1], [3, 4]]


@pytest.mark.parametrize("kind", ["other", "question", "", None, "Origin", "PRODUCTION", "cause"])
def test_other_kinds_end_the_run_and_are_skipped(kind):
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30), rec("Clay", "Brick", 40, 50, kind=kind),
               rec("Brick", "Glass", 60, 70), rec("Glass", "Lens", 80, 90)]
    assert chains(records) == [[0, 1], [3, 4]]


# --- passage, source and speech boundaries ----------------------------------------------------------------------

def test_a_different_passage_breaks_the_chain():
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30), rec("Clay", "Brick", 40, 50, passage="p:10-19"),
               rec("Brick", "Glass", 60, 70, passage="p:10-19")]
    assert chains(records) == [[0, 1], [2, 3]]


def test_a_different_source_breaks_the_chain():
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30, source="other")]
    assert chains(records) == []


def test_a_different_speaker_breaks_the_chain():
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30, speaker="Mira")]
    assert chains(records) == []


def test_separate_speeches_by_one_speaker_break_the_chain():
    later = dict(start=600, end=900, cue="Kavi said", line=40)
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30), rec("Clay", "Brick", 620, 630, speech=later),
               rec("Brick", "Glass", 640, 650, speech=copy.deepcopy(later))]
    assert chains(records) == [[0, 1], [2, 3]]


def test_records_in_the_same_speech_chain_even_when_the_dicts_are_distinct_copies():
    records = [rec("Ash", "Dust", 0, 10), rec("Dust", "Clay", 20, 30)]
    assert records[0]["speech"] is not records[1]["speech"]
    assert chains(records) == [[0, 1]]


def test_records_with_no_speech_chain_with_each_other_but_not_with_speech():
    plain = [rec("Ash", "Dust", 0, 10, speech=None, speaker=None), rec("Dust", "Clay", 20, 30, speech=None, speaker=None)]
    assert chains(plain) == [[0, 1]]
    mixed = [rec("Ash", "Dust", 0, 10, speech=None, speaker=None), rec("Dust", "Clay", 20, 30)]
    assert chains(mixed) == []


def test_an_open_ended_speech_is_compared_by_value():
    open_speech = dict(start=10, end=None, cue="Kavi said", line=3)
    records = [rec("Ash", "Dust", 0, 10, speech=open_speech), rec("Dust", "Clay", 20, 30, speech=dict(open_speech))]
    assert chains(records) == [[0, 1]]


def test_a_new_run_can_start_in_a_later_speech_by_a_new_speaker():
    other = dict(start=700, end=900, cue="Mira said", line=50)
    records = line(("Ash", "Dust"), ("Dust", "Clay")) + [
        rec("Clay", "Brick", 700, 710, speaker="Mira", speech=other),
        rec("Brick", "Glass", 720, 730, speaker="Mira", speech=copy.deepcopy(other))]
    assert chains(records) == [[0, 1], [2, 3]]


# --- gaps, repeats and cycles -----------------------------------------------------------------------------------

def test_a_gap_in_record_order_ends_the_chain():
    records = line(("Ash", "Dust"), ("Dust", "Clay"), ("Marsh", "Reed"), ("Clay", "Brick"), ("Brick", "Glass"))
    assert chains(records) == [[0, 1], [3, 4]]


def test_a_mismatch_flushes_and_restarts_with_the_current_link():
    records = line(("Ash", "Dust"), ("Marsh", "Reed"), ("Reed", "Pond"), ("Pond", "Lake"))
    assert chains(records) == [[1, 2, 3]]


def test_the_same_link_twice_does_not_extend_itself():
    records = line(("Ash", "Dust"), ("Dust", "Clay"), ("Dust", "Clay"))
    assert chains(records) == [[0, 1]]


def test_an_exact_repeat_of_the_whole_chain_gives_two_chains():
    base = line(("Ash", "Dust"), ("Dust", "Clay"))
    again = [dict(r, start=r["start"] + 100, end=r["end"] + 100) for r in base]
    assert chains(base + again) == [[0, 1], [2, 3]]


def test_a_cycle_flushes_the_run_before_it_and_starts_again_with_the_cycle_edge():
    records = line(("Ash", "Dust"), ("Dust", "Clay"), ("Clay", "Ash"), ("Ash", "Wood"))
    assert chains(records) == [[0, 1], [2, 3]]


def test_a_cycle_that_repeats_an_inner_node_flushes_and_restarts():
    records = line(("Ash", "Dust"), ("Dust", "Clay"), ("Clay", "Dust"), ("Dust", "Wood"))
    assert chains(records) == [[0, 1], [2, 3]]


def test_a_cycle_edge_alone_is_not_a_chain():
    records = line(("Ash", "Dust"), ("Dust", "Clay"), ("Clay", "Ash"))
    assert chains(records) == [[0, 1]]


def test_a_long_run_is_cut_at_the_first_repeated_node():
    records = line(("Ash", "Dust"), ("Dust", "Clay"), ("Clay", "Brick"), ("Brick", "Dust"))
    assert chains(records) == [[0, 1, 2]]


def test_repeated_nodes_are_tracked_for_each_run_separately():
    records = line(("Ash", "Dust"), ("Dust", "Clay"), ("Clay", "Ash"), ("Ash", "Wood"), ("Wood", "Dust"),
                   ("Dust", "Ash"))
    # [0,1] then Clay>Ash repeats Ash. The new run Clay>Ash, Ash>Wood, Wood>Dust is valid. Dust>Ash repeats Ash.
    assert chains(records) == [[0, 1], [2, 3, 4]]


def test_nodes_are_compared_after_normalising_when_detecting_a_repeat():
    records = line(("Ash", "the Dust"), ("Dust", "Clay"), ("Clay", "an Ash"), ("Ash", "Wood"))
    assert chains(records) == [[0, 1], [2, 3]]


def test_the_eight_step_creation_shape_in_one_speech_is_one_chain():
    names = ["the Unmanifest", "The Understanding", "Consciousness", "Space", "the Wind", "Heat", "Water", "the Earth"]
    records = [rec(a, b, 30 * i, 30 * i + 25) for i, (a, b) in enumerate(zip(names, names[1:]))]
    records[1]["kind"] = records[-1]["kind"] = "production"
    assert chains(records) == [[0, 1, 2, 3, 4, 5, 6]]


def test_an_unflagged_distractor_between_chain_links_splits_them():
    records = line(("Ash", "Dust"), ("Dust", "Clay"), ("Moss", "Fern"), ("Clay", "Brick"), ("Brick", "Glass"))
    assert chains(records) == [[0, 1], [3, 4]]


# --- purity -----------------------------------------------------------------------------------------------------

def test_chains_are_fresh_lists_and_inputs_are_unchanged():
    records = line(("Ash", "Dust"), ("Dust", "Clay"), ("Clay", "Brick"))
    snapshot = copy.deepcopy(records)
    first = chains(records)
    first[0].append(99)
    first.append([7])
    assert records == snapshot
    assert chains(records) == [[0, 1, 2]]


def test_integers_in_chains_are_plain_ints():
    for chain in chains(line(("Ash", "Dust"), ("Dust", "Clay"))):
        assert all(type(index) is int for index in chain)


def test_chains_accept_records_with_only_the_fields_it_reads():
    base = dict(passage_id="p", source_id="s", speaker=None, speech=None, flags=[], kind="origin")
    records = [dict(base, origin="Ash", result="Dust", start=0, end=5), dict(base, origin="Dust", result="Clay",
                                                                         start=6, end=9)]
    assert chains(records) == [[0, 1]]
