from copy import deepcopy
from .rules import normalize


def select(target, records):
    report = dict(target=target, proposed=[], records=deepcopy(records))

    if not records:
        return report

    seen_keys = set()

    for record in report["records"]:
        # Step 3: Set role and interpretation based on kind
        record["role"] = "context"
        record["interpretation"] = "unresolved" if record["kind"] == "origin" else "wording"

        # Step 4: Skip proposals when target is falsy, flags is nonempty or kind differs from 'origin'
        if not target or record["flags"] or record["kind"] != "origin":
            continue

        # Skip unless normalize(origin) equals normalize(target) exactly
        if normalize(record["origin"]) != normalize(target):
            continue

        # Step 5: Compute key=normalize(result)
        key = normalize(record["result"])

        # Skip empty keys and keys equal to normalize(target)
        if not key or key == normalize(target):
            continue

        # Set role='proposal' for all remaining matches
        record["role"] = "proposal"

        # Step 6: Track keys in a set. Append the original result only on its first normalized occurrence
        if key not in seen_keys:
            report["proposed"].append(record["result"])
            seen_keys.add(key)

    return report
