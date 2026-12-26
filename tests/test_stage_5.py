"""T5: continuity.link over literal synthetic records."""
import copy

import pytest

from research_engine import continuity


def prev(**changes):
    record = dict(id="prev-id", source_id="src", edition="Ed", decision="accept", polarity="positive",
                  modality="asserted", speaker=None, subject="Fire", relation="CAUSES", object="smoke")
    record.update(changes)
    return record


def cur(**changes):
    record = dict(id="cur-id", source_id="src", edition="Ed", decision="accept", polarity="positive",
                  modality="asserted", speaker=None, subject="smoke", relation="CAUSES", object="haze",
                  analysis=dict(left="smoke", predicate="causes", right="haze", relation="CAUSES",
                                reverse=False, negative=False, simple=True))
    record.update(changes)
    return record


def it(right="haze", **changes):
    analysis = dict(left="It", predicate="causes", right=right, relation="CAUSES", reverse=False,
                    negative=False, simple=True)
    changes.setdefault("decision", "defer")
    changes.setdefault("polarity", "unknown")
    changes.setdefault("subject", None)
    changes.setdefault("object", None)
    return cur(analysis=analysis, **changes)


def test_shared_subject_links_to_previous_object():
    assert continuity.link(prev(), cur(), False) == dict(
        previous_id="prev-id", subject="smoke", kind="shared", across=False)


def test_shared_reports_across_flag_and_current_spelling():
    result = continuity.link(prev(object="Ātman"), cur(subject="atman"), True)
    assert result == dict(previous_id="prev-id", subject="atman", kind="shared", across=True)
    assert result["across"] is True


def test_shared_uses_terminology_resolution():
    assert continuity.link(prev(object="Kṛṣṇa"), cur(subject="Krishna"), False)["kind"] == "shared"
    assert continuity.link(prev(object="Krsna"), cur(subject="kṛṣṇa"), False)["kind"] == "shared"


def test_shared_requires_current_subject_equal_previous_object_not_subject():
    assert continuity.link(prev(), cur(subject="Fire"), False) is None
    assert continuity.link(prev(), cur(subject="dust"), False) is None
    assert continuity.link(prev(object="smoke"), cur(subject="smokes"), False) is None


def test_pronoun_link_for_deferred_forward_it():
    assert continuity.link(prev(), it(), False) == dict(
        previous_id="prev-id", subject="smoke", kind="pronoun", across=False)
    assert continuity.link(prev(object="Ātman"), it(), True) == dict(
        previous_id="prev-id", subject="Ātman", kind="pronoun", across=True)


@pytest.mark.parametrize("left", ["It", "it", "IT", "iT"])
def test_pronoun_left_is_casefolded(left):
    current = it()
    current["analysis"]["left"] = left
    assert continuity.link(prev(), current, False)["kind"] == "pronoun"


@pytest.mark.parametrize("left", ["Its", "This", "He", "The it", "It is", " ", "", "smoke"])
def test_other_left_text_is_not_a_pronoun(left):
    current = it()
    current["analysis"]["left"] = left
    assert continuity.link(prev(), current, False) is None


def test_pronoun_requires_forward_analysis():
    current = it()
    current["analysis"]["reverse"] = True
    assert continuity.link(prev(), current, False) is None


@pytest.mark.parametrize("right", ["smoke", "Smoke", "  smoke ", "", "   "])
def test_pronoun_not_linked_when_right_is_antecedent_or_blank(right):
    assert continuity.link(prev(), it(right=right), False) is None


def test_pronoun_right_resolution_uses_terminology():
    assert continuity.link(prev(object="Ātman"), it(right="atman"), False) is None
    assert continuity.link(prev(object="Krishna"), it(right="Kṛṣṇa"), False) is None
    assert continuity.link(prev(object="Krishna"), it(right="Shiva"), False)["subject"] == "Krishna"


def test_pronoun_requires_deferred_current():
    accepted = it(decision="accept", polarity="positive", subject="It", object="haze")
    assert continuity.link(prev(), accepted, False) is None
    rejected = it(decision="reject", polarity="negative")
    assert continuity.link(prev(), rejected, False) is None


@pytest.mark.parametrize("change", [
    dict(decision="reject", polarity="negative"), dict(decision="defer", polarity="unknown"),
    dict(polarity="negative"), dict(polarity="unknown"), dict(modality="reported"),
    dict(modality="questioned"), dict(modality="uncertain"), dict(speaker="Arjuna"),
])
def test_previous_must_be_accepted_positive_asserted_without_speaker(change):
    assert continuity.link(prev(**change), cur(), False) is None
    assert continuity.link(prev(**change), it(), False) is None


@pytest.mark.parametrize("change", [dict(modality="reported"), dict(modality="uncertain"),
                                    dict(modality="questioned"), dict(speaker="Arjuna"),
                                    dict(polarity="negative", decision="reject")])
def test_current_must_be_asserted_nonnegative_without_speaker(change):
    assert continuity.link(prev(), cur(**change), False) is None
    assert continuity.link(prev(), it(**change), False) is None


@pytest.mark.parametrize("change", [dict(source_id="other"), dict(edition="Other Ed")])
def test_source_and_edition_must_agree(change):
    assert continuity.link(prev(), cur(**change), False) is None
    assert continuity.link(prev(), it(**change), False) is None
    assert continuity.link(prev(**change), cur(), True) is None


def test_none_previous_gives_none():
    assert continuity.link(None, cur(), False) is None
    assert continuity.link(None, it(), True) is None


def test_inputs_are_never_mutated_and_result_is_fresh():
    p, c, i = prev(), cur(), it()
    before = copy.deepcopy((p, c, i))
    first = continuity.link(p, c, False)
    second = continuity.link(p, i, True)
    assert (p, c, i) == before
    first["subject"] = "changed"
    assert continuity.link(p, c, False)["subject"] == "smoke"
    assert second["kind"] == "pronoun"


def test_result_has_exactly_four_keys():
    assert set(continuity.link(prev(), cur(), False)) == {"previous_id", "subject", "kind", "across"}
    assert set(continuity.link(prev(), it(), False)) == {"previous_id", "subject", "kind", "across"}
