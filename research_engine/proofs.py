"""Deterministic proof chains over confirmed PRECEDES claims."""

from collections import defaultdict, deque
from operator import itemgetter


def derive(claims):
    """Return convention proofs from the confirmed claims of a snapshot."""
    if not isinstance(claims, list):
        raise ValueError("Claims must be a list")

    scopes = defaultdict(lambda: defaultdict(list))
    for claim in claims:
        if not isinstance(claim, dict) or claim.get("relation") != "PRECEDES":
            raise ValueError("Each claim must be a PRECEDES edge")

        for field in ("id", "source_id", "subject", "object"):
            value = claim.get(field)
            if not isinstance(value, str) or not value:
                raise ValueError(f"Claim {field} must be a nonempty string")

        school = claim.get("school")
        if not isinstance(school, str):
            raise ValueError("Claim school must be a string")
        if school:
            scope = (claim["source_id"], school)
            scopes[scope][claim["subject"]].append((claim["id"], claim["object"]))

    proofs = []
    for (source_id, school), outgoing in scopes.items():
        for edges in outgoing.values():
            edges.sort(key=itemgetter(0))

        for subject in outgoing:
            visited = {subject}
            queue = deque([(subject, [])])
            # Claim-ID order makes first discovery the lexicographically first shortest path.
            while queue:
                node, premises = queue.popleft()
                for claim_id, target in outgoing.get(node, ()):
                    if target in visited:
                        continue
                    visited.add(target)
                    path = premises + [claim_id]
                    queue.append((target, path))
                    proofs.append({
                        "source_id": source_id,
                        "school": school,
                        "subject": subject,
                        "object": target,
                        "rule": "given" if len(path) == 1 else "precedes-transitive-v1",
                        "premises": path,
                    })

    proofs.sort(key=itemgetter("source_id", "school", "subject", "object"))
    return proofs
