"""Interactive claim review and correction."""

from .adjudication import apply


def _prompt(inp, out, message):
    out.write(message)
    out.flush()
    line = inp.readline()
    return None if line == "" else line.strip()


def review(records, passages, votes, reviewer, school, inp, out):
    """Prompt a reviewer over accepted records and return all votes."""
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Reviewer must be a nonblank string")
    if not isinstance(school, str) or not school.strip():
        raise ValueError("School must be a nonblank string")
    apply(records, votes)
    if not isinstance(passages, dict):
        raise ValueError("Passages must be a dict")

    reviewer = reviewer.strip()
    accumulated = list(votes)
    reviewed_ids = {vote["id"] for vote in votes if vote["reviewer"].strip() == reviewer}

    for record in records:
        record_id = record["id"]
        if record["decision"] != "accept" or record_id in reviewed_ids:
            continue

        passage_id = record.get("passage_id")
        passage = passages.get(passage_id) if isinstance(passage_id, str) else None
        if not isinstance(passage, dict) or not isinstance(passage.get("text"), str):
            raise ValueError(f"Missing or invalid passage for record {record_id!r}")

        quote = record["quote"]
        out.write(
            f"Record {record_id} ({record.get('source_id', '')}): {record.get('reference', '')}\n"
            f"Speaker: {record.get('speaker', '')}\n"
            f"Passage: {passage['text']}\n"
            f"Quote: {quote}\n"
            f"Triple: ({record['subject']}, {record['relation']}, {record['object']})\n"
        )

        while True:
            command = _prompt(inp, out, "Commands: confirm, reject, correct, skip, quit\n")
            if command is None or command == "quit":
                return accumulated
            if command == "skip":
                break
            if command not in ("confirm", "reject", "correct"):
                out.write(f"Error: Unknown command {command!r}\n")
                continue

            vote = dict(
                id=record_id,
                quote=quote,
                reviewer=reviewer,
                school=school,
                decision="confirm" if command == "correct" else command,
            )
            if command == "correct":
                correction = {}
                for field in ("subject", "relation", "object"):
                    value = _prompt(inp, out, f"{field.capitalize()}: ")
                    if value is None:
                        return accumulated
                    correction[field] = value
                vote["correction"] = correction

            try:
                apply(records, accumulated + [vote])
            except ValueError as error:
                out.write(f"Error: {error}\n")
                continue

            accumulated.append(vote)
            reviewed_ids.add(record_id)
            break

    return accumulated
