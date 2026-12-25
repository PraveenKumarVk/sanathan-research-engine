"""Finite research plans. Probe phrases locate leads for both sides of an interpretation."""

from .rules import concepts, normalize, contains, VOCABULARY
from .retrieval import query_plan

# Each pair is a reading to test and one contrasting reading. None is an assertion.
TEMPLATES = {
    "creation": [
        ("A source or maker is identified.", "What is said to originate or make the world?",
         ["first origin", "maker of", "created the world", "creator of", "formed it"]),
        ("The account leaves the origin uncertain.", "Does the text question who knows the origin?",
         ["who knows", "knows not", "perhaps", "who can here declare"]),
    ],
    "purusha": [
        ("The figure encompasses the world.", "Where does the account describe the whole or its parts?",
         ["all that", "one fourth", "thousand heads", "pervading"]),
        ("A ritual sequence explains the account.", "What is offered, divided or produced through sacrifice?",
         ["sacrifice", "victim", "divided", "offering"]),
    ],
    "cycles": [
        ("Worlds arise repeatedly.", "What language marks repetition or return?",
         ["again", "yugas", "day and night", "reborn"]),
        ("An enduring reality lies outside the cycle.", "What is described as lasting through dissolution?",
         ["imperishable", "unborn", "changeless", "eternal"]),
    ],
    "consciousness": [
        ("Consciousness is described as enduring or independent.", "Which phrases suggest independence?",
         ["unchanging", "eternal", "independent", "pure consciousness", "non changing"]),
        ("Descriptions depend on conditions or states.", "Which phrases point to states, perception or change?",
         ["depends", "state", "perceiving", "dream", "sleep", "arises"]),
    ],
    "transformation": [
        ("Change is attributed to natural processes.", "Which words describe how change occurs?",
         ["natural creative forces", "nature", "change", "transfer of powers"]),
        ("The passage interprets change in spiritual terms.", "Whose explanation connects it to spiritual practice?",
         ["spiritual birth", "spiritual man", "spiritual being", "liberation"]),
    ],
    "being": [
        ("Being is treated as primary.", "How does the passage describe unity?",
         ["one only", "without a second", "just being"]),
        ("The text considers a different starting point.", "Is an opposing account quoted, challenged or accepted?",
         ["non being", "some people say", "how could"]),
    ],
    "liberation": [
        ("Liberation is connected with knowledge.", "Where is knowledge linked to release?",
         ["knowledge", "wisdom", "discernment"]),
        ("Practice or devotion is emphasized.", "What roles are assigned to practice and devotion?",
         ["devotion", "practice", "meditation", "action"]),
    ],
    "evolution": [
        ("The author may be describing biological change.", "Are populations, inheritance or species discussed?",
         ["heredity", "species", "inheritance", "natural selection"]),
        ("The language may concern spiritual development.", "Is the passage about spiritual practice or rebirth?",
         ["spiritual", "rebirth", "soul", "incarnation"]),
    ],
    "atman": [
        ("The passage suggests identity or unity.", "Which phrases suggest a single self?",
         ["one only", "one self", "same self", "without a second", "one with"]),
        ("The passage distinguishes subjects or selves.", "Which distinctions or differences are retained?",
         ["different", "individual", "distinct", "many selves"]),
    ],
}
GENERIC = [
    ("The wording occurs directly in a translation.", "Which translated passages contain the requested wording?", []),
    ("A qualification or a commentator may change the reading.", "What qualifications occur near the same terms?",
     ["not", "never", "but", "however", "perhaps", "doubt", "denies"]),
]


def make_plan(question, work=None, reference=None, limit=5):
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 500:
        raise ValueError("Use a question between 1 and 500 characters")
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Research limit must be 1–20 per search")
    _, terms, _ = query_plan(question, reference, "guided")
    terms = [w for w in terms if len(w) > 1 and w not in
             {"there", "evidence", "textual", "discuss", "texts", "through", "between"}]
    if not terms and not reference:
        raise ValueError("Add a searchable term or a reference")
    tags = concepts(question)
    topic = next((tag for tag in TEMPLATES if tag in tags and tag != "creation"), None)
    topic = topic or ("creation" if "creation" in tags else "general")
    readings = TEMPLATES.get(topic, GENERIC)
    probes = [dict(id=f"H{i}", reading=reading, question=prompt, cues=cues)
              for i, (reading, prompt, cues) in enumerate(readings, 1)]
    anchors = VOCABULARY[topic][1] if topic in VOCABULARY else terms[:4]
    return dict(topic=topic, concepts=tags, hypotheses=probes, anchors=anchors,
                terms=terms, limit=limit, work=work, reference=reference,
                null_reading="The selected evidence may be insufficient to decide.",
                rule="Original question first, then each reading with a topic term and one cue.")


def signals(text, words):
    plain = normalize(text)
    return [word for word in words if contains(plain, word)]
