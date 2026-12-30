"""HTML for origin sequences and meaning reviews."""
from html import escape

PENDING = 'Pending human review'
SEQUENCE_NOTE = ('Machine proposal from source wording only. '
                 'It does not establish causation and is not human validation.')
REVIEW_NOTE = ('Human judgments are listed as recorded. '
               'Competing judgments stay visible. No consensus is implied.')


def _v(value):
    return escape(str(value))


def _status(row):
    status = row.get('review_status')
    if status == 'unreviewed' or not row.get('reviews'):
        return f'{_v(status)} ({PENDING})'
    return _v(status)


def _step(record, row, links):
    return (f'<li>Origin: {_v(record.get("origin"))}; '
            f'Predicate: {_v(record.get("predicate"))}; '
            f'Result: {_v(record.get("result"))}; '
            f'Review status: {_status(row)}; '
            f'Passage: {links([record.get("passage_id")])}</li>')


def _judgment(item):
    return (f'<li>Reviewer: {_v(item.get("reviewer"))}; '
            f'Version: {_v(item.get("version"))}; '
            f'Decision: {_v(item.get("decision"))}; '
            f'Note: {_v(item.get("note"))}</li>')


def _entry(record, row, links):
    parts = ['<article>',
             f'<p>Origin: {_v(record.get("origin"))}</p>',
             f'<p>Predicate: {_v(record.get("predicate"))}</p>',
             f'<p>Result: {_v(record.get("result"))}</p>',
             f'<p>Speaker: {"Unknown" if record.get("speaker") is None else _v(record.get("speaker"))}</p>',
             f'<blockquote style="white-space:pre-wrap">{_v(record.get("quote"))}</blockquote>',
             f'<p>Passage: {links([record.get("passage_id")])}</p>',
             f'<p>Meaning ID: {_v(row.get("meaning_id"))}</p>',
             f'<p>Review status: {_status(row)}</p>']
    reviews = row.get('reviews') or []
    if reviews:
        parts.append('<ul>')
        parts.extend(_judgment(item) for item in reviews)
        parts.append('</ul>')
    parts.append('</article>')
    return ''.join(parts)


def render(analysis, links):
    if not analysis:
        return ''
    origins = analysis.get('origins')
    rows = analysis.get('origin_reviews')
    if not origins or not rows:
        return ''
    records = origins.get('records') or []
    if not records:
        return ''
    pairs = list(zip(records, rows))

    parts = []
    sequences = []
    for chain in analysis.get('origin_sequences') or []:
        steps = [pairs[i] for i in chain if isinstance(i, int) and 0 <= i < len(pairs)]
        if steps:
            sequences.append(steps)
    if sequences:
        parts.append('<h3>Proposed sequence</h3>')
        parts.append(f'<p>{SEQUENCE_NOTE}</p>')
        for steps in sequences:
            parts.append('<ol>')
            parts.extend(_step(record, row, links) for record, row in steps)
            parts.append('</ol>')

    parts.append('<h3>Meaning reviews</h3>')
    parts.append(f'<p>{REVIEW_NOTE}</p>')
    parts.extend(_entry(record, row, links) for record, row in pairs)
    return ''.join(parts)
