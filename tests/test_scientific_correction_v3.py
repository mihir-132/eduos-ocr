
"""Regression tests for Scientific Correction V3."""

import pytest

from eduos_ocr.correction import CorrectionSession
from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)


def make_session(
    answer,
    question="રાસાયણિક પ્રક્રિયા સમજાવો.",
    language="guj",
):

    return CorrectionSession({
        "draft_id": "DQ-SCIENCE-V3",
        "question_language": language,
        "question_type": "reason",
        "question": question,
        "answer": answer,
        "source_filename": "chemistry.pdf",
        "source_sha256": "a" * 64,
        "page_number": 1,
        "source_excerpt": answer,
        "flags": "suspected_scientific_notation_corruption",
        "status": "Draft",
        "reviewer_check": "Pending",
    })


# Bidirectional alpha-hydrogen recognition.


@pytest.mark.parametrize(
    "original,expected",
    [
        (
            "ઓછામાં ઓછો એક %-હાઇડ્રોજન પરમાણુ ધરાવતા "
            "આલ્ડિહાઇડ અને કિટોન સંયોજનો "
            "આલ્ડોલ સંઘનન કરે છે.",
            "ઓછામાં ઓછો એક α-હાઇડ્રોજન પરમાણુ ધરાવતા "
            "આલ્ડિહાઇડ અને કિટોન સંયોજનો "
            "આલ્ડોલ સંઘનન કરે છે.",
        ),
        (
            "ઓછામાં ઓછો એક ૦-હાઇડ્રોજન પરમાણુ ધરાવતા "
            "આલ્ડિહાઇડ અને કિટોન સંયોજનો "
            "આલ્ડોલ સંઘનન કરે છે.",
            "ઓછામાં ઓછો એક α-હાઇડ્રોજન પરમાણુ ધરાવતા "
            "આલ્ડિહાઇડ અને કિટોન સંયોજનો "
            "આલ્ડોલ સંઘનન કરે છે.",
        ),
        (
            "ઓછામાં ઓછો એક 0-હાઇડ્રોજન પરમાણુ ધરાવતા "
            "આલ્ડિહાઇડ અને કિટોન સંયોજનો "
            "આલ્ડોલ સંઘનન કરે છે.",
            "ઓછામાં ઓછો એક α-હાઇડ્રોજન પરમાણુ ધરાવતા "
            "આલ્ડિહાઇડ અને કિટોન સંયોજનો "
            "આલ્ડોલ સંઘનન કરે છે.",
        ),
    ],
)
def test_forward_alpha_hydrogen_context(
    original,
    expected,
):

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == expected
    assert session.original_answer == original
    assert session.has_corrections


# Repeated expressions with contextual support.


def test_repeated_alpha_hydrogen_corrected():

    original = (
        "આલ્ડિહાઇડ સંયોજનોમાં "
        "%-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે. "
        "કિટોન સંયોજનોમાં "
        "%-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે."
    )

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == (
        original.replace(
            "%-હાઇડ્રોજન",
            "α-હાઇડ્રોજન",
        )
    )

    assert len(session.records) == 2


def test_repeated_zero_alpha_hydrogen_corrected():

    original = (
        "આલ્ડિહાઇડ સંયોજનોમાં "
        "૦-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે. "
        "કિટોન સંયોજનોમાં "
        "૦-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે."
    )

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == (
        original.replace(
            "૦-હાઇડ્રોજન",
            "α-હાઇડ્રોજન",
        )
    )

    assert len(session.records) == 2


def test_only_context_supported_occurrence_corrected():

    original = (
        "%-હાઇડ્રોજન શબ્દ અહીં આપેલો છે. "
        "કિટોન સંયોજનોમાં "
        "%-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે."
    )

    expected = (
        "%-હાઇડ્રોજન શબ્દ અહીં આપેલો છે. "
        "કિટોન સંયોજનોમાં "
        "α-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે."
    )

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == expected
    assert len(session.records) == 1

    assert session.records[0].start_offset == (
        original.rfind("%-હાઇડ્રોજન")
    )


def test_supported_first_occurrence_only():

    original = (
        "કિટોન સંયોજનોમાં "
        "%-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે. "
        "%-હાઇડ્રોજન શબ્દ અહીં આપેલો છે."
    )

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == (
        original.replace(
            "%-હાઇડ્રોજન",
            "α-હાઇડ્રોજન",
            1,
        )
    )

    assert len(session.records) == 1


# Real-world page 40 hybridization example.


PAGE_40_ANSWER = (
    "વધુ ડ-લાક્ષણિકતા ધરાવતો "
    "5[72સંકૃત કાર્બન વધુ વિઘુતત્કણ હોય છે "
    "તથ તે હેલોઆલ્કેનમાંના ઓછી ડ-લાક્ષણિકતા "
    "ધરાવતા 5[9-સંકૃત કાર્બન કરતાં વધુ "
    "મજબૂતાઈથી C-X બંધના ઇલેક્ટ્રોનયુગ્મને "
    "પકડી રાખે છે. તેથી હેલોઆલ્કેનમાં "
    "€-(| બંધલંબાઈ 177 pm છે, "
    "જયારે હેલોએરિનમાં તે 169 pm છે."
)


def test_page_40_bidirectional_hybridization():

    session = make_session(PAGE_40_ANSWER)

    apply_scientific_corrections(session)

    assert "sp²-સંકૃત" in session.corrected_answer
    assert "sp³-સંકૃત" in session.corrected_answer
    assert "C-Cl" in session.corrected_answer

    assert "5[72સંકૃત" not in session.corrected_answer
    assert "5[9-સંકૃત" not in session.corrected_answer

    assert session.original_answer == PAGE_40_ANSWER
    assert len(session.records) == 3


# Real-world page 113 aldol example.


PAGE_113_QUESTION = (
    "ઓછામાં ઓછો એક %-હાઇડ્રોજન પરમાણુ "
    "ધરાવતા આલ્ડિહાઇડ અને કિટોન સંયોજનો "
    "બેઇઝની હાજરીમાં આલ્ડોલ સંઘનન દ્વારા "
    "અનુક્રમે o- હાઇડ્રોક્સિઆલ્ડિહાઇડ "
    "(આલ્ડોલ) અને %-હાઇડ્રોક્સિકિટોન "
    "(કિટોલ) સંયોજનો બનાવે છે — કારણ આપો."
)


PAGE_113_ANSWER = (
    "આલ્ડિહાઇડ અને Bala સંયોજનોમાં "
    "%-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે. "
    "તેથી ઓછામાં ઓછો એક %-હાઇડ્રોજન "
    "પરમાણુ ધરાવતા આલ્ડિહાઇડ અને કિટોન "
    "સંયોજનો બેઇઝની હાજરીમાં આલ્ડોલ "
    "સંઘનન દ્વારા અનુક્રમે "
    "o- હાઇડ્રોક્સિઆલ્ડિહાઇડ (આલ્ડોલ) "
    "અને %-હાઇડ્રોક્સિકિટોન (કિટોલ) "
    "સંયોજનો બનાવે છે."
)


def make_page_113_session():

    return make_session(
        answer=PAGE_113_ANSWER,
        question=PAGE_113_QUESTION,
    )


def test_page_113_question_recovery():

    session = make_page_113_session()

    apply_scientific_corrections(session)

    assert "α-હાઇડ્રોજન" in (
        session.corrected_question
    )

    assert "β-હાઇડ્રોક્સિઆલ્ડિહાઇડ" in (
        session.corrected_question
    )

    assert "β-હાઇડ્રોક્સિકિટોન" in (
        session.corrected_question
    )

    assert "%-હાઇડ્રોજન" not in (
        session.corrected_question
    )


def test_page_113_repeated_answer_recovery():

    session = make_page_113_session()

    apply_scientific_corrections(session)

    assert session.corrected_answer.count(
        "α-હાઇડ્રોજન"
    ) == 2

    assert "%-હાઇડ્રોજન" not in (
        session.corrected_answer
    )

    assert "Bala" in session.corrected_answer

    assert len(session.records) == 7


# Ambiguity safeguards.


@pytest.mark.parametrize(
    "text",
    [
        "%-હાઇડ્રોજન શબ્દ અહીં આપેલો છે.",
        "૦-હાઇડ્રોજન શબ્દ અહીં આપેલો છે.",
        "0-હાઇડ્રોજન શબ્દ અહીં આપેલો છે.",
        "%-હાઇડ્રોજન અને %-હાઇડ્રોજન છે.",
        "5[72સંકૃત શબ્દ અહીં આપેલો છે.",
        "5[72સંકૃત અને 5[9-સંકૃત શબ્દો છે.",
        "%-હાઇડ્રોજન શબ્દ છે. "
        "આલ્ડિહાઇડ અને કિટોન સંયોજનો છે.",
        "10% દ્રાવણ અને 177 pm બંધલંબાઈ છે.",
        "51 પ્રક્રિયાઓ પૂર્ણ થઈ છે.",
        "1800 ગ્રામ પદાર્થ છે.",
    ],
)
def test_ambiguous_content_preserved(text):

    session = make_session(text)

    apply_scientific_corrections(session)

    assert session.corrected_answer == text
    assert not session.has_corrections


def test_legacy_repeated_formula_protection():

    original = (
        "થાયોનિલ ક્લોરાઇડ (SOCI,) "
        "અને SOCI, નો ઉલ્લેખ છે."
    )

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == original
    assert not session.has_corrections


# Valid scientific notation must remain unchanged.


@pytest.mark.parametrize(
    "text",
    [
        "કિટોન સંયોજનોમાં "
        "α-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે.",
        "આલ્ડિહાઇડ અને કિટોન સંયોજનો "
        "α-હાઇડ્રોજન ધરાવે છે.",
        "હેલોએરિનમાં sp²-સંકૃત કાર્બન છે.",
        "હેલોઆલ્કેનમાં sp³-સંકૃત કાર્બન છે.",
        "આલ્ડોલ સંઘનન દ્વારા "
        "β-હાઇડ્રોક્સિકિટોન બને છે.",
    ],
)
def test_valid_notation_preserved(text):

    session = make_session(text)

    apply_scientific_corrections(session)

    assert session.corrected_answer == text
    assert not session.has_corrections


# Audit, preservation and safety.


def test_v3_original_content_preserved():

    session = make_page_113_session()

    apply_scientific_corrections(session)

    assert session.original_question == PAGE_113_QUESTION
    assert session.original_answer == PAGE_113_ANSWER
    assert session.source_excerpt == PAGE_113_ANSWER


def test_v3_source_metadata_preserved():

    session = make_page_113_session()

    apply_scientific_corrections(session)

    assert session.source_filename == "chemistry.pdf"
    assert session.source_sha256 == "a" * 64
    assert session.page_number == 1


def test_v3_audit_history_replays_correctly():

    session = make_page_113_session()

    apply_scientific_corrections(session)

    assert len(session.records) == 7

    replayed = {
        "question": session.original_question,
        "answer": session.original_answer,
    }

    for sequence, record in enumerate(
        session.records,
        start=1,
    ):

        text = replayed[record.field]

        assert record.sequence == sequence

        assert text[
            record.start_offset:record.end_offset
        ] == record.original

        replayed[record.field] = (
            text[:record.start_offset]
            + record.replacement
            + text[record.end_offset:]
        )

        assert record.source_verified is False

    assert replayed["question"] == (
        session.corrected_question
    )

    assert replayed["answer"] == (
        session.corrected_answer
    )


def test_v3_idempotence():

    session = make_page_113_session()

    apply_scientific_corrections(session)

    first_question = session.corrected_question
    first_answer = session.corrected_answer
    first_records = session.records

    apply_scientific_corrections(session)

    assert len(first_records) == 7
    assert session.corrected_question == first_question
    assert session.corrected_answer == first_answer
    assert session.records == first_records


def test_v3_review_requirements_preserved():

    session = make_page_113_session()

    apply_scientific_corrections(session)

    assert session.has_corrections
    assert session.source_verified is False
    assert session.validation_status == "Not validated"
    assert session.review_status == "Pending"

    assert all(
        not record.source_verified
        for record in session.records
    )


@pytest.mark.parametrize(
    "language",
    ["eng", "hin"],
)
def test_v3_language_isolation(language):

    session = make_session(
        answer=PAGE_113_ANSWER,
        language=language,
    )

    apply_scientific_corrections(session)

    assert session.corrected_answer == PAGE_113_ANSWER
    assert not session.has_corrections
