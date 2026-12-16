
"""Regression tests for occurrence-specific corrections."""

import pytest

from eduos_ocr.correction import CorrectionSession


def make_session(
    answer="CH, and CH, are mentioned.",
    question="Explain the expression.",
    language="eng",
):
    return CorrectionSession({
        "draft_id": "DQ-OCCURRENCE-001",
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


def propose_at(
    session,
    start,
    end,
    original="CH,",
    replacement="CH₃",
    field="answer",
):
    return session.propose_at(
        field=field,
        start_offset=start,
        end_offset=end,
        original=original,
        replacement=replacement,
        correction_type="scientific_notation",
        method="rule",
        reason="Context-specific scientific correction proposal.",
    )


# Exact occurrence targeting.


def test_first_occurrence_corrected():

    session = make_session()

    propose_at(session, 0, 3)

    assert session.corrected_answer == (
        "CH₃ and CH, are mentioned."
    )


def test_second_occurrence_corrected():

    session = make_session()

    propose_at(session, 8, 11)

    assert session.corrected_answer == (
        "CH, and CH₃ are mentioned."
    )


def test_both_occurrences_corrected_individually():

    session = make_session()

    propose_at(session, 0, 3)
    propose_at(session, 8, 11)

    assert session.corrected_answer == (
        "CH₃ and CH₃ are mentioned."
    )

    assert len(session.records) == 2


def test_length_changing_replacement():

    session = make_session("X and X")

    propose_at(
        session,
        0,
        1,
        original="X",
        replacement="XYZ",
    )

    assert session.corrected_answer == "XYZ and X"

    propose_at(
        session,
        8,
        9,
        original="X",
        replacement="ABC",
    )

    assert session.corrected_answer == "XYZ and ABC"


def test_question_occurrence_corrected():

    session = make_session(
        question="CH, and CH, are compared."
    )

    propose_at(
        session,
        8,
        11,
        field="question",
    )

    assert session.corrected_question == (
        "CH, and CH₃ are compared."
    )

    assert session.corrected_answer == (
        session.original_answer
    )


# Source preservation and audit history.


def test_original_content_preserved():

    session = make_session()

    original = session.original_answer

    propose_at(session, 0, 3)

    assert session.original_answer == original
    assert session.source_excerpt == original


def test_source_metadata_preserved():

    session = make_session()

    propose_at(session, 0, 3)

    assert session.draft_id == "DQ-OCCURRENCE-001"
    assert session.source_filename == "chemistry.pdf"
    assert session.source_sha256 == "a" * 64
    assert session.page_number == 1


def test_occurrence_audit_record():

    session = make_session()

    record = propose_at(session, 8, 11)

    assert record.original == "CH,"
    assert record.replacement == "CH₃"
    assert record.field == "answer"
    assert record.start_offset == 8
    assert record.end_offset == 11
    assert record.sequence == 1
    assert record.method == "rule"
    assert record.correction_type == "scientific_notation"
    assert record.reason
    assert record.source_verified is False


def test_multiple_records_preserve_sequence():

    session = make_session()

    propose_at(session, 8, 11)
    propose_at(session, 0, 3)

    assert len(session.records) == 2

    assert session.records[0].sequence == 1
    assert session.records[1].sequence == 2

    assert session.records[0].start_offset == 8
    assert session.records[1].start_offset == 0


def test_review_status_preserved():

    session = make_session()

    propose_at(session, 0, 3)

    assert session.has_corrections
    assert session.source_verified is False
    assert session.validation_status == "Not validated"
    assert session.review_status == "Pending"


def test_export_preserves_original_and_corrected():

    session = make_session()

    propose_at(session, 8, 11)

    exported = session.to_dict()

    assert exported["answer"] == (
        session.original_answer
    )

    assert exported["original_answer"] == (
        session.original_answer
    )

    assert exported["corrected_answer"] == (
        session.corrected_answer
    )

    assert exported["correction_count"] == 1
    assert exported["corrections"][0]["start_offset"] == 8
    assert exported["source_verified"] is False

    assert exported["flags"] == (
        "suspected_scientific_notation_corruption"
    )


# Invalid offset protection.


@pytest.mark.parametrize(
    "start,end",
    [
        (-1, 2),
        (0, -1),
        (3, 0),
        (0, 0),
        (0, 100),
        (100, 103),
        (0, 2),
        (0, 4),
    ],
)
def test_invalid_offsets_rejected(start, end):

    session = make_session()

    with pytest.raises(ValueError):
        propose_at(session, start, end)

    assert not session.has_corrections
    assert session.corrected_answer == (
        session.original_answer
    )


@pytest.mark.parametrize(
    "start,end",
    [
        ("0", 3),
        (0, "3"),
        (0.0, 3),
        (0, 3.0),
        (None, 3),
        (0, None),
        (False, 3),
        (0, True),
    ],
)
def test_invalid_offset_types_rejected(start, end):

    session = make_session()

    with pytest.raises(ValueError):
        propose_at(session, start, end)

    assert not session.has_corrections


def test_wrong_expression_at_offset_rejected():

    session = make_session()

    with pytest.raises(ValueError):
        propose_at(session, 4, 7)

    assert not session.has_corrections


def test_stale_offsets_rejected():

    session = make_session("X and X")

    propose_at(
        session,
        0,
        1,
        original="X",
        replacement="ABC",
    )

    with pytest.raises(ValueError):
        propose_at(
            session,
            6,
            7,
            original="X",
            replacement="Y",
        )

    assert session.corrected_answer == "ABC and X"
    assert len(session.records) == 1


def test_same_occurrence_not_corrected_twice():

    session = make_session()

    propose_at(session, 0, 3)

    with pytest.raises(ValueError):
        propose_at(session, 0, 3)

    assert len(session.records) == 1


# Existing correction requirements remain enforced.


def test_invalid_field_rejected():

    session = make_session()

    with pytest.raises(ValueError):
        propose_at(
            session,
            0,
            3,
            field="source_excerpt",
        )

    assert not session.has_corrections


def test_no_op_replacement_rejected():

    session = make_session()

    with pytest.raises(ValueError):
        propose_at(
            session,
            0,
            3,
            replacement="CH,",
        )

    assert not session.has_corrections


def test_empty_replacement_rejected():

    session = make_session()

    with pytest.raises(ValueError):
        propose_at(
            session,
            0,
            3,
            replacement="",
        )

    assert not session.has_corrections


def test_empty_original_rejected():

    session = make_session()

    with pytest.raises(ValueError):
        propose_at(
            session,
            0,
            3,
            original="",
        )

    assert not session.has_corrections


def test_missing_reason_rejected():

    session = make_session()

    with pytest.raises(ValueError):
        session.propose_at(
            field="answer",
            start_offset=0,
            end_offset=3,
            original="CH,",
            replacement="CH₃",
            correction_type="scientific_notation",
            method="rule",
            reason="",
        )

    assert not session.has_corrections


# Backward compatibility.


def test_legacy_propose_still_rejects_repeated_text():

    session = make_session()

    with pytest.raises(ValueError):
        session.propose(
            field="answer",
            original="CH,",
            replacement="CH₃",
            correction_type="scientific_notation",
            method="rule",
            reason="Ambiguous repeated expression.",
        )

    assert not session.has_corrections


def test_legacy_propose_still_corrects_unique_text():

    session = make_session("CH, group")

    session.propose(
        field="answer",
        original="CH,",
        replacement="CH₃",
        correction_type="scientific_notation",
        method="rule",
        reason="Unique contextual expression.",
    )

    assert session.corrected_answer == "CH₃ group"


def test_legacy_and_occurrence_methods_coexist():

    session = make_session("CH, and CH, with HCI")

    session.propose(
        field="answer",
        original="HCI",
        replacement="HCl",
        correction_type="scientific_notation",
        method="rule",
        reason="Unique hydrogen chloride expression.",
    )

    propose_at(session, 8, 11)

    assert session.corrected_answer == (
        "CH, and CH₃ with HCl"
    )

    assert len(session.records) == 2


# Multilingual Unicode offset support.


@pytest.mark.parametrize(
    "language,text,original,replacement",
    [
        (
            "guj",
            "અહીં %-હાઇડ્રોજન અને %-હાઇડ્રોજન છે.",
            "%-હાઇડ્રોજન",
            "α-હાઇડ્રોજન",
        ),
        (
            "hin",
            "यहाँ H20 और H20 हैं।",
            "H20",
            "H₂O",
        ),
        (
            "eng",
            "Here H20 and H20 are mentioned.",
            "H20",
            "H₂O",
        ),
    ],
)
def test_multilingual_occurrence_offsets(
    language,
    text,
    original,
    replacement,
):

    session = make_session(
        answer=text,
        language=language,
    )

    start = text.rfind(original)
    end = start + len(original)

    propose_at(
        session,
        start,
        end,
        original=original,
        replacement=replacement,
    )

    expected = (
        text[:start]
        + replacement
        + text[end:]
    )

    assert session.corrected_answer == expected
    assert session.original_answer == text
    assert session.records[0].start_offset == start
    assert session.records[0].end_offset == end
    assert session.source_verified is False
