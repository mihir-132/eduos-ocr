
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


_LATIN_TOKEN = re.compile(
    r"[A-Za-z][A-Za-z0-9"
    r"\u2080-\u2089"
    r"\u2070\u00B9\u00B2\u00B3\u2074-\u2079]*"
)


_SCIENTIFIC_DIGIT_TRANSLATION = str.maketrans(
    "₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹",
    "01234567890123456789",
)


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


# Scientific Quality V3.
# Recognised periodic table element symbols.
# Formula syntax alone does not establish chemical validity.

_CHEMICAL_ELEMENT_SYMBOLS = frozenset(
    (
        "H He "
        "Li Be B C N O F Ne "
        "Na Mg Al Si P S Cl Ar "
        "K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn "
        "Ga Ge As Se Br Kr "
        "Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd "
        "In Sn Sb Te I Xe "
        "Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy "
        "Ho Er Tm Yb Lu "
        "Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi "
        "Po At Rn "
        "Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf "
        "Es Fm Md No Lr "
        "Rf Db Sg Bh Hs Mt Ds Rg Cn "
        "Nh Fl Mc Lv Ts Og"
    ).split()
)


_CHEMICAL_ELEMENT_COMPONENT = re.compile(
    r"([A-Z][a-z]?)([0-9]*)"
)


# Explicit scientific abbreviations and generic
# chemical representations that are not element formulas.

_ADDITIONAL_SCIENTIFIC_TERMS = frozenset({
    "DDT",
    "DNP",
    "RNH2",
    "R2NH",
    "R3N",
    "RCOOH",
    "ROH",
    "RX",
})


# Known OCR confusions must not be accepted merely
# because their characters resemble element symbols.

_KNOWN_SUSPICIOUS_FORMULAS = frozenset({
    "SOCI",
    "LiAIH",
    "HCI",
})


def _is_supported_chemical_formula(
    token: str,
) -> bool:
    """Check formula syntax and recognised element symbols."""

    if token in _KNOWN_SUSPICIOUS_FORMULAS:
        return False

    if not _CHEMICAL_FORMULA.fullmatch(token):
        return False

    components = list(
        _CHEMICAL_ELEMENT_COMPONENT.finditer(token)
    )

    if not components:
        return False

    for component in components:

        symbol = component.group(1)
        quantity = component.group(2)

        if symbol not in _CHEMICAL_ELEMENT_SYMBOLS:
            return False

        if quantity and not quantity.strip("0"):
            return False

    return True


def _is_allowed_latin_token(token: str) -> bool:
    """Recognise supported scientific notation.

    Translate scientific digits only for validation.
    Never modify the original source text.
    """

    validation_token = token.translate(
        _SCIENTIFIC_DIGIT_TRANSLATION
    )

    if validation_token in _KNOWN_SUSPICIOUS_FORMULAS:
        return False

    if validation_token in _ALLOWED_LATIN_TERMS:
        return True

    if validation_token in _ADDITIONAL_SCIENTIFIC_TERMS:
        return True

    return _is_supported_chemical_formula(
        validation_token
    )


# Recognise scientific Greek symbols only in
# supported Gujarati scientific terminology.

_VALID_GREEK_NOTATION = re.compile(
    r"(?<![\w\u0A80-\u0AFF])"
    r"(?P<symbol>"
    r"[αβ](?=\s*[-–]\s*(?:"
    r"કાર્બન|"
    r"હા[ઇઈ]ડ્રોજન|"
    r"હા[ઇઈ]ડ્રોક્સ[િી]|"
    r"એમિનો\s+એસિડ"
    r"))"
    r"|"
    r"[πσ](?=\s*[-–]\s*(?:"
    r"ઇલેક્ટ્રોન|બંધ"
    r"))"
    r")"
)


# Recognise positional chemical abbreviations
# only when supported by nearby terminology.

_VALID_POSITION_NOTATION = re.compile(
    r"(?<![\w\u0A80-\u0AFF])"
    r"(?:"
    r"o\s*,\s*p(?=\s+નિર્દેશક)"
    r"|"
    r"[opm](?=\s*[-–]\s*"
    r"ના[ઇઈ]ટ્રોફિનોલ)"
    r")"
)


def _scientific_script_text(text: str) -> str:
    """Prepare temporary text for script validation.

    Mask only recognised Greek scientific symbols.
    Preserve all other characters for inspection.

    Never modify the original question or answer.
    """

    return _VALID_GREEK_NOTATION.sub(
        " ",
        text,
    )


def _scientific_position_text(text: str) -> str:
    """Mask contextual chemical position abbreviations.

    Unrelated occurrences of o, p and m remain
    available for normal Latin token validation.
    """

    return _VALID_POSITION_NOTATION.sub(
        lambda match: " " * len(match.group(0)),
        text,
    )


# Recognise picometre units only after a numerical
# measurement. Preserve case sensitivity and boundaries.

_VALID_PICOMETRE_MEASUREMENT = re.compile(
    r"(?<![\w\u0A80-\u0AFF.,])"
    r"[+-]?\d+(?:\.\d+)?"
    r"[ \t]*"
    r"(?P<unit>pm)"
    r"(?![\w\u0A80-\u0AFF])"
)


def _scientific_measurement_text(
    text: str,
) -> str:
    """Mask recognised measurement units for validation.

    Preserve numerical values and all unrelated tokens.
    Never modify the original source content.
    """

    characters = list(text)

    for match in _VALID_PICOMETRE_MEASUREMENT.finditer(
        text
    ):

        start, end = match.span("unit")

        characters[start:end] = (
            [" "] * (end - start)
        )

    return "".join(characters)



def _suspicious_latin_tokens(text: str) -> list[str]:
    """Return unsupported Latin tokens for review."""

    validation_text = _scientific_position_text(
        text
    )

    validation_text = _scientific_measurement_text(
        validation_text
    )

    return [
        token
        for token in _LATIN_TOKEN.findall(
            validation_text
        )
        if not _is_allowed_latin_token(token)
    ]



_SCIENTIFIC_NOTATION_PATTERNS = [

    # Reaction mechanism OCR substitutions.
    (
        "Possible reaction mechanism corruption",
        re.compile(
            r"(?<![\w.,])"
            r"5(?:\s*,\s*|\s*)[12]"
            r"\s+પ્રક્રિયા"
        ),
    ),

    # Missing subscripts within condensed formulas.
    (
        "Possible chemical subscript corruption",
        re.compile(
            r"(?<![A-Za-z0-9])"
            r"(?:CH|C|H|NH|CHCH|SO)"
            r",(?=[A-Z0-9,()]|$)"
        ),
    ),

    # Known suspicious OCR formula representations.
    (
        "Possible corrupted chemical formula",
        re.compile(
            r"(?<![A-Za-z0-9])"
            r"(?:LiAIH|SOCI|HCI)"
            r"(?![A-Za-z0-9])"
        ),
    ),

    # Possible lost subscript represented by punctuation.
    (
        "Possible missing chemical subscript",
        re.compile(
            r"(?<![A-Za-z0-9])"
            r"(?:FeCl|NH|SO|CO|CH),"
            r"(?=\s*(?:સંયોજન|સમૂહ|વાયુ|"
            r"જળવિભાજન|બધા|$))"
        ),
    ),

    # Possible O-H bond and hydroxyl corruption.
    (
        "Possible corrupted bond or functional group",
        re.compile(
            r"(?<![\w])"
            r"(?:"
            r"0\s*[-–]\s*11\s*બંધ"
            r"|[-–]011\s*સમૂ[હઢડ]"
            r"|11\s*[-–]\s*બંધ"
            r"|।1\s*[-–]\s*બંધ"
            r")"
        ),
    ),

    # Unmatched closing bracket after a bond.
    (
        "Possible malformed chemical bond",
        re.compile(
            r"(?<![\w\[])"
            r"[CHONS][-–][CHONS]\]"
            r"\s*બંધ"
        ),
    ),

    # Suspicious Greek-letter substitutions.
    (
        "Possible Greek symbol corruption",
        re.compile(
            r"(?<![\w])"
            r"[%૦0]\s*[-–]\s*"
            r"(?:હાઇડ્રોજન|હાઈડ્રોજન|"
            r"હાઇડ્રોક્સિ|હાઇડ્રોક્સી|"
            r"એમિનો)"
        ),
    ),

    (
        "Possible electron symbol corruption",
        re.compile(
            r"(?<![\w])"
            r"7\s*[-–]\s*ઇલેક્ટ્રોન"
        ),
    ),

    # Possible hybridization OCR substitutions.
    (
        "Possible hybridization notation corruption",
        re.compile(
            r"(?<![\w])"
            r"5\[(?:72|9)"
            r"\s*[-–]?\s*"
            r"(?:સંકૃત|સંકરણ)"
        ),
    ),

    # Rotation angle corruption.
    (
        "Possible missing degree symbol",
        re.compile(
            r"(?<![\w.,])"
            r"1800(?:નું|ના|નો)?"
            r"\s+ભ્રમણ"
        ),
    ),

    # Possible ortho/para prefix corruption.
    (
        "Possible chemical position prefix corruption",
        re.compile(
            r"(?<![\w])"
            r"(?:૦|0|/9)\s*[-–]\s*"
            r"ન[ા]?ઇટ્રોફિનોલ"
            r"|(?<![\w])"
            r"(?:૦|0|/9)\s*[-–]\s*"
            r"નાઈટ્રોફિનોલ"
        ),
    ),

    # Possible stereochemical configuration corruption.
    (
        "Possible stereochemical notation corruption",
        re.compile(
            r"(?<![\w])"
            r"12\s*[-–]\s*વિન્યાસ"
        ),
    ),

    # Possible carbon-position corruption.
    (
        "Possible carbon position corruption",
        re.compile(
            r"ગ્લુકોઝ\s+એકમના\s+"
            r"61\s+સ્થાને"
        ),
    ),

    # Possible reagent formula corruption.
    (
        "Possible reagent notation corruption",
        re.compile(
            r"(?<![A-Za-z0-9])"
            r"HBr\s+અથવા\s+111"
            r"(?![0-9])"
        ),
    ),
]


# Scientific notation V2.
# Additional context-sensitive OCR corruption patterns.

_SCIENTIFIC_NOTATION_V2_PATTERNS = [

    # Possible missing subscript in sulfur oxide
    # notation when accompanied by gaseous products.
    (
        "Possible corrupted gas formula",
        re.compile(
            r"(?<![A-Za-z0-9])"
            r"SO,"
            r"(?=\s*અને\s+"
            r"(?:HCl|HCI|HBr)"
            r"\s+વાયુ)"
        ),
    ),

    # Suspicious sulfur oxide notation in
    # thionyl chloride reaction context.
    (
        "Possible corrupted reagent formula",
        re.compile(
            r"(?:થાયોનિલ|થાયોનાઈલ)"
            r"\s+ક્લોરા[ઇઈ]ડ"
            r"[^.!?।]{0,160}?"
            r"(?P<notation>SO,)"
            r"(?=\s*અને\s+"
            r"(?:HCl|HCI|HBr)"
            r"(?![A-Za-z0-9]))"
        ),
    ),

    # Currency-like OCR substitutions in bonds.
    (
        "Possible corrupted chemical structure",
        re.compile(
            r"(?<!\w)"
            r"€[-–](?:\(\||૫)"
            r"(?=\s*બંધ)"
        ),
    ),

    # Corrupted functional group notation.
    (
        "Possible corrupted functional group",
        re.compile(
            r"(?<!\w)"
            r"[-–]€11,"
            r"(?=\s*(?:સમૂહ|ના\s+સ્થાને))"
        ),
    ),

    # Suspicious ortho/para directing notation.
    (
        "Possible chemical directing prefix corruption",
        re.compile(
            r"(?<!\w)"
            r"[૦0]\s*,\s*/"
            r"(?=\s*નિર્દેશક)"
        ),
    ),

    # Greek-letter corruption in aldol condensation.
    # Preserve legitimate ortho prefixes elsewhere.
    (
        "Possible aldol Greek symbol corruption",
        re.compile(
            r"(?:આલ્ડોલ|એલ્ડોલ)"
            r"\s+સંઘનન"
            r"[^.!?।]{0,300}?"
            r"(?P<notation>"
            r"(?<![A-Za-z0-9])"
            r"o\s*[-–]\s*"
            r"હ[ા]ઇડ્રોક્સિઆલ્ડિહાઇડ"
            r")"
        ),
    ),

    # Greek-letter corruption in amino acid context.
    (
        "Possible amino acid carbon symbol corruption",
        re.compile(
            r"એમિનો\s+એસિડ"
            r"[^.!?।]{0,160}?"
            r"(?P<notation>"
            r"ભ\s*[-–]\s*કાર્બન"
            r")"
            r"(?=\s*પરમાણુ)"
        ),
    ),
]


_AMINE_CONTEXT = re.compile(
    r"એમ[ા]?[ઇઈ]ન"
)


_CORRUPTED_AMINE_GROUP = re.compile(
    r"\(\s*(?P<notation>ON-H|ON-)\s*\)"
)


def _scientific_notation_v2_problems(
    text: str,
) -> list[str]:
    """Detect additional context-dependent corruption.

    Return suspicious source expressions without
    modifying or reconstructing the source.
    """
    problems = []

    for description, pattern in (
        _SCIENTIFIC_NOTATION_V2_PATTERNS
    ):
        for match in pattern.finditer(text):

            notation = (
                match.groupdict().get("notation")
                or match.group(0)
            )

            problem = f"{description}: {notation}"

            if problem not in problems:
                problems.append(problem)

    # Inspect parenthesised amine groups only when
    # nearby text establishes an amine context.
    for match in _CORRUPTED_AMINE_GROUP.finditer(
        text
    ):
        start = max(0, match.start() - 100)
        end = min(len(text), match.end() + 100)

        context = text[start:end]

        if not _AMINE_CONTEXT.search(context):
            continue

        problem = (
            "Possible corrupted amine notation: "
            + match.group("notation")
        )

        if problem not in problems:
            problems.append(problem)

    return problems



def _scientific_notation_problems(
    text: str,
) -> list[str]:
    """Identify suspicious scientific notation.

    Combine V1 and V2 review explanations without
    correcting or replacing any source characters.
    """
    problems = []

    # Existing scientific notation V1 rules.
    for description, pattern in (
        _SCIENTIFIC_NOTATION_PATTERNS
    ):
        for match in pattern.finditer(text):
            problem = (
                f"{description}: "
                f"{match.group(0)}"
            )

            if problem not in problems:
                problems.append(problem)

    # Additional context-sensitive V2 rules.
    for problem in (
        _scientific_notation_v2_problems(text)
    ):
        if problem not in problems:
            problems.append(problem)

    return problems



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

    question_script_text = _scientific_script_text(question)
    answer_script_text = _scientific_script_text(answer)

    question_counts = script_counts(question_script_text)
    answer_counts = script_counts(answer_script_text)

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
    if question and script_ratio(question_script_text, "guj") < 0.65:
        add_problem(
            "suspected_ocr_corruption",
            "Question has a low Gujarati script ratio.",
        )

    if answer and script_ratio(answer_script_text, "guj") < 0.45:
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



    # Screen scientific notation without changing
    # the original question or answer.
    for field_name, content in (
        ("Question", question),
        ("Answer", answer),
    ):
        for problem in _scientific_notation_problems(
            content
        ):
            add_problem(
                "suspected_scientific_notation_corruption",
                f"{field_name}: {problem}",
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
