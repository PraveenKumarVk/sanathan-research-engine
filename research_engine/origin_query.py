"""Query planning for origin and production relationships."""
import re
from .rules import normalize, concepts


def plan(question):
    if not isinstance(question, str) or not question.strip():
        return None

    normalized = normalize(question)

    match = re.fullmatch(
        r'what (?:does (?:the )?[\w ]+? say )?(?:arises|proceeds) from (\w+(?: \w+){0,3})',
        normalized
    )

    if match:
        target = match.group(1)
        return dict(
            target=target,
            probe=dict(
                anchors=[target],
                cues=['proceeds', 'arises', 'produces']
            )
        )

    if 'consciousness' in concepts(normalized) and 'matter' in concepts(normalized):
        return dict(
            target=None,
            probe=dict(
                anchors=['consciousness', 'matter'],
                cues=['proceeds', 'arises', 'produces']
            )
        )

    return None
