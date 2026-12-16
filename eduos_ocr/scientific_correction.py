
"""Context-sensitive scientific notation correction.

All corrections are proposals, not verified source text.
Original content is preserved through CorrectionSession.
"""

import re

from dataclasses import dataclass

from eduos_ocr.correction import CorrectionSession


@dataclass(frozen=True)
class ScientificCorrectionRule:
    rule_id: str
    languages: tuple[str, ...]
    pattern: re.Pattern
    replacement: str
    reason: str


SCIENTIFIC_CORRECTION_RULES = (

    # Sulfur dioxide notation in Gujarati.

    ScientificCorrectionRule(
        rule_id="science_guj_so2",
        languages=("guj",),
        pattern=re.compile(
            r"(?<![A-Za-z0-9])"
            r"(?P<original>SO,)"
            r"(?=\s+અને\s+(?:HCl|HCI)\s+વાયુ)"
        ),
        replacement="SO₂",
        reason=(
            "Possible missing sulfur dioxide subscript "
            "in a gaseous product context."
        ),
    ),

    # Sulfur dioxide notation in English.

    ScientificCorrectionRule(
        rule_id="science_eng_so2",
        languages=("eng",),
        pattern=re.compile(
            r"(?<![A-Za-z0-9])"
            r"(?P<original>SO,)"
            r"(?=\s+and\s+(?:HCl|HCI)\s+gases\b)"
        ),
        replacement="SO₂",
        reason=(
            "Possible missing sulfur dioxide subscript "
            "in a gaseous product context."
        ),
    ),

    # Sulfur dioxide notation in Hindi.

    ScientificCorrectionRule(
        rule_id="science_hin_so2",
        languages=("hin",),
        pattern=re.compile(
            r"(?<![A-Za-z0-9])"
            r"(?P<original>SO,)"
            r"(?=\s+और\s+(?:HCl|HCI)\s+गैस)"
        ),
        replacement="SO₂",
        reason=(
            "Possible missing sulfur dioxide subscript "
            "in a gaseous product context."
        ),
    ),

    # Hydrogen chloride notation in Gujarati.

    ScientificCorrectionRule(
        rule_id="science_guj_hcl",
        languages=("guj",),
        pattern=re.compile(
            r"(?<![A-Za-z0-9])"
            r"(?:SO,|SO2|SO₂)\s+અને\s+"
            r"(?P<original>HCI)"
            r"(?=\s+વાયુ)"
        ),
        replacement="HCl",
        reason=(
            "Possible uppercase I and lowercase l "
            "OCR confusion in hydrogen chloride."
        ),
    ),

    # Hydrogen chloride notation in English.

    ScientificCorrectionRule(
        rule_id="science_eng_hcl",
        languages=("eng",),
        pattern=re.compile(
            r"(?<![A-Za-z0-9])"
            r"(?:SO,|SO2|SO₂)\s+and\s+"
            r"(?P<original>HCI)"
            r"(?=\s+gases\b)"
        ),
        replacement="HCl",
        reason=(
            "Possible uppercase I and lowercase l "
            "OCR confusion in hydrogen chloride."
        ),
    ),

    # Hydrogen chloride notation in Hindi.

    ScientificCorrectionRule(
        rule_id="science_hin_hcl",
        languages=("hin",),
        pattern=re.compile(
            r"(?<![A-Za-z0-9])"
            r"(?:SO,|SO2|SO₂)\s+और\s+"
            r"(?P<original>HCI)"
            r"(?=\s+गैस)"
        ),
        replacement="HCl",
        reason=(
            "Possible uppercase I and lowercase l "
            "OCR confusion in hydrogen chloride."
        ),
    ),

    # Ortho and para directing notation.

    ScientificCorrectionRule(
        rule_id="science_guj_ortho_para",
        languages=("guj",),
        pattern=re.compile(
            r"હેલોજન"
            r"[^.!?।]{0,160}?"
            r"(?P<original>[૦0]\s*,\s*/)"
            r"(?=\s*નિર્દેશક)"
        ),
        replacement="o, p",
        reason=(
            "Possible corrupted ortho and para "
            "directing notation in halogen context."
        ),
    ),

    # Alpha carbon in amino acid chemistry.

    ScientificCorrectionRule(
        rule_id="science_guj_alpha_carbon",
        languages=("guj",),
        pattern=re.compile(
            r"એમિનો\s+એસિડ"
            r"[^.!?।]{0,160}?"
            r"(?P<original>ભ\s*[-–]\s*કાર્બન)"
            r"(?=\s+પરમાણુ)"
        ),
        replacement="α-કાર્બન",
        reason=(
            "Possible corrupted alpha-carbon symbol "
            "in amino acid chemistry."
        ),
    ),

    # Alpha hydrogen in carbonyl chemistry.

    ScientificCorrectionRule(
        rule_id="science_guj_alpha_hydrogen",
        languages=("guj",),
        pattern=re.compile(
            r"(?:આલ્ડિહાઇડ|આલ્ડિહાઈડ|કિટોન|કીટોન)"
            r"[^.!?।]{0,200}?"
            r"(?P<original>"
            r"%\s*[-–]\s*હા[ઇઈ]ડ્રોજન"
            r")"
            r"(?=[^.!?।]{0,80}એસિડિક)"
        ),
        replacement="α-હાઇડ્રોજન",
        reason=(
            "Possible corrupted alpha-hydrogen symbol "
            "in acidic carbonyl hydrogen context."
        ),
    ),

    # Pi electron cloud notation.

    ScientificCorrectionRule(
        rule_id="science_guj_pi_electron",
        languages=("guj",),
        pattern=re.compile(
            r"(?<!\w)"
            r"(?P<original>7\s*[-–]\s*ઇલેક્ટ્રોન)"
            r"(?=\s+વાદળ)"
        ),
        replacement="π-ઇલેક્ટ્રોન",
        reason=(
            "Possible corrupted pi-electron symbol "
            "in electron cloud context."
        ),
    ),

    # Oxygen-hydrogen bond notation.

    ScientificCorrectionRule(
        rule_id="science_guj_oh_bond",
        languages=("guj",),
        pattern=re.compile(
            r"(?<!\w)"
            r"(?P<original>0\s*[-–]\s*11)"
            r"(?=\s+બંધની\s+ધ્રુવીયતા)"
        ),
        replacement="O-H",
        reason=(
            "Possible corrupted oxygen-hydrogen bond "
            "notation in bond polarity context."
        ),
    ),
)



# Scientific Correction V2.
# All replacements remain unverified proposals.
# Context is required before reconstructing notation.


def _gujarati_scientific_rule(
    name: str,
    pattern: str,
    replacement: str,
    reason: str,
) -> ScientificCorrectionRule:

    return ScientificCorrectionRule(
        rule_id=f"science_v2_guj_{name}",
        languages=("guj",),
        pattern=re.compile(pattern),
        replacement=replacement,
        reason=reason,
    )


SCIENTIFIC_CORRECTION_V2_RULES = (

    # Methyl and ethyl groups.
    # Require the paired electron-donating group context.

    _gujarati_scientific_rule(
        "methyl_group",
        r"ઇલેક્ટ્રોન\s+મુક્ત\s+કરનાર\s+સમૂહ"
        r"\s*\(\s*[—–-]"
        r"(?P<original>CH,)"
        r"(?=,\s*[—–-]C,H,\s*\))",
        "CH₃",
        "Possible missing methyl group subscript "
        "in paired electron-donating groups.",
    ),

    _gujarati_scientific_rule(
        "ethyl_group",
        r"ઇલેક્ટ્રોન\s+મુક્ત\s+કરનાર\s+સમૂહ"
        r"\s*\(\s*[—–-](?:CH,|CH₃)"
        r",\s*[—–-]"
        r"(?P<original>C,H,)"
        r"(?=\s*\))",
        "C₂H₅",
        "Possible missing ethyl group subscripts "
        "in paired electron-donating groups.",
    ),

    # Thionyl chloride.

    _gujarati_scientific_rule(
        "thionyl_chloride",
        r"(?:થાયોનિલ|થાયોનાઈલ)"
        r"\s+ક્લોરા[ઇઈ]ડ"
        r"\s*\(\s*"
        r"(?P<original>SOCI,)"
        r"(?=\s*\))",
        "SOCl₂",
        "Possible corrupted molecular formula "
        "associated with named thionyl chloride.",
    ),

    # Lithium aluminium hydride.

    _gujarati_scientific_rule(
        "lithium_aluminium_hydride",
        r"લિથિયમ\s+એલ્યુમિનિયમ"
        r"\s+હા[ઇઈ]ડ્રા[ઇઈ]ડ"
        r"\s*\(\s*"
        r"(?P<original>LiAIH,)"
        r"(?=\s*\))",
        "LiAlH₄",
        "Possible corrupted molecular formula "
        "associated with named lithium aluminium hydride.",
    ),

    # Hydrogen iodide.

    _gujarati_scientific_rule(
        "hydrogen_iodide",
        r"(?<![A-Za-z0-9])"
        r"HBr\s+અથવા\s+"
        r"(?P<original>111)"
        r"(?![\w])"
        r"(?=[^.!?।]{0,100}"
        r"હા[ઇઈ]ડ્રોજન\s+હેલા[ઇઈ]ડ)",
        "HI",
        "Possible hydrogen iodide OCR substitution "
        "in an explicit hydrogen halide context.",
    ),

    # Alpha hydrogen in carbonyl chemistry.

    _gujarati_scientific_rule(
        "alpha_hydrogen_zero",
        r"(?:આલ્ડિહાઇડ|આલ્ડિહાઈડ|કિટોન|કીટોન)"
        r"[^.!?।]{0,160}?"
        r"(?<![\w\u0A80-\u0AFF])"
        r"(?P<original>[૦0]\s*[-–]\s*હાઇડ્રોજન)"
        r"(?=[^.!?।]{0,80}એસિડિક)",
        "α-હાઇડ્રોજન",
        "Possible zero-to-alpha OCR confusion "
        "in acidic carbonyl hydrogen context.",
    ),

    # Alpha amino acids.

    _gujarati_scientific_rule(
        "alpha_amino_acid",
        r"ગ્લાયસીન\s+સિવાયના"
        r"[^.!?।]{0,100}?"
        r"(?<![\w\u0A80-\u0AFF])"
        r"(?P<original>%\s*[-–]\s*એમિનો)"
        r"(?=\s+એસિડ)",
        "α-એમિનો",
        "Possible corrupted alpha-amino acid prefix "
        "in a glycine exception context.",
    ),

    # Beta hydroxy products in aldol chemistry.

    _gujarati_scientific_rule(
        "beta_hydroxy_aldehyde",
        r"(?:આલ્ડોલ|એલ્ડોલ)\s+સંઘનન"
        r"[^.!?।]{0,200}?"
        r"(?<![\w\u0A80-\u0AFF])"
        r"(?P<original>[o%]\s*[-–]\s*"
        r"હાઇડ્રોક્સિઆલ્ડિહાઇડ)",
        "β-હાઇડ્રોક્સિઆલ્ડિહાઇડ",
        "Possible corrupted beta-hydroxy aldehyde "
        "notation in aldol reaction context.",
    ),

    _gujarati_scientific_rule(
        "beta_hydroxy_ketone",
        r"(?:આલ્ડોલ|એલ્ડોલ)\s+સંઘનન"
        r"[^.!?।]{0,250}?"
        r"(?<![\w\u0A80-\u0AFF])"
        r"(?P<original>[o%]\s*[-–]\s*"
        r"હાઇડ્રોક્સિકિટોન)",
        "β-હાઇડ્રોક્સિકિટોન",
        "Possible corrupted beta-hydroxy ketone "
        "notation in aldol reaction context.",
    ),

    # Carbon-chlorine bond.
    # Require the characteristic bond-length comparison.

    _gujarati_scientific_rule(
        "carbon_chlorine_bond",
        r"હેલોઆલ્કેનમાં\s+"
        r"(?P<original>€-\(\|)"
        r"(?=\s+બંધલંબાઈ\s+177\s*pm"
        r"[^.!?।]{0,100}"
        r"હેલોએરિનમાં"
        r"[^.!?।]{0,60}169\s*pm)",
        "C-Cl",
        "Possible carbon-chlorine bond OCR corruption "
        "in a specific bond-length comparison.",
    ),

    # Hydroxyl group.

    _gujarati_scientific_rule(
        "hydroxyl_group",
        r"આલ્કોહોલ"
        r"[^.!?।]{0,80}?"
        r"(?P<original>-011)"
        r"(?=\s+સમૂહ\s+હા[ઇઈ]ડ્રોક્સિલ)",
        "-OH",
        "Possible hydroxyl group notation corruption "
        "with explicit hydroxyl terminology.",
    ),

    # Hydrogen bonding.

    _gujarati_scientific_rule(
        "hydrogen_bond",
        r"હા[ઇઈ]ડ્રોજન\s+બંધન"
        r"[^.!?।]{0,80}?"
        r"(?<![\w\u0A80-\u0AFF])"
        r"(?P<original>11-બંધન)",
        "H-બંધન",
        "Possible H-symbol OCR substitution "
        "in hydrogen bonding context.",
    ),

    # Carbon hybridization.

    _gujarati_scientific_rule(
        "sp2_hybridization",
        r"(?:હેલોએરિનમાં|કાર્બોનિલ\s+કાર્બન)"
        r"[^.!?।]{0,60}?"
        r"(?<![\w\u0A80-\u0AFF])"
        r"(?P<original>5\[72\s*[-–]?)"
        r"(?=સંકૃત)",
        "sp²-",
        "Possible sp2 hybridization corruption "
        "in aromatic or carbonyl carbon context.",
    ),

    _gujarati_scientific_rule(
        "sp3_hybridization",
        r"હેલોઆલ્કેનમાં"
        r"[^.!?।]{0,60}?"
        r"(?<![\w\u0A80-\u0AFF])"
        r"(?P<original>5\[9\s*[-–]?)"
        r"(?=સંકૃત)",
        "sp³-",
        "Possible sp3 hybridization corruption "
        "in haloalkane carbon context.",
    ),

    # Nucleophilic substitution mechanisms.
    # Molecularity must agree with the proposed mechanism.

    _gujarati_scientific_rule(
        "sn1_mechanism",
        r"ન્યુક્લિયોફિલિક\s+વિસ્થાપન"
        r"[^.!?।]{0,80}?"
        r"એકઅણુકીય\s+"
        r"(?P<original>5(?:\s*,\s*|\s*)1)"
        r"(?=\s+પ્રક્રિયા(?:\s|[.,।]|$))",
        "SN1",
        "Possible SN1 notation corruption "
        "with explicit unimolecular substitution context.",
    ),

    _gujarati_scientific_rule(
        "sn2_mechanism",
        r"ન્યુક્લિયોફિલિક\s+વિસ્થાપન"
        r"[^.!?।]{0,80}?"
        r"દ્વિઅણુકીય\s+"
        r"(?P<original>5(?:\s*,\s*|\s*)2)"
        r"(?=\s+પ્રક્રિયા(?:\s|[.,।]|$))",
        "SN2",
        "Possible SN2 notation corruption "
        "with explicit bimolecular substitution context.",
    ),

    # Primary amine functional group.

    _gujarati_scientific_rule(
        "primary_amine",
        r"પ્રાથમિક\s+એમ[ા]?[ઇઈ]ન"
        r"\s*\(\s*"
        r"(?P<original>-NH,)"
        r"(?=\s*\))",
        "-NH₂",
        "Possible primary amine functional group "
        "subscript corruption.",
    ),

    # Secondary amine.
    # Generic representation, not exact source recovery.

    _gujarati_scientific_rule(
        "secondary_amine",
        r"(?:દ્વિતીયક|હિતીયક)"
        r"\s+એમ[ા]?[ઇઈ]ન"
        r"\s*\(\s*"
        r"(?P<original>ON-H)"
        r"(?=\s*\))",
        "R₂NH",
        "Possible generic secondary amine formula "
        "reconstruction; exact structure requires review.",
    ),

    # Tertiary amine.

    _gujarati_scientific_rule(
        "tertiary_amine",
        r"તૃતીયક\s+એમ[ા]?[ઇઈ]ન"
        r"\s*\(\s*"
        r"(?P<original>ON-)"
        r"(?=\s*\))",
        "R₃N",
        "Possible generic tertiary amine formula "
        "reconstruction; exact structure requires review.",
    ),
)


# Combine existing and expanded rules.
# The existing correction engine applies the same
# ambiguity checks and audit requirements to both.

SCIENTIFIC_CORRECTION_RULES = (
    SCIENTIFIC_CORRECTION_RULES
    + SCIENTIFIC_CORRECTION_V2_RULES
)


# Scientific Correction V3.
# Occurrence-specific proposals with bounded contextual evidence.
# Existing V1 and V2 ambiguity safeguards remain unchanged.


_V3_ALPHA_HYDROGEN = re.compile(
    r"(?<![\w\u0A80-\u0AFF])"
    r"[%૦0]\s*[-–]\s*"
    r"હા[ઇઈ]ડ્રોજન"
    r"(?![\w\u0A80-\u0AFF])"
)


_V3_CARBONYL_CONTEXT = re.compile(
    r"(?:આલ્ડિહાઇડ|આલ્ડિહાઈડ|કિટોન|કીટોન)"
)


_V3_ACIDIC_HYDROGEN_CONTEXT = re.compile(
    r"^\s+(?:પરમાણુઓ|પરમાણુ)"
    r"[^.!?।;\n]{0,45}?"
    r"એસિડિક"
)


_V3_ALDOL_FORWARD_CONTEXT = re.compile(
    r"^\s+પરમાણુ\s+ધરાવતા\s+"
    r"(?:આલ્ડિહાઇડ|આલ્ડિહાઈડ)"
    r"\s+અને\s+"
    r"(?:કિટોન|કીટોન)"
    r"\s+સંયોજનો"
    r"[^.!?।;\n]{0,120}?"
    r"(?:આલ્ડોલ|એલ્ડોલ)\s+સંઘનન"
)


_V3_HYBRIDIZATION_COMPARISON = re.compile(
    r"વધુ\s+[sડ][-–]લાક્ષણિકતા\s+ધરાવતો\s+"
    r"(?P<original>5\[72\s*[-–]?)"
    r"(?=સંકૃત\s+કાર્બન)"
    r"(?=[^.!?।;\n]{0,160}?"
    r"હેલોઆલ્કેનમાં"
    r"[^.!?।;\n]{0,80}?"
    r"ઓછી\s+[sડ][-–]લાક્ષણિકતા"
    r"[^.!?।;\n]{0,40}?"
    r"(?:5\[9[-–]?|sp³[-–]?)"
    r"સંકૃત\s+કાર્બન)"
)


_V3_CONTEXT_BOUNDARY = re.compile(
    r"[.!?।;\n]"
)


def _v3_local_context(
    text: str,
    start: int,
    end: int,
) -> tuple[str, str]:
    """Return bounded context around one occurrence."""

    before = text[max(0, start - 200):start]
    after = text[end:end + 250]

    # Never borrow evidence across sentence boundaries.
    before = _V3_CONTEXT_BOUNDARY.split(before)[-1]
    after = _V3_CONTEXT_BOUNDARY.split(after)[0]

    return before, after


def _v3_alpha_context_supported(
    before: str,
    after: str,
) -> bool:
    """Evaluate evidence for one alpha-hydrogen symbol."""

    # Carbonyl compound followed by acidic hydrogen.
    acidic_context = (
        _V3_CARBONYL_CONTEXT.search(before)
        and _V3_ACIDIC_HYDROGEN_CONTEXT.search(after)
    )

    # Hydrogen requirement preceding aldol condensation.
    forward_context = (
        re.search(
            r"ઓછામાં\s+ઓછો\s+એક\s*$",
            before,
        )
        and _V3_ALDOL_FORWARD_CONTEXT.search(after)
    )

    return bool(
        acidic_context or forward_context
    )


def _v3_apply_alpha_hydrogen(
    session: CorrectionSession,
    field: str,
) -> None:
    """Correct independently supported occurrences."""

    if field == "question":
        text = session.corrected_question
    else:
        text = session.corrected_answer

    candidates = []

    for match in _V3_ALPHA_HYDROGEN.finditer(text):

        start, end = match.span()

        before, after = _v3_local_context(
            text,
            start,
            end,
        )

        if not _v3_alpha_context_supported(
            before,
            after,
        ):
            continue

        original = match.group(0)

        # Preserve the original Gujarati hydrogen spelling.
        replacement = re.sub(
            r"^[%૦0]\s*[-–]\s*",
            "α-",
            original,
            count=1,
        )

        candidates.append((
            start,
            end,
            original,
            replacement,
        ))

    # Apply from right to left so earlier offsets
    # remain valid after length-changing replacements.
    for start, end, original, replacement in reversed(
        candidates
    ):

        session.propose_at(
            field=field,
            start_offset=start,
            end_offset=end,
            original=original,
            replacement=replacement,
            correction_type="scientific_notation",
            method="rule",
            reason=(
                "science_v3_guj_alpha_hydrogen: "
                "Possible corrupted alpha-hydrogen symbol "
                "with occurrence-specific carbonyl acidity "
                "or aldol reaction evidence. "
                "Original source verification required."
            ),
        )


def _v3_apply_hybridization(
    session: CorrectionSession,
    field: str,
) -> None:
    """Recover sp2 notation in explicit carbon comparisons."""

    if field == "question":
        text = session.corrected_question
    else:
        text = session.corrected_answer

    matches = list(
        _V3_HYBRIDIZATION_COMPARISON.finditer(text)
    )

    # Retain conservative ambiguity protection.
    if len(matches) != 1:
        return

    match = matches[0]

    original = match.group("original")
    start, end = match.span("original")

    session.propose_at(
        field=field,
        start_offset=start,
        end_offset=end,
        original=original,
        replacement="sp²-",
        correction_type="scientific_notation",
        method="rule",
        reason=(
            "science_v3_guj_sp2_comparison: "
            "Possible sp2 hybridization notation corruption "
            "in an explicit comparison with sp3 haloalkane "
            "carbon and lower s-character. "
            "Original source verification required."
        ),
    )


def _apply_scientific_corrections_v3(
    session: CorrectionSession,
) -> CorrectionSession:
    """Apply occurrence-specific Gujarati scientific proposals."""

    if session.language != "guj":
        return session

    for field in ("question", "answer"):

        _v3_apply_alpha_hydrogen(
            session,
            field,
        )

        _v3_apply_hybridization(
            session,
            field,
        )

    return session



def apply_scientific_corrections(
    session: CorrectionSession,
) -> CorrectionSession:
    """Apply conservative scientific correction proposals.

    Repeated or ambiguous expressions remain unchanged.
    All proposals require subsequent verification.
    """

    for field in ("question", "answer"):

        for rule in SCIENTIFIC_CORRECTION_RULES:

            if session.language not in rule.languages:
                continue

            if field == "question":
                text = session.corrected_question
            else:
                text = session.corrected_answer

            matches = list(rule.pattern.finditer(text))

            # Require exactly one contextual match.
            if len(matches) != 1:
                continue

            match = matches[0]
            original = match.group("original")

            if original == rule.replacement:
                continue

            # Protect repeated and overlapping expressions.
            start = text.find(original)

            if start == -1:
                continue

            if text.find(original, start + 1) != -1:
                continue

            session.propose(
                field=field,
                original=original,
                replacement=rule.replacement,
                correction_type="scientific_notation",
                method="rule",
                reason=(
                    f"{rule.rule_id}: {rule.reason} "
                    "Original source verification required."
                ),
            )

    return _apply_scientific_corrections_v3(session)
