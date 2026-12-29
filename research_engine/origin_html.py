from html import escape

PROCEEDS_NOTE = "The meaning of ‘proceeds from’ remains unresolved. This wording does not establish causation."
GENERAL_NOTE = "The relationship remains unresolved. This wording does not establish causation."


def _v(value):
    return 'Unknown' if value is None else escape(str(value))


def render(report, links):
    if report is None:
        return ''
    parts = ['<h2>Origin evidence</h2>']
    proposed = report.get('proposed') or []
    if proposed:
        parts.append('<h3>Proposed answer</h3>')
        parts.append(f'<p>{", ".join(escape(str(v)) for v in proposed)}</p>')
    else:
        parts.append('<h3>No proposed answer</h3>')

    for record in report.get('records') or []:
        checks = record.get('checks') or {}
        parts.append('<article>')
        parts.append(f'<p>{links([record["passage_id"]])}</p>')
        parts.append(f'<p>Work: {_v(record.get("work"))}</p>')
        parts.append(f'<p>Reference: {_v(record.get("reference"))}</p>')
        parts.append(f'<p>Translator: {_v(record.get("translator"))}</p>')
        parts.append(f'<p>Edition: {_v(record.get("edition"))}</p>')
        parts.append(f'<p>Source: {_v(record.get("source_id"))}</p>')
        parts.append(f'<p>Passage: {_v(record.get("passage_id"))}</p>')
        parts.append(f'<p>Start: {_v(record.get("start"))}, End: {_v(record.get("end"))}</p>')
        parts.append(f'<p>Quote start: {_v(checks.get("quote_start"))}, '
                     f'Quote end: {_v(checks.get("quote_end"))}</p>')

        parts.append(f'<p>Speaker: {_v(record.get("speaker"))}</p>')
        speech = record.get('speech')
        if speech is not None:
            parts.append(f'<p>Speech cue: {_v(speech.get("cue"))}, Line: {_v(speech.get("line"))}, '
                         f'Start: {_v(speech.get("start"))}, End: {_v(speech.get("end"))}</p>')

        quote = record.get('quote')
        parts.append(f'<blockquote style="white-space:pre-wrap">{_v(quote)}</blockquote>')
        sentence = record.get('sentence')
        if sentence is not None and sentence != quote:
            parts.append(f'<p style="white-space:pre-wrap">Sentence: {_v(sentence)}</p>')

        parts.append(f'<p>Origin: {_v(record.get("origin"))}</p>')
        parts.append(f'<p>Predicate: {_v(record.get("predicate"))}</p>')
        parts.append(f'<p>Result: {_v(record.get("result"))}</p>')
        parts.append(f'<p>Role: {_v(record.get("role"))}</p>')
        flags = record.get('flags') or []
        parts.append(f'<p>Flags: {", ".join(escape(str(f)) for f in flags) or "none"}</p>')

        if record.get('interpretation') == 'unresolved':
            predicate = str(record.get('predicate') or '')
            note = PROCEEDS_NOTE if predicate.lower().startswith('proceed') else GENERAL_NOTE
            parts.append(f'<p>{note}</p>')
        if record.get('kind') == 'production':
            parts.append('<p>Production: wording only.</p>')
        parts.append('</article>')
    return ''.join(parts)
