
"""Defensive tests for correction application safeguards."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

import eduos_ocr.correction_application as application

from eduos_ocr.correction import CorrectionSession

from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)


# --------------------------------------------------
# 1. Test fixtures and helpers
# --------------------------------------------------


def make_draft(**overrides):

    draft = {
        "draft_id": "DQ-SAFEGUARD-001",
        "question_language": "guj",
        "question_type": "reason",
        "question": (
            "0-11 બંધની ધ્રુવીયતા ઘટે છે, જે "
            "એસિડ પ્રબળતા ઘટાડે છે — કારણ આપો."
        ),
        "answer": (
            "ઇલેક્ટ્રોન મુક્ત કરનાર સમૂહ "
            "(—CH,, —C,H,) ઓક્સિજન પરમાણુ પર "
            "ઇલેક્ટ્રોન ઘનતા વધારે છે તેથી "
            "0-11 બંધની ધ્રુવીયતા ઘટે છે, જે "
            "એસિડ પ્રબળતા ઘટાડે છે."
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
        "reviewer_notes": "",
    }

    draft.update(overrides)

    return draft


def make_session():

    return apply_scientific_corrections(
        CorrectionSession(make_draft())
    )


def assert_blocked(row, session):

    assert row["application_status"] == "Blocked"

    assert row["question"] == (
        session.original_question
    )

    assert row["answer"] == (
        session.original_answer
    )

    assert row["applied_correction_count"] == 0
    assert row["correction_applied"] is False
    assert row["source_verified"] is False
    assert row["review_status"] == "Pending"
    assert row["application_reason"]


def mock_quality(
    monkeypatch,
    before_decision,
    after_decision,
    before_flags=(),
    after_flags=(),
):

    results = iter([
        SimpleNamespace(
            decision=before_decision,
            flags=list(before_flags),
            reasons=[],
        ),
        SimpleNamespace(
            decision=after_decision,
            flags=list(after_flags),
            reasons=[],
        ),
    ])

    monkeypatch.setattr(
        application,
        "assess_gujarati_candidate",
        lambda *args, **kwargs: next(results),
    )


# --------------------------------------------------
# 2. Fabricated rule identifier safeguards
# --------------------------------------------------


def test_fabricated_known_rule_is_not_eligible():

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

    result = (
        application.evaluate_application_eligibility(
            session
        )
    )

    assert result["eligible"] is False
    assert "regenerated" in result["reason"].lower()


def test_fabricated_known_rule_is_not_applied():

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

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert_blocked(row, session)


def test_rule_identifier_prefix_is_not_enough():

    genuine = make_session()

    session = CorrectionSession(make_draft())

    rule_id = genuine.records[0].reason.split(
        ":",
        1,
    )[0]

    session.propose(
        field="question",
        original="0-11",
        replacement="O-H",
        correction_type="scientific_notation",
        method="rule",
        reason=rule_id + "_fabricated: Invalid rule.",
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert_blocked(row, session)

    assert "unsupported" in (
        row["application_reason"].lower()
    )


# --------------------------------------------------
# 3. Regenerated proposal mismatch safeguards
# --------------------------------------------------


def test_incomplete_genuine_history_is_blocked():

    genuine = make_session()

    session = CorrectionSession(make_draft())

    record = genuine.records[0]

    session.propose_at(
        field=record.field,
        original=record.original,
        replacement=record.replacement,
        start_offset=record.start_offset,
        end_offset=record.end_offset,
        correction_type=record.correction_type,
        method=record.method,
        reason=record.reason,
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert_blocked(row, session)


def test_regeneration_mismatch_blocks_application(
    monkeypatch,
):

    session = make_session()

    monkeypatch.setattr(
        application,
        "apply_scientific_corrections",
        lambda candidate: candidate,
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert_blocked(row, session)

    assert "regenerated" in (
        row["application_reason"].lower()
    )


def test_regeneration_failure_does_not_mutate_session(
    monkeypatch,
):

    session = make_session()

    before = deepcopy(session.to_dict())

    monkeypatch.setattr(
        application,
        "apply_scientific_corrections",
        lambda candidate: candidate,
    )

    application.apply_correction_session(
        session,
        mode="apply",
    )

    assert session.to_dict() == before


# --------------------------------------------------
# 4. Quality deterioration safeguards
# --------------------------------------------------


@pytest.mark.parametrize(
    "before_decision,after_decision",
    [
        ("accept", "review"),
        ("accept", "reject"),
        ("review", "reject"),
    ],
)
def test_quality_deterioration_blocks_application(
    monkeypatch,
    before_decision,
    after_decision,
):

    session = make_session()

    mock_quality(
        monkeypatch,
        before_decision,
        after_decision,
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert_blocked(row, session)

    assert row["validation_status"] == "Failed"

    assert "deteriorates" in (
        row["application_reason"].lower()
    )


def test_unchanged_rejection_blocks_application(
    monkeypatch,
):

    session = make_session()

    mock_quality(
        monkeypatch,
        "reject",
        "reject",
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert_blocked(row, session)

    assert "rejected" in (
        row["application_reason"].lower()
    )


@pytest.mark.parametrize(
    "before_decision,after_decision",
    [
        ("unknown", "accept"),
        ("review", "unknown"),
        ("", "accept"),
        ("review", ""),
    ],
)
def test_unknown_quality_decision_blocks_application(
    monkeypatch,
    before_decision,
    after_decision,
):

    session = make_session()

    mock_quality(
        monkeypatch,
        before_decision,
        after_decision,
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert_blocked(row, session)


@pytest.mark.parametrize(
    "before_decision,after_decision",
    [
        ("review", "accept"),
        ("review", "review"),
        ("accept", "accept"),
        ("reject", "review"),
        ("reject", "accept"),
    ],
)
def test_non_rejected_quality_can_allow_application(
    monkeypatch,
    before_decision,
    after_decision,
):

    session = make_session()

    mock_quality(
        monkeypatch,
        before_decision,
        after_decision,
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert row["application_status"] == "Applied"

    assert row["correction_applied"] is True

    assert row["applied_correction_count"] == len(
        session.records
    )

    assert row["source_verified"] is False
    assert row["review_status"] == "Pending"


# --------------------------------------------------
# 5. Newly introduced quality flag safeguards
# --------------------------------------------------


@pytest.mark.parametrize(
    "before_flags,after_flags",
    [
        ([], ["new_flag"]),
        (["old_flag"], ["new_flag"]),
        (
            ["old_flag"],
            ["old_flag", "new_flag"],
        ),
        (
            ["flag_a", "flag_b", "flag_c"],
            ["new_flag"],
        ),
        (
            ["old_flag"],
            ["old_flag", "old_flag"],
        ),
    ],
)
def test_new_or_additional_flags_block_application(
    monkeypatch,
    before_flags,
    after_flags,
):

    session = make_session()

    mock_quality(
        monkeypatch,
        "review",
        "review",
        before_flags,
        after_flags,
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert_blocked(row, session)

    assert "flags" in (
        row["application_reason"].lower()
    )


def test_improved_decision_with_new_flag_is_blocked(
    monkeypatch,
):

    session = make_session()

    mock_quality(
        monkeypatch,
        "review",
        "accept",
        ["old_flag"],
        ["new_flag"],
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert_blocked(row, session)


@pytest.mark.parametrize(
    "before_flags,after_flags",
    [
        ([], []),
        (["old_flag"], []),
        (["old_flag"], ["old_flag"]),
        (
            ["flag_a", "flag_b"],
            ["flag_a"],
        ),
        (
            ["flag_a", "flag_a"],
            ["flag_a"],
        ),
        (
            ["flag_a", "flag_b"],
            ["flag_b", "flag_a"],
        ),
    ],
)
def test_no_new_flags_can_allow_application(
    monkeypatch,
    before_flags,
    after_flags,
):

    session = make_session()

    mock_quality(
        monkeypatch,
        "review",
        "review",
        before_flags,
        after_flags,
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert row["application_status"] == "Applied"

    assert row["correction_applied"] is True

    assert row["quality_flags_before"] == (
        before_flags
    )

    assert row["quality_flags_after"] == (
        after_flags
    )


def test_quality_block_does_not_mutate_session(
    monkeypatch,
):

    session = make_session()

    before = deepcopy(session.to_dict())

    mock_quality(
        monkeypatch,
        "review",
        "reject",
    )

    application.apply_correction_session(
        session,
        mode="apply",
    )

    assert session.to_dict() == before


# --------------------------------------------------
# 6. Reserved metadata collision safeguards
# --------------------------------------------------


RESERVED_FIELDS = (
    "original_question",
    "original_answer",
    "corrected_question",
    "corrected_answer",
    "correction_count",
    "has_corrections",
    "applied_correction_count",
    "correction_applied",
    "application_mode",
    "application_status",
    "application_reason",
    "correction_fingerprint",
    "source_verified",
    "validation_status",
    "review_status",
    "quality_decision_before",
    "quality_decision_after",
    "quality_flags_before",
    "quality_flags_after",
    "corrections",
)


@pytest.mark.parametrize(
    "field",
    RESERVED_FIELDS,
)
def test_reserved_metadata_collision_is_rejected(
    field,
):

    draft = make_draft(
        **{field: "Original custom metadata"}
    )

    before = deepcopy(draft)

    with pytest.raises(
        (ValueError, RuntimeError),
        match=r"(?i)reserved|collision|conflict",
    ):

        session = apply_scientific_corrections(
            CorrectionSession(draft)
        )

        application.apply_correction_session(
            session,
            mode="apply",
        )

    assert draft == before


@pytest.mark.parametrize(
    "mode",
    ["propose", "apply", "verified"],
)
def test_reserved_metadata_is_rejected_in_every_mode(
    mode,
):

    draft = make_draft(
        application_status="Original metadata"
    )

    with pytest.raises(
        (ValueError, RuntimeError),
        match=r"(?i)reserved|collision|conflict",
    ):

        session = apply_scientific_corrections(
            CorrectionSession(draft)
        )

        application.apply_correction_session(
            session,
            mode=mode,
        )


def test_non_reserved_custom_metadata_is_preserved():

    draft = make_draft(
        custom_application_note="Keep this value",
        custom_source_identifier="SOURCE-001",
    )

    session = apply_scientific_corrections(
        CorrectionSession(draft)
    )

    row = application.apply_correction_session(
        session,
        mode="apply",
    )

    assert row["custom_application_note"] == (
        "Keep this value"
    )

    assert row["custom_source_identifier"] == (
        "SOURCE-001"
    )


def test_reserved_metadata_on_unchanged_session():

    draft = make_draft(
        question="પાણીનું રાસાયણિક સૂત્ર જણાવો.",
        answer="પાણીનું રાસાયણિક સૂત્ર H₂O છે.",
        application_reason="Original metadata",
    )

    with pytest.raises(
        (ValueError, RuntimeError),
        match=r"(?i)reserved|collision|conflict",
    ):

        session = CorrectionSession(draft)

        application.apply_correction_session(
            session,
            mode="apply",
        )


# --------------------------------------------------
# 7. Idempotence failure safeguards
# --------------------------------------------------


@pytest.mark.parametrize(
    "mode",
    ["propose", "apply", "verified"],
)
def test_idempotence_failure_raises_integrity_error(
    monkeypatch,
    mode,
):

    session = make_session()

    monkeypatch.setattr(
        application,
        "check_correction_idempotence",
        lambda candidate: False,
    )

    with pytest.raises(
        RuntimeError,
        match=r"(?i)idempotence",
    ):

        application.apply_correction_session(
            session,
            mode=mode,
        )


def test_idempotence_failure_does_not_mutate_session(
    monkeypatch,
):

    session = make_session()

    before = deepcopy(session.to_dict())

    monkeypatch.setattr(
        application,
        "check_correction_idempotence",
        lambda candidate: False,
    )

    with pytest.raises(RuntimeError):

        application.apply_correction_session(
            session,
            mode="apply",
        )

    assert session.to_dict() == before


def test_idempotence_failure_prevents_quality_check(
    monkeypatch,
):

    session = make_session()

    monkeypatch.setattr(
        application,
        "check_correction_idempotence",
        lambda candidate: False,
    )

    def unexpected_quality_check(*args, **kwargs):

        pytest.fail(
            "Quality evaluation must not run "
            "after an idempotence failure."
        )

    monkeypatch.setattr(
        application,
        "assess_gujarati_candidate",
        unexpected_quality_check,
    )

    with pytest.raises(
        RuntimeError,
        match=r"(?i)idempotence",
    ):

        application.apply_correction_session(
            session,
            mode="apply",
        )
