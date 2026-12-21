"""Tests for independent correction approval."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from eduos_ocr.correction import CorrectionSession
from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)
from eduos_ocr import correction_application as application


# --------------------------------------------------
# 1. Test helpers
# --------------------------------------------------


def make_draft(**overrides):
    draft = {
        "draft_id": "DQ-APPROVAL-001",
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
        "flags": (
            "suspected_scientific_notation_corruption"
        ),
        "duplicate_of": "",
        "status": "Draft",
        "reuse_status": "Unknown",
        "reviewer_check": "Pending",
        "reviewer_notes": "Original draft notes.",
    }

    draft.update(overrides)

    return draft


def make_session(**overrides):
    return apply_scientific_corrections(
        CorrectionSession(make_draft(**overrides))
    )


def make_approval(session, **overrides):
    approval = {
        "draft_id": session.draft_id,
        "correction_fingerprint": (
            application.correction_fingerprint(session)
        ),
        "reviewer_id": "REVIEWER-001",
        "source_verified": True,
        "review_status": "Approved",
        "reviewer_notes": "Compared with original PDF.",
    }

    approval.update(overrides)

    return approval


def assert_blocked(result, session):
    assert result["application_status"] == "Blocked"
    assert result["question"] == session.original_question
    assert result["answer"] == session.original_answer
    assert result["correction_applied"] is False
    assert result["applied_correction_count"] == 0
    assert result["source_verified"] is False
    assert result["review_status"] == "Pending"
    assert result["application_reason"]
    assert result["approval"] is None


# --------------------------------------------------
# 2. Successful independent approval
# --------------------------------------------------


def test_valid_approval_applies_entire_session():
    session = make_session()
    approval = make_approval(session)

    assert session.has_corrections

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert result["question"] == session.corrected_question
    assert result["answer"] == session.corrected_answer
    assert result["correction_applied"] is True

    assert result["applied_correction_count"] == len(
        session.records
    )


def test_valid_approval_sets_verified_status():
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    assert result["application_status"] == "Applied"
    assert result["application_mode"] == "verified"
    assert result["source_verified"] is True
    assert result["review_status"] == "Approved"
    assert result["application_reason"]


def test_valid_approval_preserves_original_content():
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    assert result["original_question"] == (
        session.original_question
    )

    assert result["original_answer"] == (
        session.original_answer
    )


def test_valid_approval_preserves_source_metadata():
    session = make_session()
    original = session.original_draft

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    fields = (
        "draft_id",
        "question_language",
        "question_type",
        "source_filename",
        "source_sha256",
        "page_number",
        "source_excerpt",
        "extraction_method",
        "rule_id",
        "flags",
        "duplicate_of",
        "status",
        "reuse_status",
        "reviewer_check",
        "reviewer_notes",
    )

    for field in fields:
        assert result[field] == original[field]


def test_valid_approval_preserves_audit_history():
    session = make_session()
    original = session.to_dict()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    assert result["corrections"] == original["corrections"]

    assert result["correction_count"] == len(
        session.records
    )


def test_approval_is_recorded_separately():
    session = make_session()
    approval = make_approval(session)

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert result["approval"] == approval

    assert result["reviewer_notes"] == (
        "Original draft notes."
    )

    assert result["approval"]["reviewer_notes"] == (
        "Compared with original PDF."
    )


def test_reviewer_notes_are_optional():
    session = make_session()
    approval = make_approval(session)

    del approval["reviewer_notes"]

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert result["source_verified"] is True
    assert result["review_status"] == "Approved"

    assert result["approval"].get(
        "reviewer_notes", ""
    ) == ""


def test_approved_export_preserves_fingerprint():
    session = make_session()
    approval = make_approval(session)

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert result["correction_fingerprint"] == (
        approval["correction_fingerprint"]
    )


# --------------------------------------------------
# 3. Missing and malformed approvals
# --------------------------------------------------


def test_missing_approval_blocks_verified_mode():
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
    )

    assert_blocked(result, session)


@pytest.mark.parametrize(
    "approval",
    [
        None,
        {},
        [],
        (),
        "",
        "Approved",
        True,
        False,
        123,
    ],
)
def test_malformed_approval_is_blocked(approval):
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert_blocked(result, session)


@pytest.mark.parametrize(
    "field",
    [
        "draft_id",
        "correction_fingerprint",
        "reviewer_id",
        "source_verified",
        "review_status",
    ],
)
def test_missing_required_approval_field(field):
    session = make_session()
    approval = make_approval(session)

    del approval[field]

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert_blocked(result, session)


@pytest.mark.parametrize(
    "field,value",
    [
        ("approved", True),
        ("partial_approval", True),
        ("unexpected_field", "unexpected"),
        ("correction_count", 1),
    ],
)
def test_unexpected_approval_fields_are_blocked(
    field,
    value,
):
    session = make_session()
    approval = make_approval(session)

    approval[field] = value

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert_blocked(result, session)


# --------------------------------------------------
# 4. Draft identity and fingerprint protection
# --------------------------------------------------


@pytest.mark.parametrize(
    "draft_id",
    [
        "",
        "DQ-DIFFERENT",
        "DQ-APPROVAL-001 ",
        None,
        123,
        True,
    ],
)
def test_invalid_approval_draft_id(draft_id):
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(
            session,
            draft_id=draft_id,
        ),
    )

    assert_blocked(result, session)


@pytest.mark.parametrize(
    "fingerprint",
    [
        "",
        "0" * 64,
        "g" * 64,
        "a" * 63,
        "a" * 65,
        None,
        123,
        True,
    ],
)
def test_invalid_approval_fingerprint(fingerprint):
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(
            session,
            correction_fingerprint=fingerprint,
        ),
    )

    assert_blocked(result, session)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_filename", "different.pdf"),
        ("source_sha256", "b" * 64),
        ("page_number", "64"),
        ("source_excerpt", "Different excerpt."),
        ("reviewer_notes", "Changed original notes."),
    ],
)
def test_stale_approval_after_metadata_change(
    field,
    value,
):
    original = make_session()
    approval = make_approval(original)

    changed = make_session(**{field: value})

    assert application.correction_fingerprint(
        original
    ) != application.correction_fingerprint(changed)

    result = application.apply_correction_session(
        changed,
        mode="verified",
        approval=approval,
    )

    assert_blocked(result, changed)


def test_stale_approval_after_content_change():
    original = make_session()
    approval = make_approval(original)

    changed = make_session(
        question=original.original_question + " "
    )

    result = application.apply_correction_session(
        changed,
        mode="verified",
        approval=approval,
    )

    assert_blocked(result, changed)


def test_uppercase_fingerprint_is_not_exact_match():
    session = make_session()
    approval = make_approval(session)

    approval["correction_fingerprint"] = (
        approval["correction_fingerprint"].upper()
    )

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert_blocked(result, session)


# --------------------------------------------------
# 5. Reviewer identity and explicit verification
# --------------------------------------------------


@pytest.mark.parametrize(
    "reviewer_id",
    [
        "",
        " ",
        "\t",
        "\n",
        None,
        123,
        True,
        [],
        {},
    ],
)
def test_invalid_reviewer_identity(reviewer_id):
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(
            session,
            reviewer_id=reviewer_id,
        ),
    )

    assert_blocked(result, session)


@pytest.mark.parametrize(
    "source_verified",
    [
        False,
        None,
        0,
        1,
        "True",
        "true",
        "Yes",
        [],
        {},
    ],
)
def test_source_verification_requires_boolean_true(
    source_verified,
):
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(
            session,
            source_verified=source_verified,
        ),
    )

    assert_blocked(result, session)


@pytest.mark.parametrize(
    "review_status",
    [
        "Pending",
        "Rejected",
        "approved",
        "APPROVED",
        "Approved ",
        "",
        None,
        True,
        1,
    ],
)
def test_review_status_requires_explicit_approval(
    review_status,
):
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(
            session,
            review_status=review_status,
        ),
    )

    assert_blocked(result, session)


@pytest.mark.parametrize(
    "reviewer_notes",
    [
        None,
        True,
        123,
        [],
        {},
    ],
)
def test_invalid_reviewer_notes(reviewer_notes):
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(
            session,
            reviewer_notes=reviewer_notes,
        ),
    )

    assert_blocked(result, session)


# --------------------------------------------------
# 6. Operating mode isolation
# --------------------------------------------------


@pytest.mark.parametrize(
    "mode",
    ["propose", "apply"],
)
def test_other_modes_do_not_establish_approval(mode):
    session = make_session()

    result = application.apply_correction_session(
        session,
        mode=mode,
        approval=make_approval(session),
    )

    assert result["source_verified"] is False
    assert result["review_status"] == "Pending"
    assert result["approval"] is None

    if mode == "propose":
        assert result["correction_applied"] is False
        assert result["question"] == (
            session.original_question
        )
        assert result["answer"] == (
            session.original_answer
        )
    else:
        assert result["correction_applied"] is True


@pytest.mark.parametrize(
    "mode",
    ["propose", "apply", "verified"],
)
def test_unchanged_session_is_not_marked_verified(mode):
    session = CorrectionSession(
        make_draft(
            question="પાણીનું રાસાયણિક સૂત્ર જણાવો.",
            answer="પાણીનું રાસાયણિક સૂત્ર H₂O છે.",
        )
    )

    result = application.apply_correction_session(
        session,
        mode=mode,
        approval=make_approval(session),
    )

    assert result["application_status"] == "Unchanged"
    assert result["correction_applied"] is False
    assert result["applied_correction_count"] == 0
    assert result["source_verified"] is False
    assert result["review_status"] == "Pending"
    assert result["approval"] is None

    assert result["question"] == session.original_question
    assert result["answer"] == session.original_answer


# --------------------------------------------------
# 7. Approval cannot bypass existing safeguards
# --------------------------------------------------


def test_approval_cannot_bypass_unsupported_language():
    session = CorrectionSession(
        make_draft(
            question_language="eng",
            question="What is H20?",
            answer="H20 is water.",
        )
    )

    session.propose(
        field="question",
        original="H20",
        replacement="H₂O",
        correction_type="scientific_notation",
        method="rule",
        reason="science_guj_so2: Test proposal.",
    )

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    assert_blocked(result, session)


def test_approval_cannot_bypass_rule_regeneration():
    genuine = make_session()

    session = CorrectionSession(make_draft())

    session.propose(
        field="question",
        original="0-11",
        replacement="NaCl",
        correction_type="scientific_notation",
        method="rule",
        reason=genuine.records[0].reason,
    )

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    assert_blocked(result, session)


def test_approval_cannot_bypass_quality_deterioration(
    monkeypatch,
):
    session = make_session()

    evaluations = iter([
        SimpleNamespace(
            decision="accept",
            flags=[],
            reasons=[],
        ),
        SimpleNamespace(
            decision="reject",
            flags=[],
            reasons=[],
        ),
    ])

    monkeypatch.setattr(
        application,
        "assess_gujarati_candidate",
        lambda *args: next(evaluations),
    )

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    assert_blocked(result, session)


def test_approval_cannot_bypass_new_quality_flags(
    monkeypatch,
):
    session = make_session()

    evaluations = iter([
        SimpleNamespace(
            decision="review",
            flags=["existing_flag"],
            reasons=[],
        ),
        SimpleNamespace(
            decision="review",
            flags=["new_flag"],
            reasons=[],
        ),
    ])

    monkeypatch.setattr(
        application,
        "assess_gujarati_candidate",
        lambda *args: next(evaluations),
    )

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    assert_blocked(result, session)


def test_approval_cannot_bypass_failed_audit_replay(
    monkeypatch,
):
    session = make_session()
    approval = make_approval(session)

    monkeypatch.setattr(
        application,
        "replay_correction_history",
        lambda *args: False,
    )

    with pytest.raises(RuntimeError, match="replay"):
        application.apply_correction_session(
            session,
            mode="verified",
            approval=approval,
        )


def test_approval_cannot_bypass_failed_idempotence(
    monkeypatch,
):
    session = make_session()
    approval = make_approval(session)

    monkeypatch.setattr(
        application,
        "check_correction_idempotence",
        lambda *args: False,
    )

    with pytest.raises(RuntimeError, match="idempotence"):
        application.apply_correction_session(
            session,
            mode="verified",
            approval=approval,
        )


# --------------------------------------------------
# 8. Immutability and deterministic exports
# --------------------------------------------------


def test_approved_application_does_not_modify_session():
    session = make_session()
    before = deepcopy(session.to_dict())

    application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    assert session.to_dict() == before
    assert session.source_verified is False
    assert session.review_status == "Pending"

    assert all(
        record.source_verified is False
        for record in session.records
    )


def test_blocked_application_does_not_modify_session():
    session = make_session()
    before = deepcopy(session.to_dict())

    application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(
            session,
            source_verified=False,
        ),
    )

    assert session.to_dict() == before


def test_application_does_not_modify_approval_input():
    session = make_session()
    approval = make_approval(session)
    before = deepcopy(approval)

    application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert approval == before


def test_exported_approval_is_an_independent_copy():
    session = make_session()
    approval = make_approval(session)
    before = deepcopy(approval)

    result = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    result["approval"]["reviewer_id"] = "CHANGED"

    assert approval == before


def test_verified_application_is_deterministic():
    session = make_session()
    approval = make_approval(session)

    first = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    second = application.apply_correction_session(
        session,
        mode="verified",
        approval=approval,
    )

    assert first == second


def test_approval_does_not_change_session_fingerprint():
    session = make_session()
    before = application.correction_fingerprint(session)

    application.apply_correction_session(
        session,
        mode="verified",
        approval=make_approval(session),
    )

    assert application.correction_fingerprint(
        session
    ) == before


# --------------------------------------------------
# 9. Approval metadata collision protection
# --------------------------------------------------


@pytest.mark.parametrize(
    "mode",
    ["propose", "apply", "verified"],
)
def test_reserved_approval_metadata_collision(mode):
    session = make_session(
        approval={"source_verified": True}
    )

    with pytest.raises(
        (ValueError, RuntimeError),
        match="(?i)reserved|collision|conflict",
    ):
        application.apply_correction_session(
            session,
            mode=mode,
        )


def test_fingerprint_rejects_approval_metadata_collision():
    session = make_session(
        approval={"source_verified": True}
    )

    with pytest.raises(
        (ValueError, RuntimeError),
        match="(?i)reserved|collision|conflict",
    ):
        application.correction_fingerprint(session)


def test_eligibility_rejects_approval_metadata_collision():
    session = make_session(
        approval={"source_verified": True}
    )

    with pytest.raises(
        (ValueError, RuntimeError),
        match="(?i)reserved|collision|conflict",
    ):
        application.evaluate_application_eligibility(
            session
        )