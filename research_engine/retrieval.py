"""Exact-reference and lexical retrieval with source-local context."""

import json
import re
import sqlite3
import platform
from contextlib import closing
from pathlib import Path

from .corpus import quality_flags
from . import rules

STOP_WORDS = set("a an and are as at be by can did do does for from how in is it its of on or that the their to was were what when where which who why with would say says about described describe".split())


def evidence(connection, passage_id):
    result = connection.execute(
        "SELECT record, partition FROM passages WHERE id = ?", (passage_id,)
    ).fetchone()
    if result is None:
        raise KeyError(passage_id)
    row = json.loads(result[0])
    repeated = False
    if row["reference_granularity"] in ("verse", "sutra"):
        repeated = connection.execute(
            "SELECT COUNT(*) FROM passages WHERE source_id = ? AND reference = ?",
            (row["source_id"], row["reference"])
        ).fetchone()[0] > 1
    row["quality_flags"] = quality_flags(row, repeated)
    row["partition"] = result[1]
    return row


def context(connection, row, neighbors):
    if not neighbors:
        return []
    # Whole Rigveda hymns preserve short verse context and duplicate printed numbering.
    if row["work"] == "Rigveda" and row["reference_granularity"] == "verse":
        prefix = row["reference"].rsplit(".", 1)[0] + "."
        ids = connection.execute(
            """SELECT id FROM passages WHERE source_id = ? AND reference LIKE ?
               ORDER BY line_start, id""", (row["source_id"], prefix + "%")
        ).fetchall()
    else:
        before = connection.execute(
            """SELECT id FROM passages WHERE source_id = ? AND (line_start, id) < (?, ?)
               ORDER BY line_start DESC, id DESC LIMIT ?""",
            (row["source_id"], row["line_start"], row["id"], neighbors)
        ).fetchall()
        after = connection.execute(
            """SELECT id FROM passages WHERE source_id = ? AND (line_start, id) > (?, ?)
               ORDER BY line_start, id LIMIT ?""",
            (row["source_id"], row["line_start"], row["id"], neighbors)
        ).fetchall()
        ids = list(reversed(before)) + after
    return [evidence(connection, item[0]) for item in ids if item[0] != row["id"]]


STRATEGIES = {"guided": ("phrase", "bm25"), "bm25": ("bm25",), "phrase": ("phrase",),
              "phrase-first": ("phrase", "bm25")}
WEIGHTS = {"id": 0, "work": 2, "reference": 3, "text": 1}


def query_plan(query, reference, strategy):
    """Construct FTS expressions from words only. User punctuation cannot inject FTS operators."""
    tokens = re.findall(r"[^\W_]+", query.lower())
    terms = list(dict.fromkeys(token for token in tokens if token not in STOP_WORDS))
    expressions = {
        "phrase": '"' + " ".join(tokens) + '"' if tokens else "",
        "bm25": " OR ".join(f'"{word}"' for word in terms),
    }
    stages = []
    if reference is not None:
        stages.append(("exact_reference", reference))
    stages.extend((method, expressions[method]) for method in STRATEGIES[strategy]
                  if expressions[method])
    return tokens, terms, stages


def probe_expression(anchors, cues):
    def group(words):
        return "(" + " OR ".join(f'"{word}"' for word in words) + ")"
    return group(anchors) + " AND " + group(cues)


def candidates(connection, method, expression, work, limit, exclude=()):
    if method == "exact_reference":
        rows = connection.execute(
            """SELECT id, work, reference, source_id, line_start FROM passages
               WHERE reference = ? AND (? IS NULL OR work = ? COLLATE NOCASE)
               ORDER BY source_id, line_start, id LIMIT ?""",
            (expression, work, work, limit + 1))
    else:
        placeholders = ",".join("?" for _ in exclude)
        omit = f"AND p.id NOT IN ({placeholders})" if exclude else ""
        weights = ", ".join(map(str, WEIGHTS.values()))
        rows = connection.execute(
            f"""SELECT p.id, p.work, p.reference,
                       bm25(passage_search, {weights}) AS score,
                       snippet(passage_search, -1, '[', ']', ' … ', 18) AS snippet
                FROM passage_search JOIN passages p ON p.id = passage_search.id
                WHERE passage_search MATCH ? AND (? IS NULL OR p.work = ? COLLATE NOCASE)
                {omit} ORDER BY score, p.id LIMIT ?""",
            (expression, work, work, *exclude, limit + 1))
    return [dict(row) for row in rows]


def run_search(database, query="", *, work=None, reference=None, limit=10, neighbors=1,
               strategy="bm25", probe=None, exclude=()):
    """Return the complete local decision record and its evidence in a single snapshot."""
    if limit < 1 or neighbors < 0:
        raise ValueError("limit must be positive and neighbors nonnegative")
    if not query.strip() and reference is None:
        raise ValueError("Provide a query or exact reference")
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy}")
    tokens, terms, stages = query_plan(query, reference, strategy)
    request = dict(query=query, work=work, reference=reference, limit=limit,
                   neighbors=neighbors, strategy=strategy)
    if exclude:
        if reference is not None:
            raise ValueError("Exclusions apply only to follow-up searches")
        request["exclude"] = list(exclude)
    if probe is not None:
        if not all(isinstance(group, list) and group and
                   all(isinstance(w, str) and re.fullmatch(r"[\w ]+", w) for w in group)
                   for group in (probe["anchors"], probe["cues"])):
            raise ValueError("Invalid probe terms")
        stages = [("probe", probe_expression(probe["anchors"], probe["cues"]))]
        request["probe"] = probe
    results = []
    steps = []
    selected = {}
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        metadata = None
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='index_metadata'"
        ).fetchone():
            metadata = json.loads(connection.execute("SELECT metadata FROM index_metadata").fetchone()[0])
        guide = None
        if strategy == "guided" and probe is None:
            names = rules.focus(query, [r[0] for r in connection.execute(
                "SELECT DISTINCT work FROM passages ORDER BY work")])
            scoped = work or (names[0] if len(names) == 1 else None)
            groups = rules.expand(query)
            guide = dict(rules=rules.VERSION, named_works=names, effective_work=scoped,
                         expansions=groups)
            if groups:
                expression = " AND ".join("(" + " OR ".join(f'"{w}"' for w in words) + ")"
                                          for words in groups.values())
                stages.insert(int(reference is not None) + 1, ("concepts", expression))
            # Some collections have named texts as references, e.g. individual Upanishads.
            if scoped:
                titles = [r[0] for r in connection.execute(
                    "SELECT DISTINCT reference FROM passages WHERE work = ? COLLATE NOCASE ORDER BY reference",
                    (scoped,)) if len(r[0].split()) > 1 and not any(c.isdigit() for c in r[0])
                    and rules.contains(rules.normalize(query), rules.normalize(r[0]))]
                if len(titles) == 1:
                    title = rules.normalize(titles[0])
                    guide["title"] = titles[0]
                    topical = [t for t in terms if t not in title.split()]
                    topical.extend(word for words in groups.values() for word in words
                                   if word not in topical)
                    expr = f'reference : "{title}"'
                    if topical:
                        expr += ' AND (' + ' OR '.join(f'"{t}"' for t in topical) + ')'
                    stages.insert(int(reference is not None), ("title", expr))
            work = scoped
        for method, expression in stages:
            # A later list can lose at most as many IDs as already occupy the top k.
            rows = candidates(connection, method, expression, work, limit, exclude)
            steps.append({
                "method": method, "expression": expression,
                "order": (["source_id", "line_start", "id"] if method == "exact_reference"
                          else ["score", "id"]),
                "more_matches": len(rows) > limit, "candidates": rows[:limit],
            })
            for rank, candidate in enumerate(rows[:limit], 1):
                candidate["rank"] = rank
                passage_id = candidate["id"]
                if passage_id in selected:
                    candidate.update(decision="duplicate", final_rank=selected[passage_id])
                elif len(results) == limit:
                    candidate.update(decision="limit", final_rank=None)
                else:
                    selected[passage_id] = len(results) + 1
                    candidate.update(decision="selected", final_rank=selected[passage_id])
                    row = evidence(connection, passage_id)
                    results.append({"method": method, "passage": row,
                                    "context": context(connection, row, neighbors)})
    return {
        "version": 1, "request": request, "index": metadata,
        "runtime": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version},
        "tokens": tokens, "bm25_terms": terms, "weights": WEIGHTS.copy(),
        "merge": "Process stages in order. Keep the first occurrence of each passage ID up to the limit.",
        "steps": steps, "results": results,
        **({"guide": guide} if guide else {}),
    }


def search(database, query="", **options):
    """Preserve the original evidence-only API."""
    return run_search(database, query, **options)["results"]
