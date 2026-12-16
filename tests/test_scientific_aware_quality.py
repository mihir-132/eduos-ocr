
"""Regression tests for scientific-aware Gujarati validation."""

import pytest

from eduos_ocr.question_quality import (
    assess_gujarati_candidate,
    _suspicious_latin_tokens,
    _scientific_notation_problems,
)


QUESTION = "રાસાયણિક પ્રક્રિયા સમજાવો."


# Valid Greek scientific notation.


@pytest.mark.parametrize(
    "notation",
    [
        "α-કાર્બન",
        "α-હાઇડ્રોજન",
        "α-હાઈડ્રોજન",
        "α-એમિનો એસિડ",
        "β-હાઇડ્રોક્સિ",
        "β-હાઇડ્રોક્સી",
        "β-કાર્બન",
        "π-ઇલેક્ટ્રોન",
        "π-બંધ",
        "σ-બંધ",
        "σ-ઇલેક્ટ્રોન",
    ],
)
def test_valid_greek_notation_in_answer(notation):

    answer = (
        f"આ સંયોજનમાં {notation} "
        "મહત્વપૂર્ણ ભૂમિકા ભજવે છે."
    )

    result = assess_gujarati_candidate(
        QUESTION,
        answer,
    )

    assert "unexpected_script" not in result.flags


@pytest.mark.parametrize(
    "notation",
    [
        "α-કાર્બન",
        "β-હાઇડ્રોક્સિ",
        "π-ઇલેક્ટ્રોન",
        "σ-બંધ",
    ],
)
def test_valid_greek_notation_in_question(notation):

    question = (
        f"{notation} વિશે વિગતવાર સમજાવો."
    )

    result = assess_gujarati_candidate(
        question,
        "આ સંયોજનનું બંધારણ મહત્વપૂર્ણ છે.",
    )

    assert "unexpected_script" not in result.flags


# Valid chemical directing notation.


@pytest.mark.parametrize(
    "text",
    [
        "હેલોજન પરમાણુ o, p નિર્દેશક છે.",
        "હેલોજન પરમાણુ o,p નિર્દેશક છે.",
        "હેલોજન પરમાણુ o,  p નિર્દેશક છે.",
        "o-નાઇટ્રોફિનોલ સંયોજન.",
        "p-નાઇટ્રોફિનોલ સંયોજન.",
        "m-નાઇટ્રોફિનોલ સંયોજન.",
        "o-નાઈટ્રોફિનોલ સંયોજન.",
    ],
)
def test_valid_position_notation(text):

    assert _suspicious_latin_tokens(text) == []


def test_position_director_quality_validation():

    result = assess_gujarati_candidate(
        "હેલોજન પરમાણુ ઓર્થો અને પેરા "
        "નિર્દેશક છે — કારણ આપો.",
        "હેલોજન પરમાણુ o, p નિર્દેશક છે.",
    )

    assert "suspected_ocr_corruption" not in (
        result.flags
    )


# Preserve existing scientific digit support.


@pytest.mark.parametrize(
    "notation",
    [
        "SO₂",
        "HCl",
        "H₂O",
        "NH₃",
        "SOCl₂",
        "sp²",
        "sp³",
        "SN₁",
        "SN₂",
    ],
)
def test_existing_scientific_notation_preserved(
    notation,
):

    assert _suspicious_latin_tokens(
        notation
    ) == []


# Do not globally allow arbitrary Greek characters.


@pytest.mark.parametrize(
    "text",
    [
        "આ સંયોજનમાં αβγδε અજાણ્યા શબ્દો છે.",
        "આ સંયોજનમાં ΩΨΞ અક્ષરો છે.",
        "આ સંયોજનમાં α શબ્દ છે.",
        "આ સંયોજનમાં π શબ્દ છે.",
        "આ સંયોજનમાં α-અજાણ્યો શબ્દ છે.",
        "આ સંયોજનમાં Ελληνικά લખાણ છે.",
        "આ સંયોજનમાં हिंदी લખાણ છે.",
        "આ સંયોજનમાં 中文 લખાણ છે.",
    ],
)
def test_unexpected_scripts_still_flagged(text):

    result = assess_gujarati_candidate(
        QUESTION,
        text,
    )

    assert "unexpected_script" in result.flags


@pytest.mark.parametrize(
    "token",
    [
        "o",
        "p",
        "m",
        "weiss",
        "Bala",
        "unknownword",
    ],
)
def test_unrelated_latin_tokens_still_flagged(
    token,
):

    text = f"આ સંયોજનમાં {token} શબ્દ છે."

    assert token in _suspicious_latin_tokens(
        text
    )


def test_valid_greek_does_not_hide_foreign_script():

    result = assess_gujarati_candidate(
        QUESTION,
        "α-કાર્બન પરમાણુ સાથે हिंदी લખાણ છે.",
    )

    assert "unexpected_script" in result.flags


def test_valid_director_does_not_hide_corruption():

    tokens = _suspicious_latin_tokens(
        "હેલોજન o, p નિર્દેશક છે અને weiss."
    )

    assert "weiss" in tokens
    assert "o" not in tokens
    assert "p" not in tokens


def test_unrelated_director_tokens_not_exempted():

    tokens = _suspicious_latin_tokens(
        "o, p નિર્દેશક છે અને o શબ્દ છે."
    )

    assert tokens == ["o"]


# Preserve genuine scientific corruption detection.


@pytest.mark.parametrize(
    "notation",
    [
        "SO, અને HCI વાયુઓ",
        "0-11 બંધ",
        "%-હાઇડ્રોજન",
        "7-ઇલેક્ટ્રોન",
        "ભ-કાર્બન પરમાણુ",
        "૦, / નિર્દેશક",
    ],
)
def test_genuine_scientific_corruption_preserved(
    notation,
):

    text = (
        f"એમિનો એસિડ અને રાસાયણિક "
        f"સંયોજનમાં {notation} છે."
    )

    assert _scientific_notation_problems(text)


def test_valid_greek_does_not_hide_bad_notation():

    result = assess_gujarati_candidate(
        QUESTION,
        "α-કાર્બન સાથે %-એમિનો એસિડ હોય છે.",
    )

    assert "unexpected_script" not in (
        result.flags
    )

    assert (
        "suspected_scientific_notation_corruption"
        in result.flags
    )


# Real-world benchmark regression cases.


def test_page_42_corrected_directing_notation():

    question = (
        "પછીનું વિસ્થાપન હેલોજન પરમાણુના "
        "સ્થાનના ઓર્થો અને પેરા સ્થાનમાં "
        "થાય છે — કારણ આપો."
    )

    answer = (
        "હેલોજન પરમાણુ આંશિક અક્રિયકારક "
        "સમૂહ હોવા છતાં o, p નિર્દેશક છે. "
        "તેથી પછીનું વિસ્થાપન હેલોજન "
        "પરમાણુના સ્થાનના ઓર્થો અને "
        "પેરા સ્થાનમાં થાય છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert "suspected_ocr_corruption" not in (
        result.flags
    )


def test_page_89_corrected_pi_notation():

    question = (
        "કાર્બોનિલ કાર્બન અને તેને જોડાયેલા "
        "ત્રણ પરમાણુઓ એક જ સમતલમાં હોય છે "
        "તથા π-ઇલેક્ટ્રોન વાદળ આ સમતલની "
        "ઉપર અને નીચે હોય છે — કારણ આપો."
    )

    answer = (
        "ઓક્સિજન પરમાણુ બે અબંધકારક "
        "ઇલેક્ટ્રોનયુગ્મ પણ ધરાવે છે. તેથી "
        "કાર્બોનિલ કાર્બન અને તેને જોડાયેલા "
        "ત્રણ પરમાણુઓ એક જ સમતલમાં હોય છે "
        "તથા π-ઇલેક્ટ્રોન વાદળ આ સમતલની "
        "ઉપર અને નીચે હોય છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert "unexpected_script" not in (
        result.flags
    )


def test_page_99_remaining_corruption():

    question = "અનેક પ્રક્રિયાઓ કરે છે — કારણ આપો."

    answer = (
        "આહ્ડિહાઇડ અને કિટોન સંયોજનોના "
        "૦-હાઇડ્રોજન પરમાણુઓની એસિડિકતા : "
        "weiss અને Bala સંયોજનો "
        "α-હાઇડ્રોજનના એસિડિક સ્વભાવના કારણે "
        "અનેક પ્રક્રિયાઓ કરે છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert "unexpected_script" not in (
        result.flags
    )

    assert "suspected_ocr_corruption" in (
        result.flags
    )

    assert (
        "suspected_scientific_notation_corruption"
        in result.flags
    )


def test_page_150_remaining_corruption():

    question = (
        "તેઓ પ્રકાશ ક્રિયાશીલ હોય છે "
        "— કારણ આપો."
    )

    answer = (
        "ગ્લાયસીન સિવાયના કુદરતી રીતે પ્રાપ્ય "
        "બધા %-એમિનો એસિડ સંયોજનોમાં "
        "α-કાર્બન પરમાણુ અસમ હોવાના કારણે "
        "તેઓ પ્રકાશ ક્રિયાશીલ હોય છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert "unexpected_script" not in (
        result.flags
    )

    assert (
        "suspected_scientific_notation_corruption"
        in result.flags
    )
