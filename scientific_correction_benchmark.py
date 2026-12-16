
"""Source-preserving scientific correction benchmark.

Generate correction proposals, quality comparisons and
integrity reports without modifying the original dataset.

No correction is automatically source-verified or approved.
"""

import argparse
import csv
import hashlib
import json

from collections import Counter
from copy import deepcopy
from pathlib import Path

from eduos_ocr.correction import CorrectionSession
from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)
from eduos_ocr.question_quality import (
    assess_gujarati_candidate,
)


OUTPUT_FILES = (
    "correction_sessions.jsonl",
    "correction_proposals.csv",
    "correction_quality.csv",
    "correction_summary.json",
)


SOURCE_METADATA_FIELDS = (
    "draft_id",
    "question_language",
    "question_type",
    "source_filename",
    "source_sha256",
    "page_number",
    "source_excerpt",
)


PROPOSAL_FIELDS = (
    *SOURCE_METADATA_FIELDS,
    "sequence",
    "field",
    "original",
    "replacement",
    "start_offset",
    "end_offset",
    "correction_type",
    "method",
    "rule_id",
    "reason",
    "source_verified",
    "review_status",
    "validation_status",
)


QUALITY_FIELDS = (
    *SOURCE_METADATA_FIELDS,
    "correction_count",
    "before_decision",
    "after_decision",
    "before_flags",
    "after_flags",
    "before_reasons",
    "after_reasons",
    "before_flag_count",
    "after_flag_count",
    "flag_count_reduction",
    "source_verified",
    "review_status",
)


def _file_sha256(path):
    """Calculate the SHA-256 of a file."""

    digest = hashlib.sha256()

    with path.open("rb") as handle:
        for chunk in iter(
            lambda: handle.read(65536),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def _json_text(value):
    """Serialize Unicode content without ASCII escaping."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
    )


def _rule_id(reason):
    """Extract the rule identifier from its explanation."""

    identifier, separator, _ = reason.partition(":")

    if not separator:
        return "unknown"

    return identifier.strip() or "unknown"


def replay_correction_history(session):
    """Verify that sequential audit records reproduce
    the proposed corrected content exactly.
    """

    content = {
        "question": session.original_question,
        "answer": session.original_answer,
    }

    for expected_sequence, record in enumerate(
        session.records,
        start=1,
    ):
        if record.sequence != expected_sequence:
            return False

        if record.field not in content:
            return False

        start = record.start_offset
        end = record.end_offset

        if (
            type(start) is not int
            or type(end) is not int
        ):
            return False

        current = content[record.field]

        if not 0 <= start < end <= len(current):
            return False

        if not isinstance(record.original, str):
            return False

        if not isinstance(record.replacement, str):
            return False

        if not record.original.strip():
            return False

        if not record.replacement.strip():
            return False

        if record.original == record.replacement:
            return False

        if end - start != len(record.original):
            return False

        if current[start:end] != record.original:
            return False

        content[record.field] = (
            current[:start]
            + record.replacement
            + current[end:]
        )

    return (
        content["question"] == session.corrected_question
        and content["answer"] == session.corrected_answer
    )


def check_correction_idempotence(session):
    """Check whether another correction pass changes
    the session, without modifying the supplied session.
    """

    candidate = deepcopy(session)

    before = candidate.to_dict()

    candidate = apply_scientific_corrections(
        candidate
    )

    after = candidate.to_dict()

    return before == after


def _read_drafts(input_path):
    """Read and validate the input CSV."""

    with input_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as handle:

        reader = csv.DictReader(
            handle,
            strict=True,
        )

        headers = reader.fieldnames

        if not headers:
            raise ValueError(
                "Input CSV has no header."
            )

        if len(headers) != len(set(headers)):
            raise ValueError(
                "Input CSV contains duplicate columns."
            )

        if any(not name.strip() for name in headers):
            raise ValueError(
                "Input CSV contains an empty column name."
            )

        missing = [
            field
            for field in CorrectionSession.REQUIRED_FIELDS
            if field not in headers
        ]

        if missing:
            raise ValueError(
                "Missing required CSV columns: "
                + ", ".join(missing)
            )

        reserved_fields = {
            "original_question",
            "original_answer",
            "corrected_question",
            "corrected_answer",
            "correction_count",
            "has_corrections",
            "source_verified",
            "validation_status",
            "review_status",
            "corrections",
        }

        conflicts = reserved_fields.intersection(
            headers
        )

        if conflicts:
            raise ValueError(
                "Input contains reserved report fields: "
                + ", ".join(sorted(conflicts))
            )

        drafts = []
        seen_ids = set()

        for row in reader:

            if None in row:
                raise ValueError(
                    f"Extra CSV values at line "
                    f"{reader.line_num}."
                )

            if any(
                value is None
                for value in row.values()
            ):
                raise ValueError(
                    f"Missing CSV values at line "
                    f"{reader.line_num}."
                )

            draft_id = row["draft_id"]

            if not draft_id.strip():
                raise ValueError(
                    f"Empty draft ID at line "
                    f"{reader.line_num}."
                )

            if draft_id in seen_ids:
                raise ValueError(
                    f"Duplicate draft ID: {draft_id}"
                )

            seen_ids.add(draft_id)

            if (
                row["question_language"]
                not in CorrectionSession.SUPPORTED_LANGUAGES
            ):
                raise ValueError(
                    "Unsupported language: "
                    + row["question_language"]
                )

            drafts.append(row)

    return drafts


def _validate_output_paths(
    input_path,
    output_dir,
):
    """Prevent report files from overwriting input data."""

    resolved_input = input_path.resolve()

    if output_dir.exists() and not output_dir.is_dir():
        raise ValueError(
            "Output path must be a directory."
        )

    for filename in OUTPUT_FILES:

        target = output_dir / filename

        if target.resolve() == resolved_input:
            raise ValueError(
                "Report output would overwrite input: "
                + str(target)
            )

        if target.exists():

            if not target.is_file():
                raise ValueError(
                    "Invalid report output path: "
                    + str(target)
                )

            if target.samefile(input_path):
                raise ValueError(
                    "Report output refers to input file: "
                    + str(target)
                )

        if target.is_symlink():
            raise ValueError(
                "Symbolic-link report output is not allowed: "
                + str(target)
            )


def _source_metadata(draft):
    """Return source-identifying fields."""

    return {
        field: draft[field]
        for field in SOURCE_METADATA_FIELDS
    }


def _write_jsonl(path, rows):
    """Write one Unicode JSON object per line."""

    with path.open(
        "w",
        encoding="utf-8",
        newline="\n",
    ) as handle:

        for row in rows:
            handle.write(_json_text(row) + "\n")


def _write_csv(path, fields, rows):
    """Write a UTF-8 CSV with spreadsheet compatibility."""

    with path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as handle:

        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
        )

        writer.writeheader()
        writer.writerows(rows)


def _write_json(path, value):
    """Write a deterministic JSON summary."""

    with path.open(
        "w",
        encoding="utf-8",
        newline="\n",
    ) as handle:

        json.dump(
            value,
            handle,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )

        handle.write("\n")


def _new_quality_summary():
    """Create an empty quality statistics structure."""

    return {
        "evaluated_drafts": 0,
        "decisions_before": {},
        "decisions_after": {},
        "flags_before": {},
        "flags_after": {},
        "total_flags_before": 0,
        "total_flags_after": 0,
        "fewer_flags": 0,
        "more_flags": 0,
        "same_flag_count": 0,
        "flag_reduction_percent": 0.0,
    }


def build_correction_report(
    input_path,
    output_dir,
):
    """Build a scientific correction benchmark report.

    All supported drafts are exported.

    Quality comparisons are limited to affected
    Gujarati drafts.

    Audit replay and idempotence are checked for
    every correction session.

    The original input CSV is never intentionally
    modified.
    """

    input_path = Path(input_path)
    output_dir = Path(output_dir)

    if not input_path.is_file():
        raise FileNotFoundError(
            f"Input CSV not found: {input_path}"
        )

    _validate_output_paths(
        input_path,
        output_dir,
    )

    input_sha256_before = _file_sha256(
        input_path
    )

    drafts = _read_drafts(input_path)

    session_rows = []
    proposal_rows = []
    quality_rows = []

    drafts_by_language = Counter()
    affected_by_language = Counter()
    proposals_by_language = Counter()
    proposals_by_field = Counter()
    proposals_by_rule = Counter()

    decisions_before = Counter()
    decisions_after = Counter()
    flags_before = Counter()
    flags_after = Counter()

    quality = _new_quality_summary()

    integrity = {
        "input_sha256_before": input_sha256_before,
        "input_sha256_after": "",
        "input_unchanged": False,
        "original_content_mismatches": 0,
        "source_metadata_mismatches": 0,
        "original_field_mismatches": 0,
        "audit_replay_checked": 0,
        "audit_replay_failures": 0,
        "audit_replay_failed_drafts": [],
        "idempotence_checked": 0,
        "idempotence_failures": 0,
        "idempotence_failed_drafts": [],
    }

    affected_drafts = 0
    source_verified_proposals = 0

    for draft in drafts:

        session = apply_scientific_corrections(
            CorrectionSession(draft)
        )

        exported = session.to_dict()

        session_rows.append(exported)

        language = session.language

        drafts_by_language[language] += 1

        if (
            session.original_question
            != draft["question"]
            or session.original_answer
            != draft["answer"]
        ):
            integrity[
                "original_content_mismatches"
            ] += 1

        metadata = _source_metadata(draft)

        session_metadata = {
            "draft_id": session.draft_id,
            "question_language": session.language,
            "question_type": session.question_type,
            "source_filename": session.source_filename,
            "source_sha256": session.source_sha256,
            "page_number": session.page_number,
            "source_excerpt": session.source_excerpt,
        }

        if (
            session_metadata != metadata
            or any(
                exported.get(field) != value
                for field, value in metadata.items()
            )
        ):
            integrity[
                "source_metadata_mismatches"
            ] += 1

        if any(
            exported.get(field) != value
            for field, value in draft.items()
        ):
            integrity[
                "original_field_mismatches"
            ] += 1

        integrity["audit_replay_checked"] += 1

        if not replay_correction_history(session):

            integrity["audit_replay_failures"] += 1

            integrity[
                "audit_replay_failed_drafts"
            ].append(session.draft_id)

        integrity["idempotence_checked"] += 1

        if not check_correction_idempotence(session):

            integrity["idempotence_failures"] += 1

            integrity[
                "idempotence_failed_drafts"
            ].append(session.draft_id)

        if not session.has_corrections:
            continue

        affected_drafts += 1

        affected_by_language[language] += 1

        for record in session.records:

            rule_id = _rule_id(record.reason)

            proposals_by_language[language] += 1
            proposals_by_field[record.field] += 1
            proposals_by_rule[rule_id] += 1

            if record.source_verified:
                source_verified_proposals += 1

            proposal_rows.append({
                **metadata,
                "sequence": record.sequence,
                "field": record.field,
                "original": record.original,
                "replacement": record.replacement,
                "start_offset": record.start_offset,
                "end_offset": record.end_offset,
                "correction_type": record.correction_type,
                "method": record.method,
                "rule_id": rule_id,
                "reason": record.reason,
                "source_verified": record.source_verified,
                "review_status": session.review_status,
                "validation_status": session.validation_status,
            })

        if language != "guj":
            continue

        before = assess_gujarati_candidate(
            session.original_question,
            session.original_answer,
        )

        after = assess_gujarati_candidate(
            session.corrected_question,
            session.corrected_answer,
        )

        before_count = len(before.flags)
        after_count = len(after.flags)

        reduction = before_count - after_count

        quality["evaluated_drafts"] += 1

        decisions_before[before.decision] += 1
        decisions_after[after.decision] += 1

        flags_before.update(before.flags)
        flags_after.update(after.flags)

        quality["total_flags_before"] += before_count
        quality["total_flags_after"] += after_count

        if reduction > 0:
            quality["fewer_flags"] += 1

        elif reduction < 0:
            quality["more_flags"] += 1

        else:
            quality["same_flag_count"] += 1

        quality_rows.append({
            **metadata,
            "correction_count": len(session.records),
            "before_decision": before.decision,
            "after_decision": after.decision,
            "before_flags": _json_text(before.flags),
            "after_flags": _json_text(after.flags),
            "before_reasons": _json_text(before.reasons),
            "after_reasons": _json_text(after.reasons),
            "before_flag_count": before_count,
            "after_flag_count": after_count,
            "flag_count_reduction": reduction,
            "source_verified": session.source_verified,
            "review_status": session.review_status,
        })

    quality["decisions_before"] = dict(
        decisions_before
    )

    quality["decisions_after"] = dict(
        decisions_after
    )

    quality["flags_before"] = dict(flags_before)
    quality["flags_after"] = dict(flags_after)

    total_before = quality["total_flags_before"]
    total_after = quality["total_flags_after"]

    if total_before:

        quality["flag_reduction_percent"] = round(
            (total_before - total_after)
            / total_before
            * 100,
            2,
        )

    summary = {
        "total_drafts": len(drafts),
        "affected_drafts": affected_drafts,
        "unchanged_drafts": (
            len(drafts) - affected_drafts
        ),
        "total_proposals": len(proposal_rows),
        "source_verified_proposals": (
            source_verified_proposals
        ),
        "drafts_by_language": dict(
            drafts_by_language
        ),
        "affected_by_language": dict(
            affected_by_language
        ),
        "proposals_by_language": dict(
            proposals_by_language
        ),
        "proposals_by_field": dict(
            proposals_by_field
        ),
        "proposals_by_rule": dict(
            proposals_by_rule
        ),
        "quality": quality,
        "integrity": integrity,
        "quality_scope": (
            "Affected Gujarati drafts only"
        ),
        "source_verification_required": True,
        "limitations": [
            "Correction proposals require original "
            "source verification.",
            "Quality flag reduction is not a measured "
            "OCR accuracy improvement.",
            "Validator acceptance is not human approval.",
            "Hindi and English quality comparisons "
            "are not performed.",
        ],
    }

    # Confirm input integrity before writing reports.

    if _file_sha256(input_path) != input_sha256_before:
        raise RuntimeError(
            "Input CSV changed during benchmark processing."
        )

    _validate_output_paths(
        input_path,
        output_dir,
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    _write_jsonl(
        output_dir / "correction_sessions.jsonl",
        session_rows,
    )

    _write_csv(
        output_dir / "correction_proposals.csv",
        PROPOSAL_FIELDS,
        proposal_rows,
    )

    _write_csv(
        output_dir / "correction_quality.csv",
        QUALITY_FIELDS,
        quality_rows,
    )

    input_sha256_after = _file_sha256(
        input_path
    )

    integrity["input_sha256_after"] = (
        input_sha256_after
    )

    integrity["input_unchanged"] = (
        input_sha256_before == input_sha256_after
    )

    integrity["all_checks_passed"] = (
        integrity["input_unchanged"]
        and integrity["original_content_mismatches"] == 0
        and integrity["source_metadata_mismatches"] == 0
        and integrity["original_field_mismatches"] == 0
        and integrity["audit_replay_failures"] == 0
        and integrity["idempotence_failures"] == 0
    )

    _write_json(
        output_dir / "correction_summary.json",
        summary,
    )

    return summary


def main():
    """Command-line interface."""

    parser = argparse.ArgumentParser(
        description=(
            "Generate a source-preserving scientific "
            "correction benchmark report."
        )
    )

    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Original draft_questions.csv file.",
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="Directory for benchmark report files.",
    )

    args = parser.parse_args()

    try:

        summary = build_correction_report(
            args.input,
            args.output_dir,
        )

    except (
        OSError,
        ValueError,
        RuntimeError,
        csv.Error,
    ) as error:

        parser.exit(
            status=1,
            message=f"Benchmark failed: {error}\n",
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
    print("Report directory:", args.output_dir)

    if not summary["integrity"]["all_checks_passed"]:

        print(
            "WARNING: One or more integrity checks failed."
        )

        return 1

    print("All benchmark integrity checks passed.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
