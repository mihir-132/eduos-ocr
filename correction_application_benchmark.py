"""Real-world correction application effectiveness benchmark.

Compare original drafts, scientific correction proposals,
actual application results and independent approval safeguards.

Synthetic approvals are used exclusively for testing.
They must never be interpreted as genuine source verification.
"""

import argparse
import csv
import json

from collections import Counter
from copy import deepcopy
from pathlib import Path

from eduos_ocr.correction import CorrectionSession

from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)

from eduos_ocr.correction_application import (
    APPLICATION_FIELDS,
    apply_correction_session,
    correction_fingerprint,
    evaluate_application_eligibility,
)

from eduos_ocr.question_quality import (
    assess_gujarati_candidate,
)

from scientific_correction_benchmark import (
    _file_sha256,
    _read_drafts,
    _source_metadata,
    _write_json,
    _write_jsonl,
    _write_csv,
    replay_correction_history,
    check_correction_idempotence,
)


# --------------------------------------------------
# 1. Benchmark configuration
# --------------------------------------------------

APPLICATION_MODES = (
    "propose",
    "apply",
    "verified",
)

EXPECTED_INPUT_SHA256 = (
    "e9ab3ffb5974b60a846b28e4bb31295f3"
    "b28ac9286137efa285b798c5b98df81"
)

EXPECTED_TOTAL_DRAFTS = 225

EXPECTED_AFFECTED_DRAFTS = 9

EXPECTED_TOTAL_PROPOSALS = 26

SYNTHETIC_REVIEWER_ID = (
    "BENCHMARK-SIMULATION-NOT-A-REAL-REVIEWER"
)


# --------------------------------------------------
# 2. General benchmark helpers
# --------------------------------------------------

def require(condition, message):
    """Raise an explicit benchmark integrity error."""

    if not condition:
        raise RuntimeError(message)


def json_text(value):
    """Serialize Unicode values for CSV reports."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
    )


def content_pair(row):
    """Return actual exported question and answer."""

    return (
        row["question"],
        row["answer"],
    )


def original_pair(session):
    """Return original question and answer."""

    return (
        session.original_question,
        session.original_answer,
    )


def corrected_pair(session):
    """Return proposed corrected question and answer."""

    return (
        session.corrected_question,
        session.corrected_answer,
    )


def validate_output_directory(output_dir):
    """Require a completely new benchmark directory."""

    if output_dir.exists() or output_dir.is_symlink():

        raise FileExistsError(
            "Benchmark output directory already exists: "
            + str(output_dir)
        )


def validate_application_headers(input_path):
    """Reject reserved application metadata columns."""

    with input_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as handle:

        reader = csv.DictReader(
            handle,
            strict=True,
        )

        headers = reader.fieldnames or []

    conflicts = sorted(
        set(headers).intersection(
            APPLICATION_FIELDS
        )
    )

    require(
        not conflicts,
        "Reserved application columns: "
        + ", ".join(conflicts),
    )


# --------------------------------------------------
# 3. Previous benchmark comparison
# --------------------------------------------------

def load_previous_sessions(previous_dir):
    """Load the previously generated V3 sessions."""

    path = (
        previous_dir
        / "correction_sessions.jsonl"
    )

    sessions = {}

    with path.open(
        encoding="utf-8",
    ) as handle:

        for line in handle:

            if not line.strip():
                continue

            row = json.loads(line)

            draft_id = row["draft_id"]

            require(
                draft_id not in sessions,
                "Duplicate previous session: "
                + draft_id,
            )

            sessions[draft_id] = row

    return sessions


def validate_previous_session(session, previous):
    """Compare regenerated sessions with V3 results."""

    current = session.to_dict()

    require(
        current == previous,
        "Regenerated session differs from V3: "
        + session.draft_id,
    )


# --------------------------------------------------
# 4. Application integrity validation
# --------------------------------------------------

def validate_application_row(
    draft,
    session,
    row,
    mode,
    eligibility,
):
    """Validate actual application output."""

    draft_id = session.draft_id

    require(
        row["application_mode"] == mode,
        "Incorrect application mode: "
        + draft_id,
    )

    require(
        row["original_question"]
        == draft["question"],
        "Original question mismatch: "
        + draft_id,
    )

    require(
        row["original_answer"]
        == draft["answer"],
        "Original answer mismatch: "
        + draft_id,
    )

    for field, value in draft.items():

        if field in ("question", "answer"):
            continue

        require(
            row.get(field) == value,
            "Original metadata mismatch: "
            + draft_id
            + " / "
            + field,
        )

    require(
        row["corrected_question"]
        == session.corrected_question,
        "Corrected question mismatch: "
        + draft_id,
    )

    require(
        row["corrected_answer"]
        == session.corrected_answer,
        "Corrected answer mismatch: "
        + draft_id,
    )

    require(
        row["correction_count"]
        == len(session.records),
        "Proposal count mismatch: "
        + draft_id,
    )

    require(
        row["corrections"]
        == session.to_dict()["corrections"],
        "Audit history mismatch: "
        + draft_id,
    )

    require(
        row["correction_fingerprint"]
        == correction_fingerprint(session),
        "Fingerprint mismatch: "
        + draft_id,
    )

    require(
        row["source_verified"] is False,
        "Unexpected genuine source verification: "
        + draft_id,
    )

    require(
        row["review_status"] == "Pending",
        "Unexpected review approval: "
        + draft_id,
    )

    require(
        row["approval"] is None,
        "Unexpected approval metadata: "
        + draft_id,
    )

    should_apply = (
        mode == "apply"
        and session.has_corrections
        and eligibility["eligible"]
    )

    if should_apply:

        require(
            content_pair(row)
            == corrected_pair(session),
            "Applied content mismatch: "
            + draft_id,
        )

        require(
            row["correction_applied"] is True,
            "Missing applied status: "
            + draft_id,
        )

        require(
            row["applied_correction_count"]
            == len(session.records),
            "Partial application detected: "
            + draft_id,
        )

        expected_status = "Applied"

    else:

        require(
            content_pair(row)
            == original_pair(session),
            "Unexpected original content change: "
            + draft_id,
        )

        require(
            row["correction_applied"] is False,
            "Unexpected applied status: "
            + draft_id,
        )

        require(
            row["applied_correction_count"] == 0,
            "Unexpected applied corrections: "
            + draft_id,
        )

        if not session.has_corrections:

            expected_status = "Unchanged"

        elif mode == "propose":

            expected_status = "Proposed"

        else:

            expected_status = "Blocked"

    require(
        row["application_status"]
        == expected_status,
        "Unexpected application status: "
        + draft_id,
    )


# --------------------------------------------------
# 5. Synthetic approval tests
# --------------------------------------------------

def run_synthetic_approval_tests(
    session,
    eligibility,
):
    """Test approval handling without genuine verification."""

    original_snapshot = session.to_dict()

    fingerprint = correction_fingerprint(
        session
    )

    valid_approval = {
        "draft_id": session.draft_id,
        "correction_fingerprint": fingerprint,
        "reviewer_id": SYNTHETIC_REVIEWER_ID,
        "source_verified": True,
        "review_status": "Approved",
        "reviewer_notes": (
            "Synthetic benchmark test only. "
            "No original source was verified."
        ),
    }

    cases = [
        (
            "valid_synthetic_approval",
            valid_approval,
            eligibility["eligible"],
        ),
        (
            "incorrect_draft_id",
            {
                **valid_approval,
                "draft_id": "INVALID-DRAFT-ID",
            },
            False,
        ),
        (
            "incorrect_fingerprint",
            {
                **valid_approval,
                "correction_fingerprint": (
                    "0" * 64
                    if fingerprint != "0" * 64
                    else "1" * 64
                ),
            },
            False,
        ),
        (
            "source_verification_not_confirmed",
            {
                **valid_approval,
                "source_verified": False,
            },
            False,
        ),
        (
            "review_not_approved",
            {
                **valid_approval,
                "review_status": "Pending",
            },
            False,
        ),
        (
            "missing_reviewer_identity",
            {
                **valid_approval,
                "reviewer_id": "",
            },
            False,
        ),
        (
            "missing_approval",
            None,
            False,
        ),
    ]

    results = []

    for name, approval, expected_apply in cases:

        approval_before = deepcopy(approval)

        row = apply_correction_session(
            session,
            mode="verified",
            approval=approval,
        )

        expected_content = (
            corrected_pair(session)
            if expected_apply
            else original_pair(session)
        )

        expected_count = (
            len(session.records)
            if expected_apply
            else 0
        )

        expected_status = (
            "Applied"
            if expected_apply
            else "Blocked"
        )

        expected_review = (
            "Approved"
            if expected_apply
            else "Pending"
        )

        passed = (
            row["correction_applied"]
            is expected_apply
            and row["source_verified"]
            is expected_apply
            and row["review_status"]
            == expected_review
            and row["application_status"]
            == expected_status
            and row["applied_correction_count"]
            == expected_count
            and content_pair(row)
            == expected_content
            and row["approval"]
            == (
                approval
                if expected_apply
                else None
            )
            and row["correction_fingerprint"]
            == fingerprint
            and session.to_dict()
            == original_snapshot
            and approval == approval_before
        )

        require(
            passed,
            "Synthetic approval test failed: "
            + session.draft_id
            + " / "
            + name,
        )

        results.append({
            "draft_id": session.draft_id,
            "test_case": name,
            "synthetic_test": True,
            "genuine_source_verification": False,
            "expected_application": expected_apply,
            "observed_application": (
                row["correction_applied"]
            ),
            "simulated_verified_status": (
                row["source_verified"]
            ),
            "simulated_review_status": (
                row["review_status"]
            ),
            "application_status": (
                row["application_status"]
            ),
            "application_reason": (
                row["application_reason"]
            ),
            "passed": passed,
        })

    return results


# --------------------------------------------------
# 6. Quality assessment
# --------------------------------------------------

def compare_actual_quality(
    draft,
    session,
    applied,
):
    """Evaluate original and actual exported content."""

    before = assess_gujarati_candidate(
        draft["question"],
        draft["answer"],
    )

    after = assess_gujarati_candidate(
        applied["question"],
        applied["answer"],
    )

    proposed = assess_gujarati_candidate(
        session.corrected_question,
        session.corrected_answer,
    )

    before_flags = list(before.flags)

    after_flags = list(after.flags)

    proposed_flags = list(proposed.flags)

    return {
        **_source_metadata(draft),
        "application_status": (
            applied["application_status"]
        ),
        "proposed_correction_count": (
            len(session.records)
        ),
        "applied_correction_count": (
            applied["applied_correction_count"]
        ),
        "before_decision": before.decision,
        "proposed_decision": proposed.decision,
        "actual_after_decision": after.decision,
        "before_flags": before_flags,
        "proposed_flags": proposed_flags,
        "actual_after_flags": after_flags,
        "before_reasons": list(before.reasons),
        "actual_after_reasons": (
            list(after.reasons)
        ),
        "before_flag_count": len(before_flags),
        "proposed_flag_count": (
            len(proposed_flags)
        ),
        "actual_after_flag_count": (
            len(after_flags)
        ),
        "actual_flag_reduction": (
            len(before_flags)
            - len(after_flags)
        ),
        "source_verified": False,
    }


def summarize_quality(rows):
    """Summarize actual quality changes."""

    decisions_before = Counter()

    decisions_after = Counter()

    decisions_proposed = Counter()

    flags_before = Counter()

    flags_after = Counter()

    flags_proposed = Counter()

    for row in rows:

        decisions_before[
            row["before_decision"]
        ] += 1

        decisions_after[
            row["actual_after_decision"]
        ] += 1

        decisions_proposed[
            row["proposed_decision"]
        ] += 1

        flags_before.update(
            row["before_flags"]
        )

        flags_after.update(
            row["actual_after_flags"]
        )

        flags_proposed.update(
            row["proposed_flags"]
        )

    total_before = sum(
        flags_before.values()
    )

    total_after = sum(
        flags_after.values()
    )

    total_proposed = sum(
        flags_proposed.values()
    )

    reduction = (
        total_before - total_after
    )

    reduction_percent = (
        round(
            reduction / total_before * 100,
            2,
        )
        if total_before
        else 0.0
    )

    return {
        "evaluated_drafts": len(rows),
        "decisions_before": dict(
            decisions_before
        ),
        "decisions_proposed": dict(
            decisions_proposed
        ),
        "decisions_actual_after": dict(
            decisions_after
        ),
        "flags_before": dict(flags_before),
        "flags_proposed": dict(
            flags_proposed
        ),
        "flags_actual_after": dict(
            flags_after
        ),
        "total_flags_before": total_before,
        "total_flags_proposed": (
            total_proposed
        ),
        "total_flags_actual_after": (
            total_after
        ),
        "actual_flag_reduction": reduction,
        "actual_flag_reduction_percent": (
            reduction_percent
        ),
        "drafts_with_fewer_flags": sum(
            row["actual_flag_reduction"] > 0
            for row in rows
        ),
        "drafts_with_more_flags": sum(
            row["actual_flag_reduction"] < 0
            for row in rows
        ),
        "drafts_with_same_flag_count": sum(
            row["actual_flag_reduction"] == 0
            for row in rows
        ),
    }


# --------------------------------------------------
# 7. CSV report helpers
# --------------------------------------------------

def write_comparison_csv(path, rows):
    """Write readable comparison reports."""

    require(
        bool(rows),
        "Cannot write an empty comparison report.",
    )

    fields = list(rows[0])

    serialized = []

    for row in rows:

        require(
            set(row) == set(fields),
            "Inconsistent comparison report fields.",
        )

        serialized.append({
            field: (
                json_text(value)
                if isinstance(value, (list, dict))
                else value
            )
            for field, value in row.items()
        })

    _write_csv(
        path,
        fields,
        serialized,
    )


# --------------------------------------------------
# 8. Main benchmark implementation
# --------------------------------------------------

def build_application_benchmark(
    input_path,
    previous_dir,
    output_dir,
):
    """Benchmark actual correction application."""

    input_path = Path(input_path)

    previous_dir = Path(previous_dir)

    output_dir = Path(output_dir)

    require(
        input_path.is_file(),
        "Original draft CSV does not exist.",
    )

    require(
        previous_dir.is_dir(),
        "Previous benchmark directory does not exist.",
    )

    validate_output_directory(output_dir)

    previous_paths = [
        previous_dir / "correction_sessions.jsonl",
        previous_dir / "correction_proposals.csv",
        previous_dir / "correction_quality.csv",
        previous_dir / "correction_summary.json",
    ]

    previous_hashes = {
        str(path): _file_sha256(path)
        for path in previous_paths
    }

    input_hash_before = _file_sha256(
        input_path
    )

    require(
        input_hash_before
        == EXPECTED_INPUT_SHA256,
        "Input dataset differs from the "
        "original V3 benchmark dataset.",
    )

    validate_application_headers(input_path)

    drafts = _read_drafts(input_path)

    require(
        len(drafts) == EXPECTED_TOTAL_DRAFTS,
        "Unexpected original draft count.",
    )

    previous_sessions = load_previous_sessions(
        previous_dir
    )

    require(
        set(previous_sessions)
        == {
            draft["draft_id"]
            for draft in drafts
        },
        "Previous benchmark draft IDs differ "
        "from original dataset.",
    )

    with (
        previous_dir
        / "correction_summary.json"
    ).open(encoding="utf-8") as handle:

        previous_summary = json.load(handle)

    require(
        previous_summary["integrity"][
            "all_checks_passed"
        ] is True,
        "Previous benchmark integrity failed.",
    )

    require(
        previous_summary["integrity"][
            "input_sha256_before"
        ] == input_hash_before,
        "Previous benchmark input hash mismatch.",
    )

    mode_rows = {
        mode: []
        for mode in APPLICATION_MODES
    }

    mode_status_counts = {
        mode: Counter()
        for mode in APPLICATION_MODES
    }

    mode_applied_counts = Counter()

    language_counts = Counter()

    comparison_rows = []

    correction_rows = []

    quality_rows = []

    synthetic_results = []

    affected_drafts = 0

    eligible_drafts = 0

    applied_drafts = 0

    total_proposals = 0

    preserved_unaffected_drafts = 0

    audit_replay_checked = 0

    idempotence_checked = 0

    previous_sessions_matched = 0

    application_checks = 0

    for draft in drafts:

        draft_before = deepcopy(draft)

        session = apply_scientific_corrections(
            CorrectionSession(draft)
        )

        session_before = session.to_dict()

        draft_id = session.draft_id

        language_counts[session.language] += 1

        validate_previous_session(
            session,
            previous_sessions[draft_id],
        )

        previous_sessions_matched += 1

        require(
            replay_correction_history(session),
            "Audit replay failed: " + draft_id,
        )

        audit_replay_checked += 1

        require(
            check_correction_idempotence(session),
            "Idempotence failed: " + draft_id,
        )

        idempotence_checked += 1

        eligibility = (
            evaluate_application_eligibility(
                session
            )
        )

        results = {}

        for mode in APPLICATION_MODES:

            row = apply_correction_session(
                session,
                mode=mode,
            )

            validate_application_row(
                draft,
                session,
                row,
                mode,
                eligibility,
            )

            require(
                row == apply_correction_session(
                    session,
                    mode=mode,
                ),
                "Non-deterministic application: "
                + draft_id
                + " / "
                + mode,
            )

            application_checks += 1

            results[mode] = row

            mode_rows[mode].append(row)

            mode_status_counts[mode][
                row["application_status"]
            ] += 1

            mode_applied_counts[mode] += (
                row["applied_correction_count"]
            )

        applied = results["apply"]

        if session.has_corrections:

            affected_drafts += 1

            total_proposals += len(
                session.records
            )

            if eligibility["eligible"]:

                eligible_drafts += 1

            if applied["correction_applied"]:

                applied_drafts += 1

            comparison_rows.append({
                **_source_metadata(draft),
                "original_question": (
                    draft["question"]
                ),
                "proposed_question": (
                    session.corrected_question
                ),
                "actual_question": (
                    applied["question"]
                ),
                "original_answer": (
                    draft["answer"]
                ),
                "proposed_answer": (
                    session.corrected_answer
                ),
                "actual_answer": (
                    applied["answer"]
                ),
                "eligible": (
                    eligibility["eligible"]
                ),
                "application_status": (
                    applied["application_status"]
                ),
                "application_reason": (
                    applied["application_reason"]
                ),
                "proposed_correction_count": (
                    len(session.records)
                ),
                "applied_correction_count": (
                    applied[
                        "applied_correction_count"
                    ]
                ),
                "source_verified": False,
                "review_status": (
                    applied["review_status"]
                ),
                "correction_fingerprint": (
                    applied[
                        "correction_fingerprint"
                    ]
                ),
            })

            for record in session.records:

                correction_rows.append({
                    **_source_metadata(draft),
                    "sequence": record.sequence,
                    "field": record.field,
                    "original": record.original,
                    "replacement": (
                        record.replacement
                    ),
                    "start_offset": (
                        record.start_offset
                    ),
                    "end_offset": (
                        record.end_offset
                    ),
                    "correction_type": (
                        record.correction_type
                    ),
                    "method": record.method,
                    "reason": record.reason,
                    "actually_applied": (
                        applied[
                            "correction_applied"
                        ]
                    ),
                    "source_verified": False,
                })

            if session.language == "guj":

                quality_rows.append(
                    compare_actual_quality(
                        draft,
                        session,
                        applied,
                    )
                )

            synthetic_results.extend(
                run_synthetic_approval_tests(
                    session,
                    eligibility,
                )
            )

        else:

            preserved_unaffected_drafts += 1

        require(
            draft == draft_before,
            "Original draft dictionary changed: "
            + draft_id,
        )

        require(
            session.to_dict() == session_before,
            "Correction session was modified: "
            + draft_id,
        )

    require(
        affected_drafts
        == EXPECTED_AFFECTED_DRAFTS,
        "Unexpected affected draft count.",
    )

    require(
        total_proposals
        == EXPECTED_TOTAL_PROPOSALS,
        "Unexpected proposal count.",
    )

    require(
        preserved_unaffected_drafts
        == len(drafts) - affected_drafts,
        "Unaffected draft count mismatch.",
    )

    require(
        applied_drafts == eligible_drafts,
        "Eligible and applied draft counts differ.",
    )

    require(
        mode_applied_counts["propose"] == 0,
        "Proposal mode applied corrections.",
    )

    require(
        mode_applied_counts["verified"] == 0,
        "Unapproved verified mode applied corrections.",
    )

    require(
        sum(
            row["actually_applied"]
            for row in correction_rows
        )
        == mode_applied_counts["apply"],
        "Applied correction report count mismatch.",
    )

    quality_summary = summarize_quality(
        quality_rows
    )

    previous_quality = previous_summary[
        "quality"
    ]

    require(
        quality_summary["total_flags_before"]
        == previous_quality[
            "total_flags_before"
        ],
        "Original quality flag count differs "
        "from previous benchmark.",
    )

    require(
        quality_summary["total_flags_proposed"]
        == previous_quality[
            "total_flags_after"
        ],
        "Proposed quality flag count differs "
        "from previous benchmark.",
    )

    input_hash_after = _file_sha256(
        input_path
    )

    require(
        input_hash_before == input_hash_after,
        "Original input CSV changed.",
    )

    require(
        all(
            _file_sha256(Path(path)) == digest
            for path, digest
            in previous_hashes.items()
        ),
        "Previous benchmark files changed.",
    )

    synthetic_passed = sum(
        row["passed"]
        for row in synthetic_results
    )

    summary = {
        "benchmark_type": (
            "real_world_correction_application"
        ),
        "total_drafts": len(drafts),
        "drafts_by_language": dict(
            language_counts
        ),
        "affected_drafts": affected_drafts,
        "eligible_drafts": eligible_drafts,
        "actually_corrected_drafts": (
            applied_drafts
        ),
        "blocked_affected_drafts": (
            affected_drafts - applied_drafts
        ),
        "preserved_unaffected_drafts": (
            preserved_unaffected_drafts
        ),
        "total_proposals": total_proposals,
        "actually_applied_corrections": (
            mode_applied_counts["apply"]
        ),
        "unapplied_proposals": (
            total_proposals
            - mode_applied_counts["apply"]
        ),
        "correction_application_percent": (
            round(
                mode_applied_counts["apply"]
                / total_proposals
                * 100,
                2,
            )
            if total_proposals
            else 0.0
        ),
        "genuine_source_verified_drafts": 0,
        "genuine_source_verified_corrections": 0,
        "application_modes": {
            mode: {
                "total_drafts": len(
                    mode_rows[mode]
                ),
                "status_counts": dict(
                    mode_status_counts[mode]
                ),
                "applied_corrections": (
                    mode_applied_counts[mode]
                ),
            }
            for mode in APPLICATION_MODES
        },
        "quality": quality_summary,
        "previous_benchmark_comparison": {
            "previous_total_drafts": (
                previous_summary["total_drafts"]
            ),
            "previous_total_proposals": (
                previous_summary["total_proposals"]
            ),
            "previous_affected_drafts": (
                previous_summary["affected_drafts"]
            ),
            "previous_proposed_flag_reduction_percent": (
                previous_quality[
                    "flag_reduction_percent"
                ]
            ),
            "current_actual_flag_reduction_percent": (
                quality_summary[
                    "actual_flag_reduction_percent"
                ]
            ),
        },
        "synthetic_approval_testing": {
            "synthetic_only": True,
            "genuine_source_verification": False,
            "total_tests": len(
                synthetic_results
            ),
            "passed": synthetic_passed,
            "failed": (
                len(synthetic_results)
                - synthetic_passed
            ),
            "simulated_successful_approvals": sum(
                row["observed_application"]
                for row in synthetic_results
            ),
        },
        "integrity": {
            "input_sha256_before": (
                input_hash_before
            ),
            "input_sha256_after": (
                input_hash_after
            ),
            "input_unchanged": True,
            "previous_reports_unchanged": True,
            "previous_sessions_matched": (
                previous_sessions_matched
            ),
            "audit_replay_checked": (
                audit_replay_checked
            ),
            "audit_replay_failures": 0,
            "idempotence_checked": (
                idempotence_checked
            ),
            "idempotence_failures": 0,
            "application_checks": (
                application_checks
            ),
            "application_check_failures": 0,
            "original_content_mismatches": 0,
            "original_metadata_mismatches": 0,
            "session_mutation_failures": 0,
            "all_checks_passed": True,
        },
        "limitations": [
            "Quality evaluation covers affected "
            "Gujarati drafts only.",
            "Quality flag reduction is not measured "
            "OCR accuracy improvement.",
            "Synthetic approvals do not establish "
            "genuine source verification.",
            "Reviewer identity is not authenticated.",
            "No original source PDF was independently "
            "verified by this benchmark.",
            "Application effectiveness is measured "
            "against existing scientific proposals, "
            "not independently verified ground truth.",
        ],
    }

    # All processing checks must pass before writing.

    validate_output_directory(output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    _write_jsonl(
        output_dir / "application_propose.jsonl",
        mode_rows["propose"],
    )

    _write_jsonl(
        output_dir / "application_apply.jsonl",
        mode_rows["apply"],
    )

    _write_jsonl(
        output_dir
        / "application_verified_without_approval.jsonl",
        mode_rows["verified"],
    )

    write_comparison_csv(
        output_dir / "application_comparison.csv",
        comparison_rows,
    )

    write_comparison_csv(
        output_dir / "application_corrections.csv",
        correction_rows,
    )

    write_comparison_csv(
        output_dir / "application_quality.csv",
        quality_rows,
    )

    _write_jsonl(
        output_dir / "synthetic_approval_tests.jsonl",
        synthetic_results,
    )

    # Recheck protected files after report writing.

    require(
        _file_sha256(input_path)
        == input_hash_before,
        "Original input changed during report writing.",
    )

    require(
        all(
            _file_sha256(Path(path)) == digest
            for path, digest
            in previous_hashes.items()
        ),
        "Previous reports changed during writing.",
    )

    _write_json(
        output_dir / "application_summary.json",
        summary,
    )

    return summary


# --------------------------------------------------
# 9. Command-line interface
# --------------------------------------------------

def main():
    """Run the application effectiveness benchmark."""

    parser = argparse.ArgumentParser(
        description=(
            "Benchmark actual scientific correction "
            "application and approval safeguards."
        )
    )

    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Original draft_questions.csv file.",
    )

    parser.add_argument(
        "--previous-dir",
        required=True,
        type=Path,
        help="Previous scientific V3 benchmark directory.",
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="New application benchmark directory.",
    )

    args = parser.parse_args()

    try:

        summary = build_application_benchmark(
            args.input,
            args.previous_dir,
            args.output_dir,
        )

    except (
        OSError,
        ValueError,
        RuntimeError,
        TypeError,
        KeyError,
        csv.Error,
    ) as error:

        parser.exit(
            status=1,
            message=(
                f"Application benchmark failed: "
                f"{error}\n"
            ),
        )

    print(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )

    print()

    print(
        "Report directory:",
        args.output_dir,
    )

    print(
        "All application benchmark "
        "integrity checks passed."
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())