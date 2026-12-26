"""Unit tests for research_engine.interview.review with literal records and StringIO prompts."""
import copy
import io

import pytest

from research_engine import interview

TEXT_A = "Fire causes smoke.\nRain falls today."
TEXT_B = "Ash is later than smoke."
PASSAGES = {"pa": {"id": "pa", "text": TEXT_A}, "pb": {"id": "pb", "text": TEXT_B}}


def make_record(rid, pid, quote, subject, relation, obj, decision="accept", speaker=None, reference="1.1",
                source_id="src"):
    return dict(id=rid, passage_id=pid, source_id=source_id, reference=reference, quote=quote, start=0,
                end=len(quote), subject=subject if decision == "accept" else None, relation=relation,
                object=obj if decision == "accept" else None, decision=decision, speaker=speaker,
                reviews=[], review_status="unreviewed", school="", effective=None)


REC_A = make_record("ra", "pa", "Fire causes smoke.", "Fire", "CAUSES", "smoke", speaker="Arjuna", reference="Ref A")
REC_D = make_record("rd", "pa", "Rain falls today.", None, "CAUSES", None, decision="defer")
REC_B = make_record("rb", "pb", "Ash is later than smoke.", "smoke", "PRECEDES", "Ash", reference="Ref B",
                    source_id="other")
RECORDS = [REC_A, REC_D, REC_B]


def vote(rid, quote, reviewer="Amy", school="Advaita", decision="confirm", **extra):
    return dict(id=rid, quote=quote, reviewer=reviewer, school=school, decision=decision, **extra)


def run(script, records=RECORDS, votes=(), reviewer="Amy", school="Advaita"):
    inp, out = io.StringIO(script), io.StringIO()
    result = interview.review(copy.deepcopy(records), PASSAGES, list(votes), reviewer, school, inp, out)
    return result, out.getvalue(), inp


class Recorder(io.StringIO):
    def __init__(self):
        super().__init__()
        self.flushes = 0
        self.at_flush = []

    def flush(self):
        self.flushes += 1
        self.at_flush.append(len(self.getvalue()))
        super().flush()


@pytest.mark.parametrize("reviewer", ["", "   ", None, 5, ["Amy"]])
def test_invalid_reviewer_is_rejected_before_any_input(reviewer):
    with pytest.raises(ValueError):
        run("confirm\n", reviewer=reviewer)


@pytest.mark.parametrize("school", ["", " \t", None, 5])
def test_invalid_school_is_rejected_before_any_input(school):
    with pytest.raises(ValueError):
        run("confirm\n", school=school)


@pytest.mark.parametrize("votes", [
    [vote("missing", "x")],
    [vote("ra", "Wrong quote.")],
    [vote("rd", "Rain falls today.")],                     # vote on a deferred record
    [vote("ra", "Fire causes smoke.", decision="correct")],
    [vote("ra", "Fire causes smoke."), vote("ra", "Fire causes smoke.")],
    [vote("ra", "Fire causes smoke.", correction=None)],
    ["not a vote"],
])
def test_starting_votes_are_validated(votes):
    with pytest.raises(ValueError):
        run("confirm\n", votes=votes)


def test_confirm_reject_and_stable_order():
    result, out, _ = run("confirm\nreject\n")
    assert result == [vote("ra", "Fire causes smoke."), vote("rb", "Ash is later than smoke.", decision="reject")]
    assert all(set(v) == {"id", "quote", "reviewer", "school", "decision"} for v in result)


def test_only_accepted_records_are_queued():
    _, out, _ = run("quit\n")
    assert "Fire causes smoke." in out
    assert "Rain falls today." not in out.replace(TEXT_A, "")      # the deferred quote only appears in passage text


def test_record_display_contains_the_required_context():
    _, out, _ = run("skip\nquit\n")
    for needle in ("ra", "src", "Ref A", "Arjuna", TEXT_A, "Fire causes smoke.", "Fire", "CAUSES", "smoke"):
        assert needle in out
    # The second record is shown after skip, with its own source, reference and full passage.
    for needle in ("rb", "other", "Ref B", TEXT_B, "Ash is later than smoke.", "PRECEDES"):
        assert needle in out
    assert out.index("Ref A") < out.index("Ref B")


def test_prompts_are_written_to_out_and_flushed_before_each_read():
    out = Recorder()

    class Input:
        def __init__(self):
            self.lines = ["confirm\n", "reject\n"]
            self.written_at_read = []

        def readline(self):
            self.written_at_read.append(len(out.getvalue()))
            return self.lines.pop(0) if self.lines else ""

    inp = Input()
    result = interview.review(copy.deepcopy(RECORDS), PASSAGES, [], "Amy", "Advaita", inp, out)
    assert [v["decision"] for v in result] == ["confirm", "reject"]
    assert len(inp.written_at_read) == 2 and out.flushes >= 2
    assert all(written > 0 for written in inp.written_at_read)
    assert all(any(f == w for f in out.at_flush) for w in inp.written_at_read)


def test_commands_are_stripped_and_skip_advances_without_a_vote():
    result, _, _ = run("  skip  \n\tconfirm \n")
    assert result == [vote("rb", "Ash is later than smoke.")]


def test_quit_and_eof_return_accumulated_votes_without_reading_more():
    result, _, inp = run("confirm\nquit\nreject\n")
    assert result == [vote("ra", "Fire causes smoke.")]
    assert inp.readline() == "reject\n"
    assert run("confirm\n")[0] == [vote("ra", "Fire causes smoke.")]
    assert run("")[0] == []
    assert run("quit\n", votes=[vote("rb", "Ash is later than smoke.", reviewer="Bo")])[0] == [
        vote("rb", "Ash is later than smoke.", reviewer="Bo")]


def test_prior_votes_are_copied_and_kept_first():
    prior = [vote("rb", "Ash is later than smoke.", reviewer="Bo", school="Advaita")]
    before = copy.deepcopy(prior)
    result, _, _ = run("confirm\n", votes=prior)
    assert prior == before
    assert result == prior + [vote("ra", "Fire causes smoke.")]
    assert result is not prior


def test_records_already_voted_by_this_reviewer_are_skipped_but_not_those_of_others():
    prior = [vote("ra", "Fire causes smoke.", reviewer="Amy")]
    result, out, _ = run("confirm\n", votes=prior)
    assert result == prior + [vote("rb", "Ash is later than smoke.")]
    assert "Ref A" not in out and "Ref B" in out
    other = [vote("ra", "Fire causes smoke.", reviewer="Bo")]
    result, out, _ = run("confirm\nconfirm\n", votes=other)
    assert result == other + [vote("ra", "Fire causes smoke."), vote("rb", "Ash is later than smoke.")]
    assert "Ref A" in out


def test_reviewer_is_stripped_when_matching_prior_votes():
    prior = [vote("ra", "Fire causes smoke.", reviewer="Amy")]
    result, out, _ = run("confirm\n", votes=prior, reviewer="  Amy ")
    assert [v["id"] for v in result] == ["ra", "rb"] and result[1]["reviewer"].strip() == "Amy"
    assert "Ref A" not in out


def test_empty_queue_returns_votes_unchanged_without_reading():
    class Boom:
        def readline(self):
            raise AssertionError("input must not be read")

    out = io.StringIO()
    assert interview.review([], PASSAGES, [], "Amy", "Advaita", Boom(), out) == []
    assert interview.review([REC_D], PASSAGES, [], "Amy", "Advaita", Boom(), out) == []
    done = [vote("ra", "Fire causes smoke."), vote("rb", "Ash is later than smoke.")]
    assert interview.review(copy.deepcopy(RECORDS), PASSAGES, done, "Amy", "Advaita", Boom(), out) == done


def test_correct_prompts_for_three_fields_and_attaches_a_correction():
    result, _, _ = run("correct\n smoke \n CAUSES\nFire \nquit\n")
    assert result == [vote("ra", "Fire causes smoke.",
                           correction=dict(subject="smoke", relation="CAUSES", object="Fire"))]
    assert result[0]["decision"] == "confirm"


def test_correct_fields_are_read_one_line_each():
    result, _, inp = run("correct\nsmoke\nCAUSES\nFire\nreject\n")
    assert [v["decision"] for v in result] == ["confirm", "reject"]
    assert result[1]["id"] == "rb" and "correction" not in result[1]


@pytest.mark.parametrize("script", ["correct\n", "correct\nsmoke\n", "correct\nsmoke\nCAUSES\n"])
def test_eof_during_correction_returns_only_prior_votes(script):
    assert run("confirm\n" + script)[0] == [vote("ra", "Fire causes smoke.")]
    assert run(script)[0] == []


def test_unknown_command_shows_an_error_and_retries_the_same_record():
    result, out, _ = run("bogus\nconfirm\nquit\n")
    assert result == [vote("ra", "Fire causes smoke.")]
    assert "Ref A" in out and "Ref B" in out
    result, _, _ = run("bogus\nnonsense\nreject\nskip\n")
    assert result == [vote("ra", "Fire causes smoke.", decision="reject")]


def test_unknown_commands_never_create_votes_and_eof_ends_the_retry():
    assert run("bogus\n")[0] == []
    assert run("maybe\nskip\nunknown\n")[0] == []


def test_invalid_correction_is_an_error_and_the_record_is_retried():
    result, _, _ = run("correct\nwater\nCAUSES\nFire\nconfirm\nquit\n")
    assert result == [vote("ra", "Fire causes smoke.")]
    result, _, _ = run("correct\nsmoke\nLIKES\nFire\ncorrect\nsmoke\nCAUSES\nFire\nquit\n")
    assert result == [vote("ra", "Fire causes smoke.",
                           correction=dict(subject="smoke", relation="CAUSES", object="Fire"))]
    result, _, _ = run("correct\nFire\nCAUSES\nFire\nquit\n")
    assert result == []


def test_apply_conflicts_are_errors_and_retry_until_eof():
    prior = [vote("ra", "Fire causes smoke.", reviewer="Bo", school="Madhva")]
    result, out, _ = run("confirm\n", votes=prior)           # conflicting school: error, retry, then EOF
    assert result == prior


def test_records_and_passages_are_not_mutated():
    records, passages = copy.deepcopy(RECORDS), copy.deepcopy(PASSAGES)
    interview.review(records, passages, [], "Amy", "Advaita", io.StringIO("confirm\ncorrect\nAsh\nPART_OF\nsmoke\n"),
                     io.StringIO())
    assert (records, passages) == (RECORDS, PASSAGES)


def test_corrected_vote_makes_the_record_confirmed_when_applied():
    from research_engine import adjudication
    result, _, _ = run("correct\nsmoke\nCAUSES\nFire\nquit\n")
    [item] = [r for r in adjudication.apply(copy.deepcopy(RECORDS), result) if r["id"] == "ra"]
    assert item["review_status"] == "confirmed" and item["effective"]["subject"] == "smoke"
