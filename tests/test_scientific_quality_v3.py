
"""Regression tests for Scientific Quality V3."""

import pytest

from eduos_ocr.question_quality import (
    _is_allowed_latin_token,
    _suspicious_latin_tokens,
    assess_gujarati_candidate,
)


# Context-sensitive scientific units.


@pytest.mark.parametrize(
    "measurement",
    [
        "177 pm",
        "169 pm",
        "0.25 pm",
        "177pm",
        "૧૭૭ pm",
        "૧૬૯ pm",
        "1.5 pm",
        "177  pm",
        "100 nm",
        "10 mm",
        "15 cm",
        "25 mL",
    ],
)
def test_valid_scientific_measurements(measurement):

    text = (
        f"આ સંયોજનની બંધલંબાઈ {measurement} છે."
    )

    assert _suspicious_latin_tokens(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "pm શબ્દ અહીં આપેલો છે.",
        "આ સંયોજનમાં pm લખેલું છે.",
        "pm 177 અહીં લખેલું છે.",
        "Xpm શબ્દ આપેલો છે.",
        "177 pmabc લખેલું છે.",
        "177 PM લખેલું છે.",
    ],
)
def test_unsupported_unit_context_flagged(text):

    assert _suspicious_latin_tokens(text)


def test_valid_unit_does_not_hide_corruption():

    text = (
        "આ સંયોજનની બંધલંબાઈ 177 pm છે "
        "અને Bala શબ્દ આપેલો છે."
    )

    tokens = _suspicious_latin_tokens(text)

    assert "pm" not in tokens
    assert "Bala" in tokens


def test_repeated_unit_context_is_independent():

    text = (
        "177 pm બંધલંબાઈ છે. "
        "pm શબ્દ અહીં આપેલો છે."
    )

    tokens = _suspicious_latin_tokens(text)

    assert tokens == ["pm"]


# Valid chemical element combinations.


@pytest.mark.parametrize(
    "formula",
    [
        "H2O",
        "H₂O",
        "NaCl",
        "NaOH",
        "HCl",
        "HBr",
        "HI",
        "SO₂",
        "SOCl₂",
        "NH₃",
        "CH₃",
        "C₂H₅",
        "LiAlH₄",
        "FeCl₃",
        "CaCl₂",
        "MgO",
        "Al₂O₃",
        "KMnO₄",
        "K₂Cr₂O₇",
        "H₂SO₄",
        "CO₂",
        "AgNO₃",
        "CuSO₄",
        "C₆H₁₂O₆",
        "XeF₂",
        "O₂",
        "N₂",
        "Cl₂",
    ],
)
def test_valid_chemical_formulas(formula):

    assert _is_allowed_latin_token(formula)


# Scientific abbreviations and generic notation.


@pytest.mark.parametrize(
    "token",
    [
        "DDT",
        "DNP",
        "DNA",
        "RNA",
        "ATP",
        "ADP",
        "NADH",
        "NADPH",
        "IUPAC",
        "SI",
        "SN1",
        "SN2",
        "SN₁",
        "SN₂",
        "sp²",
        "sp³",
        "pH",
        "pKa",
        "pKb",
        "R",
        "X",
        "R₂NH",
        "R₃N",
        "R2NH",
        "R3N",
    ],
)
def test_existing_scientific_terms_preserved(token):

    assert _is_allowed_latin_token(token)


# Invalid chemical element symbols.


@pytest.mark.parametrize(
    "token",
    [
        "VAAL",
        "ABCD",
        "QXYZ",
        "ZZZ",
        "QQ",
        "Qq2",
        "Aa2",
        "H2Q",
        "NaXx",
        "ClQ",
        "LiAIH",
        "SOCI",
    ],
)
def test_invalid_chemical_symbols_rejected(token):

    assert not _is_allowed_latin_token(token)


# Genuine OCR corruption must remain visible.


@pytest.mark.parametrize(
    "token",
    [
        "Bala",
        "weiss",
        "unknownword",
        "VAAL",
        "ABCD",
    ],
)
def test_ocr_tokens_remain_suspicious(token):

    text = (
        f"આ સંયોજનમાં {token} શબ્દ આપેલો છે."
    )

    assert token in _suspicious_latin_tokens(text)


# Public quality validation integration.


def test_page_40_corrected_measurements():

    question = (
        "હેલોઆલ્કેનમાં C-Cl બંધલંબાઈ 177 pm છે, "
        "જયારે હેલોએરિનમાં તે 169 pm છે "
        "— કારણ આપો."
    )

    answer = (
        "વધુ ડ-લાક્ષણિકતા ધરાવતો sp²-સંકૃત "
        "કાર્બન વધુ વિઘુતત્કણ હોય છે તથ તે "
        "હેલોઆલ્કેનમાંના ઓછી ડ-લાક્ષણિકતા "
        "ધરાવતા sp³-સંકૃત કાર્બન કરતાં વધુ "
        "મજબૂતાઈથી C-X બંધના ઇલેક્ટ્રોનયુગ્મને "
        "પકડી રાખે છે. તેથી હેલોઆલ્કેનમાં "
        "C-Cl બંધલંબાઈ 177 pm છે, "
        "જયારે હેલોએરિનમાં તે 169 pm છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert "suspected_ocr_corruption" not in (
        result.flags
    )

    assert "suspected_scientific_notation_corruption" not in (
        result.flags
    )

    assert result.decision == "accept"


def test_page_110_remaining_corruption():

    question = (
        "થાયોનિલ ક્લોરાઇડ (SOCl₂)A VAAL "
        "આપવામાં આવે છે — કારણ આપો."
    )

    answer = (
        "થાયોનિલ ક્લોરાઇડ (SOCl₂)A VAAL "
        "આપવામાં આવે છે કારણ કે આ પ્રક્રિયાની "
        "અન્ય બે નીપજો વાયુમય હોય છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert result.decision == "review"

    assert "suspected_ocr_corruption" in (
        result.flags
    )

    assert any(
        "VAAL" in reason
        for reason in result.reasons
    )


def test_valid_formula_does_not_hide_invalid_formula():

    question = "રાસાયણિક સંયોજન સમજાવો."

    answer = (
        "આ સંયોજનમાં H₂O અને VAAL "
        "શબ્દો આપેલા છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert "suspected_ocr_corruption" in (
        result.flags
    )

    assert any(
        "VAAL" in reason
        for reason in result.reasons
    )

    assert not any(
        "H₂O" in reason
        for reason in result.reasons
    )


def test_scientific_corruption_not_hidden_by_units():

    question = "રાસાયણિક બંધ સમજાવો."

    answer = (
        "આ સંયોજનમાં 0-11 બંધની "
        "લંબાઈ 177 pm છે."
    )

    result = assess_gujarati_candidate(
        question,
        answer,
    )

    assert "suspected_scientific_notation_corruption" in (
        result.flags
    )


def test_validator_does_not_modify_source():

    question = "રાસાયણિક બંધ સમજાવો."

    answer = (
        "આ સંયોજનની બંધલંબાઈ 177 pm છે "
        "અને VAAL શબ્દ આપેલો છે."
    )

    original_question = question
    original_answer = answer

    assess_gujarati_candidate(
        question,
        answer,
    )

    assert question == original_question
    assert answer == original_answer
