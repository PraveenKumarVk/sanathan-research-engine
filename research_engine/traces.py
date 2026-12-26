"""Attach source evidence to derived proofs."""

from copy import deepcopy

from .inference import derive
from .paths import three


def trace(edges, records):
    """Return derived proofs with evidence from confirmed records."""
    if not edges:
        return []

    proofs = derive(edges)
    by_edge_id = {edge["id"]: edge for edge in edges}
    proofs.extend(three(list(by_edge_id.values())))
    proofs.sort(key=lambda proof: proof["steps"])

    # Build lookup by original_id
    by_original_id = {}
    for record in records:
        by_original_id[record["id"]] = record

    result = []
    for proof in proofs:
        steps = proof["steps"]
        evidence = []
        for step_id in steps:
            edge = by_edge_id.get(step_id)
            if edge is None:
                raise ValueError(f"Missing edge {step_id!r} in proof steps")

            original_id = edge["original_id"]
            record = by_original_id.get(original_id)
            if record is None:
                raise ValueError(f"Missing record {original_id!r} for edge {step_id!r}")

            # Validate record status and effective id
            if record["review_status"] != "confirmed":
                raise ValueError(f"Record {original_id!r} is not confirmed")

            if record["effective"] is None:
                raise ValueError(f"Record {original_id!r} has no effective id")

            if record["effective"]["id"] != step_id:
                raise ValueError(f"Effective id {record['effective']['id']!r} does not match step {step_id!r}")

            # Deep copy evidence fields
            item = deepcopy(dict(
                original_id=record["id"],
                quote=record["quote"],
                reference=record["reference"],
                speaker=record["speaker"],
                reviews=record["reviews"],
                effective=record["effective"]
            ))
            evidence.append(item)

        # Create new proof with evidence, preserving all other fields
        new_proof = deepcopy(proof)
        new_proof["evidence"] = evidence
        result.append(new_proof)

    return result
