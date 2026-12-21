
"""Tests for source-preserving correction application."""

from copy import deepcopy
from dataclasses import replace

import pytest

from eduos_ocr.correction import CorrectionSession
from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)
from eduos_ocr.correction_application import (
    apply_correction_session,
    evaluate_application_eligibility,
    correction_fingerprint,
)


def make_draft(**overrides):
    """Create a representative Gujarati chemistry draft."""

    draft = {
        "draft_id": "DQ-APPLICATION-001",
        "question_language": "guj",
        "question_type": "reason",
        "question": (
            "0-11 બંધની ધ્રુવીયતા ઘટે છે, "
            "જે એસિડ પ્રબળતા ઘટાડે છે — કારણ આપો."
        ),
        "answer": (
            "ઇલેક્ટ્રોન મુક્ત કરનાર સમૂહ "
            "(—CH,, —C,H,) ઓક્સિજન પરમાણુ પર "
            "ઇલેક્ટ્રોન ઘનતા વધારે છે તેથી "
            "0-11 બંધની ધ્રુવીયતા ઘટે છે, "
            "જે એસિડ પ્રબળતા ઘટાડે છે."
        ),
        "source_filename": "chemistry.pdf",
        "source_sha256": "a" * 64,
        "page_number": "63",
        "source_excerpt": "Original source excerpt.",
        "extraction_method": "ocr",
        "rule_id": "reason_generation",
        "flags": "suspected_scientific_notation_corruption",
        "duplicate_of": "",
        "status": "Draft",
        "reuse_status": "Unknown",
        "reviewer_check": "Pending",
        "reviewer_notes": "",
    }

    draft.update(overrides)

    return draft


def make_session(**overrides):
    """Generate real scientific correction proposals."""

    return apply_scientific_corrections(
        CorrectionSession(make_draft(**overrides))
    )


def make_unchanged_session():
    """Create a session without correction proposals."""

    return CorrectionSession(
        make_draft(
            question="પાણીનું રાસાયણિક સૂત્ર જણાવો.",
            answer="પાણીનું રાસાયણિક સૂત્ર H₂O છે.",
        )
    )


# --------------------------------------------------
# 1. Automatic application eligibility
# --------------------------------------------------


def test_supported_session_is_eligible():
    session = make_session()

    result = evaluate_application_eligibility(session)

    assert result["eligible"] is True


def test_eligible_session_has_reason():
    result = evaluate_application_eligibility(
        make_session()
    )

    assert isinstance(result["reason"], str)
    assert result["reason"].strip()


def test_unchanged_session_is_not_eligible():
    result = evaluate_application_eligibility(
        make_unchanged_session()
    )

    assert result["eligible"] is False


@pytest.mark.parametrize("language", ["eng", "hin"])
def test_unsupported_quality_language_is_not_eligible(
    language,
):
    session = CorrectionSession(
        make_draft(
            question_language=language,
            question="Explain 0-11 bond.",
            answer="The 0-11 bond is polar.",
        )
    )

    session.propose(
        field="answer",
        original="0-11",
        replacement="O-H",
        correction_type="scientific_notation",
        method="rule",
        reason="science_guj_oh_bond: Test correction.",
    )

    result = evaluate_application_eligibility(session)

    assert result["eligible"] is False


def test_unsupported_correction_method_is_blocked():
    session = CorrectionSession(make_draft())

    session.propose(
        field="question",
        original="0-11",
        replacement="O-H",
        correction_type="scientific_notation",
        method="unknown_method",
        reason="science_guj_oh_bond: Test correction.",
    )

    result = evaluate_application_eligibility(session)

    assert result["eligible"] is False


def test_unsupported_correction_type_is_blocked():
    session = CorrectionSession(make_draft())

    session.propose(
        field="question",
        original="0-11",
        replacement="O-H",
        correction_type="unknown_type",
        method="rule",
        reason="science_guj_oh_bond: Test correction.",
    )

    result = evaluate_application_eligibility(session)

    assert result["eligible"] is False


def test_unknown_rule_is_blocked():
    session = CorrectionSession(make_draft())

    session.propose(
        field="question",
        original="0-11",
        replacement="O-H",
        correction_type="scientific_notation",
        method="rule",
        reason="unknown_rule: Unsupported correction.",
    )

    result = evaluate_application_eligibility(session)

    assert result["eligible"] is False


def test_eligibility_does_not_modify_session():
    session = make_session()
    before = deepcopy(session.to_dict())

    evaluate_application_eligibility(session)

    assert session.to_dict() == before


# --------------------------------------------------
# 2. Propose mode
# --------------------------------------------------


def test_propose_mode_preserves_question():
    session = make_session()

    row = apply_correction_session(
        session,
        mode="propose",
    )

    assert row["question"] == session.original_question


def test_propose_mode_preserves_answer():
    session = make_session()

    row = apply_correction_session(
        session,
        mode="propose",
    )

    assert row["answer"] == session.original_answer


def test_propose_mode_applies_no_corrections():
    row = apply_correction_session(
        make_session(),
        mode="propose",
    )

    assert row["applied_correction_count"] == 0
    assert row["correction_applied"] is False


def test_propose_mode_preserves_proposal_count():
    session = make_session()

    row = apply_correction_session(
        session,
        mode="propose",
    )

    assert row["correction_count"] == len(session.records)


def test_propose_mode_remains_unverified():
    row = apply_correction_session(
        make_session(),
        mode="propose",
    )

    assert row["source_verified"] is False
    assert row["review_status"] == "Pending"


# --------------------------------------------------
# 3. Apply mode
# --------------------------------------------------


def test_apply_mode_replaces_actual_question():
    session = make_session()

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert row["question"] == session.corrected_question
    assert row["question"] != session.original_question
    assert "O-H" in row["question"]


def test_apply_mode_replaces_actual_answer():
    session = make_session()

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert row["answer"] == session.corrected_answer
    assert row["answer"] != session.original_answer
    assert "O-H" in row["answer"]
    assert "CH₃" in row["answer"]
    assert "C₂H₅" in row["answer"]


def test_apply_mode_preserves_original_question():
    session = make_session()

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert (
        row["original_question"]
        == session.original_question
    )


def test_apply_mode_preserves_original_answer():
    session = make_session()

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert row["original_answer"] == session.original_answer


def test_apply_mode_applies_complete_session():
    session = make_session()

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert len(session.records) == 4
    assert row["correction_count"] == 4
    assert row["applied_correction_count"] == 4
    assert row["correction_applied"] is True


def test_apply_mode_has_applied_status():
    row = apply_correction_session(
        make_session(),
        mode="apply",
    )

    assert row["application_status"] == "Applied"


def test_apply_mode_has_application_reason():
    row = apply_correction_session(
        make_session(),
        mode="apply",
    )

    assert isinstance(row["application_reason"], str)
    assert row["application_reason"].strip()


def test_apply_mode_does_not_verify_source():
    row = apply_correction_session(
        make_session(),
        mode="apply",
    )

    assert row["source_verified"] is False


def test_apply_mode_does_not_approve_review():
    row = apply_correction_session(
        make_session(),
        mode="apply",
    )

    assert row["review_status"] == "Pending"


def test_apply_mode_has_validation_status():
    row = apply_correction_session(
        make_session(),
        mode="apply",
    )

    assert isinstance(row["validation_status"], str)
    assert row["validation_status"].strip()
    assert row["validation_status"] != "Not validated"


def test_apply_mode_does_not_modify_session():
    session = make_session()
    before = deepcopy(session.to_dict())

    apply_correction_session(
        session,
        mode="apply",
    )

    assert session.to_dict() == before


def test_apply_mode_is_deterministic():
    session = make_session()

    first = apply_correction_session(
        session,
        mode="apply",
    )

    second = apply_correction_session(
        session,
        mode="apply",
    )

    assert first == second


# --------------------------------------------------
# 4. Source metadata and original field preservation
# --------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "draft_id",
        "question_language",
        "question_type",
        "source_filename",
        "source_sha256",
        "page_number",
        "source_excerpt",
        "extraction_method",
        "rule_id",
        "duplicate_of",
        "status",
        "reuse_status",
        "reviewer_check",
        "reviewer_notes",
    ],
)
def test_original_metadata_is_preserved(field):
    draft = make_draft()
    session = make_session()

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert row[field] == draft[field]


def test_custom_metadata_is_preserved():
    session = make_session(
        custom_metadata="Preserve this value."
    )

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert (
        row["custom_metadata"]
        == "Preserve this value."
    )


def test_original_input_dictionary_is_unchanged():
    draft = make_draft()
    before = deepcopy(draft)

    session = apply_scientific_corrections(
        CorrectionSession(draft)
    )

    apply_correction_session(
        session,
        mode="apply",
    )

    assert draft == before


# --------------------------------------------------
# 5. Unchanged and blocked sessions
# --------------------------------------------------


def test_unchanged_session_preserves_content():
    session = make_unchanged_session()

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert row["question"] == session.original_question
    assert row["answer"] == session.original_answer


def test_unchanged_session_has_zero_counts():
    row = apply_correction_session(
        make_unchanged_session(),
        mode="apply",
    )

    assert row["correction_count"] == 0
    assert row["applied_correction_count"] == 0
    assert row["correction_applied"] is False


def test_unchanged_session_has_correct_status():
    row = apply_correction_session(
        make_unchanged_session(),
        mode="apply",
    )

    assert row["application_status"] == "Unchanged"


def test_unchanged_session_is_not_source_verified():
    row = apply_correction_session(
        make_unchanged_session(),
        mode="apply",
    )

    assert row["source_verified"] is False


def test_blocked_session_preserves_original_content():
    session = CorrectionSession(make_draft())

    session.propose(
        field="question",
        original="0-11",
        replacement="O-H",
        correction_type="scientific_notation",
        method="unsupported",
        reason="unknown_rule: Unsupported correction.",
    )

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert row["question"] == session.original_question
    assert row["answer"] == session.original_answer
    assert row["correction_applied"] is False
    assert row["applied_correction_count"] == 0
    assert row["application_status"] == "Blocked"


def test_mixed_session_is_never_partially_applied():
    session = make_session()

    session.propose(
        field="answer",
        original="ઓક્સિજન",
        replacement="નાઇટ્રોજન",
        correction_type="terminology",
        method="unsupported",
        reason="unknown_rule: Unsupported correction.",
    )

    row = apply_correction_session(
        session,
        mode="apply",
    )

    assert row["question"] == session.original_question
    assert row["answer"] == session.original_answer
    assert row["applied_correction_count"] == 0
    assert row["application_status"] == "Blocked"


# --------------------------------------------------
# 6. Structural integrity safeguards
# --------------------------------------------------


def test_tampered_corrected_answer_blocks_application():
    session = make_session()

    session._corrected_answer += " Tampered content."

    with pytest.raises(RuntimeError):
        apply_correction_session(
            session,
            mode="apply",
        )


def test_tampered_corrected_question_blocks_application():
    session = make_session()

    session._corrected_question += " Tampered content."

    with pytest.raises(RuntimeError):
        apply_correction_session(
            session,
            mode="apply",
        )


def test_missing_audit_record_blocks_application():
    session = make_session()

    session._records.pop()

    with pytest.raises(RuntimeError):
        apply_correction_session(
            session,
            mode="apply",
        )


def test_reordered_audit_records_block_application():
    session = make_session()

    session._records.reverse()

    with pytest.raises(RuntimeError):
        apply_correction_session(
            session,
            mode="apply",
        )


def test_invalid_audit_offset_blocks_application():
    session = make_session()

    session._records[0] = replace(
        session._records[0],
        start_offset=-1,
    )

    with pytest.raises(RuntimeError):
        apply_correction_session(
            session,
            mode="apply",
        )


def test_invalid_audit_sequence_blocks_application():
    session = make_session()

    session._records[0] = replace(
        session._records[0],
        sequence=99,
    )

    with pytest.raises(RuntimeError):
        apply_correction_session(
            session,
            mode="apply",
        )


def test_invalid_audit_original_blocks_application():
    session = make_session()

    session._records[0] = replace(
        session._records[0],
        original="INVALID",
    )

    with pytest.raises(RuntimeError):
        apply_correction_session(
            session,
            mode="apply",
        )


def test_invalid_audit_replacement_blocks_application():
    session = make_session()

    session._records[0] = replace(
        session._records[0],
        replacement="INVALID",
    )

    with pytest.raises(RuntimeError):
        apply_correction_session(
            session,
            mode="apply",
        )


def test_propose_mode_also_checks_integrity():
    session = make_session()

    session._corrected_answer = "Tampered answer."

    with pytest.raises(RuntimeError):
        apply_correction_session(
            session,
            mode="propose",
        )


# --------------------------------------------------
# 7. Approval fingerprint safeguards
# --------------------------------------------------


def test_fingerprint_is_valid_sha256():
    fingerprint = correction_fingerprint(
        make_session()
    )

    assert isinstance(fingerprint, str)
    assert len(fingerprint) == 64
    assert all(
        character in "0123456789abcdef"
        for character in fingerprint
    )


def test_fingerprint_is_deterministic():
    assert (
        correction_fingerprint(make_session())
        == correction_fingerprint(make_session())
    )


def test_fingerprint_changes_with_draft_id():
    assert (
        correction_fingerprint(make_session())
        != correction_fingerprint(
            make_session(draft_id="DQ-DIFFERENT")
        )
    )


def test_fingerprint_changes_with_source_filename():
    assert (
        correction_fingerprint(make_session())
        != correction_fingerprint(
            make_session(source_filename="different.pdf")
        )
    )


def test_fingerprint_changes_with_source_hash():
    assert (
        correction_fingerprint(make_session())
        != correction_fingerprint(
            make_session(source_sha256="b" * 64)
        )
    )


def test_fingerprint_changes_with_page_number():
    assert (
        correction_fingerprint(make_session())
        != correction_fingerprint(
            make_session(page_number="64")
        )
    )


def test_fingerprint_changes_with_source_excerpt():
    assert (
        correction_fingerprint(make_session())
        != correction_fingerprint(
            make_session(source_excerpt="Different excerpt.")
        )
    )


def test_fingerprint_changes_with_original_question():
    first = make_session()

    second = make_session(
        question=(
            "0-11 બંધની ધ્રુવીયતા ઘટે છે — કારણ આપો."
        )
    )

    assert (
        correction_fingerprint(first)
        != correction_fingerprint(second)
    )


def test_fingerprint_changes_with_original_answer():
    first = make_session()

    second = make_session(
        answer=(
            make_draft()["answer"]
            + " આ એક વધારાનું વાક્ય છે."
        )
    )

    assert (
        correction_fingerprint(first)
        != correction_fingerprint(second)
    )


def test_fingerprint_changes_with_correction_history():
    first = make_session()

    second = make_session()

    second._records[0] = replace(
        second._records[0],
        reason="Changed correction explanation.",
    )

    assert (
        correction_fingerprint(first)
        != correction_fingerprint(second)
    )


def test_fingerprint_does_not_modify_session():
    session = make_session()
    before = deepcopy(session.to_dict())

    correction_fingerprint(session)

    assert session.to_dict() == before


# --------------------------------------------------
# 8. Mode validation
# --------------------------------------------------


@pytest.mark.parametrize(
    "mode",
    [
        "",
        "unknown",
        "automatic",
        "APPLY",
        None,
        123,
    ],
)
def test_invalid_application_mode_is_rejected(mode):
    with pytest.raises(ValueError):
        apply_correction_session(
            make_session(),
            mode=mode,
        )


def test_verified_mode_without_approval_never_applies():
    session = make_session()

    row = apply_correction_session(
        session,
        mode="verified",
    )

    assert row["question"] == session.original_question
    assert row["answer"] == session.original_answer
    assert row["applied_correction_count"] == 0
    assert row["correction_applied"] is False
    assert row["source_verified"] is False
    assert row["application_status"] == "Blocked"
