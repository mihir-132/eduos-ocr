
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



# ------------------------------------------------------------------
# Conservative subject and object recovery
# ------------------------------------------------------------------

_SUBJECT_RECOVERY_PATTERNS = [
    # A named entity followed by a possessive reference.
    re.compile(
        r"^(?P<subject>.+?)\s+"
        r"(?:તેના|તેની|તેનું|તેઓના|તેઓની|તેઓનું|"
        r"તેમના|તેમની|તેમનું)\s+"
        r"(?P<reason>.+)$"
    ),

    # A named entity followed by a possession marker.
    re.compile(
        r"^(?P<subject>.+?)\s+"
        r"પાસે\s+"
        r"(?P<reason>.+)$"
    ),

    # Scientific entities followed by an explicit location phrase.
    re.compile(
        r"^(?P<subject>.+?\s+"
        r"(?:સંયોજનો|અણુઓ|પરમાણુઓ|આયનો|સમઘટકો))"
        r"\s+(?P<reason>\S+\s+"
        r"(?:પરના|પરની|પરનું|"
        r"માંના|માંની|માંનું)\s+.+)$"
    ),
]


_SUBJECTLESS_EFFECT_START = re.compile(
    r"^(?:"
    r"સહેલાઈથી|"
    r"સરળતાથી|"
    r"વધુ|"
    r"ઓછા|"
    r"ઓછું|"
    r"ઓછી|"
    r"ઝડપથી|"
    r"મુશ્કેલીથી|"
    r"સૌથી"
    r")(?:\s|$)"
)


_ROLE_PREDICATE = re.compile(
    r"^.{2,60}?\s+તરીકે\s+"
    r"(?:વર્તે|કાર્ય\s+કરે)(?:\s|$)"
)



# Reject ambiguous subject candidates that are actually
# time, location, or contextual phrases.
_AMBIGUOUS_SUBJECT_END = re.compile(
    r"(?:^|\s)(?:"
    r"દરમિયાન|"
    r"સમયે|"
    r"પહેલાં|"
    r"પછી|"
    r"માટે|"
    r"વિશે|"
    r"અનુસાર|"
    r"મુજબ|"
    r"દ્વારા|"
    r"સાથે|"
    r"વચ્ચે"
    r")$"
)


# Comparative expressions that introduce an existing
# noun phrase rather than a subjectless predicate.
_COMPARATIVE_EFFECT_SUBJECT = re.compile(
    r"^(?:વધુ|ઓછા|ઓછી|ઓછું|સૌથી)\s+"
    r"(?:મોટા|મોટી|મોટું|નાના|નાની|નાનું|"
    r"લાંબા|લાંબી|લાંબું|ટૂંકા|ટૂંકી|ટૂંકું)"
    r"\s+"
    r"(?:\S+\s+){0,3}?"
    r"(?:અણુઓ|અણુ|પરમાણુઓ|પરમાણુ|"
    r"આયનો|આયન|સંયોજનો|સંયોજન|"
    r"સમૂહો|સમૂહ|કણો|કણ|બંધો|બંધ)"
    r"(?:\s|$)"
)



# Detect suspicious standalone OCR fragments in a
# recovered subject without modifying the source answer.
_CORRUPTED_SUBJECT_PREFIX = re.compile(
    r"^(?:ન્ન)(?:\s|$)"
)


# Recognize introductory discourse phrases that
# are not part of the grammatical subject.
_CAUSAL_INTRO_PREFIX = re.compile(
    r"^(?:આનાથી\s+વિશેષ|વિશેષમાં|વધુમાં|"
    r"આ\s+ઉપરાંત|આ\s+સિવાય|બીજી\s+બાજુ)"
    r"(?:\s*[,;:]\s*|\s+)"
)


# Recognize a subject followed directly by a causal
# noun phrase without an explicit possessive marker.
_DIRECT_SUBJECT_CAUSE = re.compile(
    r"^(?P<subject>.+?\s+"
    r"(?:સંયોજનો|અણુઓ|પરમાણુઓ|આયનો|સમઘટકો))"
    r"\s+"
    r"(?P<reason>.+?\s+"
    r"(?:હાજરીના|ગેરહાજરીના|અભાવના|ઊણપના))$"
)


# Recognize additional subjectless association predicates.
_ASSOCIATION_PREDICATE = re.compile(
    r"^આંતરઆણ્વીય\s+જોડાણમાં\s+"
    r"(?:રહેલા|રહેલાં|રહેલી)\s+હોય\s+છે$"
)


def _recover_causal_subject(
    effect: str,
    cause: str,
    rule_id: str,
) -> tuple[str, list[str]]:
    """Recover a source-supported subject or object conservatively."""

    effect = _clean_clause(effect)
    cause = _clean_clause(cause)

    flags = []

    # Only cause-first patterns currently need this recovery.
    if rule_id not in {
        "gu_reason_karane",
        "gu_reason_hovathi",
    }:
        return effect, flags


    # A comparative expression may already introduce
    # its own subject or another complete noun phrase.
    if _COMPARATIVE_EFFECT_SUBJECT.match(effect):
        return effect, flags

    needs_subject = bool(
        _SUBJECTLESS_EFFECT_START.match(effect)
        or _ROLE_PREDICATE.match(effect)
        or _ASSOCIATION_PREDICATE.match(effect)
    )

    # Preserve effects that already contain their own subject.
    if not needs_subject:
        return effect, flags


    # Remove recognized introductory phrases only from
    # the working copy used for subject identification.
    recovery_cause = _CAUSAL_INTRO_PREFIX.sub(
        "", cause, count=1
    ).strip()

    recovery_patterns = [
        *_SUBJECT_RECOVERY_PATTERNS,
        _DIRECT_SUBJECT_CAUSE,
    ]

    for pattern in recovery_patterns:
        match = pattern.match(recovery_cause)


        if not match:
            continue

        subject = _clean_clause(match.group("subject"))
        reason = _clean_clause(match.group("reason"))


        # Do not insert a visibly corrupted subject.
        # Preserve the original answer for source review.
        if _CORRUPTED_SUBJECT_PREFIX.match(subject):
            flags.append("suspected_ocr_corruption")
            flags.append("context_required")
            return effect, flags

        if len(subject.split()) > 8:
            continue

        if script_counts(subject)["guj"] < 3:
            continue


        if subject in _GENERIC_CLAUSES:
            continue

        # Do not mistake contextual or temporal phrases
        # for the grammatical subject.
        if _AMBIGUOUS_SUBJECT_END.search(subject):
            continue


        if _CONTEXT_REFERENCE.search(subject):
            continue

        if _INCOMPLETE_START.match(subject):
            continue

        if "?" in subject or ";" in subject:
            continue

        if effect == subject or effect.startswith(subject + " "):
            return effect, flags

        recovered = f"{subject} {effect}"

        return recovered, flags

    # Retain unresolved candidates for review instead of guessing.
    flags.append("context_required")

    return effect, flags


# Additional unresolved pronouns and possessive references.
_EXTENDED_CONTEXT_REFERENCE = re.compile(
    r"(?:^|\s)(?:"
    r"તેના|તેની|તેનું|તેનો|"
    r"તેમના|તેમની|તેમનું|તેમનો|"
    r"તેમને|તેઓને|તેમાં|તેમા"
    r")(?=\s|$|[.,;:])"
)


# Recover an explicitly named plural subject from
# a cause containing a possession predicate.
_EXPLICIT_PLURAL_ANTECEDENT = re.compile(
    r"^(?P<subject>.+?\s+"
    r"(?:સમૂહો|સંયોજનો|અણુઓ|પરમાણુઓ|"
    r"આયનો|પ્રક્રિયકો|સમઘટકો))"
    r"\s+"
    r"(?P<reason>.+?)\s+ધરાવે\s+છે$"
)


# Recover a plural subject expressed in genitive form.
_GENITIVE_PLURAL_ANTECEDENT = re.compile(
    r"^(?P<subject>.+?\s+"
    r"(?:સંયોજનો|અણુઓ|પરમાણુઓ|"
    r"સમૂહો|આયનો|સમઘટકો))"
    r"(?:ની|ના|નું)\s+"
    r"(?P<reason>.+)$"
)


# A narrow pattern for a named bond followed by
# an internal reference to the same bond.
_INTERNAL_BOND_REFERENCE = re.compile(
    r"^.+?\s+બંધ\s+સહસંયોજક\s+છે"
    r"\s+પણ\s+તે\s+વધુ\s+ધ્રુવીય\s+છે$"
)



def _resolve_causal_context(
    effect: str,
    cause: str,
    rule_id: str,
) -> str:
    effect = _clean_clause(effect)
    cause = _clean_clause(cause)

    # Initially resolve only explicit plural pronouns.
    if not effect.startswith("તેઓ "):
        return effect

    if rule_id in {
        "gu_reason_tethi",
        "gu_reason_cross_tethi",
    }:
        patterns = [_EXPLICIT_PLURAL_ANTECEDENT]

    elif rule_id in {
        "gu_reason_karane",
        "gu_reason_hovathi",
    }:
        patterns = [_GENITIVE_PLURAL_ANTECEDENT]

    else:
        return effect

    for pattern in patterns:
        match = pattern.match(cause)

        if not match:
            continue

        subject = _clean_clause(match.group("subject"))
        reason = _clean_clause(match.group("reason"))

        if not subject or not reason:
            continue

        if len(subject.split()) > 12:
            continue

        if script_counts(subject)["guj"] < 3:
            continue

        if subject in _GENERIC_CLAUSES:
            continue

        if _CONTEXT_REFERENCE.search(subject):
            continue

        if _EXTENDED_CONTEXT_REFERENCE.search(subject):
            continue

        if _INCOMPLETE_START.match(subject):
            continue

        if _CORRUPTED_SUBJECT_PREFIX.match(subject):
            continue

        if _AMBIGUOUS_SUBJECT_END.search(subject):
            continue

        # Avoid copying mixed-script or numeric OCR
        # fragments into a recovered antecedent.
        if re.search(r"[A-Za-z0-9\u0900-\u097F]", subject):
            continue

        if re.search(r"[?;:]", subject):
            continue

        remainder = effect[len("તેઓ "):].strip()

        if not remainder:
            continue

        return f"{subject} {remainder}"

    # Never guess an antecedent when no safe match exists.
    return effect



def _has_unresolved_context(effect: str) -> bool:
    effect = _clean_clause(effect)

    if _INTERNAL_BOND_REFERENCE.fullmatch(effect):
        return False

    if _has_internal_comparison_reference(effect):
        return False

    return bool(
        _CONTEXT_REFERENCE.search(effect)
        or _EXTENDED_CONTEXT_REFERENCE.search(effect)
    )



_COMPLETE_PREDICATE_END = re.compile(
    r"(?:^|\s)(?:"
    r"છે|છું|છીએ|છો|"
    r"નથી|હતું|હતો|હતા|હતી|હતાં|"
    r"હશે|થશે|થયું|થયા|થઈ|"
    r"જોઈએ|નહીં|નહિ|"
    r"મળી|મળ્યું|મળ્યા|"
    r"આવે|જાય|થાય|કરે|"
    r"રહે|બને|મળે|"
    r"શકે|શકાય|"
    r"શીખીએ"
    r")$"
)

_INCOMPLETE_RELATIONAL_END = re.compile(
    r"(?:^|\s)(?:"
    r"સાથે|દ્વારા|દ્દારા|"
    r"પણ|અને|અથવા|પરંતુ|"
    r"માટે|પર|વચ્ચે|"
    r"તરફ|વિશે|કારણે"
    r")$"
)

_INCOMPLETE_POSSESSIVE_END = re.compile(
    r"[\u0A80-\u0AFF]+"
    r"(?:નું|નો|ની|ના)$"
)

_INCOMPLETE_SUBORDINATE_END = re.compile(
    r"[\u0A80-\u0AFF]+"
    r"(?:વાથી|વાથી|હોવાથી)$"
)

_INCOMPLETE_MAIN_CLAUSE = re.compile(
    r"^(?:"
    r"હોય\s+છે|"
    r"હોય\s+નથી|"
    r"છે|નથી"
    r")\s*[,;:]"
)

_CORRUPTED_NEGATION_END = re.compile(
    r"(?:^|\s)જોઈએ\s+નિ$"
)


def _predicate_check_text(text: str) -> str:
    """Prepare a temporary copy for completeness checks."""
    text = _clean_clause(text)

    # A final parenthetical explanation may follow
    # an otherwise complete statement.
    while text.endswith(")"):
        updated = re.sub(
            r"\s*\([^()]*\)$",
            "",
            text,
        ).strip()

        if updated == text:
            break

        if not updated:
            break

        text = updated

    return _clean_clause(text)


def _has_complete_predicate(text: str) -> bool:
    """Check for supported Gujarati predicate endings."""
    text = _predicate_check_text(text)

    return bool(
        _COMPLETE_PREDICATE_END.search(text)
    )


def _get_completeness_flags(
    effect: str,
    cause: str,
    source: str,
    rule_id: str,
) -> list[str]:
    """Flag incomplete clauses without rewriting the source."""
    flags = []

    effect_check = _predicate_check_text(effect)
    source_check = _predicate_check_text(source)

    incomplete_effect = (
        not _has_complete_predicate(effect)
        or bool(
            _INCOMPLETE_MAIN_CLAUSE.match(effect_check)
        )
    )

    if incomplete_effect:
        flags.append("incomplete_clause")

    severe_effect = (
        bool(
            _INCOMPLETE_RELATIONAL_END.search(effect_check)
        )
        or bool(
            _INCOMPLETE_POSSESSIVE_END.search(effect_check)
        )
        or bool(
            _INCOMPLETE_SUBORDINATE_END.search(effect_check)
        )
    )

    if incomplete_effect and severe_effect:
        flags.append("source_recheck_required")

    incomplete_answer = (
        not _has_complete_predicate(source)
    )

    # For reason-after-effect rules, the cause must
    # also contain a complete explanatory predicate.
    if rule_id in {
        "gu_reason_karan_ke",
        "gu_reason_cross_karan_ke",
    }:
        if not _has_complete_predicate(cause):
            incomplete_answer = True

    if incomplete_answer:
        flags.append("incomplete_answer")
        flags.append("source_recheck_required")

    if (
        _CORRUPTED_NEGATION_END.search(effect_check)
        or _CORRUPTED_NEGATION_END.search(source_check)
    ):
        flags.append("suspected_ocr_corruption")
        flags.append("source_recheck_required")

    return list(dict.fromkeys(flags))


_INTERNAL_COMPARISON_REFERENCE = re.compile(
    r"^(?P<subject>.+?\s+સંયોજનોના)"
    r"\s+ઉત્કલનબિ[ં]?દુ"
    r"\s+(?:તેઓને|તેમને)"
    r"\s+(?:સમતુલ્ય|અનુવર્તી)"
    r"\s+.+?"
    r"\s+ઊંચા\s+હોય\s+છે$"
)


def _has_internal_comparison_reference(
    effect: str,
) -> bool:
    """Protect explicit internal comparison antecedents."""
    effect = _clean_clause(effect)

    match = _INTERNAL_COMPARISON_REFERENCE.fullmatch(
        effect
    )

    if not match:
        return False

    subject = match.group("subject")

    if _CONTEXT_REFERENCE.search(subject):
        return False

    if _EXTENDED_CONTEXT_REFERENCE.search(subject):
        return False

    if _INCOMPLETE_START.match(subject):
        return False

    if _CORRUPTED_SUBJECT_PREFIX.match(subject):
        return False

    if script_counts(subject)["guj"] < 3:
        return False

    references = list(
        _EXTENDED_CONTEXT_REFERENCE.finditer(effect)
    )

    if len(references) != 1:
        return False

    if _CONTEXT_REFERENCE.search(effect):
        return False

    return True


_NON_CAUSAL_TETHI = re.compile(
    r"(?:^|\s)કે\s+"
    r"(?P<marker>તેથી)"
    r"(?=\s+(?:વધુ|ઓછા|ઓછી|ઓછું|ઓછો)"
    r"(?:\s|$|[.,;:]))"
)

_CAUSAL_TETHI_MARKER = re.compile(
    r"(?<!\S)તેથી(?=\s)"
)

_NEGATED_CAUSAL_MARKER = re.compile(
    r"(?:^|\s)કારણે\s*[,;:]?\s+"
    r"(?:નહીં|નહિ|નહી|નથી)"
    r"\s+(?:પણ|પરંતુ)(?:\s|$)"
)

_INSTRUCTIONAL_EFFECT = re.compile(
    r"^(?:ચાલો|ચાલો\s+આપણે)(?:\s|$)"
)

_REDUNDANT_CAUSAL_INTRO = re.compile(
    r"^(?:આમ|આવું|આવુ|આ રીતે)\s+"
    r"થવાનું\s+કારણ(?:\s|$)"
)

_KARANE_MARKER = re.compile(
    r"(?<!\S)કારણે(?=\s|$|[.,;:])"
)

_COORDINATED_CAUSAL_EFFECT = re.compile(
    r"(?:છે|નથી|હતું|હતો|હતી|હતા)"
    r"\s*[,;:]?\s+અને\s+"
)


def _find_valid_tethi_splits(
    sentence: str,
) -> list[tuple[str, str]]:
    """Locate causal tethi without changing source text."""
    excluded = {
        match.start("marker")
        for match in _NON_CAUSAL_TETHI.finditer(sentence)
    }

    splits = []

    for match in _CAUSAL_TETHI_MARKER.finditer(sentence):
        if match.start() in excluded:
            continue

        cause = _clean_clause(
            sentence[:match.start()]
        )

        effect = _clean_clause(
            sentence[match.end():]
        )

        if cause and effect:
            splits.append((cause, effect))

    return splits



def _causal_rejection_reason(
    effect: str,
    source: str,
    rule_id: str,
) -> str | None:
    """Return the reason for rejecting a causal split."""
    effect = _clean_clause(effect)

    if _INSTRUCTIONAL_EFFECT.match(effect):
        return "instructional_transition"

    if rule_id == "gu_reason_karane":
        if _NEGATED_CAUSAL_MARKER.search(source):
            return "negated_causal_split"

    return None


def _reject_causal_split(
    effect: str,
    source: str,
    rule_id: str,
) -> bool:
    """Reject clearly misleading causal candidates."""
    return _causal_rejection_reason(
        effect=effect,
        source=source,
        rule_id=rule_id,
    ) is not None


def _get_causal_structure_flags(
    effect: str,
    source: str,
    rule_id: str,
) -> list[str]:
    """Identify ambiguous causal structures for review."""
    effect = _clean_clause(effect)
    source_check = _clean_clause(source)

    flags = []

    if rule_id == "gu_reason_karane":
        if _REDUNDANT_CAUSAL_INTRO.match(source_check):
            flags.append(
                "ambiguous_causal_structure"
            )

        if (
            _KARANE_MARKER.search(effect)
            and _COORDINATED_CAUSAL_EFFECT.search(effect)
        ):
            flags.append(
                "ambiguous_causal_structure"
            )

    return list(dict.fromkeys(flags))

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


    if _reject_causal_split(
        effect=effect,
        source=source,
        rule_id=rule_id,
    ):
        return None

    effect, recovery_flags = _recover_causal_subject(
        effect=effect,
        cause=cause,
        rule_id=rule_id,
    )

    effect = _resolve_causal_context(
        effect=effect,
        cause=cause,
        rule_id=rule_id,
    )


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

    flags = list(recovery_flags)


    causal_flags = _get_causal_structure_flags(
        effect=effect,
        source=source,
        rule_id=rule_id,
    )

    for flag in causal_flags:
        if flag not in flags:
            flags.append(flag)


    completeness_flags = _get_completeness_flags(
        effect=effect,
        cause=cause,
        source=source,
        rule_id=rule_id,
    )

    for flag in completeness_flags:
        if flag not in flags:
            flags.append(flag)


    # Keep potentially useful candidates while identifying unresolved
    # references for later context recovery or human review.

    if _has_unresolved_context(effect):
        if "context_required" not in flags:
            flags.append("context_required")

    return {
        "question": question,
        "answer": source,
        "rule": rule_id,
        "flags": flags,
        "excerpt": source[:400],
        "type": "reason",
    }




def _same_sentence_reason(
    sentence: str,
    rejections: list[dict] | None = None,
):
    sentence = sentence.strip()

    if not sentence or sentence.endswith("?"):
        return None

    if _LEADING_KARAN_KE.match(sentence):
        return None

    if _LEADING_TETHI.match(sentence):
        return None

    rejected = []

    for rule_id, pattern in _CAUSAL_PATTERNS:

        if rule_id == "gu_reason_tethi":

            if _NON_CAUSAL_TETHI.search(sentence):
                rejected.append({
                    "reason": "non_causal_marker",
                    "source": sentence,
                    "rule": rule_id,
                })

            for cause, effect in _find_valid_tethi_splits(
                sentence
            ):
                reason = _causal_rejection_reason(
                    effect=effect,
                    source=sentence,
                    rule_id=rule_id,
                )

                if reason:
                    rejected.append({
                        "reason": reason,
                        "source": sentence,
                        "rule": rule_id,
                    })
                    continue

                candidate = _make_reason_candidate(
                    effect=effect,
                    cause=cause,
                    source=sentence,
                    rule_id=rule_id,
                )

                if candidate is not None:
                    return candidate

            continue

        match = pattern.match(sentence)

        if not match:
            continue

        effect = match.group("effect")
        cause = match.group("cause")

        reason = _causal_rejection_reason(
            effect=effect,
            source=sentence,
            rule_id=rule_id,
        )

        if reason:
            rejected.append({
                "reason": reason,
                "source": sentence,
                "rule": rule_id,
            })
            continue

        candidate = _make_reason_candidate(
            effect=effect,
            cause=cause,
            source=sentence,
            rule_id=rule_id,
        )

        if candidate is not None:
            return candidate

    if rejections is not None:
        rejections.extend(rejected)

    return None



def _cross_sentence_reason(
    previous: str,
    current: str,
    source: str,
    rejections: list[dict] | None = None,
) -> dict | None:
    """Recover causal relationships across adjacent sentences."""

    previous = previous.strip()
    current = current.strip()

    if not previous or not current:
        return None

    if previous.endswith("?") or current.endswith("?"):
        return None

    if _LEADING_KARAN_KE.match(previous):
        return None

    if _LEADING_TETHI.match(previous):
        return None

    match = _LEADING_KARAN_KE.match(current)

    if match:
        effect = previous
        cause = match.group("cause")
        rule_id = "gu_reason_cross_karan_ke"

    else:
        match = _LEADING_TETHI.match(current)

        if not match:
            return None

        effect = match.group("effect")
        cause = previous
        rule_id = "gu_reason_cross_tethi"

    reason = _causal_rejection_reason(
        effect=effect,
        source=source,
        rule_id=rule_id,
    )

    if reason:
        if rejections is not None:
            rejections.append({
                "reason": reason,
                "source": source,
                "rule": rule_id,
            })

        return None

    return _make_reason_candidate(
        effect=effect,
        cause=cause,
        source=source,
        rule_id=rule_id,
    )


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
    rejections: list[dict] | None = None,
) -> list[dict]:
    """Generate source-supported Gujarati Reason drafts.

    Optionally collect rejected causal relationships
    without changing the existing draft return format.
    """

    if not text.strip():
        return []

    masked = _mask_qa_spans(text, spans)

    found = []
    seen = set()
    rejected = []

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

    # Preserve paragraph and explicit Q&A boundaries.
    for paragraph in masked.split(R.SENT):
        records = _sentence_records(paragraph)

        for index, (sentence, start, end) in enumerate(records):

            candidate = _same_sentence_reason(
                sentence,
                rejections=rejected,
            )

            add_candidate(candidate)

            if index == 0:
                continue

            previous, previous_start, _ = records[index - 1]

            source = paragraph[previous_start:end].strip()

            candidate = _cross_sentence_reason(
                previous=previous,
                current=sentence,
                source=source,
                rejections=rejected,
            )

            add_candidate(candidate)

    if rejections is not None:

        seen_rejections = {
            (item["reason"], item["source"])
            for item in rejections
        }

        accepted_sources = {
            item["answer"]
            for item in found
        }

        for item in rejected:

            if item["source"] not in text:
                continue

            if item["source"] in accepted_sources:
                continue

            key = (
                item["reason"],
                item["source"],
            )

            if key in seen_rejections:
                continue

            seen_rejections.add(key)
            rejections.append(item)

    return found
