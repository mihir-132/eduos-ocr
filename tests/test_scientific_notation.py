
import pytest

from eduos_ocr.question_quality import (
    assess_gujarati_candidate,
    _is_allowed_latin_token,
)

from eduos_ocr.generate import generate_drafts
from tests.helpers import page, settings


SCIENCE_FLAG = "suspected_scientific_notation_corruption"


# ----------------------------------------
# Reaction mechanism corruption
# ----------------------------------------

@pytest.mark.parametrize(
    "notation",
    [
        "51",
        "52",
        "5, 1",
        "5, 2",
        "5 1",
        "5 2",
    ],
)
def test_suspicious_reaction_mechanism(notation):
    question = (
        f"આલ્કાઇલ હેલાઇડ {notation} પ્રક્રિયા "
        "ઝડપથી આપે છે — કારણ આપો."
    )

    answer = (
        f"કાર્બોકેટાયનની સ્થાયીતાના કારણે "
        f"આલ્કાઇલ હેલાઇડ {notation} પ્રક્રિયા "
        "ઝડપથી આપે છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert SCIENCE_FLAG in result.flags
    assert result.decision == "review"


# ----------------------------------------
# Suspicious chemical formulas
# ----------------------------------------

@pytest.mark.parametrize(
    "notation",
    [
        "CH,CH,CH,CH,Br",
        "(CH,),CHCH,Br",
        "H,SO",
        "LiAIH,",
        "SOCI,",
        "FeCl,",
        "-NH,",
        "C,(H,0),",
    ],
)
def test_suspicious_chemical_formula(notation):
    question = (
        "આ સંયોજનની રાસાયણિક પ્રક્રિયા "
        "ઝડપથી થાય છે — કારણ આપો."
    )

    answer = (
        f"{notation} સંયોજનના વિશિષ્ટ "
        "ગુણધર્મોના કારણે રાસાયણિક "
        "પ્રક્રિયા ઝડપથી થાય છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert SCIENCE_FLAG in result.flags
    assert result.decision == "review"


# ----------------------------------------
# Corrupted bond and functional group
# ----------------------------------------

@pytest.mark.parametrize(
    "notation",
    [
        "0-11 બંધ",
        "-011 સમૂહ",
        "11-બંધન",
        "C-C] બંધ",
    ],
)
def test_suspicious_bond_notation(notation):
    question = (
        f"{notation} વધુ સ્થાયી હોય છે "
        "— કારણ આપો."
    )

    answer = (
        f"આંતરઆણ્વીય આકર્ષણના કારણે "
        f"{notation} વધુ સ્થાયી હોય છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert SCIENCE_FLAG in result.flags
    assert result.decision == "review"


# ----------------------------------------
# Greek symbols and hybridization
# ----------------------------------------

@pytest.mark.parametrize(
    "notation",
    [
        "%-હાઇડ્રોજન",
        "૦-હાઇડ્રોજન",
        "7-ઇલેક્ટ્રોન",
        "%-એમિનો",
        "5[72સંકૃત",
        "5[9-સંકૃત",
    ],
)
def test_suspicious_scientific_symbols(notation):
    question = (
        f"{notation} રાસાયણિક પ્રક્રિયાને "
        "અસર કરે છે — કારણ આપો."
    )

    answer = (
        f"ઇલેક્ટ્રોનિક અસરના કારણે "
        f"{notation} રાસાયણિક પ્રક્રિયાને "
        "અસર કરે છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert SCIENCE_FLAG in result.flags
    assert result.decision == "review"


# ----------------------------------------
# Suspicious numerical notation
# ----------------------------------------

def test_suspicious_rotation_notation():
    question = (
        "અણુનું અધ્યારોપણ શક્ય બને છે "
        "— કારણ આપો."
    )

    answer = (
        "અણુને 1800નું ભ્રમણ આપવાથી "
        "અધ્યારોપણ શક્ય બને છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert SCIENCE_FLAG in result.flags
    assert result.decision == "review"


# ----------------------------------------
# Valid scientific tokens
# ----------------------------------------

@pytest.mark.parametrize(
    "token",
    [
        "H2O",
        "H₂O",
        "NaOH",
        "HBr",
        "HCl",
        "SOCl2",
        "SOCl₂",
        "NH3",
        "NH₃",
        "SN1",
        "SN2",
        "SN₁",
        "SN₂",
        "sp²",
        "sp³",
        "DDT",
    ],
)
def test_valid_scientific_token(token):
    assert _is_allowed_latin_token(token)


# ----------------------------------------
# Scientific notation false positives
# ----------------------------------------

@pytest.mark.parametrize(
    "notation",
    [
        "H₂O",
        "NaOH",
        "HBr",
        "HCl",
        "SOCl₂",
        "-OH",
        "C-C",
        "C-N",
        "C-O",
        "SN1 પ્રક્રિયા",
        "SN2 પ્રક્રિયા",
        "SN₁ પ્રક્રિયા",
        "SN₂ પ્રક્રિયા",
        "sp² સંકરણ",
        "sp³ સંકરણ",
        "α-હાઇડ્રોજન",
        "β-હાઇડ્રોક્સિ",
        "π-ઇલેક્ટ્રોન",
        "σ-બંધ",
        "180°નું ભ્રમણ",
        "-92.4°",
        "+52.5°",
        "177 pm",
        "169 pm",
        "1940",
        "1800 ગ્રામ",
        "51 ગ્રામ",
        "52 પરમાણુઓ",
        "1-ક્લોરોપ્રોપેન",
        "2, 4-DNP",
        "આકૃતિ 10.7",
        "DDT",
        "hydrophobic",
        "10% દ્રાવણ",
    ],
)
def test_valid_notation_not_flagged(notation):
    question = (
        "આ સંયોજન વિશિષ્ટ ગુણધર્મો "
        "ધરાવે છે — કારણ આપો."
    )

    answer = (
        f"{notation} સંબંધિત ગુણધર્મોના "
        "કારણે આ સંયોજન વિશિષ્ટ વર્તન "
        "ધરાવે છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert SCIENCE_FLAG not in result.flags


# ----------------------------------------
# Inspect both question and answer
# ----------------------------------------

def test_scientific_corruption_in_question_only():
    question = (
        "51 પ્રક્રિયા ઝડપથી થાય છે "
        "— કારણ આપો."
    )

    answer = (
        "કાર્બોકેટાયનની સ્થાયીતાના કારણે "
        "રાસાયણિક પ્રક્રિયા ઝડપથી થાય છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert SCIENCE_FLAG in result.flags


# ----------------------------------------
# Integration and source preservation
# ----------------------------------------

def test_generator_preserves_corrupted_source():
    text = (
        "આલ્કાઇલ હેલાઇડ વધુ ઝડપથી "
        "51 પ્રક્રિયા આપે છે કારણ કે "
        "કાર્બોકેટાયન વધુ સ્થાયી હોય છે."
    )

    drafts, issues = generate_drafts(
        [page(text, "guj")],
        settings(),
    )

    reasons = [
        draft
        for draft in drafts
        if draft.question_type == "reason"
    ]

    assert len(reasons) == 1

    draft = reasons[0]

    assert SCIENCE_FLAG in draft.flags
    assert draft.answer == text
    assert "51 પ્રક્રિયા" in draft.question
    assert "SN1" not in draft.answer


def test_generator_preserves_valid_notation():
    text = (
        "આલ્કાઇલ હેલાઇડ વધુ ઝડપથી "
        "SN1 પ્રક્રિયા આપે છે કારણ કે "
        "કાર્બોકેટાયન વધુ સ્થાયી હોય છે."
    )

    drafts, issues = generate_drafts(
        [page(text, "guj")],
        settings(),
    )

    reasons = [
        draft
        for draft in drafts
        if draft.question_type == "reason"
    ]

    assert len(reasons) == 1

    draft = reasons[0]

    assert draft.answer == text
    assert "SN1" in draft.question
    assert SCIENCE_FLAG not in draft.flags


def test_scientific_validation_preserves_english():
    drafts, issues = generate_drafts(
        [page("Water is a compound.", "eng")],
        settings(),
    )

    assert all(
        SCIENCE_FLAG not in draft.flags
        for draft in drafts
    )
