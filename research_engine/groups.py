from collections import defaultdict
from typing import Any


def _is_valid_row(row: dict[str, Any]) -> bool:
    """Check if a row has valid provenance and integer line bounds."""
    required_provenance = ("source_id", "work", "edition", "translator")
    for field in required_provenance:
        if field not in row or row[field] is None or row[field] == "":
            return False
        if not isinstance(row[field], str):
            return False
        if row[field].strip() == "":
            return False

    line_start = row.get("line_start")
    line_end = row.get("line_end")

    if type(line_start) is not int or type(line_end) is not int:
        return False
    if line_start < 1 or line_end < line_start:
        return False

    return True


def _make_row_id(row: dict[str, Any]) -> str:
    """Extract a stable ID from a row dict."""
    return str(row.get("id", hash(tuple(sorted(row.items())))))


def components(passages: dict[str, dict[str, Any]]) -> dict[str, tuple[str, ...]]:
    """Map each passage ID to its sorted component of overlapping passages."""
    result = {pid: (pid,) for pid in passages}
    groups = defaultdict(list)
    for pid, row in passages.items():
        if not _is_valid_row(row):
            continue

        provenance = (
            row["source_id"],
            row["work"],
            row["edition"],
            row["translator"],
        )
        start = row["line_start"]
        end = row["line_end"]

        groups[provenance].append((start, end, pid))

    for rows in groups.values():
        rows.sort()
        current_component: list[str] = []
        running_max_end = rows[0][1]

        for start, end, pid in rows:
            if start > running_max_end:
                result.update(dict.fromkeys(current_component, tuple(sorted(current_component))))
                current_component = []

            current_component.append(pid)
            running_max_end = max(running_max_end, end)

        result.update(dict.fromkeys(current_component, tuple(sorted(current_component))))

    return result
