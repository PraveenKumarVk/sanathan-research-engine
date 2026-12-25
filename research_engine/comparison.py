"""Attributed comparisons between claims and local papers."""
from .corpus import digest
from .rules import normalize


def compare(claims, papers, entries):
    """Compare claims against papers using provided review entries.

    Args:
        claims: List of claim dicts with 'id' key.
        papers: List of paper dicts with 'id' and 'version' keys.
        entries: List of review entry dicts.

    Returns:
        List of dicts with keys 'review', 'paper', 'claim_id' in input order.

    Raises:
        ValueError: If any entry is invalid, claim unknown, or paper/version mismatch.
    """
    if not entries:
        return []

    # Index claims by id
    claim_index = {c["id"]: c for c in claims}

    # Index papers by (id, version)
    paper_index = {}
    for p in papers:
        key = (p["id"], p["version"])
        paper_index[key] = p

    # Validate and process each entry
    results = []
    for entry in entries:
        # Validate entry is a dict
        if not isinstance(entry, dict):
            raise ValueError("Each entry must be a dict")

        # Validate required fields exist and are nonblank strings
        required_fields = ["claim_id", "paper_id", "paper_version", "excerpt", "method",
                          "finding", "limitation", "reviewer", "note", "category"]
        for field in required_fields:
            if field not in entry:
                raise ValueError(f"Missing required field: {field}")
            value = entry[field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Field {field} must be a nonblank string")

        # Validate claim exists
        claim_id = entry["claim_id"]
        if claim_id not in claim_index:
            raise ValueError(f"Unknown claim: {claim_id}")

        # Validate paper exists and version matches
        paper_id = entry["paper_id"]
        paper_version = entry["paper_version"]
        key = (paper_id, paper_version)
        if key not in paper_index:
            raise ValueError(f"Unknown paper or version: {paper_id} {paper_version}")

        # Validate excerpt is literal substring of abstract
        paper = paper_index[key]
        abstract = paper["abstract"]
        excerpt = entry["excerpt"]
        if excerpt not in abstract:
            raise ValueError(f"Excerpt not found in abstract: {excerpt!r}")

        # Validate category
        allowed_categories = {"analogy", "prediction", "supports", "challenges", "inconclusive"}
        if entry["category"] not in allowed_categories:
            raise ValueError(f"Invalid category: {entry['category']}")

        # Build result dict
        result = {
            "review": entry,
            "paper": paper,
            "claim_id": claim_id
        }
        results.append(result)

    return results
