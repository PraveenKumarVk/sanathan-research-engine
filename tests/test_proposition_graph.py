"""Unit tests for graph.add_propositions on an existing run graph with synthetic records."""
import copy
import unittest

QUESTION_REVIEWS = [
    dict(reviewer="Reviewer A", decision="confirm", note="Wording checked.", version="r1"),
    dict(reviewer="Reviewer B", decision="reject", note="Reads as a question.", version="r2"),
]
ALLOWED = {"HAS_CANDIDATE", "EXTRACTION_DECISION"}
FORBIDDEN = {"SUPPORTS", "CONTRADICTS", "INTERPRETS", "DISPUTES", "LATER_THAN", "EARLIER_THAN",
             "PRECEDES", "FOLLOWS", "BEFORE", "AFTER"}


def add_propositions(graph, propositions):
    from research_engine.graph import add_propositions as function
    return function(graph, propositions)


def base_graph():
    nodes = [dict(id="reading:H1", kind="reading", label="A reading"),
             dict(id="passage:src:1-1", kind="passage", label="Rigveda 1.1.1"),
             dict(id="passage:src:2-2", kind="passage", label="Rigveda 1.1.2"),
             dict(id="work:Rigveda", kind="work", label="Rigveda"),
             dict(id="edition:src", kind="edition", label="A Translator · Edition")]
    edges = [dict(source="passage:src:1-1", relation="DERIVED_FROM", target="edition:src",
                  evidence=["src:1-1"], basis="file", attribution="metadata", confidence=1.0),
             dict(source="edition:src", relation="EDITION_OF", target="work:Rigveda",
                  evidence=["src:1-1"], basis="Edition", attribution="metadata", confidence=1.0),
             dict(source="passage:src:2-2", relation="CUE_FOR", target="reading:H1",
                  evidence=["src:2-2"], basis="cue", attribution="metadata", confidence=1.0)]
    return dict(nodes=nodes, edges=edges, legend="Existing legend.")


def record(n, passage, decision="accept", status="unreviewed", reviews=(), **over):
    quote = f"Fire {n} is later than the sun."
    base = dict(version=1, id=f"{n:02d}" * 16, rule_id="later-than", rule_version=1, passage_id=passage,
                reference="1.1.1", source_id="src", edition="Edition", attribution="A Translator",
                quote=quote, start=3, end=3 + len(quote), checks=dict(quote_start=1, quote_end=1),
                subject="the sun" if decision == "accept" else None, relation="PRECEDES",
                object=f"Fire {n}" if decision == "accept" else None,
                polarity="positive" if decision == "accept" else "unknown", modality="asserted",
                decision=decision, reason=f"Reason text number {n}.", review_status=status,
                reviews=[dict(r) for r in reviews])
    base.update(over)
    return base


def sample():
    return [record(1, "src:1-1"),
            record(2, "src:1-1", "reject", polarity="negative"),
            record(3, "src:2-2", "defer", modality="uncertain"),
            record(4, "src:2-2", status="disputed", reviews=QUESTION_REVIEWS)]


def find_node(graph, prop):
    matches = [n for n in graph["nodes"] if prop["id"] in n["id"]]
    assert len(matches) == 1, (prop["id"], matches)
    return matches[0]


def edges_to(graph, node):
    return [e for e in graph["edges"] if e["target"] == node["id"]]


class AddPropositionsTests(unittest.TestCase):
    def test_returns_none_and_mutates_in_place(self):
        graph = base_graph()
        self.assertIsNone(add_propositions(graph, sample()))
        self.assertGreater(len(graph["nodes"]), len(base_graph()["nodes"]))

    def test_existing_graph_content_is_intact(self):
        graph, original = base_graph(), base_graph()
        add_propositions(graph, sample())
        self.assertEqual(graph["nodes"][:len(original["nodes"])], original["nodes"])
        self.assertEqual(graph["edges"][:len(original["edges"])], original["edges"])
        self.assertEqual(graph["legend"], original["legend"])

    def test_every_endpoint_exists_and_ids_are_unique(self):
        graph = base_graph()
        add_propositions(graph, sample())
        ids = [n["id"] for n in graph["nodes"]]
        self.assertEqual(len(ids), len(set(ids)))
        for edge in graph["edges"]:
            self.assertIn(edge["source"], ids)
            self.assertIn(edge["target"], ids)

    def test_passage_links_use_decision_relations(self):
        graph, props = base_graph(), sample()
        add_propositions(graph, props)
        new = graph["edges"][len(base_graph()["edges"]):]
        self.assertEqual(len(new), len(props))
        self.assertTrue({e["relation"] for e in new} <= ALLOWED)
        for prop in props:
            node = find_node(graph, prop)
            self.assertEqual(node["kind"], "proposition")
            self.assertEqual(node["id"], "proposition:" + prop["id"])
            links = edges_to(graph, node)
            self.assertEqual(len(links), 1)
            link = links[0]
            self.assertEqual(link["source"], "passage:" + prop["passage_id"])
            self.assertIn(link["relation"], ALLOWED)
            self.assertEqual(link["evidence"], [prop["passage_id"]])

    def test_basis_has_rule_quote_and_reason(self):
        graph, props = base_graph(), sample()
        add_propositions(graph, props)
        for prop in props:
            link = edges_to(graph, find_node(graph, prop))[0]
            for expected in (f'{prop["rule_id"]} v{prop["rule_version"]}', prop["quote"], prop["reason"]):
                self.assertIn(expected, link["basis"])
            self.assertIsInstance(link["attribution"], str)

    def test_review_status_in_label_and_reviews_on_node(self):
        graph, props = base_graph(), sample()
        add_propositions(graph, props)
        for prop in props:
            node = find_node(graph, prop)
            self.assertIn(prop["review_status"], node["label"])
            self.assertEqual(node["reviews"], prop["reviews"])
        self.assertEqual(find_node(graph, props[0])["reviews"], [])
        accepted = props[0]
        self.assertIn(f"{accepted['subject']} PRECEDES {accepted['object']}", find_node(graph, accepted)["label"])

    def test_each_attributed_review_is_in_the_edge_basis(self):
        graph, props = base_graph(), sample()
        add_propositions(graph, props)
        disputed = props[3]
        link = edges_to(graph, find_node(graph, disputed))[0]
        for review in disputed["reviews"]:
            self.assertIn(review["reviewer"], link["basis"])
            self.assertIn(review["note"], link["basis"])
        self.assertNotIn("Reviewer", edges_to(graph, find_node(graph, props[0]))[0]["basis"])

    def test_no_stance_or_ordering_edges(self):
        graph = base_graph()
        add_propositions(graph, sample())
        new = graph["edges"][len(base_graph()["edges"]):]
        self.assertFalse({e["relation"] for e in new} & FORBIDDEN)
        proposition_ids = {n["id"] for n in graph["nodes"] if n["kind"] == "proposition"}
        for edge in new:
            self.assertNotIn(edge["source"], proposition_ids)
        # Subject and object strings do not become nodes, so no ordering between them is inferred.
        self.assertFalse(any(n["label"] in ("the sun", "Fire 1") for n in graph["nodes"]))

    def test_inputs_are_not_mutated_and_empty_is_a_noop(self):
        graph, props = base_graph(), sample()
        before = copy.deepcopy(props)
        add_propositions(graph, props)
        self.assertEqual(props, before)
        empty = base_graph()
        add_propositions(empty, [])
        self.assertEqual(empty, base_graph())

    def test_node_reviews_are_copies(self):
        graph, props = base_graph(), sample()
        add_propositions(graph, props)
        find_node(graph, props[3])["reviews"].append({"reviewer": "X"})
        self.assertEqual(len(props[3]["reviews"]), 2)


if __name__ == "__main__":
    unittest.main()
