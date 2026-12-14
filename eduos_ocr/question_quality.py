
"""Language-specific quality validation for generated question candidates.

Validation is deliberately conservative:
- accept: no obvious quality problem detected
- review: potentially useful candidate requiring human verification
- reject: clearly invalid or unusable candidate

These checks do not establish factual or linguistic correctness.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .langdetect import script_counts, script_ratio


@dataclass
class QualityResult:
    decision: str
    flags: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


# Question endings used by the existing Gujarati generator.
_GUJARATI_QUESTION_ENDING = re.compile(
    r"\s*(?:"
    r"એટલે\s+શું"
    r"|કોને\s+કહેવાય"
    r"|શું\s+છે"
    r"|શું"
    r"|ની\s*વ્યાખ્યા\s+આપો"
    r")\s*[?.।]?\s*$"
)


# Generic concepts that cannot form meaningful standalone questions.
_GENERIC_TERMS = {
    "અહીં",
    "ત્યાં",
    "આ",
    "તે",
    "અને",
    "અથવા",
    "આમ",
    "આનું કારણ",
    "આમ થવાનું કારણ",
    "તેનું કારણ",
    "આ પ્રક્રિયા",
    "તે પ્રક્રિયા",
    "આવા સમઘટકો",
    "આવા સંયોજનો",
    "ઉદાહરણ",
}


_CONTEXT_PREFIX = re.compile(
    r"^(?:આનું|તેનું|આવા|આવી|આવું|આમ|અહીં|ત્યાં)"
    r"(?:\s|$)"
)


_BAD_CHARACTERS = re.compile(
    r"[\ufffd\ue000-\uf8ff\x00-\x08\x0b\x0c\x0e-\x1f]"
)


_SUSPICIOUS_SYMBOLS = re.compile(r"[€£¥$@]")


_LATIN_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9]*")


# Syntactic chemical formula detection.
# This is not a chemical correctness validator.
_CHEMICAL_FORMULA = re.compile(
    r"(?:[A-Z][a-z]?\d*){2,}"
    r"|[A-Z][a-z]?\d+"
)


_ALLOWED_LATIN_TERMS = {
    "DNA",
    "RNA",
    "ATP",
    "ADP",
    "NAD",
    "NADH",
    "NADPH",
    "SN1",
    "SN2",
    "pH",
    "pKa",
    "pKb",
    "IUPAC",
    "SI",
    "Retention",
    "retention",
    "hydrophobic",
    "hydrophilic",
    "dextrorotatory",
    "levorotatory",
    "cis",
    "trans",
    "sp",
    "sp2",
    "sp3",
    "mol",
    "kg",
    "cm",
    "mm",
    "nm",
    "mL",
    "Hz",
    "kJ",
    "J",
    "K",
    "C",
    "H",
    "O",
    "N",
    "S",
    "P",
    "R",
    "X",
    "Na",
    "Cl",
    "Br",
    "Ag",
    "Cu",
}


def _is_allowed_latin_token(token: str) -> bool:
    """Recognise common scientific notation and terminology."""
    if token in _ALLOWED_LATIN_TERMS:
        return True

    return bool(_CHEMICAL_FORMULA.fullmatch(token))


def _suspicious_latin_tokens(text: str) -> list[str]:
    """Return unrecognised Latin tokens for review, not correction."""
    return [
        token
        for token in _LATIN_TOKEN.findall(text)
        if not _is_allowed_latin_token(token)
    ]


def _question_concept(question: str) -> str:
    """Extract the concept from a recognised question ending."""
    concept = _GUJARATI_QUESTION_ENDING.sub("", question)

    return concept.strip(" \t.,:;?!।")


def assess_gujarati_candidate(
    question: str,
    answer: str,
) -> QualityResult:
    """Assess obvious quality problems in a Gujarati Q&A candidate."""

    question = re.sub(r"\s+", " ", question).strip()
    answer = re.sub(r"\s+", " ", answer).strip()

    flags: list[str] = []
    reasons: list[str] = []
    rejected = False

    def add_problem(
        flag: str,
        reason: str,
        reject: bool = False,
    ) -> None:
        nonlocal rejected

        if flag not in flags:
            flags.append(flag)

        if reason not in reasons:
            reasons.append(reason)

        if reject:
            rejected = True

    # Basic completeness.
    if not question:
        add_problem(
            "weak_concept",
            "Question is empty.",
            reject=True,
        )

    if not answer:
        add_problem(
            "missing_answer",
            "Answer is empty.",
            reject=True,
        )

    concept = _question_concept(question)

    # Reject clearly meaningless or contextless concepts.
    if not concept or concept in _GENERIC_TERMS:
        add_problem(
            "ambiguous_question",
            "Question has no meaningful standalone concept.",
            reject=True,
        )

    elif _CONTEXT_PREFIX.match(concept):
        add_problem(
            "context_required",
            "Question may depend on an unresolved reference.",
        )

    # Reject undecodable characters in questions.
    if _BAD_CHARACTERS.search(question):
        add_problem(
            "suspected_ocr_corruption",
            "Question contains undecodable characters.",
            reject=True,
        )

    # Flag undecodable characters in answers.
    if _BAD_CHARACTERS.search(answer):
        add_problem(
            "suspected_ocr_corruption",
            "Answer contains undecodable characters.",
        )

    question_counts = script_counts(question)
    answer_counts = script_counts(answer)

    # A Gujarati question must contain Gujarati text.
    if question and question_counts["guj"] == 0:
        add_problem(
            "weak_concept",
            "Question contains no Gujarati text.",
            reject=True,
        )

    # Inspect the concept separately so the Gujarati question
    # ending cannot hide a corrupted concept name.
    concept_counts = script_counts(concept)

    if (
        concept
        and concept_counts["guj"] == 0
        and not any(
            _is_allowed_latin_token(token)
            for token in _LATIN_TOKEN.findall(concept)
        )
    ):
        add_problem(
            "suspected_ocr_corruption",
            "Concept contains no recognisable Gujarati "
            "or supported scientific terminology.",
            reject=True,
        )

    # Suspicious symbols are particularly problematic when
    # the concept contains very little meaningful text.
    if _SUSPICIOUS_SYMBOLS.search(concept):
        add_problem(
            "suspected_ocr_corruption",
            "Concept contains suspicious symbols.",
            reject=concept_counts["guj"] < 8,
        )

    # Hindi or other unexpected scripts require review.
    if question_counts["hin"] or question_counts["other"]:
        add_problem(
            "unexpected_script",
            "Gujarati question contains unexpected script characters.",
        )

    if answer_counts["hin"] or answer_counts["other"]:
        add_problem(
            "unexpected_script",
            "Gujarati answer contains unexpected script characters.",
        )

    # Questions use a stricter script threshold than answers.
    if question and script_ratio(question, "guj") < 0.65:
        add_problem(
            "suspected_ocr_corruption",
            "Question has a low Gujarati script ratio.",
        )

    if answer and script_ratio(answer, "guj") < 0.45:
        add_problem(
            "suspected_ocr_corruption",
            "Answer has a low Gujarati script ratio.",
        )

    # Preserve legitimate scientific notation while flagging
    # unrecognised Latin words.
    question_tokens = _suspicious_latin_tokens(question)
    answer_tokens = _suspicious_latin_tokens(answer)

    if question_tokens:
        add_problem(
            "suspected_ocr_corruption",
            "Unrecognised Latin tokens in question: "
            + ", ".join(question_tokens),
        )

    if answer_tokens:
        add_problem(
            "suspected_ocr_corruption",
            "Unrecognised Latin tokens in answer: "
            + ", ".join(answer_tokens),
        )

    # Detect answers that appear to begin in the middle
    # of a sentence.
    if re.match(r"^(?:કે|છે કે|અને|અથવા)\s+", answer):
        add_problem(
            "incomplete_answer",
            "Answer may begin with a sentence fragment.",
        )

    if rejected:
        decision = "reject"
    elif flags:
        decision = "review"
    else:
        decision = "accept"

    return QualityResult(
        decision=decision,
        flags=flags,
        reasons=reasons,
    )
