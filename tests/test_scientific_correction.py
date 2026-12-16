
import pytest

from eduos_ocr.correction import CorrectionSession
from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)


def make_session(
    answer,
    language="guj",
    question="Explain the scientific reason.",
):
    draft = {
        "draft_id": "DQ-SCIENCE-TEST",
        "question_language": language,
        "question_type": "reason",
        "question": question,
        "answer": answer,
        "source_filename": "textbook.pdf",
        "source_sha256": "a" * 64,
        "page_number": 22,
        "source_excerpt": answer,
        "flags": "suspected_scientific_notation_corruption",
        "status": "Draft",
    }

    return CorrectionSession(draft)


# Gujarati scientific correction.

@pytest.mark.parametrize(
    "original,expected",
    [
        (
            "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે.",
            "SO₂ અને HCl વાયુઓ ઉત્પન્ન થાય છે.",
        ),
        (
            "SO, અને HCI વાયુઓ ઉત્પન્ન થાય છે.",
            "SO₂ અને HCl વાયુઓ ઉત્પન્ન થાય છે.",
        ),
        (
            "હેલોજન પરમાણુ ૦, / નિર્દેશક છે.",
            "હેલોજન પરમાણુ o, p નિર્દેશક છે.",
        ),
        (
            "એમિનો એસિડમાં ભ-કાર્બન પરમાણુ અસમ છે.",
            "એમિનો એસિડમાં α-કાર્બન પરમાણુ અસમ છે.",
        ),
        (
            "આલ્ડિહાઇડમાં %-હાઇડ્રોજન એસિડિક હોય છે.",
            "આલ્ડિહાઇડમાં α-હાઇડ્રોજન એસિડિક હોય છે.",
        ),
        (
            "કાર્બનના 7-ઇલેક્ટ્રોન વાદળની હાજરી.",
            "કાર્બનના π-ઇલેક્ટ્રોન વાદળની હાજરી.",
        ),
        (
            "0-11 બંધની ધ્રુવીયતા ઘટે છે.",
            "O-H બંધની ધ્રુવીયતા ઘટે છે.",
        ),
    ],
)
def test_gujarati_scientific_correction(
    original,
    expected,
):
    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == expected
    assert session.original_answer == original
    assert session.has_corrections


# English and Hindi scientific correction.

@pytest.mark.parametrize(
    "language,original,expected",
    [
        (
            "eng",
            "SO, and HCl gases are produced.",
            "SO₂ and HCl gases are produced.",
        ),
        (
            "eng",
            "SO, and HCI gases are produced.",
            "SO₂ and HCl gases are produced.",
        ),
        (
            "hin",
            "SO, और HCl गैसें उत्पन्न होती हैं।",
            "SO₂ और HCl गैसें उत्पन्न होती हैं।",
        ),
        (
            "hin",
            "SO, और HCI गैसें उत्पन्न होती हैं।",
            "SO₂ और HCl गैसें उत्पन्न होती हैं।",
        ),
    ],
)
def test_multilingual_scientific_correction(
    language,
    original,
    expected,
):
    session = make_session(
        original,
        language=language,
    )

    apply_scientific_corrections(session)

    assert session.corrected_answer == expected
    assert session.original_answer == original


# Protect valid scientific expressions.

@pytest.mark.parametrize(
    "language,text",
    [
        ("guj", "SO₂ અને HCl વાયુઓ ઉત્પન્ન થાય છે."),
        ("guj", "SO2 અને HCl વાયુઓ ઉત્પન્ન થાય છે."),
        ("guj", "α-કાર્બન પરમાણુ અસમ હોય છે."),
        ("guj", "π-ઇલેક્ટ્રોન વાદળની હાજરી."),
        ("guj", "O-H બંધની ધ્રુવીયતા."),
        ("guj", "o, p નિર્દેશક છે."),
        ("guj", "51 પ્રક્રિયાઓ પૂર્ણ થઈ છે."),
        ("guj", "1800 ગ્રામ પદાર્થ."),
        ("guj", "177 pm બંધલંબાઈ છે."),
        ("guj", "180°નું ભ્રમણ."),
        ("guj", "10% દ્રાવણ."),
        ("eng", "HCI means human-computer interaction."),
        ("eng", "SO, CO and NO are listed."),
        ("eng", "The temperature is 1800 K."),
        ("eng", "H₂O and NaOH are compounds."),
        ("hin", "SO₂ और HCl गैसें उत्पन्न होती हैं।"),
    ],
)
def test_valid_scientific_text_preserved(
    language,
    text,
):
    session = make_session(
        text,
        language=language,
    )

    apply_scientific_corrections(session)

    assert session.corrected_answer == text
    assert session.records == []


# Do not guess when evidence is insufficient.

@pytest.mark.parametrize(
    "text",
    [
        "FeCl, સંયોજન.",
        "NH, સંયોજન.",
        "CH, સમૂહ.",
        "1800નું ભ્રમણ.",
        "તેઓ 51 પ્રક્રિયા આપે છે.",
        "ON-H બંધારણ.",
        "ભ-કાર્બન શબ્દનો ઉલ્લેખ.",
        "%-હાઇડ્રોજન શબ્દનો ઉલ્લેખ.",
        "€-(| બંધલંબાઈ છે.",
        "-€11, સમૂહ.",
    ],
)
def test_ambiguous_notation_not_corrected(text):
    session = make_session(text)

    apply_scientific_corrections(session)

    assert session.corrected_answer == text
    assert session.records == []


# Correction audit and source preservation.

def test_scientific_correction_audit():
    session = make_session(
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે."
    )

    apply_scientific_corrections(session)

    assert len(session.records) == 1

    record = session.records[0]

    assert record.field == "answer"
    assert record.original == "SO,"
    assert record.replacement == "SO₂"

    assert record.correction_type == (
        "scientific_notation"
    )

    assert record.method == "rule"
    assert record.reason
    assert record.source_verified is False


def test_multiple_scientific_corrections():
    session = make_session(
        "SO, અને HCI વાયુઓ ઉત્પન્ન થાય છે."
    )

    apply_scientific_corrections(session)

    assert session.corrected_answer == (
        "SO₂ અને HCl વાયુઓ ઉત્પન્ન થાય છે."
    )

    assert len(session.records) == 2

    assert [
        record.sequence
        for record in session.records
    ] == [1, 2]


def test_scientific_question_correction():
    question = (
        "હેલોજન પરમાણુ ૦, / નિર્દેશક છે "
        "— કારણ આપો."
    )

    session = make_session(
        answer="મૂળ સમજૂતી.",
        question=question,
    )

    apply_scientific_corrections(session)

    assert session.corrected_question == (
        "હેલોજન પરમાણુ o, p નિર્દેશક છે "
        "— કારણ આપો."
    )

    assert session.original_question == question
    assert session.corrected_answer == "મૂળ સમજૂતી."
    assert session.records[0].field == "question"


def test_scientific_correction_is_idempotent():
    session = make_session(
        "SO, અને HCI વાયુઓ ઉત્પન્ન થાય છે."
    )

    apply_scientific_corrections(session)

    first_result = session.to_dict()

    apply_scientific_corrections(session)

    assert session.to_dict() == first_result


def test_scientific_correction_preserves_metadata():
    session = make_session(
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે."
    )

    original_excerpt = session.source_excerpt

    apply_scientific_corrections(session)

    assert session.source_filename == "textbook.pdf"
    assert session.source_sha256 == "a" * 64
    assert session.page_number == 22
    assert session.source_excerpt == original_excerpt


def test_scientific_correction_requires_review():
    session = make_session(
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે."
    )

    apply_scientific_corrections(session)

    assert session.source_verified is False
    assert session.review_status == "Pending"

    assert session.validation_status == (
        "Not validated"
    )


def test_repeated_expression_is_not_guessed():
    original = (
        "SO, અને HCl વાયુઓ ઉત્પન્ન થાય છે. "
        "SO, અન્ય સંયોજનનો ઉલ્લેખ છે."
    )

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == original
    assert session.records == []
