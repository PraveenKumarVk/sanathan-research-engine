"""Evidence graph scoped to the selected passages. IDs are type-qualified."""
from .rules import VOCABULARY
from .planner import signals


def build_graph(plan, records, reviews):
    nodes, edges = {}, []

    def node(kind, key, label):
        id_ = f"{kind}:{key}"
        nodes[id_] = {"id": id_, "kind": kind, "label": label}
        return id_

    for h in plan["hypotheses"]:
        node("reading", h["id"], h["reading"])
    for item in records:
        p = item["passage"]
        pid = p["id"]
        source = node("passage", pid, p["work"] + " " + p["reference"])
        book = node("work", p["work"], p["work"])
        edition = node("edition", p["source_id"], p["translator"] + " · " + p["edition"])

        def connect(origin, relation, target, basis, attribution="metadata", confidence=1.0):
            edges.append(dict(source=origin, relation=relation, target=target,
                              evidence=[pid], basis=basis, attribution=attribution,
                              confidence=confidence))
        connect(source, "DERIVED_FROM", edition, p["source_file"])
        connect(edition, "EDITION_OF", book, p["edition"])
        for concept, (cues, _) in VOCABULARY.items():
            matches = signals(p["text"], cues)
            if matches:
                connect(source, "MENTIONS", node("concept", concept, concept),
                        ", ".join(matches), "literal wording")
        for hid, cues in item["signals"].items():
            if cues:
                connect(source, "CUE_FOR", "reading:" + hid, ", ".join(cues), "literal wording")
        for review in reviews:
            if review["passage_id"] != pid:
                continue
            attribution = review["reviewer"]
            connect(source, review["relation"], "reading:" + review["reading"],
                    review["quote"], attribution, review["confidence"])
            if review.get("school"):
                connect(source, "ATTRIBUTED_TO", node("school", review["school"], review["school"]),
                        review["note"], attribution, review["confidence"])
    return dict(nodes=list(nodes.values()), edges=edges,
                legend="Confidence applies to a metadata or wording match, or the reviewer's judgment. "
                       "A shared word does not establish agreement.")


def connections(graph):
    """Group only exact concept mentions in distinct works and retain the passage IDs."""
    works = {}
    for edge in graph["edges"]:
        if edge["relation"] == "EDITION_OF":
            works[edge["evidence"][0]] = edge["target"].split(":", 1)[1]
    links = {}
    for edge in graph["edges"]:
        if edge["relation"] == "MENTIONS":
            concept = edge["target"].split(":", 1)[1]
            pid = edge["evidence"][0]
            links.setdefault(concept, {}).setdefault(works[pid], []).append(pid)
    return {tag: refs for tag, refs in links.items() if len(refs) > 1}


def add_propositions(graph, propositions):
    """Append extraction decisions and their attributed reviews to the run graph."""
    if not propositions:
        return None

    for prop in propositions:
        decision = prop["decision"]
        reason = prop["reason"]
        if decision == "accept":
            description = f"{prop['subject']} {prop['relation']} {prop['object']}"
            relation = "HAS_CANDIDATE"
        else:
            description = reason
            relation = "EXTRACTION_DECISION"

        node_id = f"proposition:{prop['id']}"
        reviews = [review.copy() for review in prop["reviews"]]
        graph["nodes"].append({
            "id": node_id,
            "kind": "proposition",
            "label": f"{decision} ({prop['review_status']}) · {description}",
            "reviews": reviews,
        })

        rule_id = f"{prop['rule_id']} v{prop['rule_version']}"
        basis_parts = [
            f"{rule_id} · Quote: {prop['quote']}",
            f"Modality: {prop['modality']}",
            f"Decision: {decision}",
            f"Reason: {reason}",
            "Confidence covers rule matching only.",
        ]
        for review in reviews:
            basis_parts.append(
                f"Review by {review['reviewer']} ({review['version']}): "
                f"{review['decision']} · {review['note']}"
            )

        passage_id = prop["passage_id"]
        graph["edges"].append({
            "source": f"passage:{passage_id}",
            "relation": relation,
            "target": node_id,
            "evidence": [passage_id],
            "attribution": rule_id,
            "basis": " · ".join(basis_parts),
            "confidence": 1.0,
        })
