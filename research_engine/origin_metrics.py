"""Development scoring for origin studies."""

COUNTS = ("found", "expected", "counter_found", "counter_expected", "duplicates", "abstentions")
MISMATCH = "Development cases do not align"


def _aligned(cases, runs, previous):
    if not (len(cases) == len(runs) == len(previous)):
        return False
    for case, run, prior in zip(cases, runs, previous):
        if case["id"] != prior["id"] or case["question"] != run["request"]["question"]:
            return False
    return True


def score(cases, runs, previous):
    """Score aligned development cases against study runs and a previous snapshot."""
    if not _aligned(cases, runs, previous):
        raise ValueError(MISMATCH)
    result = {"cases": [], "totals": {key: 0 for key in COUNTS}}
    for case, run, prior in zip(cases, runs, previous):
        ids = [item["passage"]["id"] for item in run.get("evidence") or []]
        origins = (run.get("analysis") or {}).get("origins") or {}
        proposed = list(origins.get("proposed") or [])
        expected_ids = list(case.get("expected_ids") or [])
        counter_ids = list(case.get("counter_ids") or [])
        current = set(ids)
        before = set(prior.get("ids") or [])
        row = {
            "id": case["id"],
            "ids": ids,
            "proposed": proposed,
            "gained": [pid for pid in expected_ids if pid in current and pid not in before],
            "lost": [pid for pid in expected_ids if pid in before and pid not in current],
            "missing": [pid for pid in expected_ids if pid not in current],
            "found": len(current & set(expected_ids)),
            "expected": len(expected_ids),
            "counter_found": len(current & set(counter_ids)),
            "counter_expected": len(counter_ids),
            "duplicates": len(ids) - len(current),
            "abstentions": int(not proposed),
        }
        result["cases"].append(row)
        for key in COUNTS:
            result["totals"][key] += row[key]
    return result
