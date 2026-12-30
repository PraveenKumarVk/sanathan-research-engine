"""Milestone 1: dependency parsing of one origin clause. Nouns and verbs vary and no corpus sentence is used."""
import copy
import re

import pytest

ALLOWED = {"root", "nsubj", "obj", "nsubj:pass", "aux:pass", "obl:agent", "obl:from", "case", "det", "compound",
           "neg", "amod", "acl", "advmod", "punct", "aux", "cc", "conj", "nmod", "mark", "dep"}


def parse(body):
    from research_engine import origin_dependencies
    return origin_dependencies.parse(body)


def relation(tree):
    from research_engine import origin_dependencies
    return origin_dependencies.relation(tree)


def rel(body):
    tree = parse(body)
    return None if tree is None else relation(tree)


def want(kind, origin, predicate, result, negative=False):
    return dict(kind=kind, origin=origin, predicate=predicate, result=result, negative=negative)


def checked(body):
    """Parse and verify the tree invariants. Return the tree."""
    tree = parse(body)
    assert isinstance(tree, dict) and set(tree) == {"body", "tokens"}
    assert tree["body"] == body
    tokens = tree["tokens"]
    assert isinstance(tokens, list) and tokens
    previous_end = 0
    for token in tokens:
        assert set(token) == {"text", "start", "end", "head", "dep"}
        assert type(token["start"]) is int and type(token["end"]) is int
        assert previous_end <= token["start"] < token["end"] <= len(body)
        assert body[token["start"]:token["end"]].casefold() == token["text"].casefold()
        assert type(token["head"]) is int and 0 <= token["head"] < len(tokens)
        assert isinstance(token["dep"], str) and token["dep"]
        previous_end = token["end"]
    roots = [i for i, token in enumerate(tokens) if token["head"] == i]
    assert len(roots) == 1 and tokens[roots[0]]["dep"] == "root"
    assert [i for i, t in enumerate(tokens) if t["dep"] == "root"] == roots
    for index in range(len(tokens)):
        seen, here = set(), index
        while tokens[here]["head"] != here:
            assert here not in seen, "cycle in heads"
            seen.add(here)
            here = tokens[here]["head"]
        assert here == roots[0]
    covered = set()
    for token in tokens:
        covered.update(range(token["start"], token["end"]))
    for match in re.finditer(r"\w+", body):
        assert set(range(match.start(), match.end())) <= covered, match.group()
    for token in tokens:
        if token["text"] in (",", ";"):
            assert token["dep"] == "punct"
    return tree


def by_text(tree, text, occurrence=0):
    found = [i for i, t in enumerate(tree["tokens"]) if t["text"].casefold() == text.casefold()]
    return found[occurrence]


def arc(tree, text, occurrence=0):
    token = tree["tokens"][by_text(tree, text, occurrence)]
    return tree["tokens"][token["head"]]["text"], token["dep"]


# --- exact trees ------------------------------------------------------------------------------------------------

def test_an_active_clause_has_exact_heads_and_roles():
    tree = checked("Marrow produces Quill")
    assert [(t["text"], t["start"], t["end"], t["head"], t["dep"]) for t in tree["tokens"]] == [
        ("Marrow", 0, 6, 1, "nsubj"), ("produces", 7, 15, 1, "root"), ("Quill", 16, 21, 1, "obj")]


def test_a_by_passive_has_the_grammatical_subject_and_a_separate_agent():
    tree = checked("Quill is produced by Marrow")
    assert [(t["text"], t["head"], t["dep"]) for t in tree["tokens"]] == [
        ("Quill", 2, "nsubj:pass"), ("is", 2, "aux:pass"), ("produced", 2, "root"), ("by", 4, "case"),
        ("Marrow", 2, "obl:agent")]


def test_produced_from_attaches_the_preposition_to_its_nominal():
    tree = checked("Quill is produced from Marrow")
    assert [(t["text"], t["head"], t["dep"]) for t in tree["tokens"]] == [
        ("Quill", 2, "nsubj:pass"), ("is", 2, "aux:pass"), ("produced", 2, "root"), ("from", 4, "case"),
        ("Marrow", 2, "obl:from")]


def test_an_inverted_passive_has_a_leading_from_phrase():
    tree = checked("From Marrow is produced Quill")
    assert [(t["text"], t["head"], t["dep"]) for t in tree["tokens"]] == [
        ("From", 1, "case"), ("Marrow", 3, "obl:from"), ("is", 3, "aux:pass"), ("produced", 3, "root"),
        ("Quill", 3, "nsubj:pass")]


def test_an_inverted_intransitive_clause_makes_the_later_noun_the_subject():
    tree = checked("From the Tide flows the Silt")
    assert [(t["text"], t["head"], t["dep"]) for t in tree["tokens"]] == [
        ("From", 2, "case"), ("the", 2, "det"), ("Tide", 3, "obl:from"), ("flows", 3, "root"),
        ("the", 5, "det"), ("Silt", 3, "nsubj")]


def test_a_trailing_participial_modifier_attaches_to_the_result_noun():
    tree = checked("From Ember flows the Mind determined by Acts")
    head, dep = arc(tree, "determined")
    assert (head, dep) == ("Mind", "acl")
    assert arc(tree, "flows")[1] == "root"
    assert arc(tree, "Mind") == ("flows", "nsubj")
    assert arc(tree, "the")[1] == "det"
    # The modifier is not a second predicate or the agent of the clause.
    assert [t["dep"] for t in tree["tokens"]].count("root") == 1
    assert not any(t["dep"] == "obl:agent" and t["head"] == by_text(tree, "flows") for t in tree["tokens"])


def test_negation_attaches_to_the_lexical_predicate():
    tree = checked("Marrow does not produce Quill")
    root = by_text(tree, "produce")
    assert tree["tokens"][root]["dep"] == "root"
    assert arc(tree, "not") == ("produce", "neg")
    assert tree["tokens"][by_text(tree, "does")]["head"] == root
    assert arc(tree, "Marrow") == ("produce", "nsubj") and arc(tree, "Quill") == ("produce", "obj")


def test_never_is_a_negation_and_an_adverb_is_not():
    assert arc(checked("Marrow never produces Quill"), "never") == ("produces", "neg")
    assert arc(checked("Marrow quickly produces Quill"), "quickly") == ("produces", "advmod")
    assert arc(checked("Quill is slowly produced by Marrow"), "slowly") == ("produced", "advmod")


def test_determiners_and_modifiers_attach_to_the_noun_phrase_head():
    tree = checked("From the grey Ash flows the pale Dust")
    assert arc(tree, "the", 0) == ("Ash", "det") and arc(tree, "the", 1) == ("Dust", "det")
    assert arc(tree, "grey")[0] == "Ash" and arc(tree, "grey")[1] in ("amod", "compound")
    assert arc(tree, "pale")[0] == "Dust" and arc(tree, "pale")[1] in ("amod", "compound")
    assert arc(tree, "Ash") == ("flows", "obl:from") and arc(tree, "Dust") == ("flows", "nsubj")


def test_commas_are_punctuation_tokens():
    tree = checked("From Marrow, flows Quill")
    for token in tree["tokens"]:
        if token["text"] == ",":
            assert token["dep"] == "punct"
    assert rel("From Marrow, flows Quill") == want("origin", "Marrow", "flows", "Quill")


def test_every_dependency_label_comes_from_the_documented_set():
    for body in ["Marrow produces Quill", "Quill is produced by Marrow", "From Marrow is produced Quill",
                 "From the Tide flows the Silt determined by Acts", "Marrow does not produce Quill"]:
        assert {t["dep"] for t in checked(body)["tokens"]} <= ALLOWED


# --- offsets ----------------------------------------------------------------------------------------------------

def test_offsets_survive_newlines_mixed_case_and_outer_blanks():
    body = "  From the Tide\nFLOWS the Silt \n"
    tree = checked(body)
    assert tree["body"] == body
    assert [body[t["start"]:t["end"]] for t in tree["tokens"]] == ["From", "the", "Tide", "FLOWS", "the", "Silt"]
    assert rel(body) == want("origin", "the Tide", "FLOWS", "the Silt")


def test_tabs_runs_of_blanks_and_crlf_do_not_shift_offsets():
    body = "Quill\t is \r\n produced   by\tMarrow"
    tree = checked(body)
    assert [body[t["start"]:t["end"]] for t in tree["tokens"]] == ["Quill", "is", "produced", "by", "Marrow"]


def test_the_body_is_preserved_verbatim():
    body = "Marrow produces\nQuill"
    assert parse(body)["body"] == body


# --- relations --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body,expected", [
    ("Marrow produces Quill", want("production", "Marrow", "produces", "Quill")),
    ("The Lantern produces the Glow", want("production", "The Lantern", "produces", "the Glow")),
    ("Quill is produced by Marrow", want("production", "Marrow", "produced", "Quill")),
    ("Quill is produced from Marrow", want("production", "Marrow", "produced", "Quill")),
    ("From Marrow is produced Quill", want("production", "Marrow", "produced", "Quill")),
    ("By Marrow is produced Quill", want("production", "Marrow", "produced", "Quill")),
    ("Quills are produced by Marrows", want("production", "Marrows", "produced", "Quills")),
    ("The Quill was produced by the Marrow", want("production", "the Marrow", "produced", "The Quill")),
    ("Quills were produced from Marrow", want("production", "Marrow", "produced", "Quills")),
    ("From Marrows are produced Quills", want("production", "Marrows", "produced", "Quills")),
    ("From the Marrow was produced the Quill", want("production", "the Marrow", "produced", "the Quill")),
    ("From Marrows were produced the Quills", want("production", "Marrows", "produced", "the Quills")),
    ("By the Marrow was produced the Quill", want("production", "the Marrow", "produced", "the Quill")),
])
def test_production_in_active_passive_and_inverted_forms(body, expected):
    assert rel(body) == expected


@pytest.mark.parametrize("body,expected", [
    ("Embers produce Sparks", want("production", "Embers", "produce", "Sparks")),
    ("Marrow produced Quill", want("production", "Marrow", "produced", "Quill")),
    ("Marrows produce the Quills", want("production", "Marrows", "produce", "the Quills")),
])
def test_active_production_with_inflections(body, expected):
    assert rel(body) == expected


@pytest.mark.parametrize("body,expected", [
    ("Quill was born from Marrow", want("origin", "Marrow", "born", "Quill")),
    ("Quills are born from Marrow", want("origin", "Marrow", "born", "Quills")),
    ("Quill is born from Marrows", want("origin", "Marrows", "born", "Quill")),
    ("Quills were born from the Marrow", want("origin", "the Marrow", "born", "Quills")),
    ("From Marrow was born Quill", want("origin", "Marrow", "born", "Quill")),
    ("From the Marrow were born the Quills", want("origin", "the Marrow", "born", "the Quills")),
    ("From Marrow is born the Quill", want("origin", "Marrow", "born", "the Quill")),
])
def test_passive_born_from_is_an_origin(body, expected):
    assert rel(body) == expected


@pytest.mark.parametrize("verb,present,past", [
    ("spring", "springs", "sprang"), ("flow", "flows", "flowed"), ("arise", "arises", "arose"),
    ("proceed", "proceeds", "proceeded"), ("emerge", "emerges", "emerged"),
])
def test_origin_verbs_in_every_word_order_and_common_inflections(verb, present, past):
    assert rel(f"Quill {present} from Marrow") == want("origin", "Marrow", present, "Quill")
    assert rel(f"Quill {past} from Marrow") == want("origin", "Marrow", past, "Quill")
    assert rel(f"Quills {verb} from Marrow") == want("origin", "Marrow", verb, "Quills")
    assert rel(f"From Marrow {present} Quill") == want("origin", "Marrow", present, "Quill")
    assert rel(f"From Marrow {past} the Quill") == want("origin", "Marrow", past, "the Quill")
    assert rel(f"From the Marrow {verb} the Quills") == want("origin", "the Marrow", verb, "the Quills")


@pytest.mark.parametrize("body,expected", [
    ("From Marrow Quill springs", want("origin", "Marrow", "springs", "Quill")),
    ("From the Marrow the Quill flows", want("origin", "the Marrow", "flows", "the Quill")),
    ("From Marrow Quills emerge", want("origin", "Marrow", "emerge", "Quills")),
    ("From Marrow Quill sprang", want("origin", "Marrow", "sprang", "Quill")),
    ("From Marrow, Quill springs", want("origin", "Marrow", "springs", "Quill")),
])
def test_from_a_b_verb_order(body, expected):
    assert rel(body) == expected


@pytest.mark.parametrize("body,expected", [
    ("From Marrow, flows Quill", want("origin", "Marrow", "flows", "Quill")),
    ("From the Marrow, springs the Quill", want("origin", "the Marrow", "springs", "the Quill")),
    ("From Marrow flows Quill,", want("origin", "Marrow", "flows", "Quill")),
])
def test_commas_are_optional(body, expected):
    assert rel(body) == expected


@pytest.mark.parametrize("body,expected", [
    ("Marrow quickly produces Quill", want("production", "Marrow", "produces", "Quill")),
    ("Marrow always produces Quill", want("production", "Marrow", "produces", "Quill")),
    ("Quill slowly springs from Marrow", want("origin", "Marrow", "springs", "Quill")),
    ("Quill is slowly produced by Marrow", want("production", "Marrow", "produced", "Quill")),
    ("From Marrow quickly flows Quill", want("origin", "Marrow", "flows", "Quill")),
    ("From Marrow flows swiftly the Quill", want("origin", "Marrow", "flows", "the Quill")),
])
def test_simple_adverbs_are_attached_not_included_in_arguments(body, expected):
    assert rel(body) == expected


@pytest.mark.parametrize("body,expected", [
    ("Marrow does not produce Quill", want("production", "Marrow", "produce", "Quill", True)),
    ("Marrow did not produce Quill", want("production", "Marrow", "produce", "Quill", True)),
    ("Marrow never produces Quill", want("production", "Marrow", "produces", "Quill", True)),
    ("Quill is not produced by Marrow", want("production", "Marrow", "produced", "Quill", True)),
    ("Quill was never produced from Marrow", want("production", "Marrow", "produced", "Quill", True)),
    ("Quill does not arise from Marrow", want("origin", "Marrow", "arise", "Quill", True)),
    ("Quill did not spring from Marrow", want("origin", "Marrow", "spring", "Quill", True)),
    ("Quill never springs from Marrow", want("origin", "Marrow", "springs", "Quill", True)),
    ("Quills were not born from Marrow", want("origin", "Marrow", "born", "Quills", True)),
    ("From Marrow does not flow Quill", want("origin", "Marrow", "flow", "Quill", True)),
    ("From Marrow is not produced Quill", want("production", "Marrow", "produced", "Quill", True)),
])
def test_negation_is_reported_for_each_form(body, expected):
    assert rel(body) == expected


def test_negative_is_a_bool_and_absent_negation_is_false():
    result = rel("Marrow produces Quill")
    assert result["negative"] is False
    assert rel("Marrow does not produce Quill")["negative"] is True


def test_do_support_without_negation_is_not_negative():
    assert rel("Marrow does produce Quill") == want("production", "Marrow", "produce", "Quill")


def test_the_trailing_modifier_stays_outside_the_result_phrase():
    assert rel("From Ember flows the Mind determined by Acts") == want("origin", "Ember", "flows", "the Mind")
    assert rel("From Cinder flows the Spark determined by Wind") == want("origin", "Cinder", "flows", "the Spark")
    assert rel("From Ember is produced the Mind determined by Acts") == want("production", "Ember", "produced",
                                                                             "the Mind")
    assert rel("Ember produces the Mind determined by Acts") == want("production", "Ember", "produces", "the Mind")
    assert rel("From Ember flowed the Marrow determined by Acts") == want("origin", "Ember", "flowed",
                                                                          "the Marrow")


def test_the_modifier_is_not_treated_as_an_agent_or_a_second_production():
    result = rel("From Ember flows the Mind determined by Acts")
    assert result["origin"] != "Acts" and result["result"] != "Acts"
    assert result["predicate"] == "flows"


def test_determiners_and_compound_phrases_are_kept_in_arguments():
    assert rel("From the Cold Stone flows the Grey Dust") == want("origin", "the Cold Stone", "flows",
                                                                  "the Grey Dust")
    assert rel("the grey Ash produces the pale Dust") == want("production", "the grey Ash", "produces",
                                                              "the pale Dust")
    assert rel("A Lantern produces an Ember") == want("production", "A Lantern", "produces", "an Ember")


def test_arguments_are_exact_slices_of_the_body_including_newlines():
    assert rel("From the Cold\nStone flows the Grey\nDust") == want("origin", "the Cold\nStone", "flows",
                                                                    "the Grey\nDust")
    assert rel("The Understanding\nproduces Consciousness") == want("production", "The Understanding", "produces",
                                                                    "Consciousness")
    assert rel("From Space\nproceeds Wind") == want("origin", "Space", "proceeds", "Wind")


def test_the_lexical_verb_keeps_its_case_and_inflection():
    assert rel("FROM EMBER FLOWS THE ASH") == want("origin", "EMBER", "FLOWS", "THE ASH")
    assert rel("fire PRODUCES Light") == want("production", "fire", "PRODUCES", "Light")
    assert rel("Quill is Produced By Marrow") == want("production", "Marrow", "Produced", "Quill")


def test_surrounding_blanks_do_not_change_the_relation():
    assert rel("  \n Marrow produces Quill \t") == want("production", "Marrow", "produces", "Quill")


def test_varied_nouns_without_any_corpus_vocabulary():
    for a, b in [("Zorb", "Qux"), ("the Harbor Lamp", "a Tern"), ("Cinder", "Vellum"), ("Orrery", "the Gears")]:
        assert rel(f"{a} produces {b}") == want("production", a, "produces", b)
        assert rel(f"{b} is produced by {a}") == want("production", a, "produced", b)
        assert rel(f"From {a} flows {b}") == want("origin", a, "flows", b)
        assert rel(f"{b} springs from {a}") == want("origin", a, "springs", b)


# --- unsupported and malformed input ----------------------------------------------------------------------------

@pytest.mark.parametrize("body", [None, 5, 1.5, b"Marrow produces Quill", ["Marrow produces Quill"], {}, (), True,
                                  "", "   ", "\n\t"])
def test_nonstrings_and_blank_text_give_no_tree(body):
    assert parse(body) is None


def test_relation_of_none_is_none():
    assert relation(None) is None


@pytest.mark.parametrize("body", [
    "Marrow",
    "Marrow produces",
    "produces Quill",
    "Quill is produced",
    "Quill is produced by",
    "is produced by Marrow",
    "Quill is born from",
    "From produces Quill",
    "From flows Quill",
    "From Marrow",
    "From Marrow flows",
    "Quill springs from",
    "springs from Marrow",
    "From Marrow is produced",
    "by by by",
    "Marrow ,, produces ,",
    "the produces the",
])
def test_missing_arguments_give_no_relation_and_never_infer_participants(body):
    assert rel(body) is None


@pytest.mark.parametrize("body", [
    "Marrow consumes Quill",
    "Quill is consumed by Marrow",
    "From Marrow descends Quill",
    "Quill rises from Marrow",
    "Quill derives from Marrow",
    "Marrow shapes Quill",
    "Quill comes from Marrow",
    "From Marrow originates Quill",
    "Marrow is Quill",
    "Marrow is bright",
])
def test_unknown_verbs_give_no_relation(body):
    assert rel(body) is None


@pytest.mark.parametrize("body", [
    "Marrow produces Quill and Tide springs from Silt",
    "Marrow produces Quill, Tide flows from Silt",
    "From Marrow flows Quill and Tide produces Silt",
    "Marrow produces and flows Quill",
    "Quill is produced by Marrow and springs from Silt",
    "Quill is produced by Marrow from Silt",
    "From Marrow is produced Quill by Silt",
    "Quill springs from Marrow from Silt",
])
def test_competing_predicates_or_ambiguous_attachment_give_no_relation(body):
    assert rel(body) is None


@pytest.mark.parametrize("body", [
    "From Marrow produces", "from from Marrow", "Quill from Marrow springs from",
    "Quill is produced by Marrow by Silt", "Does Marrow produce",
])
def test_malformed_fragments_give_no_relation_or_a_valid_tree(body):
    tree = parse(body)
    if tree is not None:
        checked(body)
    assert rel(body) is None


# --- hand-built trees follow the labelled arcs ------------------------------------------------------------------

def test_relation_follows_labelled_arcs_not_surface_words():
    tree = checked("Zorb produces Qux")
    swapped = copy.deepcopy(tree)
    swapped["tokens"][0]["dep"] = "obj"
    swapped["tokens"][2]["dep"] = "nsubj"
    assert relation(tree) == want("production", "Zorb", "produces", "Qux")
    assert relation(swapped) == want("production", "Qux", "produces", "Zorb")


def test_relation_of_an_empty_tree_is_none():
    assert relation({"body": "", "tokens": []}) is None


# --- purity -----------------------------------------------------------------------------------------------------

def test_parse_and_relation_are_deterministic_and_do_not_mutate():
    body = "From Ember flows the Mind determined by Acts"
    first, second = parse(body), parse(body)
    assert first == second and first is not second
    snapshot = copy.deepcopy(first)
    assert relation(first) == relation(first)
    assert first == snapshot
    result = relation(first)
    result["origin"] = "changed"
    assert relation(first)["origin"] == "Ember"


def test_relation_returns_exactly_the_documented_keys():
    result = rel("Marrow produces Quill")
    assert set(result) == {"kind", "origin", "predicate", "result", "negative"}
    assert result["kind"] in ("origin", "production")
