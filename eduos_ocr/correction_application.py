
"""Source-preserving correction application engine.

Apply eligible correction sessions to exported content
without modifying original drafts.

Automatic application does not establish source
verification or human approval.
"""

import hashlib
import json

from collections import Counter

from eduos_ocr.correction import CorrectionSession

from eduos_ocr.scientific_correction import (
    SCIENTIFIC_CORRECTION_RULES,
    apply_scientific_corrections,
)

from eduos_ocr.question_quality import (
    assess_gujarati_candidate,
)

from scientific_correction_benchmark import (
    replay_correction_history,
    check_correction_idempotence,
)


# --------------------------------------------------
# 1. Application configuration
# --------------------------------------------------


SUPPORTED_APPLICATION_MODES = frozenset({
    "propose",
    "apply",
    "verified",
})


SUPPORTED_AUTOMATIC_LANGUAGES = frozenset({
    "guj",
})


SUPPORTED_CORRECTION_TYPES = frozenset({
    "scientific_notation",
})


SUPPORTED_CORRECTION_METHODS = frozenset({
    "rule",
})


SUPPORTED_RULE_IDS = frozenset(
    rule.rule_id
    for rule in SCIENTIFIC_CORRECTION_RULES
).union({
    "science_v3_guj_alpha_hydrogen",
    "science_v3_guj_sp2_comparison",
})


QUALITY_DECISION_RANK = {
    "reject": 0,
    "review": 1,
    "accept": 2,
}


APPLICATION_FIELDS = (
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
    "approval",
)


# --------------------------------------------------
# 2. Internal validation helpers
# --------------------------------------------------


def _validate_session_type(session):
    """Require a supported correction session."""

    if not isinstance(session, CorrectionSession):
        raise TypeError(
            "Expected a CorrectionSession instance."
        )


def _validate_mode(mode):
    """Reject unsupported application modes."""

    if (
        not isinstance(mode, str)
        or mode not in SUPPORTED_APPLICATION_MODES
    ):
        raise ValueError(
            f"Unsupported application mode: {mode!r}"
        )


def _rule_id(reason):
    """Extract the exact correction rule identifier."""

    if not isinstance(reason, str):
        return ""

    identifier, separator, _ = reason.partition(":")

    if not separator:
        return ""

    return identifier.strip()


def _original_draft_snapshot(session):
    """Retrieve original metadata without silent overwrites."""

    original = session.original_draft

    collisions = sorted(
        set(original).intersection(APPLICATION_FIELDS)
    )

    if collisions:
        raise ValueError(
            "Reserved correction metadata field collision: "
            + ", ".join(collisions)
        )

    return original

def _validate_original_fields(session):
    """Check original content and source metadata."""

    exported = session.to_dict()

    expected = {
        "draft_id": session.draft_id,
        "question_language": session.language,
        "question_type": session.question_type,
        "question": session.original_question,
        "answer": session.original_answer,
        "source_filename": session.source_filename,
        "source_sha256": session.source_sha256,
        "page_number": session.page_number,
        "source_excerpt": session.source_excerpt,
        "original_question": session.original_question,
        "original_answer": session.original_answer,
        "corrected_question": session.corrected_question,
        "corrected_answer": session.corrected_answer,
    }

    for field, value in expected.items():

        if exported.get(field) != value:
            raise RuntimeError(
                "Correction session field mismatch: "
                + field
            )

    if exported.get("correction_count") != len(
        session.records
    ):
        raise RuntimeError(
            "Correction count does not match audit history."
        )

    if exported.get("has_corrections") != bool(
        session.records
    ):
        raise RuntimeError(
            "Correction presence does not match audit history."
        )


def _validate_session_integrity(session):
    """Fail closed when structural integrity checks fail."""

    _validate_session_type(session)

    _original_draft_snapshot(session)

    _validate_original_fields(session)

    if not replay_correction_history(session):
        raise RuntimeError(
            "Correction audit replay failed for draft: "
            + str(session.draft_id)
        )

    if session.source_verified is not False:
        raise RuntimeError(
            "Unexpected source verification state."
        )

    if session.review_status != "Pending":
        raise RuntimeError(
            "Unexpected correction review state."
        )

    for record in session.records:

        if type(record.sequence) is not int:
            raise RuntimeError(
                "Invalid correction sequence type."
            )

        if record.source_verified is not False:
            raise RuntimeError(
                "Unexpected verified correction record."
            )


# --------------------------------------------------
# 3. Deterministic correction fingerprints
# --------------------------------------------------


def correction_fingerprint(session):
    """Bind a fingerprint to original and corrected content.

    The fingerprint includes the original draft fields,
    proposed content and complete correction history.

    It detects mismatched approval content but does not
    authenticate a reviewer.
    """

    _validate_session_type(session)

    original = _original_draft_snapshot(session)

    exported = session.to_dict()

    payload = {
        "fingerprint_version": 1,
        "original_draft": original,
        "original_question": session.original_question,
        "original_answer": session.original_answer,
        "corrected_question": session.corrected_question,
        "corrected_answer": session.corrected_answer,
        "correction_count": len(session.records),
        "corrections": exported["corrections"],
    }

    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


# --------------------------------------------------
# 4. Quality evaluation
# --------------------------------------------------


def _empty_eligibility_result(reason):
    """Create a standard blocked eligibility result."""

    return {
        "eligible": False,
        "reason": reason,
        "validation_status": "Not validated",
        "quality_decision_before": "",
        "quality_decision_after": "",
        "quality_flags_before": [],
        "quality_flags_after": [],
    }


def _evaluate_quality(session):
    """Compare original and corrected Gujarati content."""

    before = assess_gujarati_candidate(
        session.original_question,
        session.original_answer,
    )

    after = assess_gujarati_candidate(
        session.corrected_question,
        session.corrected_answer,
    )

    before_flags = list(before.flags)
    after_flags = list(after.flags)

    result = {
        "eligible": False,
        "reason": "",
        "validation_status": "Failed",
        "quality_decision_before": before.decision,
        "quality_decision_after": after.decision,
        "quality_flags_before": before_flags,
        "quality_flags_after": after_flags,
    }

    before_rank = QUALITY_DECISION_RANK.get(
        before.decision
    )

    after_rank = QUALITY_DECISION_RANK.get(
        after.decision
    )

    if before_rank is None or after_rank is None:

        result["reason"] = (
            "Unsupported quality validation decision."
        )

        return result

    if after_rank < before_rank:

        result["reason"] = (
            "Corrected content deteriorates the "
            "quality validation decision."
        )

        return result

    if after.decision == "reject":

        result["reason"] = (
            "Corrected content remains rejected "
            "by the quality validator."
        )

        return result

    before_counts = Counter(before_flags)
    after_counts = Counter(after_flags)

    introduced_flags = after_counts - before_counts

    if introduced_flags:

        result["reason"] = (
            "Corrected content introduces new or "
            "additional quality flags: "
            + ", ".join(sorted(introduced_flags))
        )

        return result

    if len(after_flags) > len(before_flags):

        result["reason"] = (
            "Corrected content increases the "
            "total quality flag count."
        )

        return result

    result["eligible"] = True

    result["reason"] = (
        "Supported correction session passed "
        "integrity and quality safeguards. "
        "Independent source verification required."
    )

    result["validation_status"] = (
        "Passed" if after.decision == "accept"
        else "Review required"
    )

    return result


# --------------------------------------------------
# 5. Correction rule eligibility
# --------------------------------------------------


def _evaluate_supported_records(session):
    """Check every record against supported rules."""

    for record in session.records:

        if (
            record.correction_type
            not in SUPPORTED_CORRECTION_TYPES
        ):
            return (
                "Unsupported correction type: "
                + str(record.correction_type)
            )

        if (
            record.method
            not in SUPPORTED_CORRECTION_METHODS
        ):
            return (
                "Unsupported correction method: "
                + str(record.method)
            )

        identifier = _rule_id(record.reason)

        if identifier not in SUPPORTED_RULE_IDS:
            return (
                "Unsupported correction rule: "
                + (identifier or "unknown")
            )

    return ""


def _matches_regenerated_session(session):
    """Verify proposals against the actual correction engine.

    A recognized rule identifier alone is not sufficient
    evidence that a replacement was generated by that rule.
    """

    original = _original_draft_snapshot(session)

    regenerated = apply_scientific_corrections(
        CorrectionSession(original)
    )

    return (
        regenerated.original_question
        == session.original_question
        and regenerated.original_answer
        == session.original_answer
        and regenerated.corrected_question
        == session.corrected_question
        and regenerated.corrected_answer
        == session.corrected_answer
        and regenerated.records == session.records
    )


def evaluate_application_eligibility(session):
    """Determine whether a complete session may be applied.

    Structural integrity failures raise RuntimeError.

    Ordinary eligibility failures return a blocked result.
    The supplied session is never modified.
    """

    _validate_session_integrity(session)

    if not session.has_corrections:

        return _empty_eligibility_result(
            "No correction proposals are available."
        )

    if (
        session.language
        not in SUPPORTED_AUTOMATIC_LANGUAGES
    ):
        return _empty_eligibility_result(
            "Automatic quality validation is not "
            "supported for language: "
            + str(session.language)
        )

    unsupported_reason = _evaluate_supported_records(
        session
    )

    if unsupported_reason:

        return _empty_eligibility_result(
            unsupported_reason
        )

    if not _matches_regenerated_session(session):

        return _empty_eligibility_result(
            "Correction history does not match "
            "regenerated scientific proposals."
        )

    if not check_correction_idempotence(session):

        raise RuntimeError(
            "Correction idempotence failed for draft: "
            + str(session.draft_id)
        )

    return _evaluate_quality(session)


# --------------------------------------------------
# 6. Independent approval validation
# --------------------------------------------------


REQUIRED_APPROVAL_FIELDS = frozenset({
    "draft_id",
    "correction_fingerprint",
    "reviewer_id",
    "source_verified",
    "review_status",
})


OPTIONAL_APPROVAL_FIELDS = frozenset({
    "reviewer_notes",
})


ALLOWED_APPROVAL_FIELDS = (
    REQUIRED_APPROVAL_FIELDS
    | OPTIONAL_APPROVAL_FIELDS
)


def _validate_independent_approval(
    approval,
    session,
    fingerprint,
):
    """Validate an explicit whole-session approval.

    Returns an independent approval dictionary and
    an explanatory message when approval is valid.

    Invalid approvals return None and a blocking reason.

    Approval represents a reviewer attestation.
    It does not authenticate the reviewer or prove
    that the original source was actually inspected.
    """

    if approval is None:
        return (
            None,
            "Independent source verification and "
            "explicit approval are required.",
        )

    if type(approval) is not dict:
        return (
            None,
            "Independent approval must be a dictionary.",
        )

    candidate = approval.copy()

    supplied_fields = set(candidate)

    missing_fields = (
        REQUIRED_APPROVAL_FIELDS - supplied_fields
    )

    if missing_fields:
        return (
            None,
            "Missing required approval fields: "
            + ", ".join(sorted(missing_fields)),
        )

    unexpected_fields = (
        supplied_fields - ALLOWED_APPROVAL_FIELDS
    )

    if unexpected_fields:
        return (
            None,
            "Unexpected approval fields are not allowed.",
        )

    draft_id = candidate["draft_id"]

    if (
        type(draft_id) is not str
        or not draft_id.strip()
        or draft_id != session.draft_id
    ):
        return (
            None,
            "Approval draft ID does not match "
            "the correction session.",
        )

    approved_fingerprint = candidate[
        "correction_fingerprint"
    ]

    if (
        type(approved_fingerprint) is not str
        or len(approved_fingerprint) != 64
        or any(
            character not in "0123456789abcdef"
            for character in approved_fingerprint
        )
    ):
        return (
            None,
            "Invalid approval fingerprint format.",
        )

    if approved_fingerprint != fingerprint:
        return (
            None,
            "Approval fingerprint does not match "
            "the current correction session.",
        )

    reviewer_id = candidate["reviewer_id"]

    if (
        type(reviewer_id) is not str
        or not reviewer_id.strip()
    ):
        return (
            None,
            "A non-empty reviewer identifier "
            "is required.",
        )

    if candidate["source_verified"] is not True:
        return (
            None,
            "Independent source verification "
            "must be explicitly confirmed.",
        )

    if (
        type(candidate["review_status"]) is not str
        or candidate["review_status"] != "Approved"
    ):
        return (
            None,
            "Explicit Approved review status "
            "is required.",
        )

    if "reviewer_notes" in candidate:

        if type(candidate["reviewer_notes"]) is not str:
            return (
                None,
                "Reviewer notes must be a string.",
            )

    return (
        candidate,
        "Independent reviewer approval accepted "
        "for the exact correction session.",
    )


# --------------------------------------------------
# 7. Actual correction application
# --------------------------------------------------


def apply_correction_session(
    session,
    *,
    mode="propose",
    approval=None,
):
    """Export a correction session in the selected mode.

    propose:
        Preserve original question and answer.

    apply:
        Replace question and answer with eligible
        corrected content without independent approval.

    verified:
        Apply eligible corrected content only when
        explicit independent approval matches the
        complete correction session.

    Original source metadata and correction history
    remain available in every mode.

    Approval is recorded separately from the original
    draft and does not modify the correction session.

    Reviewer approval represents an attestation,
    not authenticated proof of source inspection.
    """

    _validate_mode(mode)

    eligibility = evaluate_application_eligibility(
        session
    )

    fingerprint = correction_fingerprint(session)

    row = session.to_dict()

    row.update({
        "question": session.original_question,
        "answer": session.original_answer,
        "applied_correction_count": 0,
        "correction_applied": False,
        "application_mode": mode,
        "application_status": "Unchanged",
        "application_reason": eligibility["reason"],
        "correction_fingerprint": fingerprint,
        "source_verified": False,
        "validation_status": (
            eligibility["validation_status"]
        ),
        "review_status": "Pending",
        "quality_decision_before": (
            eligibility["quality_decision_before"]
        ),
        "quality_decision_after": (
            eligibility["quality_decision_after"]
        ),
        "quality_flags_before": (
            eligibility["quality_flags_before"]
        ),
        "quality_flags_after": (
            eligibility["quality_flags_after"]
        ),
        "approval": None,
    })

    # Sessions without proposals remain unchanged
    # in every operating mode.

    if not session.has_corrections:

        row["application_reason"] = (
            "No corrections proposed."
        )

        return row

    # Propose mode never replaces the actual content
    # or establishes independent approval.

    if mode == "propose":

        row["application_status"] = "Proposed"

        row["application_reason"] = (
            "Proposal-only mode. Original question "
            "and answer retained. "
            + eligibility["reason"]
        )

        return row

    # Existing safeguards cannot be bypassed by
    # supplying an independent approval.

    if not eligibility["eligible"]:

        row["application_status"] = "Blocked"

        return row

    # Verified mode requires explicit approval
    # for the complete eligible correction session.

    validated_approval = None
    approval_reason = ""

    if mode == "verified":

        (
            validated_approval,
            approval_reason,
        ) = _validate_independent_approval(
            approval,
            session,
            fingerprint,
        )

        if validated_approval is None:

            row["application_status"] = "Blocked"

            row["application_reason"] = (
                approval_reason
            )

            return row

    # Apply the entire eligible correction session
    # to the actual exported question and answer.

    row["question"] = session.corrected_question
    row["answer"] = session.corrected_answer

    row["applied_correction_count"] = len(
        session.records
    )

    row["correction_applied"] = True

    row["application_status"] = "Applied"

    row["application_reason"] = (
        eligibility["reason"]
    )

    # Automatic application alone must never establish
    # independent verification or human approval.

    row["source_verified"] = False
    row["review_status"] = "Pending"

    # Only verified mode with valid independent
    # approval may establish verified export metadata.

    if mode == "verified":

        row["source_verified"] = True

        row["review_status"] = "Approved"

        row["approval"] = validated_approval

        row["application_reason"] = (
            "Supported correction session passed "
            "integrity and quality safeguards. "
            + approval_reason
        )

    return row