
"""Source-supported Gujarati question-generation strategies.

This module extends definition-based generation with additional
question categories.

Design principles:
- Preserve answers from the source text.
- Do not invent missing scientific information.
- Respect paragraph and explicit Q&A boundaries.
- Flag unresolved contextual references.
- Support multiple distinct questions from a page.
- Require no external libraries or paid services.
"""

from __future__ import annotations

import re

from . import rules as R
from .langdetect import script_counts


# ------------------------------------------------------------------
# Sentence boundaries
# ------------------------------------------------------------------

_SENTENCE_SPLIT = re.compile(
    r"(?<=[.!?\u0964])\s+"
)


# ------------------------------------------------------------------
# Same-sentence causal patterns
# ------------------------------------------------------------------

_CAUSAL_PATTERNS = [
    (
        "gu_reason_karan_ke",
        re.compile(
            r"^(?P<effect>.+?)"
            r"\s*[,;:]?\s+"
            r"(?:કારણ|કારણે)\s+કે\s+"
            r"(?P<cause>.+)$"
        ),
    ),
    (
        "gu_reason_hovathi",
        re.compile(
            r"^(?P<cause>.+?)\s+"
            r"હોવાથી"
            r"\s*[,;:]?\s+"
            r"(?P<effect>.+)$"
        ),
    ),
    (
        "gu_reason_karane",
        re.compile(
            r"^(?P<cause>.+?)\s+"
            r"કારણે"
            r"\s*[,;:]?\s+"
            r"(?P<effect>.+)$"
        ),
    ),
    (
        "gu_reason_tethi",
        re.compile(
            r"^(?P<cause>.+?)"
            r"\s*[,;:]?\s+"
            r"તેથી\s+"
            r"(?P<effect>.+)$"
        ),
    ),
]


# ------------------------------------------------------------------
# Cross-sentence causal patterns
# ------------------------------------------------------------------

_LEADING_KARAN_KE = re.compile(
    r"^(?:કારણ|કારણે)\s+કે\s+"
    r"(?P<cause>.+)$"
)

_LEADING_TETHI = re.compile(
    r"^તેથી\s+(?P<effect>.+)$"
)


# ------------------------------------------------------------------
# Context and quality safeguards
# ------------------------------------------------------------------

_CONTEXT_REFERENCE = re.compile(
    r"(?:^|\s)(?:"
    r"આ\s+પ્રક્રિયા\S*"
    r"|આ\s+પદ્ધતિ\S*"
    r"|આ\s+સંયોજન\S*"
    r"|આ\s+બંધારણ\S*"
    r"|આ\s+પરિસ્થિતિ\S*"
    r"|ઉપરોક્ત"
    r"|ઉપર\s+દર્શાવેલ\S*"
    r"|નીચે\s+દર્શાવેલ\S*"
    r"|આમ"
    r"|અહીં"
    r"|ત્યાં"
    r"|તે"
    r"|તેઓ"
    r"|તેને"
    r"|તેમના"
    r")(?:\s|$|[.,;:])"
)

_INCOMPLETE_START = re.compile(
    r"^(?:કે|અને|અથવા|પરંતુ|કારણ\s+કે|તેથી)"
    r"(?:\s|$)"
)

_QUESTION_MARKERS = re.compile(
    r"(?:શા\s+માટે|કારણ\s+આપો|સમજાવો)"
)

_GENERIC_CLAUSES = {
    "આ",
    "તે",
    "આમ",
    "અહીં",
    "ત્યાં",
    "આ પ્રક્રિયા",
    "આ પદ્ધતિ",
    "તે પ્રક્રિયા",
    "તે પદ્ધતિ",
}


# ------------------------------------------------------------------
# Conservative candidate limits
# ------------------------------------------------------------------

_MIN_CLAUSE_WORDS = 3
_MIN_GUJARATI_CHARACTERS = 8

_MAX_QUESTION_CHARS = 300
_MAX_ANSWER_CHARS = 600


def _clean_clause(text: str) -> str:
    """Remove surrounding whitespace and punctuation."""

    text = re.sub(r"\s+", " ", text).strip()

    return text.strip(" \t\r\n.,;:!?।")


def _mask_qa_spans(
    text: str,
    spans: list[tuple[int, int]],
) -> str:
    """Prevent generation from existing explicit Q&A regions."""

    work = list(text)

    for start, end in spans:
        start = max(0, start)
        end = min(end, len(work))

        for index in range(start, end):
            work[index] = R.SENT

    return "".join(work)


def _valid_clause(
    clause: str,
    min_words: int = _MIN_CLAUSE_WORDS,
) -> bool:
    """Check whether a clause contains sufficient source content."""

    clause = _clean_clause(clause)

    if not clause:
        return False

    if clause in _GENERIC_CLAUSES:
        return False

    if len(clause.split()) < min_words:
        return False

    if _INCOMPLETE_START.match(clause):
        return False

    counts = script_counts(clause)

    if counts["guj"] < _MIN_GUJARATI_CHARACTERS:
        return False

    return True


def _make_reason_candidate(
    effect: str,
    cause: str,
    source: str,
    rule_id: str,
) -> dict | None:
    """Build a source-supported Reason question candidate."""

    effect = _clean_clause(effect)
    cause = _clean_clause(cause)

    source = source.strip()

    if not _valid_clause(effect):
        return None

    if not _valid_clause(cause, min_words=2):
        return None

    if effect == cause:
        return None

    if "?" in effect:
        return None

    if "?" in source:
        return None

    if _QUESTION_MARKERS.search(effect):
        return None

    if len(source) > _MAX_ANSWER_CHARS:
        return None

    question = f"{effect} — કારણ આપો."

    if len(question) > _MAX_QUESTION_CHARS:
        return None

    flags = []

    # Keep potentially useful candidates while identifying unresolved
    # references for later context recovery or human review.
    if _CONTEXT_REFERENCE.search(effect):
        flags.append("context_required")

    return {
        "question": question,
        "answer": source,
        "rule": rule_id,
        "flags": flags,
        "excerpt": source[:400],
        "type": "reason",
    }


def _same_sentence_reason(sentence: str) -> dict | None:
    """Find a causal relationship within one source sentence."""

    sentence = sentence.strip()

    if not sentence:
        return None

    if sentence.endswith("?"):
        return None

    # Leading causal markers require a previous sentence.
    if _LEADING_KARAN_KE.match(sentence):
        return None

    if _LEADING_TETHI.match(sentence):
        return None

    for rule_id, pattern in _CAUSAL_PATTERNS:
        match = pattern.match(sentence)

        if not match:
            continue

        candidate = _make_reason_candidate(
            effect=match.group("effect"),
            cause=match.group("cause"),
            source=sentence,
            rule_id=rule_id,
        )

        if candidate is not None:
            return candidate

    return None


def _cross_sentence_reason(
    previous: str,
    current: str,
    source: str,
) -> dict | None:
    """Recover a causal relationship across adjacent sentences."""

    previous = previous.strip()
    current = current.strip()

    if not previous or not current:
        return None

    if previous.endswith("?") or current.endswith("?"):
        return None

    # Avoid treating an unresolved causal fragment as a complete
    # preceding statement.
    if _LEADING_KARAN_KE.match(previous):
        return None

    if _LEADING_TETHI.match(previous):
        return None

    match = _LEADING_KARAN_KE.match(current)

    if match:
        return _make_reason_candidate(
            effect=previous,
            cause=match.group("cause"),
            source=source,
            rule_id="gu_reason_cross_karan_ke",
        )

    match = _LEADING_TETHI.match(current)

    if match:
        return _make_reason_candidate(
            effect=match.group("effect"),
            cause=previous,
            source=source,
            rule_id="gu_reason_cross_tethi",
        )

    return None


def _sentence_records(
    paragraph: str,
) -> list[tuple[str, int, int]]:
    """Return sentence text together with original source offsets."""

    records = []
    start = 0

    for boundary in _SENTENCE_SPLIT.finditer(paragraph):
        end = boundary.start()

        sentence = paragraph[start:end].strip()

        if sentence:
            records.append((sentence, start, end))

        start = boundary.end()

    sentence = paragraph[start:].strip()

    if sentence:
        records.append((sentence, start, len(paragraph)))

    return records


def find_gujarati_reasons(
    text: str,
    spans: list[tuple[int, int]],
) -> list[dict]:
    """Generate Gujarati Reason questions from normalized source text.

    Supported relationships:
    - Effect followed by કારણ કે or કારણે કે.
    - Cause followed by હોવાથી.
    - Cause followed by કારણે.
    - Cause followed by તેથી.
    - Adjacent sentences connected by કારણ કે.
    - Adjacent sentences connected by તેથી.

    Cross-sentence extraction is restricted to the same paragraph.

    Every generated answer is preserved from the supplied source text.
    """

    if not text.strip():
        return []

    masked = _mask_qa_spans(text, spans)

    found = []
    seen = set()

    def add_candidate(candidate: dict | None) -> None:
        if candidate is None:
            return

        if candidate["answer"] not in text:
            return

        key = (
            candidate["question"],
            candidate["answer"],
        )

        if key in seen:
            return

        seen.add(key)
        found.append(candidate)

    # Process each paragraph independently so causal relationships
    # never cross paragraph or masked Q&A boundaries.
    for paragraph in masked.split(R.SENT):
        records = _sentence_records(paragraph)

        for index, (sentence, start, end) in enumerate(records):

            candidate = _same_sentence_reason(sentence)
            add_candidate(candidate)

            if index == 0:
                continue

            previous, previous_start, _ = records[index - 1]

            # Use the original paragraph substring rather than
            # reconstructing an answer from separate sentences.
            source = paragraph[previous_start:end].strip()

            candidate = _cross_sentence_reason(
                previous=previous,
                current=sentence,
                source=source,
            )

            add_candidate(candidate)

    return found
