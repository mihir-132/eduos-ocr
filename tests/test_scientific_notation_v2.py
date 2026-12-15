
import pytest

from eduos_ocr.question_quality import (
    assess_gujarati_candidate,
    _scientific_notation_problems,
)

from eduos_ocr.generate import generate_drafts
from tests.helpers import page, settings


SCIENCE_FLAG = "suspected_scientific_notation_corruption"


# Missing subscripts and reagent notation.

@pytest.mark.parametrize(
    "text",
    [
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે.",
        "CO, વાયુ ઉત્પન્ન થાય છે.",
        "થાયોનિલ ક્લોરાઇડ સાથે SO, અને HBr બને છે.",
    ],
)
def test_suspicious_gas_formula(text):
    assert _scientific_notation_problems(text)


# Corrupted chemical structures and bonds.

@pytest.mark.parametrize(
    "text",
    [
        "€-(| બંધલંબાઈ 177 pm છે.",
        "€-૫ બંધનું બંધારણ દર્શાવવામાં આવ્યું છે.",
        "-€11, સમૂહ ઇલેક્ટ્રોન મુક્ત કરે છે.",
        "કાર્બન સાથે -€11, સમૂહ જોડાયેલો છે.",
    ],
)
def test_corrupted_structure_notation(text):
    assert _scientific_notation_problems(text)


# Ortho and para direction notation.

def test_corrupted_position_director():
    text = (
        "આ સમૂહ ૦, / નિર્દેશક તરીકે "
        "વર્તે છે."
    )

    assert _scientific_notation_problems(text)


# Greek symbol corruption.

@pytest.mark.parametrize(
    "text",
    [
        (
            "એલ્ડોલ સંઘનન દ્વારા "
            "o- હાઇડ્રોક્સિઆલ્ડિહાઇડ બને છે."
        ),
        (
            "આલ્ડોલ સંઘનનમાં "
            "o-હાઇડ્રોક્સિઆલ્ડિહાઇડ બને છે."
        ),
        (
            "એમિનો એસિડ સંયોજનોમાં "
            "ભ-કાર્બન પરમાણુ અસમ હોય છે."
        ),
    ],
)
def test_contextual_greek_symbol_corruption(text):
    assert _scientific_notation_problems(text)


# Primary, secondary and tertiary amines.

@pytest.mark.parametrize(
    "text",
    [
        "દ્વિતીયક એમાઇન (ON-H) હોય છે.",
        "તૃતીયક એમાઇન (ON-) હોય છે.",
        "હિતીયક (ON-H) એમાઇન સંયોજનો.",
    ],
)
def test_corrupted_amine_notation(text):
    assert _scientific_notation_problems(text)


# False-positive protection.

@pytest.mark.parametrize(
    "text",
    [
        "SO2 અને HCl વાયુઓ ઉત્પન્ન થાય છે.",
        "SO₂ અને HCl વાયુઓ ઉત્પન્ન થાય છે.",
        "CO₂ વાયુ ઉત્પન્ન થાય છે.",
        "CO, CO2 અને H2O નો અભ્યાસ.",
        "H2O, NaOH અને HCl સંયોજનો.",
        "C-C બંધલંબાઈ 177 pm છે.",
        "C-Cl બંધનું બંધારણ.",
        "-CH3 સમૂહ ઇલેક્ટ્રોન મુક્ત કરે છે.",
        "-CH₃ સમૂહ કાર્બન સાથે જોડાયેલો છે.",
        "o, p નિર્દેશક તરીકે વર્તે છે.",
        "o-નાઇટ્રોફિનોલ વરાળ બાષ્પશીલ છે.",
        "p-નાઇટ્રોફિનોલ ઓછું બાષ્પશીલ છે.",
        "o-હાઇડ્રોક્સિબેન્ઝાલ્ડિહાઇડ સંયોજન.",
        "β-હાઇડ્રોક્સિઆલ્ડિહાઇડ બને છે.",
        "α-કાર્બન પરમાણુ અસમ હોય છે.",
        "ભ-કાર્બન શબ્દનો સામાન્ય ઉલ્લેખ.",
        "દ્વિતીયક એમાઇન (R2NH) હોય છે.",
        "તૃતીયક એમાઇન (R3N) હોય છે.",
        "દ્વિતીયક એમાઇન (R₂NH) હોય છે.",
        "તૃતીયક એમાઇન (R₃N) હોય છે.",
        "આ વસ્તુની કિંમત €50 છે.",
        "177 pm અને 169 pm બંધલંબાઈ છે.",
        "180°નું ભ્રમણ શક્ય છે.",
        "આકૃતિ 8.4 માં બંધારણ દર્શાવ્યું છે.",
        "1, 2-વિસ્થાપિત સંયોજનો.",
    ],
)
def test_v2_valid_notation_not_flagged(text):
    assert not _scientific_notation_problems(text)


# Multiple independent corruption expressions.

def test_multiple_scientific_problems():
    text = (
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે. "
        "€-(| બંધલંબાઈ 177 pm છે."
    )

    problems = _scientific_notation_problems(text)

    assert any("SO," in p for p in problems)
    assert any("€-(|" in p for p in problems)


# Quality flag integration.

def test_v2_quality_flag_integration():
    question = (
        "આ સંયોજન વિશિષ્ટ ગુણધર્મો "
        "ધરાવે છે — કારણ આપો."
    )

    answer = (
        "આ રાસાયણિક પ્રક્રિયામાં "
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert SCIENCE_FLAG in result.flags
    assert result.decision == "review"


# Flag deduplication.

def test_v2_scientific_flag_not_duplicated():
    question = (
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે "
        "— કારણ આપો."
    )

    answer = (
        "રાસાયણિક પ્રક્રિયાના કારણે "
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert result.flags.count(SCIENCE_FLAG) == 1


# Generator integration and source preservation.

def test_v2_generator_preserves_source():
    text = (
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે "
        "તેથી નીપજનું શુદ્ધીકરણ સરળ બને છે."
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
    assert "SO," in draft.answer
    assert "SO2" not in draft.answer


def test_v2_generator_preserves_valid_source():
    text = (
        "SO₂ અને HCl વાયુઓ ઉત્પન્ન થાય છે "
        "તેથી નીપજનું શુદ્ધીકરણ સરળ બને છે."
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
    assert SCIENCE_FLAG not in draft.flags
