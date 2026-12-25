"""Behavior tests for research_engine.comparison.compare using literal claims, papers and reviews."""
import copy

import pytest

from research_engine.comparison import compare

CLAIMS = [{"id": "claim-1", "subject": "entity:a", "object": "entity:b", "relation": "PRECEDES"},
          {"id": "claim-2", "subject": "entity:b", "object": "entity:c", "relation": "PRECEDES"}]
ABSTRACT = "We measured spectra of early structure formation. Results suggest a staged emergence."
PAPERS = [
    {"id": "paper-1", "version": "v2", "title": "Staged emergence", "authors": "A. Author",
     "citation": "Author, A. (2020). Staged emergence. Journal.", "abstract": ABSTRACT, "study_type": "observational",
     "abstract_sha256": "x"},
    {"id": "paper-2", "version": "v1", "title": "Other", "authors": "B. Author", "citation": "B (2019)",
     "abstract": "Unrelated abstract text.", "study_type": "review", "abstract_sha256": "y"},
]


def entry(**over):
    base = dict(claim_id="claim-1", paper_id="paper-1", paper_version="v2", excerpt="a staged emergence",
                method="Spectral survey", finding="Staged ordering is observed", limitation="Small sample",
                reviewer="Reviewer A", note="Compared by hand", category="analogy")
    base.update(over)
    return base


def test_no_entries_gives_empty_list():
    assert compare(CLAIMS, PAPERS, []) == []
    assert compare([], [], []) == []
    assert compare(CLAIMS, PAPERS, ()) == []


def test_valid_entries_return_in_input_order_with_matched_paper():
    first = entry(claim_id="claim-2", paper_id="paper-2", paper_version="v1", excerpt="Unrelated abstract",
                  category="inconclusive")
    second = entry()
    result = compare(CLAIMS, PAPERS, [first, second])
    assert result == [dict(review=first, paper=PAPERS[1], claim_id="claim-2"),
                      dict(review=second, paper=PAPERS[0], claim_id="claim-1")]


def test_all_categories_are_accepted_and_never_inferred_from_wording():
    for category in ("analogy", "prediction", "supports", "challenges", "inconclusive"):
        (item,) = compare(CLAIMS, PAPERS, [entry(category=category, finding="This clearly challenges and supports")])
        assert item["review"]["category"] == category


def test_repeated_entries_are_all_returned():
    result = compare(CLAIMS, PAPERS, [entry(), entry()])
    assert len(result) == 2


def test_inputs_are_not_mutated():
    claims, papers, entries = copy.deepcopy(CLAIMS), copy.deepcopy(PAPERS), [entry()]
    before = copy.deepcopy(entries)
    compare(claims, papers, entries)
    assert (claims, papers, entries) == (CLAIMS, PAPERS, before)


@pytest.mark.parametrize("bad", [None, "text", ["claim-1"], 7])
def test_entries_must_be_dicts(bad):
    with pytest.raises(ValueError):
        compare(CLAIMS, PAPERS, [bad])


@pytest.mark.parametrize("field", ["claim_id", "paper_id", "paper_version", "excerpt", "method", "finding",
                                   "limitation", "reviewer", "note", "category"])
@pytest.mark.parametrize("value", ["missing", "", "  \t", 3, None, ["x"]])
def test_required_fields_must_be_nonblank_strings(field, value):
    given = entry()
    if value == "missing":
        del given[field]
    else:
        given[field] = value
    with pytest.raises(ValueError):
        compare(CLAIMS, PAPERS, [given])


def test_unknown_claim_is_rejected():
    with pytest.raises(ValueError):
        compare(CLAIMS, PAPERS, [entry(claim_id="claim-9")])
    with pytest.raises(ValueError):
        compare([], PAPERS, [entry()])


@pytest.mark.parametrize("over", [dict(paper_id="paper-9"), dict(paper_version="v1"), dict(paper_version="V2"),
                                  dict(paper_id="paper-2")])
def test_unknown_paper_or_version_mismatch_is_rejected(over):
    with pytest.raises(ValueError):
        compare(CLAIMS, PAPERS, [entry(**over)])


@pytest.mark.parametrize("excerpt", ["a Staged emergence", "not in the abstract", "spectra  of early",
                                     "Results suggest a staged emergence. And more"])
def test_excerpt_must_be_literal_substring_of_abstract(excerpt):
    with pytest.raises(ValueError):
        compare(CLAIMS, PAPERS, [entry(excerpt=excerpt)])


def test_excerpt_may_span_sentences_literally():
    (item,) = compare(CLAIMS, PAPERS, [entry(excerpt="formation. Results suggest")])
    assert item["claim_id"] == "claim-1"


@pytest.mark.parametrize("category", ["Supports", "support", "refutes", "confirms", "analogy ", "other"])
def test_category_must_be_one_of_the_allowed_values(category):
    with pytest.raises(ValueError):
        compare(CLAIMS, PAPERS, [entry(category=category)])


def test_one_invalid_entry_rejects_the_whole_comparison():
    with pytest.raises(ValueError):
        compare(CLAIMS, PAPERS, [entry(), entry(claim_id="nope")])
