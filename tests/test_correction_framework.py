
import pytest

from eduos_ocr.correction import (
    CorrectionRecord,
    CorrectionSession,
)


def make_draft(language="guj"):
    return {
        "draft_id": "DQ-TEST-001",
        "question_language": language,
        "question_type": "reason",
        "question": "Original question",
        "answer": "Original answer",
        "source_filename": "textbook.pdf",
        "source_sha256": "a" * 64,
        "page_number": 42,
        "source_excerpt": "Original source text",
        "flags": "suspected_ocr_corruption",
        "status": "Draft",
    }


def make_session():
    return CorrectionSession(make_draft())


# Original content preservation.

def test_original_question_preserved():
    session = make_session()

    assert session.original_question == (
        "Original question"
    )


def test_original_answer_preserved():
    session = make_session()

    assert session.original_answer == (
        "Original answer"
    )


def test_initial_corrected_content_matches_original():
    session = make_session()

    assert session.corrected_question == (
        session.original_question
    )

    assert session.corrected_answer == (
        session.original_answer
    )


def test_input_draft_is_not_modified():
    draft = make_draft()
    original = draft.copy()

    session = CorrectionSession(draft)

    session.propose(
        field="question",
        original="Original question",
        replacement="Improved question",
        correction_type="grammar",
        method="rule",
        reason="Question grammar improvement",
    )

    assert draft == original


# Source traceability.

def test_source_metadata_preserved():
    session = make_session()

    assert session.draft_id == "DQ-TEST-001"
    assert session.source_filename == "textbook.pdf"
    assert session.source_sha256 == "a" * 64
    assert session.page_number == 42

    assert session.source_excerpt == (
        "Original source text"
    )


# Multilingual support.

@pytest.mark.parametrize(
    "language",
    ["guj", "hin", "eng"],
)
def test_supported_languages(language):
    session = CorrectionSession(
        make_draft(language)
    )

    assert session.language == language


@pytest.mark.parametrize(
    "language,original,replacement",
    [
        ("guj", "SO,", "SO₂"),
        ("hin", "हाइड्रोजन", "हाइड्रोजन गैस"),
        ("eng", "H20", "H₂O"),
    ],
)
def test_multilingual_correction(
    language,
    original,
    replacement,
):
    draft = make_draft(language)
    draft["answer"] = original

    session = CorrectionSession(draft)

    session.propose(
        field="answer",
        original=original,
        replacement=replacement,
        correction_type="notation",
        method="rule",
        reason="Possible OCR correction",
    )

    assert session.corrected_answer == replacement
    assert session.original_answer == original


# Individual correction records.

def test_correction_creates_audit_record():
    session = make_session()

    session.propose(
        field="question",
        original="Original question",
        replacement="Improved question",
        correction_type="grammar",
        method="rule",
        reason="Grammar improvement",
    )

    assert len(session.records) == 1

    record = session.records[0]

    assert isinstance(record, CorrectionRecord)
    assert record.field == "question"
    assert record.original == "Original question"
    assert record.replacement == "Improved question"
    assert record.correction_type == "grammar"
    assert record.method == "rule"
    assert record.reason == "Grammar improvement"


def test_question_and_answer_corrected_separately():
    session = make_session()

    session.propose(
        field="question",
        original="Original question",
        replacement="Improved question",
        correction_type="grammar",
        method="rule",
        reason="Question correction",
    )

    assert session.corrected_question == (
        "Improved question"
    )

    assert session.corrected_answer == (
        "Original answer"
    )


def test_multiple_corrections_preserve_history():
    session = make_session()

    session.propose(
        field="answer",
        original="Original",
        replacement="Updated",
        correction_type="grammar",
        method="rule",
        reason="First correction",
    )

    session.propose(
        field="answer",
        original="Updated",
        replacement="Improved",
        correction_type="grammar",
        method="rule",
        reason="Second correction",
    )

    assert session.corrected_answer == (
        "Improved answer"
    )

    assert session.original_answer == (
        "Original answer"
    )

    assert len(session.records) == 2


# Invalid corrections must be blocked.

def test_invalid_field_rejected():
    session = make_session()

    with pytest.raises(ValueError):
        session.propose(
            field="source_filename",
            original="textbook.pdf",
            replacement="different.pdf",
            correction_type="metadata",
            method="rule",
            reason="Invalid modification",
        )


def test_missing_original_expression_rejected():
    session = make_session()

    with pytest.raises(ValueError):
        session.propose(
            field="answer",
            original="Nonexistent expression",
            replacement="Replacement",
            correction_type="grammar",
            method="rule",
            reason="Invalid replacement",
        )

    assert session.records == []


def test_empty_original_expression_rejected():
    session = make_session()

    with pytest.raises(ValueError):
        session.propose(
            field="answer",
            original="",
            replacement="Invented content",
            correction_type="grammar",
            method="rule",
            reason="Invalid insertion",
        )


def test_empty_replacement_rejected():
    session = make_session()

    with pytest.raises(ValueError):
        session.propose(
            field="answer",
            original="Original answer",
            replacement="",
            correction_type="grammar",
            method="rule",
            reason="Invalid deletion",
        )


def test_ambiguous_replacement_rejected():
    draft = make_draft()
    draft["answer"] = "SO, and SO,"

    session = CorrectionSession(draft)

    with pytest.raises(ValueError):
        session.propose(
            field="answer",
            original="SO,",
            replacement="SO₂",
            correction_type="scientific",
            method="rule",
            reason="Ambiguous occurrence",
        )

    assert session.corrected_answer == "SO, and SO,"
    assert session.records == []


def test_no_op_correction_rejected():
    session = make_session()

    with pytest.raises(ValueError):
        session.propose(
            field="answer",
            original="Original answer",
            replacement="Original answer",
            correction_type="grammar",
            method="rule",
            reason="Unchanged content",
        )


def test_missing_correction_reason_rejected():
    session = make_session()

    with pytest.raises(ValueError):
        session.propose(
            field="answer",
            original="Original",
            replacement="Updated",
            correction_type="grammar",
            method="rule",
            reason="",
        )


# Verification and approval safeguards.

def test_correction_is_unverified_by_default():
    session = make_session()

    session.propose(
        field="answer",
        original="Original",
        replacement="Corrected",
        correction_type="scientific",
        method="rule",
        reason="Possible correction",
    )

    assert session.source_verified is False

    assert session.records[0].source_verified is False


def test_correction_requires_review():
    session = make_session()

    session.propose(
        field="answer",
        original="Original",
        replacement="Corrected",
        correction_type="scientific",
        method="rule",
        reason="Possible correction",
    )

    assert session.review_status == "Pending"
    assert session.validation_status == "Not validated"


def test_initial_session_has_no_corrections():
    session = make_session()

    assert session.records == []
    assert session.has_corrections is False


def test_session_detects_corrections():
    session = make_session()

    session.propose(
        field="answer",
        original="Original",
        replacement="Corrected",
        correction_type="grammar",
        method="rule",
        reason="Possible correction",
    )

    assert session.has_corrections is True


# Correction report export.

def test_export_preserves_original_and_corrected_text():
    session = make_session()

    session.propose(
        field="answer",
        original="Original",
        replacement="Corrected",
        correction_type="grammar",
        method="rule",
        reason="Possible improvement",
    )

    result = session.to_dict()

    assert result["original_answer"] == (
        "Original answer"
    )

    assert result["corrected_answer"] == (
        "Corrected answer"
    )

    assert result["draft_id"] == "DQ-TEST-001"
    assert result["correction_count"] == 1
    assert result["source_verified"] is False

    assert result["review_status"] == "Pending"


def test_export_contains_correction_history():
    session = make_session()

    session.propose(
        field="answer",
        original="Original",
        replacement="Corrected",
        correction_type="grammar",
        method="rule",
        reason="Possible improvement",
    )

    result = session.to_dict()

    assert len(result["corrections"]) == 1

    record = result["corrections"][0]

    assert record["original"] == "Original"
    assert record["replacement"] == "Corrected"
    assert record["field"] == "answer"
    assert record["source_verified"] is False
