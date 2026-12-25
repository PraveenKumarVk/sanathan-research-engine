"""One bounded research session with deterministic follow-up priority."""
from .research import investigate
from .rules import normalize


def agenda(run):
    plan = run["plan"]
    queue = []
    seen = {normalize(run["request"]["question"])}
    topic = plan["topic"] if plan["topic"] != "general" else " ".join(plan["terms"][:5])
    if not topic or not run["evidence"]:
        return queue
    # Probe the reading with least evidence first. Equal counts favor the alternative.
    for reading in sorted(run["analysis"]["readings"], key=lambda h: (len(h["leads"]), -int(h["id"][1:]))):
        question = f'Concerning {topic}, {reading["question"][0].lower()}{reading["question"][1:]}'
        if normalize(question) not in seen:
            targeted = dict(anchors=plan["anchors"], cues=reading["cues"]) if reading["cues"] else None
            queue.append(dict(question=question, targeted=targeted, reason=f'{reading["id"]} had {len(reading["leads"])} leads. '
                              'Check the less represented reading first.', work=run["searches"][0]["guide"]["effective_work"]))
            seen.add(normalize(question))
    others = [c for c in run["analysis"]["shared"] if c != topic]
    other = others[0] if others else "its limits"
    question = f"How do texts describe {topic} and {other}?"
    if normalize(question) not in seen:
        queue.append(dict(question=question, reason="Compare recurring wording across available works.",
                          work=run["request"]["work"]))
    return queue


def study(database, question, *, limit=5, work=None, reference=None, follow=0, **inputs):
    if type(follow) is not int or not 0 <= follow <= 3:
        raise ValueError("Use 0–3 follow-up searches")
    root = investigate(database, question, limit=limit, work=work, reference=reference, **inputs)
    root["request"]["follow"] = follow
    root["queue"] = agenda(root)
    root["followups"] = []
    seen = [p["passage"]["id"] for p in root["evidence"]]
    for item in root["queue"][:follow]:
        child = investigate(database, item["question"], work=item["work"], limit=limit,
                            exclude=seen, targeted=item.get("targeted"), **inputs)
        seen.extend(p["passage"]["id"] for p in child["evidence"])
        if child["index"] != root["index"]:
            raise ValueError("Index changed between searches")
        root["followups"].append(child)
    root["additional_passages"] = len(seen) - len(root["evidence"])
    root["stop"] = ("Queue exhausted." if len(root["followups"]) == len(root["queue"])
                    else f"Stopped at the configured follow-up budget ({follow}).")
    return root
