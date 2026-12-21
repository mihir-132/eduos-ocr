"""Read-only data-loading foundation for the review dashboard.

This module discovers benchmark datasets and provides strict,
Unicode-safe readers for CSV, JSON and JSONL files.

It does not modify source files or execute OCR processing.
"""

from __future__ import annotations

import csv
import json
import math
import os

from pathlib import Path, PureWindowsPath
from typing import Any


# ============================================================
# Exceptions
# ============================================================


class ReviewDataError(ValueError):
    """Raised when review data cannot be safely loaded."""


# ============================================================
# Supported benchmark files
# ============================================================


SUPPORTED_DATA_FILES = {
    # Original question drafts
    "draft_questions.csv": "drafts",
    "older_version_drafts.csv": "historical_drafts",

    # OCR extraction and generation
    "pages.json": "pages",
    "issues.csv": "issues",
    "summary.json": "summary",
    "run_meta.json": "run_metadata",

    # Historical question comparisons
    "question_comparison.csv": "question_comparison",
    "filtered_questions.csv": "filtered_questions",
    "retained_questions.csv": "retained_questions",

    # Manual educational review
    "reason_quality_review.csv": "manual_review",
    "reason_quality_review_completed.csv": (
        "completed_manual_review"
    ),

    # Scientific notation review
    "scientific_review.csv": "scientific_review",

    # Scientific correction proposals
    "correction_sessions.jsonl": "correction_sessions",
    "correction_proposals.csv": "correction_proposals",
    "correction_quality.csv": "correction_quality",
    "correction_summary.json": "correction_summary",

    # Correction application modes
    "application_apply.jsonl": "application_apply",
    "application_propose.jsonl": "application_propose",
    "application_verified_without_approval.jsonl": (
        "application_verified"
    ),

    # Correction application reports
    "application_comparison.csv": "application_comparison",
    "application_corrections.csv": "application_corrections",
    "application_quality.csv": "application_quality",
    "application_summary.json": "application_summary",

    # Synthetic testing
    "synthetic_approval_tests.jsonl": (
        "synthetic_approval_tests"
    ),
}


# ============================================================
# File classification
# ============================================================


def classify_data_file(
    filename: str | Path,
) -> str | None:
    """Return the recognized data category for a filename.

    Unknown filenames return None.
    """

    name = PureWindowsPath(str(filename)).name.lower()

    return SUPPORTED_DATA_FILES.get(name)


# ============================================================
# Secure path handling
# ============================================================


def _resolve_dataset_root(
    root: str | Path,
) -> Path:
    """Resolve and validate the configured dataset root."""

    try:
        resolved = Path(root).resolve(strict=True)

        if not resolved.is_dir():
            raise ReviewDataError(
                f"Dataset root is not a directory: {root}"
            )

        return resolved

    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        if isinstance(exc, ReviewDataError):
            raise

        raise ReviewDataError(
            f"Invalid dataset root: {root}: {exc}"
        ) from exc


def resolve_data_path(
    root: str | Path,
    relative_path: str | Path,
) -> Path:
    """Resolve an existing file inside the permitted root.

    Absolute paths, parent traversal and paths resolving
    outside the configured dataset root are rejected.
    """

    root_path = _resolve_dataset_root(root)

    if not isinstance(relative_path, (str, Path)):
        raise ReviewDataError(
            "Data path must be a string or Path."
        )

    raw_path = str(relative_path)

    if not raw_path.strip():
        raise ReviewDataError(
            "Data path cannot be empty."
        )

    if "\x00" in raw_path:
        raise ReviewDataError(
            "Data path contains a null character."
        )

    # Recognize both Windows and POSIX path separators.
    normalized = raw_path.replace("\\", "/")

    windows_path = PureWindowsPath(raw_path)
    candidate_path = Path(normalized)

    if (
        candidate_path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or windows_path.root
    ):
        raise ReviewDataError(
            "Absolute data paths are not permitted."
        )

    if ".." in normalized.split("/"):
        raise ReviewDataError(
            "Parent-directory traversal is not permitted."
        )

    # Reject Windows alternate data streams and drive syntax.
    if ":" in normalized:
        raise ReviewDataError(
            "Colon characters are not permitted in data paths."
        )

    try:
        resolved = (
            root_path / candidate_path
        ).resolve(strict=True)

        if not resolved.is_relative_to(root_path):
            raise ReviewDataError(
                "Data path escapes the permitted dataset root."
            )

        if not resolved.is_file():
            raise ReviewDataError(
                f"Data path is not a file: {relative_path}"
            )

        return resolved

    except (OSError, RuntimeError, ValueError) as exc:
        if isinstance(exc, ReviewDataError):
            raise

        raise ReviewDataError(
            f"Unable to resolve data file: "
            f"{relative_path}: {exc}"
        ) from exc


# ============================================================
# Dataset discovery
# ============================================================


def discover_datasets(
    root: str | Path,
) -> list[dict[str, Any]]:
    """Discover directories containing recognized data files.

    The root dataset has the identifier ".".

    Nested dataset identifiers use forward slashes so they
    remain consistent across operating systems.

    Unrecognized files and empty directories are ignored.
    Discovery does not parse the contents of data files.
    """

    root_path = _resolve_dataset_root(root)

    datasets = []

    def handle_walk_error(error: OSError) -> None:
        raise ReviewDataError(
            f"Unable to inspect dataset directory: {error}"
        ) from error

    try:
        for current, directories, filenames in os.walk(
            root_path,
            topdown=True,
            onerror=handle_walk_error,
            followlinks=False,
        ):
            current_path = Path(current)

            # Do not traverse symbolic links or Windows
            # directory junctions.
            safe_directories = []

            for name in sorted(directories):
                directory = current_path / name

                if directory.is_symlink():
                    continue

                is_junction = getattr(
                    directory,
                    "is_junction",
                    None,
                )

                if is_junction and is_junction():
                    continue

                resolved_directory = directory.resolve(
                    strict=True
                )

                if not resolved_directory.is_relative_to(
                    root_path
                ):
                    continue

                safe_directories.append(name)

            directories[:] = safe_directories

            recognized_files = {}

            for filename in sorted(filenames):
                category = classify_data_file(filename)

                if category is None:
                    continue

                file_path = current_path / filename

                # Discovery excludes symbolic-link files.
                if file_path.is_symlink():
                    continue

                relative_file = file_path.relative_to(
                    root_path
                ).as_posix()

                resolved_file = resolve_data_path(
                    root_path,
                    relative_file,
                )

                recognized_files[filename] = {
                    "category": category,
                    "relative_path": relative_file,
                    "format": resolved_file.suffix.lower().lstrip(
                        "."
                    ),
                    "size_bytes": resolved_file.stat().st_size,
                }

            if not recognized_files:
                continue

            relative_directory = current_path.relative_to(
                root_path
            )

            dataset_id = relative_directory.as_posix()

            dataset_name = (
                "Root dataset"
                if dataset_id == "."
                else current_path.name
            )

            datasets.append({
                "dataset_id": dataset_id,
                "name": dataset_name,
                "files": recognized_files,
                "file_count": len(recognized_files),
                "size_bytes": sum(
                    info["size_bytes"]
                    for info in recognized_files.values()
                ),
            })

    except (OSError, RuntimeError, ValueError) as exc:
        if isinstance(exc, ReviewDataError):
            raise

        raise ReviewDataError(
            f"Dataset discovery failed: {exc}"
        ) from exc

    return sorted(
        datasets,
        key=lambda dataset: dataset["dataset_id"],
    )


# ============================================================
# Strict CSV reader
# ============================================================


def read_csv_records(
    path: str | Path,
) -> list[dict[str, str]]:
    """Read a UTF-8 CSV file with strict structural validation.

    A valid header-only file returns an empty list.

    Empty files, blank headers, duplicate headers and
    inconsistent record lengths are rejected.
    """

    file_path = Path(path)

    try:
        with file_path.open(
            "r",
            encoding="utf-8-sig",
            newline="",
        ) as file:

            reader = csv.reader(
                file,
                strict=True,
            )

            headers = next(reader, None)

            if not headers:
                raise ReviewDataError(
                    f"CSV file has no header: {file_path}"
                )

            if any(
                not header.strip()
                for header in headers
            ):
                raise ReviewDataError(
                    f"CSV contains a blank header: "
                    f"{file_path}"
                )

            if len(set(headers)) != len(headers):
                raise ReviewDataError(
                    f"CSV contains duplicate headers: "
                    f"{file_path}"
                )

            records = []

            for values in reader:

                # Ignore completely empty physical records.
                if not values:
                    continue

                if len(values) != len(headers):
                    raise ReviewDataError(
                        f"Invalid CSV record at line "
                        f"{reader.line_num} in {file_path}: "
                        f"expected {len(headers)} values, "
                        f"found {len(values)}."
                    )

                records.append(
                    dict(zip(headers, values))
                )

            return records

    except (OSError, UnicodeError, csv.Error) as exc:
        raise ReviewDataError(
            f"Unable to read CSV file {file_path}: {exc}"
        ) from exc


# ============================================================
# Strict JSON parsing helpers
# ============================================================


def _reject_duplicate_json_keys(
    pairs: list[tuple[str, Any]],
) -> dict[str, Any]:
    """Reject duplicate keys in JSON objects."""

    result = {}

    for key, value in pairs:

        if key in result:
            raise ReviewDataError(
                f"Duplicate JSON key: {key!r}"
            )

        result[key] = value

    return result


def _reject_json_constant(
    value: str,
) -> Any:
    """Reject NaN and Infinity JSON constants."""

    raise ReviewDataError(
        f"Non-finite JSON number is not permitted: {value}"
    )


def _parse_finite_float(
    value: str,
) -> float:
    """Parse a JSON float and reject numeric overflow."""

    number = float(value)

    if not math.isfinite(number):
        raise ReviewDataError(
            f"Non-finite JSON number is not permitted: {value}"
        )

    return number


def _parse_json(
    content: str,
) -> Any:
    """Parse JSON using strict duplicate and number checks."""

    return json.loads(
        content,
        object_pairs_hook=_reject_duplicate_json_keys,
        parse_constant=_reject_json_constant,
        parse_float=_parse_finite_float,
    )


# ============================================================
# Strict JSON reader
# ============================================================


def read_json_data(
    path: str | Path,
) -> Any:
    """Read a UTF-8 JSON file without altering its values.

    Duplicate keys, malformed JSON and non-finite numbers
    are rejected.

    Report-specific schema validation is performed separately.
    """

    file_path = Path(path)

    try:
        content = file_path.read_text(
            encoding="utf-8-sig"
        )

        return _parse_json(content)

    except (
        OSError,
        UnicodeError,
        ValueError,
        RecursionError,
    ) as exc:
        raise ReviewDataError(
            f"Unable to read JSON file {file_path}: {exc}"
        ) from exc


# ============================================================
# Strict JSONL reader
# ============================================================


def read_jsonl_records(
    path: str | Path,
) -> list[dict[str, Any]]:
    """Read a UTF-8 JSON Lines file.

    Each nonblank line must contain exactly one JSON object.

    An empty file returns an empty list. Malformed records
    cause the entire read operation to fail.
    """

    file_path = Path(path)

    records = []

    try:
        with file_path.open(
            "r",
            encoding="utf-8-sig",
        ) as file:

            for line_number, line in enumerate(
                file,
                start=1,
            ):

                if not line.strip():
                    continue

                try:
                    record = _parse_json(line)

                except (
                    ValueError,
                    RecursionError,
                ) as exc:
                    raise ReviewDataError(
                        f"Invalid JSONL record at line "
                        f"{line_number} in {file_path}: {exc}"
                    ) from exc

                if not isinstance(record, dict):
                    raise ReviewDataError(
                        f"JSONL record at line {line_number} "
                        f"in {file_path} must be an object."
                    )

                records.append(record)

        return records

    except (OSError, UnicodeError) as exc:
        raise ReviewDataError(
            f"Unable to read JSONL file {file_path}: {exc}"
        ) from exc

# ============================================================
# Record normalization helpers
# ============================================================


def normalize_boolean(
    value: Any,
) -> bool | None:
    """Normalize an explicitly represented Boolean value.

    True and False represent known Boolean states.
    None represents missing or unknown information.

    Numeric values and unsupported strings are rejected
    to prevent accidental verification claims.
    """

    if value is None:
        return None

    # Check the actual Boolean type rather than relying
    # on Python's truth-value conversion.
    if type(value) is bool:
        return value

    if isinstance(value, str):

        normalized = value.strip().casefold()

        if normalized in {
            "yes",
            "true",
            "1",
        }:
            return True

        if normalized in {
            "no",
            "false",
            "0",
        }:
            return False

        if normalized in {
            "",
            "unknown",
            "pending",
        }:
            return None

    raise ReviewDataError(
        f"Invalid Boolean value: {value!r}"
    )


# ============================================================
# Quality flag normalization
# ============================================================


def normalize_flags(
    value: Any,
) -> list[str]:
    """Normalize quality flags into an independent list.

    Supported representations:

    - None for missing flags.
    - Semicolon-separated strings from CSV files.
    - Lists of strings from JSON and JSONL files.

    Blank entries are removed. Duplicate flags are removed
    while preserving their first occurrence and original case.

    Unknown flag names are retained for future compatibility.
    The supplied value is never modified.
    """

    if value is None:
        return []

    if isinstance(value, str):
        entries = value.split(";")

    elif isinstance(value, list):
        entries = value

    else:
        raise ReviewDataError(
            f"Invalid flag representation: {value!r}"
        )

    normalized_flags: list[str] = []

    seen: set[str] = set()

    for entry in entries:

        if not isinstance(entry, str):
            raise ReviewDataError(
                f"Flag entries must be strings: {entry!r}"
            )

        flag = entry.strip()

        if not flag:
            continue

        if flag in seen:
            continue

        seen.add(flag)

        normalized_flags.append(flag)

    return normalized_flags


# ============================================================
# Physical page number normalization
# ============================================================


def normalize_page_number(
    value: Any,
    *,
    allow_zero: bool = False,
) -> int:
    """Normalize and validate a physical page number.

    Accepts actual integers and ASCII decimal strings.

    Positive integers are required by default. Zero may
    be explicitly permitted for file-level or run-level
    issue records.

    Boolean values, floating-point numbers, negative
    numbers and unsupported string formats are rejected.
    """

    if type(allow_zero) is not bool:
        raise ReviewDataError(
            "allow_zero must be a Boolean value."
        )

    if type(value) is int:

        page_number = value

    elif isinstance(value, str):

        normalized = value.strip()

        # Restrict page-number metadata to ASCII decimal
        # digits. Multilingual question and answer content
        # is not affected by this restriction.
        if (
            not normalized
            or not normalized.isascii()
            or not normalized.isdecimal()
        ):
            raise ReviewDataError(
                f"Invalid page number: {value!r}"
            )

        try:
            page_number = int(normalized)

        except ValueError as exc:
            raise ReviewDataError(
                f"Invalid page number: {value!r}"
            ) from exc

    else:
        raise ReviewDataError(
            f"Invalid page number: {value!r}"
        )

    minimum = 0 if allow_zero else 1

    if page_number < minimum:
        raise ReviewDataError(
            f"Page number must be at least {minimum}: "
            f"{value!r}"
        )

    return page_number

# ============================================================
# Draft record validation and normalization
# ============================================================

from copy import deepcopy

from eduos_ocr.io_utils import DRAFT_COLUMNS


DRAFT_REQUIRED_FIELDS = tuple(DRAFT_COLUMNS)


DRAFT_TEXT_FIELDS = tuple(
    field
    for field in DRAFT_REQUIRED_FIELDS
    if field not in {
        "page_number",
        "flags",
    }
)


DRAFT_NONEMPTY_FIELDS = (
    "draft_id",
    "status",
    "reuse_status",
    "question_language",
    "question_type",
    "source_filename",
    "source_sha256",
    "extraction_method",
    "rule_id",
    "reviewer_check",
)


SUPPORTED_DRAFT_LANGUAGES = frozenset({
    "eng",
    "hin",
    "guj",
})


_HEXADECIMAL_CHARACTERS = frozenset(
    "0123456789abcdefABCDEF"
)


# ============================================================
# Internal draft validation
# ============================================================


def _validate_draft_record(
    record: Any,
) -> None:
    """Validate the structural integrity of one draft.

    Structural validity is independent of educational
    quality. Incomplete or low-quality educational content
    remains available for inspection.

    The supplied record is never modified.
    """

    if not isinstance(record, dict):
        raise ReviewDataError(
            "Draft record must be a dictionary."
        )

    missing_fields = [
        field
        for field in DRAFT_REQUIRED_FIELDS
        if field not in record
    ]

    if missing_fields:
        raise ReviewDataError(
            "Draft record is missing required fields: "
            + ", ".join(missing_fields)
        )

    # Validate text fields without altering their contents.
    for field in DRAFT_TEXT_FIELDS:

        if not isinstance(record[field], str):
            raise ReviewDataError(
                f"Draft field {field!r} must be a string."
            )

    # Essential metadata must contain meaningful values.
    for field in DRAFT_NONEMPTY_FIELDS:

        if not record[field].strip():
            raise ReviewDataError(
                f"Draft field {field!r} must not be blank."
            )

    # Language codes are deliberately strict.
    language = record["question_language"]

    if language not in SUPPORTED_DRAFT_LANGUAGES:
        raise ReviewDataError(
            f"Unsupported draft language: {language!r}"
        )

    # Validate the representation of the source fingerprint.
    source_hash = record["source_sha256"]

    if (
        len(source_hash) != 64
        or any(
            character not in _HEXADECIMAL_CHARACTERS
            for character in source_hash
        )
    ):
        raise ReviewDataError(
            "Draft source_sha256 must contain exactly "
            "64 hexadecimal characters."
        )

    # Drafts must refer to positive physical page numbers.
    normalize_page_number(
        record["page_number"]
    )

    # Validate both CSV and JSON flag representations.
    normalize_flags(
        record["flags"]
    )

    # Verification is optional and must never be inferred
    # from reviewer_check, status or reuse_status.
    if "source_verified" in record:

        normalize_boolean(
            record["source_verified"]
        )


# ============================================================
# Single draft normalization
# ============================================================


def normalize_draft_record(
    record: Any,
) -> dict[str, Any]:
    """Return an independent, normalized draft record.

    Normalized fields:

    - page_number: positive integer.
    - flags: independent list of unique strings.
    - source_sha256: lowercase hexadecimal string.
    - source_verified: True, False or None, when present.

    All other fields are preserved without modification,
    including unknown additional metadata.

    The original record is never modified.
    """

    _validate_draft_record(record)

    normalized = deepcopy(record)

    normalized["page_number"] = normalize_page_number(
        record["page_number"]
    )

    normalized["flags"] = normalize_flags(
        record["flags"]
    )

    normalized["source_sha256"] = (
        record["source_sha256"].lower()
    )

    if "source_verified" in record:

        normalized["source_verified"] = normalize_boolean(
            record["source_verified"]
        )

    return normalized


# ============================================================
# Draft collection validation
# ============================================================


def validate_draft_records(
    records: Any,
) -> None:
    """Validate a collection of question draft records.

    Requirements:

    - The collection must be a list.
    - Every entry must be a structurally valid draft.
    - Draft identities must be unique within the collection.

    Empty collections are permitted.

    Repeated educational content and multiple questions
    from the same physical source page are permitted.

    The supplied collection and its records are never
    modified.
    """

    if not isinstance(records, list):
        raise ReviewDataError(
            "Draft records must be supplied as a list."
        )

    seen_ids: set[str] = set()

    for index, record in enumerate(records, start=1):

        try:
            _validate_draft_record(record)

        except ReviewDataError as exc:
            raise ReviewDataError(
                f"Invalid draft record at position "
                f"{index}: {exc}"
            ) from exc

        draft_id = record["draft_id"]

        if draft_id in seen_ids:
            raise ReviewDataError(
                f"Duplicate draft identity at position "
                f"{index}: {draft_id!r}"
            )

        seen_ids.add(draft_id)

# ============================================================
# Correction record and session validation
# ============================================================

from dataclasses import fields

from eduos_ocr.correction import (
    CorrectionRecord,
    CorrectionSession,
)


CORRECTION_RECORD_REQUIRED_FIELDS = tuple(
    field.name
    for field in fields(CorrectionRecord)
)


CORRECTION_SESSION_REQUIRED_FIELDS = (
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
)


CORRECTION_TEXT_FIELDS = (
    "original",
    "replacement",
    "correction_type",
    "method",
    "reason",
)


CORRECTION_CONTENT_FIELDS = (
    "original_question",
    "original_answer",
    "corrected_question",
    "corrected_answer",
)


SUPPORTED_CORRECTION_FIELDS = frozenset({
    "question",
    "answer",
})


# ============================================================
# Individual correction record validation
# ============================================================


def validate_correction_record(
    record: Any,
) -> None:
    """Validate one stored correction record.

    This function checks structural validity only.
    It does not establish scientific correctness or
    independently verify the original source.

    The supplied record is never modified.
    """

    if not isinstance(record, dict):
        raise ReviewDataError(
            "Correction record must be a dictionary."
        )

    missing_fields = [
        field
        for field in CORRECTION_RECORD_REQUIRED_FIELDS
        if field not in record
    ]

    if missing_fields:
        raise ReviewDataError(
            "Correction record is missing required fields: "
            + ", ".join(missing_fields)
        )

    field = record["field"]

    if (
        not isinstance(field, str)
        or field not in SUPPORTED_CORRECTION_FIELDS
    ):
        raise ReviewDataError(
            f"Unsupported correction field: {field!r}"
        )

    # Correction text and metadata must be nonblank.
    for field in CORRECTION_TEXT_FIELDS:

        value = record[field]

        if (
            not isinstance(value, str)
            or not value.strip()
        ):
            raise ReviewDataError(
                f"Correction field {field!r} must be "
                "a nonblank string."
            )

    original = record["original"]

    replacement = record["replacement"]

    if original == replacement:
        raise ReviewDataError(
            "Correction replacement must differ "
            "from the original expression."
        )

    # Native integers are required for JSONL history.
    # Boolean values must not be accepted as integers.
    sequence = record["sequence"]

    if type(sequence) is not int or sequence < 1:
        raise ReviewDataError(
            "Correction sequence must be a positive "
            "integer."
        )

    for field in (
        "start_offset",
        "end_offset",
    ):

        value = record[field]

        if type(value) is not int or value < 0:
            raise ReviewDataError(
                f"Correction field {field!r} must be "
                "a nonnegative integer."
            )

    start = record["start_offset"]

    end = record["end_offset"]

    if end <= start:
        raise ReviewDataError(
            "Correction end_offset must be greater "
            "than start_offset."
        )

    if end - start != len(original):
        raise ReviewDataError(
            "Correction span length does not match "
            "the original expression length."
        )

    # Individual records may structurally contain either
    # Boolean state. Session-specific rules are enforced
    # separately.
    if type(record["source_verified"]) is not bool:
        raise ReviewDataError(
            "Correction source_verified must be "
            "a native Boolean."
        )


# ============================================================
# Sequential correction history replay
# ============================================================


def replay_correction_history(
    original_question: Any,
    original_answer: Any,
    corrections: Any,
) -> tuple[str, str]:
    """Replay saved corrections in their recorded order.

    Offsets refer to the evolving question or answer,
    using Python Unicode character positions.

    Replay operates on an independent in-memory
    CorrectionSession and never modifies stored data.
    """

    if not isinstance(original_question, str):
        raise ReviewDataError(
            "Original question must be a string."
        )

    if not isinstance(original_answer, str):
        raise ReviewDataError(
            "Original answer must be a string."
        )

    if not isinstance(corrections, list):
        raise ReviewDataError(
            "Correction history must be a list."
        )

    # This temporary draft exists only to reuse the
    # correction framework's replacement safeguards.
    # Its placeholder metadata is never exported.
    replay_draft = {
        "draft_id": "DASHBOARD-INTERNAL-REPLAY",
        "question_language": "eng",
        "question_type": "qa",
        "question": original_question,
        "answer": original_answer,
        "source_filename": "internal_replay.pdf",
        "source_sha256": "0" * 64,
        "page_number": 1,
        "source_excerpt": "",
    }

    try:
        session = CorrectionSession(replay_draft)

    except (ValueError, TypeError) as exc:
        raise ReviewDataError(
            f"Unable to initialize correction replay: {exc}"
        ) from exc

    for index, record in enumerate(
        corrections,
        start=1,
    ):

        try:
            validate_correction_record(record)

            if record["sequence"] != index:
                raise ReviewDataError(
                    f"Expected correction sequence {index}, "
                    f"received {record['sequence']}."
                )

            field = record["field"]

            if field == "question":
                current_text = session.corrected_question

            else:
                current_text = session.corrected_answer

            start = record["start_offset"]

            end = record["end_offset"]

            if end > len(current_text):
                raise ReviewDataError(
                    "Correction offsets exceed the "
                    "current content length."
                )

            if current_text[start:end] != record["original"]:
                raise ReviewDataError(
                    "Correction original expression does "
                    "not match the current content."
                )

            expected_text = (
                current_text[:start]
                + record["replacement"]
                + current_text[end:]
            )

            # Reuse the existing production correction
            # framework instead of maintaining a separate
            # replacement implementation.
            session.propose_at(
                field=field,
                start_offset=start,
                end_offset=end,
                original=record["original"],
                replacement=record["replacement"],
                correction_type=record["correction_type"],
                method=record["method"],
                reason=record["reason"],
            )

            if field == "question":
                actual_text = session.corrected_question

            else:
                actual_text = session.corrected_answer

            if actual_text != expected_text:
                raise ReviewDataError(
                    "Correction framework did not produce "
                    "the expected replacement."
                )

        except (ValueError, TypeError) as exc:
            raise ReviewDataError(
                f"Invalid correction at position "
                f"{index}: {exc}"
            ) from exc

    return (
        session.corrected_question,
        session.corrected_answer,
    )


# ============================================================
# Complete correction session validation
# ============================================================


def validate_correction_session(
    record: Any,
) -> None:
    """Validate an ordinary, unapplied correction session.

    Application records and approved correction records
    require separate validation.

    This function verifies internal correction history
    consistency without establishing source accuracy.
    """

    _validate_draft_record(record)

    missing_fields = [
        field
        for field in CORRECTION_SESSION_REQUIRED_FIELDS
        if field not in record
    ]

    if missing_fields:
        raise ReviewDataError(
            "Correction session is missing required fields: "
            + ", ".join(missing_fields)
        )

    # Original and corrected content must remain strings.
    for field in CORRECTION_CONTENT_FIELDS:

        if not isinstance(record[field], str):
            raise ReviewDataError(
                f"Correction session field {field!r} "
                "must be a string."
            )

    # Ordinary sessions must preserve original content
    # in the base question and answer fields.
    if record["question"] != record["original_question"]:
        raise ReviewDataError(
            "Correction session question does not "
            "match the original question."
        )

    if record["answer"] != record["original_answer"]:
        raise ReviewDataError(
            "Correction session answer does not "
            "match the original answer."
        )

    count = record["correction_count"]

    if type(count) is not int or count < 0:
        raise ReviewDataError(
            "Correction count must be a nonnegative "
            "integer."
        )

    corrections = record["corrections"]

    if not isinstance(corrections, list):
        raise ReviewDataError(
            "Correction session history must be a list."
        )

    if count != len(corrections):
        raise ReviewDataError(
            "Correction count does not match "
            "the correction history length."
        )

    has_corrections = record["has_corrections"]

    if type(has_corrections) is not bool:
        raise ReviewDataError(
            "has_corrections must be a native Boolean."
        )

    if has_corrections != (count > 0):
        raise ReviewDataError(
            "has_corrections does not agree with "
            "the correction count."
        )

    # Ordinary correction sessions are proposals.
    # They must not claim completed source verification
    # or approved review status.
    if record["source_verified"] is not False:
        raise ReviewDataError(
            "Ordinary correction sessions must have "
            "source_verified=False."
        )

    if record["review_status"] != "Pending":
        raise ReviewDataError(
            "Ordinary correction sessions must have "
            "review_status='Pending'."
        )

    if record["validation_status"] != "Not validated":
        raise ReviewDataError(
            "Ordinary correction sessions must have "
            "validation_status='Not validated'."
        )

    # Nested correction records must also remain
    # explicitly unverified.
    for index, correction in enumerate(
        corrections,
        start=1,
    ):

        try:
            validate_correction_record(correction)

            if correction["source_verified"] is not False:
                raise ReviewDataError(
                    "Ordinary session corrections must "
                    "remain source-unverified."
                )

        except ReviewDataError as exc:
            raise ReviewDataError(
                f"Invalid nested correction at "
                f"position {index}: {exc}"
            ) from exc

    # Replay the complete history from the original text.
    replayed_question, replayed_answer = (
        replay_correction_history(
            record["original_question"],
            record["original_answer"],
            corrections,
        )
    )

    if replayed_question != record["corrected_question"]:
        raise ReviewDataError(
            "Correction history replay does not match "
            "the recorded corrected question."
        )

    if replayed_answer != record["corrected_answer"]:
        raise ReviewDataError(
            "Correction history replay does not match "
            "the recorded corrected answer."
        )


# ============================================================
# Correction session normalization
# ============================================================


def normalize_correction_session(
    record: Any,
) -> dict[str, Any]:
    """Return an independent normalized correction session.

    Base draft metadata is normalized using the existing
    draft normalizer.

    Correction history, original content, corrected
    content and additional metadata remain unchanged.

    The original session is never modified.
    """

    validate_correction_session(record)

    normalized = normalize_draft_record(record)

    return normalized


# ============================================================
# Correction session collection validation
# ============================================================


def validate_correction_sessions(
    records: Any,
) -> None:
    """Validate a collection of ordinary correction sessions.

    Each session must be structurally valid and contain
    a consistent correction history.

    Draft identities must be unique within the collection.

    Empty collections are permitted.
    """

    if not isinstance(records, list):
        raise ReviewDataError(
            "Correction sessions must be supplied "
            "as a list."
        )

    seen_ids: set[str] = set()

    for index, record in enumerate(
        records,
        start=1,
    ):

        try:
            validate_correction_session(record)

        except ReviewDataError as exc:
            raise ReviewDataError(
                f"Invalid correction session at "
                f"position {index}: {exc}"
            ) from exc

        draft_id = record["draft_id"]

        if draft_id in seen_ids:
            raise ReviewDataError(
                f"Duplicate correction session identity "
                f"at position {index}: {draft_id!r}"
            )

        seen_ids.add(draft_id)


# ==================================================
# Correction application record validation
# ==================================================

from collections import Counter

from eduos_ocr.correction_application import (
    APPLICATION_FIELDS,
    SUPPORTED_APPLICATION_MODES,
    QUALITY_DECISION_RANK,
    REQUIRED_APPROVAL_FIELDS,
    ALLOWED_APPROVAL_FIELDS,
    correction_fingerprint,
)


APPLICATION_REQUIRED_FIELDS = tuple(APPLICATION_FIELDS)

APPLICATION_MODE_STATUSES = {
    "propose": frozenset({
        "Unchanged",
        "Proposed",
    }),
    "apply": frozenset({
        "Unchanged",
        "Blocked",
        "Applied",
    }),
    "verified": frozenset({
        "Unchanged",
        "Blocked",
        "Applied",
    }),
}

APPLICATION_VALIDATION_STATUSES = frozenset({
    "Not validated",
    "Failed",
    "Review required",
    "Passed",
})

APPLICATION_ELIGIBLE_VALIDATION_STATUSES = frozenset({
    "Review required",
    "Passed",
})

APPLICATION_QUALITY_DECISIONS = frozenset({
    "",
    "reject",
    "review",
    "accept",
})

_APPLICATION_HEX_CHARACTERS = frozenset(
    "0123456789abcdef"
)


# --------------------------------------------------
# Original correction session reconstruction
# --------------------------------------------------


def _reconstruct_application_session(
    record: dict,
) -> CorrectionSession:
    """Reconstruct the original session without changing input."""

    original_draft = {
        key: deepcopy(value)
        for key, value in record.items()
        if key not in APPLICATION_REQUIRED_FIELDS
    }

    original_draft["question"] = record["original_question"]
    original_draft["answer"] = record["original_answer"]

    try:
        session = CorrectionSession(original_draft)

        for correction in record["corrections"]:
            session.propose_at(
                field=correction["field"],
                start_offset=correction["start_offset"],
                end_offset=correction["end_offset"],
                original=correction["original"],
                replacement=correction["replacement"],
                correction_type=correction["correction_type"],
                method=correction["method"],
                reason=correction["reason"],
            )

    except (ValueError, TypeError, KeyError) as exc:
        raise ReviewDataError(
            "Application session reconstruction failed: "
            + str(exc)
        ) from exc

    if session.corrected_question != record["corrected_question"]:
        raise ReviewDataError(
            "Reconstructed question does not match "
            "the stored corrected question."
        )

    if session.corrected_answer != record["corrected_answer"]:
        raise ReviewDataError(
            "Reconstructed answer does not match "
            "the stored corrected answer."
        )

    return session


# --------------------------------------------------
# Fingerprint integrity
# --------------------------------------------------


def _validate_application_fingerprint(
    record: dict,
    session: CorrectionSession,
) -> None:
    """Verify the fingerprint against the original session."""

    fingerprint = record["correction_fingerprint"]

    if (
        type(fingerprint) is not str
        or len(fingerprint) != 64
        or any(
            character not in _APPLICATION_HEX_CHARACTERS
            for character in fingerprint
        )
    ):
        raise ReviewDataError(
            "Invalid correction fingerprint format."
        )

    try:
        exported = session.to_dict()

        if exported["corrections"] != record["corrections"]:
            raise ReviewDataError(
                "Stored correction history differs from "
                "the reconstructed fingerprint history."
            )

        expected = correction_fingerprint(session)

    except ReviewDataError:
        raise

    except (
        ValueError,
        TypeError,
        RuntimeError,
        UnicodeError,
        OverflowError,
        RecursionError,
    ) as exc:
        raise ReviewDataError(
            "Correction fingerprint calculation failed: "
            + str(exc)
        ) from exc

    if fingerprint != expected:
        raise ReviewDataError(
            "Correction fingerprint does not match "
            "the original draft and correction history."
        )


# --------------------------------------------------
# Stored quality metadata validation
# --------------------------------------------------


def _validate_application_quality(
    record: dict,
) -> None:
    """Validate historical quality metadata without rerunning OCR."""

    validation_status = record["validation_status"]

    if (
        not isinstance(validation_status, str)
        or validation_status not in APPLICATION_VALIDATION_STATUSES
    ):
        raise ReviewDataError(
            "Unsupported application validation status."
        )

    for field in (
        "quality_decision_before",
        "quality_decision_after",
    ):
        value = record[field]

        if (
            not isinstance(value, str)
            or value not in APPLICATION_QUALITY_DECISIONS
        ):
            raise ReviewDataError(
                f"Invalid application quality decision: {field}"
            )

    for field in (
        "quality_flags_before",
        "quality_flags_after",
    ):
        flags = record[field]

        if not isinstance(flags, list):
            raise ReviewDataError(
                f"Application quality flags must be a list: {field}"
            )

        for flag in flags:
            if (
                not isinstance(flag, str)
                or not flag.strip()
            ):
                raise ReviewDataError(
                    f"Invalid application quality flag: {field}"
                )

    before = record["quality_decision_before"]
    after = record["quality_decision_after"]

    before_flags = record["quality_flags_before"]
    after_flags = record["quality_flags_after"]

    if not record["has_corrections"]:
        if validation_status != "Not validated":
            raise ReviewDataError(
                "Unchanged sessions must not claim "
                "correction quality validation."
            )

    if validation_status == "Not validated":
        if (
            before != ""
            or after != ""
            or before_flags
            or after_flags
        ):
            raise ReviewDataError(
                "Unevaluated sessions must not contain "
                "quality decisions or quality flags."
            )

    else:
        if (
            before not in QUALITY_DECISION_RANK
            or after not in QUALITY_DECISION_RANK
        ):
            raise ReviewDataError(
                "Evaluated sessions require complete "
                "before and after quality decisions."
            )

    if (
        record["application_status"] == "Applied"
        and validation_status
        not in APPLICATION_ELIGIBLE_VALIDATION_STATUSES
    ):
        raise ReviewDataError(
            "Applied corrections require an eligible "
            "quality validation status."
        )

    if validation_status in APPLICATION_ELIGIBLE_VALIDATION_STATUSES:

        if after == "reject":
            raise ReviewDataError(
                "Eligible corrected content cannot be rejected."
            )

        if (
            QUALITY_DECISION_RANK[after]
            < QUALITY_DECISION_RANK[before]
        ):
            raise ReviewDataError(
                "Eligible corrections cannot deteriorate "
                "the quality decision."
            )

        introduced_flags = (
            Counter(after_flags) - Counter(before_flags)
        )

        if introduced_flags:
            raise ReviewDataError(
                "Eligible corrections introduce new or "
                "additional quality flags."
            )

        expected_status = (
            "Passed"
            if after == "accept"
            else "Review required"
        )

        if validation_status != expected_status:
            raise ReviewDataError(
                "Validation status does not match "
                "the corrected quality decision."
            )


# --------------------------------------------------
# Independent approval validation
# --------------------------------------------------


def _validate_application_approval(
    record: dict,
) -> None:
    """Validate approval metadata and verification consistency."""

    source_verified = record["source_verified"]
    review_status = record["review_status"]
    approval = record["approval"]

    if type(source_verified) is not bool:
        raise ReviewDataError(
            "Application source_verified must be a Boolean."
        )

    verified_application = (
        record["application_mode"] == "verified"
        and record["application_status"] == "Applied"
    )

    if not verified_application:

        if source_verified is not False:
            raise ReviewDataError(
                "Unapproved applications cannot claim "
                "source verification."
            )

        if review_status != "Pending":
            raise ReviewDataError(
                "Unapproved applications must retain "
                "Pending review status."
            )

        if approval is not None:
            raise ReviewDataError(
                "Unexpected independent approval metadata."
            )

        return

    if source_verified is not True:
        raise ReviewDataError(
            "Verified applications require explicit "
            "source verification."
        )

    if review_status != "Approved":
        raise ReviewDataError(
            "Verified applications require Approved review status."
        )

    if type(approval) is not dict:
        raise ReviewDataError(
            "Verified applications require an approval dictionary."
        )

    supplied_fields = set(approval)

    missing_fields = (
        REQUIRED_APPROVAL_FIELDS - supplied_fields
    )

    if missing_fields:
        raise ReviewDataError(
            "Missing required approval fields: "
            + ", ".join(sorted(missing_fields))
        )

    unexpected_fields = (
        supplied_fields - ALLOWED_APPROVAL_FIELDS
    )

    if unexpected_fields:
        raise ReviewDataError(
            "Unexpected independent approval fields."
        )

    if (
        type(approval["draft_id"]) is not str
        or not approval["draft_id"].strip()
        or approval["draft_id"] != record["draft_id"]
    ):
        raise ReviewDataError(
            "Approval draft ID does not match "
            "the application record."
        )

    if (
        type(approval["correction_fingerprint"]) is not str
        or approval["correction_fingerprint"]
        != record["correction_fingerprint"]
    ):
        raise ReviewDataError(
            "Approval fingerprint does not match "
            "the application record."
        )

    reviewer_id = approval["reviewer_id"]

    if (
        type(reviewer_id) is not str
        or not reviewer_id.strip()
    ):
        raise ReviewDataError(
            "Approval requires a non-empty reviewer identifier."
        )

    if approval["source_verified"] is not True:
        raise ReviewDataError(
            "Approval must explicitly confirm source verification."
        )

    if (
        type(approval["review_status"]) is not str
        or approval["review_status"] != "Approved"
    ):
        raise ReviewDataError(
            "Approval requires explicit Approved review status."
        )

    if "reviewer_notes" in approval:
        if type(approval["reviewer_notes"]) is not str:
            raise ReviewDataError(
                "Approval reviewer notes must be a string."
            )


# --------------------------------------------------
# Complete application record validation
# --------------------------------------------------


def validate_application_record(
    record: Any,
) -> None:
    """Validate a persisted correction application record."""

    _validate_draft_record(record)

    missing_fields = [
        field
        for field in APPLICATION_REQUIRED_FIELDS
        if field not in record
    ]

    if missing_fields:
        raise ReviewDataError(
            "Missing required application fields: "
            + ", ".join(missing_fields)
        )

    # Validate application mode and status.

    mode = record["application_mode"]

    if (
        not isinstance(mode, str)
        or mode not in SUPPORTED_APPLICATION_MODES
    ):
        raise ReviewDataError(
            "Unsupported correction application mode."
        )

    status = record["application_status"]

    if (
        not isinstance(status, str)
        or status not in APPLICATION_MODE_STATUSES[mode]
    ):
        raise ReviewDataError(
            "Application status is incompatible "
            "with the selected mode."
        )

    reason = record["application_reason"]

    if (
        not isinstance(reason, str)
        or not reason.strip()
    ):
        raise ReviewDataError(
            "Application reason must be a non-empty string."
        )

    # Validate original and proposed content.

    for field in (
        "original_question",
        "original_answer",
        "corrected_question",
        "corrected_answer",
    ):
        if not isinstance(record[field], str):
            raise ReviewDataError(
                f"Application content must be a string: {field}"
            )

    # Validate the underlying correction session separately.
    #
    # Application records may contain actually corrected
    # content and approved export metadata. Ordinary
    # correction sessions must retain original content
    # and pending, unverified review metadata.

    session_record = {
        key: deepcopy(value)
        for key, value in record.items()
        if (
            key not in APPLICATION_REQUIRED_FIELDS
            or key in CORRECTION_SESSION_REQUIRED_FIELDS
        )
    }

    session_record["question"] = record["original_question"]
    session_record["answer"] = record["original_answer"]

    session_record["source_verified"] = False
    session_record["review_status"] = "Pending"
    session_record["validation_status"] = "Not validated"

    validate_correction_session(session_record)

    correction_count = record["correction_count"]
    has_corrections = record["has_corrections"]

    # Enforce correction presence and application status.

    if status == "Unchanged" and has_corrections:
        raise ReviewDataError(
            "Unchanged application records cannot "
            "contain correction proposals."
        )

    if status != "Unchanged" and not has_corrections:
        raise ReviewDataError(
            "Application status requires correction proposals."
        )

    applied_count = record["applied_correction_count"]
    correction_applied = record["correction_applied"]

    if type(applied_count) is not int or applied_count < 0:
        raise ReviewDataError(
            "Applied correction count must be "
            "a non-negative integer."
        )

    if type(correction_applied) is not bool:
        raise ReviewDataError(
            "correction_applied must be a Boolean."
        )

    applied = status == "Applied"

    expected_count = correction_count if applied else 0

    if applied_count != expected_count:
        raise ReviewDataError(
            "Applied correction count is inconsistent "
            "with the application status."
        )

    if correction_applied is not applied:
        raise ReviewDataError(
            "Correction application indicator is inconsistent "
            "with the application status."
        )

    # Verify the actual exported content.

    expected_question = (
        record["corrected_question"]
        if applied
        else record["original_question"]
    )

    expected_answer = (
        record["corrected_answer"]
        if applied
        else record["original_answer"]
    )

    if record["question"] != expected_question:
        raise ReviewDataError(
            "Actual question does not match "
            "the expected application content."
        )

    if record["answer"] != expected_answer:
        raise ReviewDataError(
            "Actual answer does not match "
            "the expected application content."
        )

    # Reconstruct and verify the original fingerprint.

    session = _reconstruct_application_session(record)

    _validate_application_fingerprint(
        record,
        session,
    )

    # Validate historical quality and approval metadata.

    _validate_application_quality(record)
    _validate_application_approval(record)


# --------------------------------------------------
# Fingerprint-preserving normalization
# --------------------------------------------------


def normalize_application_record(
    record: Any,
) -> dict:
    """Return an independent, fingerprint-preserving record.

    Fingerprinted metadata must retain its original
    representation. Normalizing page numbers, draft flags
    or source hash capitalization could invalidate the
    stored correction fingerprint.

    Presentation-specific normalization must therefore
    occur separately from this authoritative record.
    """

    validate_application_record(record)

    return deepcopy(record)


# --------------------------------------------------
# Application collection validation
# --------------------------------------------------


def validate_application_records(
    records: Any,
) -> None:
    """Validate application records and mode-scoped identities."""

    if not isinstance(records, list):
        raise ReviewDataError(
            "Application records must be supplied as a list."
        )

    seen_identities = set()

    for index, record in enumerate(records, start=1):

        try:
            validate_application_record(record)

        except ReviewDataError as exc:
            raise ReviewDataError(
                f"Invalid application record at position "
                f"{index}: {exc}"
            ) from exc

        identity = (
            record["draft_id"],
            record["application_mode"],
        )

        if identity in seen_identities:
            raise ReviewDataError(
                "Duplicate application identity: "
                f"{identity[0]} / {identity[1]}"
            )

        seen_identities.add(identity)



# ==================================================
# OCR page record validation
# ==================================================

from eduos_ocr.io_utils import PAGE_FIELDS
from eduos_ocr.models import INFO, WARNING, ERROR


PAGE_REQUIRED_FIELDS = tuple(PAGE_FIELDS)

PAGE_ISSUE_REQUIRED_FIELDS = (
    "type",
    "severity",
    "detail",
)

SUPPORTED_PAGE_LANGUAGES = frozenset({
    "eng",
    "hin",
    "guj",
    "unknown",
})

SUPPORTED_ISSUE_SEVERITIES = frozenset({
    INFO,
    WARNING,
    ERROR,
})


# --------------------------------------------------
# Nested page issue validation
# --------------------------------------------------


def validate_page_issue(
    issue: Any,
) -> None:
    """Validate an individual nested OCR page issue."""

    if not isinstance(issue, dict):
        raise ReviewDataError(
            "Page issue must be a dictionary."
        )

    missing_fields = [
        field
        for field in PAGE_ISSUE_REQUIRED_FIELDS
        if field not in issue
    ]

    if missing_fields:
        raise ReviewDataError(
            "Missing required page issue fields: "
            + ", ".join(missing_fields)
        )

    issue_type = issue["type"]

    if (
        not isinstance(issue_type, str)
        or not issue_type.strip()
    ):
        raise ReviewDataError(
            "Page issue type must be a non-empty string."
        )

    severity = issue["severity"]

    if (
        not isinstance(severity, str)
        or severity not in SUPPORTED_ISSUE_SEVERITIES
    ):
        raise ReviewDataError(
            "Unsupported page issue severity."
        )

    detail = issue["detail"]

    if not isinstance(detail, str):
        raise ReviewDataError(
            "Page issue detail must be a string."
        )


# --------------------------------------------------
# Complete OCR page record validation
# --------------------------------------------------


def validate_page_record(
    record: Any,
) -> None:
    """Validate a persisted OCR page record."""

    if not isinstance(record, dict):
        raise ReviewDataError(
            "OCR page record must be a dictionary."
        )

    missing_fields = [
        field
        for field in PAGE_REQUIRED_FIELDS
        if field not in record
    ]

    if missing_fields:
        raise ReviewDataError(
            "Missing required OCR page fields: "
            + ", ".join(missing_fields)
        )

    # Validate source filename.

    source_filename = record["source_filename"]

    if (
        not isinstance(source_filename, str)
        or not source_filename.strip()
    ):
        raise ReviewDataError(
            "OCR page source filename must be "
            "a non-empty string."
        )

    # Validate source SHA-256 metadata.

    digest = record["sha256"]

    if (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(
            character not in _HEXADECIMAL_CHARACTERS
            for character in digest
        )
    ):
        raise ReviewDataError(
            "OCR page SHA-256 must contain exactly "
            "64 hexadecimal characters."
        )

    # Physical PDF page numbers must be positive.
    #
    # Page zero is reserved for file-level or
    # run-level issues, not OCR page records.

    normalize_page_number(
        record["page_number"],
        allow_zero=False,
    )

    # Validate the OCR language classification.

    language = record["language"]

    if (
        not isinstance(language, str)
        or language not in SUPPORTED_PAGE_LANGUAGES
    ):
        raise ReviewDataError(
            "Unsupported OCR page language."
        )

    # Preserve compatibility with historical and
    # future extraction methods.

    extraction_method = record["extraction_method"]

    if (
        not isinstance(extraction_method, str)
        or not extraction_method.strip()
    ):
        raise ReviewDataError(
            "OCR page extraction method must be "
            "a non-empty string."
        )

    # Empty OCR text is valid.
    #
    # Blank pages and failed extraction attempts
    # must remain available for diagnostic review.

    if not isinstance(record["text"], str):
        raise ReviewDataError(
            "OCR page text must be a string."
        )

    # Validate nested page issues.

    issues = record["issues"]

    if not isinstance(issues, list):
        raise ReviewDataError(
            "OCR page issues must be supplied as a list."
        )

    for index, issue in enumerate(issues, start=1):

        try:
            validate_page_issue(issue)

        except ReviewDataError as exc:
            raise ReviewDataError(
                f"Invalid nested page issue at position "
                f"{index}: {exc}"
            ) from exc


# --------------------------------------------------
# Non-destructive OCR page normalization
# --------------------------------------------------


def normalize_page_record(
    record: Any,
) -> dict:
    """Return an independent, normalized OCR page record.

    Only physical page numbering and source hash
    capitalization are standardized.

    OCR text, language, extraction method, nested
    issues and additional metadata remain unchanged.
    """

    validate_page_record(record)

    normalized = deepcopy(record)

    normalized["page_number"] = normalize_page_number(
        record["page_number"],
        allow_zero=False,
    )

    normalized["sha256"] = record["sha256"].lower()

    return normalized


# --------------------------------------------------
# OCR page collection validation
# --------------------------------------------------


def validate_page_records(
    records: Any,
) -> None:
    """Validate OCR page records and physical page identities."""

    if not isinstance(records, list):
        raise ReviewDataError(
            "OCR page records must be supplied as a list."
        )

    seen_identities = set()

    for index, record in enumerate(records, start=1):

        try:
            validate_page_record(record)

        except ReviewDataError as exc:
            raise ReviewDataError(
                f"Invalid OCR page record at position "
                f"{index}: {exc}"
            ) from exc

        identity = (
            record["source_filename"],
            record["sha256"].lower(),
            normalize_page_number(
                record["page_number"],
                allow_zero=False,
            ),
        )

        if identity in seen_identities:
            raise ReviewDataError(
                "Duplicate OCR page identity: "
                f"{identity[0]} / "
                f"{identity[1]} / "
                f"page {identity[2]}"
            )

        seen_identities.add(identity)


# ---------------------------------------------------------------------------
# Standalone issue record validation and normalization
# ---------------------------------------------------------------------------

from eduos_ocr.io_utils import ISSUE_COLUMNS


ISSUE_REQUIRED_FIELDS = tuple(ISSUE_COLUMNS)

SUPPORTED_ISSUE_STAGES = frozenset({
    "extraction",
    "generation",
    "run",
})

RUN_ISSUE_SOURCE_FILENAME = "(input set)"


def validate_issue_record(record: Any) -> None:
    """Validate one standalone issue without modifying its contents.

    Extraction issues may refer to an entire source file or a
    physical page.

    Generation issues must refer to a positive physical page.

    Run-level issues use the input-set marker, an empty source
    hash, and page number zero.

    Diagnostic descriptions and additional metadata are preserved.
    """

    if not isinstance(record, dict):
        raise ReviewDataError(
            "Standalone issue record must be a dictionary."
        )

    missing = [
        field
        for field in ISSUE_REQUIRED_FIELDS
        if field not in record
    ]

    if missing:
        raise ReviewDataError(
            "Standalone issue record is missing required fields: "
            + ", ".join(missing)
        )

    # Validate the processing stage.

    stage = record["stage"]

    if (
        not isinstance(stage, str)
        or stage not in SUPPORTED_ISSUE_STAGES
    ):
        raise ReviewDataError(
            "Unsupported standalone issue stage: "
            f"{stage!r}."
        )

    # Validate source filename metadata.

    filename = record["source_filename"]

    if (
        not isinstance(filename, str)
        or not filename.strip()
    ):
        raise ReviewDataError(
            "Issue source_filename must be a nonempty string."
        )

    # Validate physical page numbering.

    page_number = normalize_page_number(
        record["page_number"],
        allow_zero=(stage != "generation"),
    )

    # Validate stage-specific source metadata.

    digest = record["sha256"]

    if not isinstance(digest, str):
        raise ReviewDataError(
            "Issue sha256 must be a string."
        )

    if stage == "run":

        if filename != RUN_ISSUE_SOURCE_FILENAME:
            raise ReviewDataError(
                "Run-level issues must use "
                f"{RUN_ISSUE_SOURCE_FILENAME!r} "
                "as their source_filename."
            )

        if digest != "":
            raise ReviewDataError(
                "Run-level issues must have an empty sha256."
            )

        if page_number != 0:
            raise ReviewDataError(
                "Run-level issues must have page_number zero."
            )

    else:

        if filename == RUN_ISSUE_SOURCE_FILENAME:
            raise ReviewDataError(
                "Document-level issues cannot use the "
                "run-level source filename marker."
            )

        if (
            len(digest) != 64
            or any(
                character not in _HEXADECIMAL_CHARACTERS
                for character in digest
            )
        ):
            raise ReviewDataError(
                "Document-level issue sha256 must contain "
                "exactly 64 hexadecimal characters."
            )

    # Validate the diagnostic category.
    #
    # Issue types remain extensible because extraction and
    # generation rules may introduce new diagnostic categories.

    issue_type = record["issue_type"]

    if (
        not isinstance(issue_type, str)
        or not issue_type.strip()
    ):
        raise ReviewDataError(
            "Issue issue_type must be a nonempty string."
        )

    # Validate severity using the existing production constants.

    severity = record["severity"]

    if (
        not isinstance(severity, str)
        or severity not in SUPPORTED_ISSUE_SEVERITIES
    ):
        raise ReviewDataError(
            f"Unsupported issue severity: {severity!r}."
        )

    # Diagnostic text may be empty but must remain a string.
    #
    # Do not strip, replace, or otherwise modify diagnostic text.

    details = record["details"]

    if not isinstance(details, str):
        raise ReviewDataError(
            "Issue details must be a string."
        )

    # Validate resolution status.
    #
    # Informational issues use the production status "Info".
    # Warning and error statuses remain extensible to support
    # future review and resolution workflows.

    status = record["status"]

    if (
        not isinstance(status, str)
        or not status.strip()
    ):
        raise ReviewDataError(
            "Issue status must be a nonempty string."
        )

    if severity == INFO:

        if status != "Info":
            raise ReviewDataError(
                "Informational issues must have status 'Info'."
            )

    elif status == "Info":
        raise ReviewDataError(
            "Warning and error issues cannot have "
            "informational status 'Info'."
        )


def normalize_issue_record(
    record: Any,
) -> dict[str, Any]:
    """Return an independent, normalized standalone issue record.

    Only page_number and sha256 are standardized.

    All other fields, including diagnostic text, resolution
    status, and additional metadata, are preserved exactly.

    The original record is never modified.
    """

    validate_issue_record(record)

    normalized = deepcopy(record)

    normalized["page_number"] = normalize_page_number(
        normalized["page_number"],
        allow_zero=(
            normalized["stage"] != "generation"
        ),
    )

    normalized["sha256"] = normalized["sha256"].lower()

    return normalized


def validate_issue_records(records: Any) -> None:
    """Validate a collection of standalone issue records.

    Empty collections and repeated issue records are permitted.

    Standalone issues do not have a guaranteed unique identifier,
    so records must not be deduplicated or reordered.

    Validation does not modify the collection or its members.
    """

    if not isinstance(records, list):
        raise ReviewDataError(
            "Standalone issue collection must be a list."
        )

    for position, record in enumerate(records, start=1):

        try:
            validate_issue_record(record)

        except ReviewDataError as exc:
            raise ReviewDataError(
                "Invalid standalone issue record "
                f"at position {position}: {exc}"
            ) from exc

# ============================================================
# Manual review record validation and normalization
# ============================================================

MANUAL_REVIEW_ADDITIONAL_FIELDS = (
    "manual_review_status",
    "manual_issue_category",
    "manual_review_notes",
    "suggested_question",
    "suggested_answer",
    "source_verified",
)

MANUAL_REVIEW_REQUIRED_FIELDS = (
    DRAFT_REQUIRED_FIELDS + MANUAL_REVIEW_ADDITIONAL_FIELDS
)

SUPPORTED_MANUAL_REVIEW_STATUSES = frozenset(
    {
        "Pending",
        "Needs Correction",
        "Unsuitable",
        "Acceptable",
    }
)

MANUAL_REVIEW_TEXT_FIELDS = (
    "manual_review_status",
    "manual_issue_category",
    "manual_review_notes",
    "suggested_question",
    "suggested_answer",
)

MANUAL_REVIEW_ISSUE_STATUSES = frozenset(
    {
        "Needs Correction",
        "Unsuitable",
    }
)


def validate_manual_review_record(record: Any) -> None:
    """
    Validate a manual question review record.

    Manual review records contain the original draft fields
    together with review status, issue category, reviewer
    observations, optional suggested corrections, and recorded
    source verification.

    Manual review completion, question suitability, suggested
    corrections, and source verification are independent
    properties.

    Validation does not modify the supplied record, apply
    suggested corrections, authenticate reviewers, or verify
    the original source document.

    Raises:
        ReviewDataError: If the record violates the supported
            manual review data contract.
    """
    _validate_draft_record(record)

    missing_fields = [
        field
        for field in MANUAL_REVIEW_REQUIRED_FIELDS
        if field not in record
    ]

    if missing_fields:
        raise ReviewDataError(
            "Manual review record is missing required fields: "
            + ", ".join(missing_fields)
        )

    # Review-specific text fields must contain strings.
    # Empty strings remain valid where permitted by the
    # status-dependent rules below.

    for field in MANUAL_REVIEW_TEXT_FIELDS:
        if not isinstance(record[field], str):
            raise ReviewDataError(
                f"Manual review field '{field}' must be a string."
            )

    review_status = record["manual_review_status"]

    if review_status not in SUPPORTED_MANUAL_REVIEW_STATUSES:
        raise ReviewDataError(
            "Unsupported manual review status: "
            f"{review_status!r}."
        )

    issue_category = record["manual_issue_category"]
    review_notes = record["manual_review_notes"]

    # Pending reviews may contain preliminary observations
    # and suggested corrections, but their issue category
    # must remain exactly empty.

    if review_status == "Pending":
        if issue_category != "":
            raise ReviewDataError(
                "Pending manual reviews must have an empty "
                "manual_issue_category."
            )

    # Issue-bearing completed reviews require a nonblank
    # category. New categories are permitted, except for
    # the reserved 'none' category and its variants.

    elif review_status in MANUAL_REVIEW_ISSUE_STATUSES:
        if not issue_category.strip():
            raise ReviewDataError(
                f"Manual review status {review_status!r} "
                "requires a nonblank manual_issue_category."
            )

        if issue_category.strip().casefold() == "none":
            raise ReviewDataError(
                f"Manual review status {review_status!r} "
                "cannot use the reserved 'none' issue category."
            )

    # Acceptable reviews must use the exact reserved
    # category 'none'.

    elif review_status == "Acceptable":
        if issue_category != "none":
            raise ReviewDataError(
                "Acceptable manual reviews must use "
                "manual_issue_category='none'."
            )

    # Every completed review requires a meaningful
    # reviewer observation.

    if review_status != "Pending":
        if not review_notes.strip():
            raise ReviewDataError(
                "Completed manual reviews require nonblank "
                "manual_review_notes."
            )

    # Source verification is independent of manual review
    # status and question suitability.
    #
    # Supported values normalize to True, False, or None.
    # This validates the representation only and does not
    # establish that a source was actually inspected.

    try:
        normalize_boolean(record["source_verified"])
    except ReviewDataError as exc:
        raise ReviewDataError(
            "Invalid manual review source_verified value: "
            f"{exc}"
        ) from exc

    # Suggested question and answer fields are optional
    # replacement content. Their string types have already
    # been validated above.
    #
    # They are never automatically applied to the original
    # question or answer.


def normalize_manual_review_record(
    record: Any,
) -> dict[str, Any]:
    """
    Return an independent normalized manual review record.

    Normalization standardizes the existing base draft
    fields:

        - page_number
        - source_sha256
        - flags
        - source_verified

    Original question and answer content, review status,
    issue category, review notes, suggested corrections,
    and additional metadata are preserved.

    The supplied record is never modified.

    Raises:
        ReviewDataError: If the record is invalid.
    """
    validate_manual_review_record(record)

    normalized = normalize_draft_record(record)

    return normalized


def validate_manual_review_records(records: Any) -> None:
    """
    Validate a collection of manual review records.

    The collection must be a list. Empty collections,
    mixed review statuses, and unsorted records are valid.

    Draft identifiers must be unique within the supplied
    collection. The same draft identifier may appear in
    separate historical review datasets.

    Validation does not modify the collection or its
    individual records.

    Raises:
        ReviewDataError: If the collection contains an
            invalid record or duplicate draft identifier.
    """
    if not isinstance(records, list):
        raise ReviewDataError(
            "Manual review records must be provided as a list."
        )

    seen_draft_ids: set[str] = set()

    for position, record in enumerate(records, start=1):
        try:
            validate_manual_review_record(record)
        except ReviewDataError as exc:
            raise ReviewDataError(
                "Invalid manual review record at "
                f"position {position}: {exc}"
            ) from exc

        draft_id = record["draft_id"]

        if draft_id in seen_draft_ids:
            raise ReviewDataError(
                f"Duplicate manual review draft_id {draft_id!r} "
                f"at position {position}."
            )

        seen_draft_ids.add(draft_id)


# ============================================================
# End of manual review record validation and normalization
# ============================================================

# ============================================================
# Scientific review record validation
# ============================================================

SCIENTIFIC_REVIEW_REQUIRED_FIELDS = (
    "review_id",
    "draft_id",
    "source_filename",
    "source_sha256",
    "page_number",
    "question_language",
    "question_type",
    "rule_id",
    "affected_field",
    "suspicious_expression",
    "detection_reason",
    "detector_version",
    "question",
    "answer",
    "source_excerpt",
    "draft_flags",
    "review_status",
    "source_verified",
    "verified_notation",
    "reviewer_notes",
)


SCIENTIFIC_REVIEW_NONEMPTY_FIELDS = (
    "review_id",
    "draft_id",
    "source_filename",
    "source_sha256",
    "question_language",
    "question_type",
    "rule_id",
    "affected_field",
    "suspicious_expression",
    "detection_reason",
    "detector_version",
    "review_status",
)


SCIENTIFIC_REVIEW_TEXT_FIELDS = (
    SCIENTIFIC_REVIEW_NONEMPTY_FIELDS
    + (
        "question",
        "answer",
        "source_excerpt",
        "verified_notation",
        "reviewer_notes",
    )
)


SUPPORTED_SCIENTIFIC_REVIEW_FIELDS = frozenset({
    "question",
    "answer",
})


def validate_scientific_review_record(record: Any) -> None:
    """
    Validate an individual scientific review finding.

    Validation checks structural integrity, source metadata,
    scientific expression references and review metadata.

    It does not confirm scientific correctness or independently
    verify the original source document.

    The supplied record is never modified.
    """

    if not isinstance(record, dict):
        raise ReviewDataError(
            "Scientific review record must be a dictionary."
        )

    missing_fields = [
        field
        for field in SCIENTIFIC_REVIEW_REQUIRED_FIELDS
        if field not in record
    ]

    if missing_fields:
        raise ReviewDataError(
            "Scientific review record is missing required "
            "fields: " + ", ".join(missing_fields)
        )

    # Validate all fields that must contain strings.

    for field in SCIENTIFIC_REVIEW_TEXT_FIELDS:
        if not isinstance(record[field], str):
            raise ReviewDataError(
                f"Scientific review field '{field}' "
                "must be a string."
            )

    # Validate mandatory nonempty metadata.

    for field in SCIENTIFIC_REVIEW_NONEMPTY_FIELDS:
        if not record[field].strip():
            raise ReviewDataError(
                f"Scientific review field '{field}' "
                "must not be empty."
            )

    # Validate the source document fingerprint.

    digest = record["source_sha256"]

    if (
        len(digest) != 64
        or any(
            character not in _HEXADECIMAL_CHARACTERS
            for character in digest
        )
    ):
        raise ReviewDataError(
            "Scientific review source_sha256 must contain "
            "exactly 64 hexadecimal characters."
        )

    # Scientific findings must reference a physical source page.

    normalize_page_number(
        record["page_number"],
        allow_zero=False,
    )

    # Validate supported question languages.

    if (
        record["question_language"]
        not in SUPPORTED_DRAFT_LANGUAGES
    ):
        raise ReviewDataError(
            "Unsupported scientific review question language: "
            f"{record['question_language']!r}."
        )

    # Validate the affected educational content field.

    affected_field = record["affected_field"]

    if affected_field not in SUPPORTED_SCIENTIFIC_REVIEW_FIELDS:
        raise ReviewDataError(
            "Scientific review affected_field must be "
            "'question' or 'answer'."
        )

    # Confirm that the reported expression exists literally
    # within the specified affected field.

    expression = record["suspicious_expression"]
    affected_text = record[affected_field]

    if expression not in affected_text:
        raise ReviewDataError(
            "Scientific review suspicious_expression was "
            f"not found in the affected field "
            f"'{affected_field}'."
        )

    # Validate flags independently of scientific findings.
    # A detailed finding does not require a scientific flag.

    normalize_flags(record["draft_flags"])

    # Validate recorded source verification independently
    # of review status and verified notation.

    normalize_boolean(record["source_verified"])


def normalize_scientific_review_record(
    record: Any,
) -> dict[str, Any]:
    """
    Validate and normalize a scientific review finding.

    Only page_number, source_sha256, draft_flags and
    source_verified are normalized.

    Original educational content, scientific expressions,
    review metadata and additional fields are preserved.

    Returns an independent deep copy of the supplied record.
    """

    validate_scientific_review_record(record)

    normalized = deepcopy(record)

    normalized["page_number"] = normalize_page_number(
        record["page_number"],
        allow_zero=False,
    )

    normalized["source_sha256"] = (
        record["source_sha256"].lower()
    )

    normalized["draft_flags"] = normalize_flags(
        record["draft_flags"]
    )

    normalized["source_verified"] = normalize_boolean(
        record["source_verified"]
    )

    return normalized


def validate_scientific_review_records(
    records: Any,
) -> None:
    """
    Validate a collection of scientific review findings.

    Each review_id must be unique within the collection.

    Multiple findings may reference the same draft, provided
    their composite finding identities are different.

    The composite identity follows the production scientific
    review report generator:

        draft_id
        affected_field
        suspicious_expression
        detection_reason

    Separate historical collections may contain identical
    review identifiers and finding identities.

    The supplied collection is never modified.
    """

    if not isinstance(records, list):
        raise ReviewDataError(
            "Scientific review records must be a list."
        )

    seen_review_ids = set()
    seen_finding_identities = set()

    for position, record in enumerate(records, start=1):

        try:
            validate_scientific_review_record(record)

        except ReviewDataError as exc:
            raise ReviewDataError(
                "Invalid scientific review record at "
                f"position {position}: {exc}"
            ) from exc

        review_id = record["review_id"]

        if review_id in seen_review_ids:
            raise ReviewDataError(
                "Duplicate scientific review_id "
                f"{review_id!r} at position {position}."
            )

        finding_identity = (
            record["draft_id"],
            record["affected_field"],
            record["suspicious_expression"],
            record["detection_reason"],
        )

        if finding_identity in seen_finding_identities:
            raise ReviewDataError(
                "Duplicate scientific finding identity "
                f"at position {position}: "
                f"{finding_identity!r}."
            )

        seen_review_ids.add(review_id)
        seen_finding_identities.add(finding_identity)

# ============================================================
# Historical comparison report validation and normalization
# ============================================================

import re


COMPARISON_REQUIRED_FIELDS = (
    "comparison_status",
    "source_filename",
    "page_number",
    "old_question",
    "old_answer",
    "new_question",
    "new_answer",
    "old_rule_id",
    "new_rule_id",
    "old_flags",
    "new_flags",
)


COMPARISON_TEXT_FIELDS = (
    "comparison_status",
    "source_filename",
    "old_question",
    "old_answer",
    "new_question",
    "new_answer",
    "old_rule_id",
    "new_rule_id",
)


SUPPORTED_COMPARISON_STATUSES = frozenset({
    "Retained unchanged",
    "Retained, answer modified",
    "Removed",
    "New",
})


COMPARISON_REPORT_STATUSES = {
    "question_comparison": SUPPORTED_COMPARISON_STATUSES,
    "filtered_questions": frozenset({
        "Removed",
        "Retained, answer modified",
    }),
    "retained_questions": frozenset({
        "Retained unchanged",
        "Retained, answer modified",
    }),
}


# ------------------------------------------------------------
# Historical text matching
# ------------------------------------------------------------


def normalize_comparison_text(value: str) -> str:
    """
    Reproduce the historical comparison matching algorithm.

    This normalization is used only for comparison matching.
    It must never replace the original educational content.
    """
    if not isinstance(value, str):
        raise ReviewDataError(
            "Comparison text must be a string"
        )

    value = value.strip().lower()
    value = re.sub(r"\s+", " ", value)
    value = re.sub(r"[^\w\s]", "", value)

    return value


# ------------------------------------------------------------
# Represented and absent side validation
# ------------------------------------------------------------


def _validate_comparison_represented_side(
    record: dict,
    prefix: str,
) -> None:
    """
    Validate a side representing an existing draft.

    Answers may be empty because historical comparisons
    can include missing or recovered answers.
    """
    for suffix in ("question", "rule_id"):
        field = f"{prefix}_{suffix}"

        if not record[field].strip():
            raise ReviewDataError(
                f"Comparison field '{field}' "
                "must be nonempty"
            )


def _validate_comparison_absent_side(
    record: dict,
    prefix: str,
) -> None:
    """
    Validate the intentionally absent side of a comparison.
    """
    for suffix in ("question", "answer", "rule_id"):
        field = f"{prefix}_{suffix}"

        if record[field] != "":
            raise ReviewDataError(
                f"Comparison field '{field}' "
                "must be an empty string "
                "for an absent draft"
            )

    flags_field = f"{prefix}_flags"

    if normalize_flags(record[flags_field]):
        raise ReviewDataError(
            f"Comparison field '{flags_field}' "
            "must contain no flags "
            "for an absent draft"
        )


# ------------------------------------------------------------
# Individual comparison record validation
# ------------------------------------------------------------


def validate_comparison_record(record: Any) -> None:
    """
    Validate an individual historical comparison record.

    Validation preserves the historical comparison semantics
    and does not modify the supplied record.
    """
    if not isinstance(record, dict):
        raise ReviewDataError(
            "Comparison record must be a dictionary"
        )

    missing_fields = [
        field
        for field in COMPARISON_REQUIRED_FIELDS
        if field not in record
    ]

    if missing_fields:
        raise ReviewDataError(
            "Comparison record missing required fields: "
            + ", ".join(missing_fields)
        )

    for field in COMPARISON_TEXT_FIELDS:
        if not isinstance(record[field], str):
            raise ReviewDataError(
                f"Comparison field '{field}' "
                "must be a string"
            )

    status = record["comparison_status"]

    if status not in SUPPORTED_COMPARISON_STATUSES:
        raise ReviewDataError(
            f"Unsupported comparison status: {status!r}"
        )

    if not record["source_filename"].strip():
        raise ReviewDataError(
            "Comparison source_filename must be nonempty"
        )

    normalize_page_number(
        record["page_number"],
        allow_zero=False,
    )

    normalize_flags(record["old_flags"])
    normalize_flags(record["new_flags"])

    if status == "Removed":
        _validate_comparison_represented_side(
            record,
            "old",
        )

        _validate_comparison_absent_side(
            record,
            "new",
        )

        return

    if status == "New":
        _validate_comparison_absent_side(
            record,
            "old",
        )

        _validate_comparison_represented_side(
            record,
            "new",
        )

        return

    # Both retained classifications represent two drafts.
    _validate_comparison_represented_side(
        record,
        "old",
    )

    _validate_comparison_represented_side(
        record,
        "new",
    )

    old_question = normalize_comparison_text(
        record["old_question"]
    )

    new_question = normalize_comparison_text(
        record["new_question"]
    )

    if old_question != new_question:
        raise ReviewDataError(
            "Retained comparison records must have "
            "matching normalized questions"
        )

    old_answer = normalize_comparison_text(
        record["old_answer"]
    )

    new_answer = normalize_comparison_text(
        record["new_answer"]
    )

    if status == "Retained unchanged":
        if old_answer != new_answer:
            raise ReviewDataError(
                "Retained unchanged comparison records "
                "must have matching normalized answers"
            )

    elif status == "Retained, answer modified":
        if old_answer == new_answer:
            raise ReviewDataError(
                "Retained, answer modified comparison "
                "records must have different "
                "normalized answers"
            )


# ------------------------------------------------------------
# Individual comparison record normalization
# ------------------------------------------------------------


def normalize_comparison_record(record: Any) -> dict:
    """
    Return an independent normalized comparison record.

    Only page_number, old_flags and new_flags are normalized.
    Original questions, answers and additional metadata
    are preserved exactly.
    """
    validate_comparison_record(record)

    normalized = deepcopy(record)

    normalized["page_number"] = normalize_page_number(
        record["page_number"],
        allow_zero=False,
    )

    normalized["old_flags"] = normalize_flags(
        record["old_flags"]
    )

    normalized["new_flags"] = normalize_flags(
        record["new_flags"]
    )

    return normalized


# ------------------------------------------------------------
# Comparison collection and category validation
# ------------------------------------------------------------


def validate_comparison_records(
    records: Any,
    *,
    category: str,
) -> None:
    """
    Validate a historical comparison report collection.

    Duplicate records are permitted because the historical
    production algorithm does not assign unique row IDs.
    """
    if (
        not isinstance(category, str)
        or category not in COMPARISON_REPORT_STATUSES
    ):
        raise ReviewDataError(
            f"Unsupported comparison report category: "
            f"{category!r}"
        )

    if not isinstance(records, list):
        raise ReviewDataError(
            "Comparison records must be a list"
        )

    allowed_statuses = COMPARISON_REPORT_STATUSES[
        category
    ]

    for position, record in enumerate(records, 1):
        try:
            validate_comparison_record(record)

            status = record["comparison_status"]

            if status not in allowed_statuses:
                raise ReviewDataError(
                    f"Comparison status {status!r} "
                    f"is not allowed in category "
                    f"{category!r}"
                )

        except ReviewDataError as exc:
            raise ReviewDataError(
                f"Invalid comparison record at "
                f"position {position} "
                f"in category {category!r}: {exc}"
            ) from exc


# ------------------------------------------------------------
# Cross-report relationship validation
# ------------------------------------------------------------


def validate_comparison_report_relationships(
    comparison_records: Any,
    filtered_records: Any,
    retained_records: Any,
) -> None:
    """
    Validate consistency between historical comparison reports.

    Derived reports must match the expected selections from
    the main comparison report, preserving row multiplicity,
    relative ordering, content and additional metadata.

    Raw and normalized record representations may be mixed.
    No supplied collection or record is modified.
    """
    validate_comparison_records(
        comparison_records,
        category="question_comparison",
    )

    validate_comparison_records(
        filtered_records,
        category="filtered_questions",
    )

    validate_comparison_records(
        retained_records,
        category="retained_questions",
    )

    normalized_comparison = [
        normalize_comparison_record(record)
        for record in comparison_records
    ]

    normalized_filtered = [
        normalize_comparison_record(record)
        for record in filtered_records
    ]

    normalized_retained = [
        normalize_comparison_record(record)
        for record in retained_records
    ]

    expected_filtered = [
        record
        for record in normalized_comparison
        if record["comparison_status"]
        in COMPARISON_REPORT_STATUSES[
            "filtered_questions"
        ]
    ]

    expected_retained = [
        record
        for record in normalized_comparison
        if record["comparison_status"]
        in COMPARISON_REPORT_STATUSES[
            "retained_questions"
        ]
    ]

    if len(normalized_filtered) != len(expected_filtered):
        raise ReviewDataError(
            "Filtered comparison report record count "
            "does not match the expected selection: "
            f"expected {len(expected_filtered)}, "
            f"received {len(normalized_filtered)}"
        )

    if len(normalized_retained) != len(expected_retained):
        raise ReviewDataError(
            "Retained comparison report record count "
            "does not match the expected selection: "
            f"expected {len(expected_retained)}, "
            f"received {len(normalized_retained)}"
        )

    for position, (actual, expected) in enumerate(
        zip(
            normalized_filtered,
            expected_filtered,
        ),
        1,
    ):
        if actual != expected:
            raise ReviewDataError(
                "Filtered comparison report differs "
                "from the expected selection "
                f"at position {position}"
            )

    for position, (actual, expected) in enumerate(
        zip(
            normalized_retained,
            expected_retained,
        ),
        1,
    ):
        if actual != expected:
            raise ReviewDataError(
                "Retained comparison report differs "
                "from the expected selection "
                f"at position {position}"
            )


# ============================================================
# End historical comparison report validation and normalization
# ============================================================

# ============================================================
# Correction and application audit report validation
# ============================================================


AUDIT_SOURCE_FIELDS = (
    "draft_id",
    "question_language",
    "question_type",
    "source_filename",
    "source_sha256",
    "page_number",
    "source_excerpt",
)


AUDIT_CORRECTION_FIELDS = tuple(
    CORRECTION_RECORD_REQUIRED_FIELDS
)


AUDIT_PROPOSAL_REQUIRED_FIELDS = (
    AUDIT_SOURCE_FIELDS
    + AUDIT_CORRECTION_FIELDS
    + (
        "rule_id",
        "review_status",
        "validation_status",
    )
)


AUDIT_CORRECTION_QUALITY_REQUIRED_FIELDS = (
    AUDIT_SOURCE_FIELDS
    + (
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
)


AUDIT_APPLICATION_COMPARISON_REQUIRED_FIELDS = (
    AUDIT_SOURCE_FIELDS
    + (
        "original_question",
        "proposed_question",
        "actual_question",
        "original_answer",
        "proposed_answer",
        "actual_answer",
        "eligible",
        "application_status",
        "application_reason",
        "proposed_correction_count",
        "applied_correction_count",
        "source_verified",
        "review_status",
        "correction_fingerprint",
    )
)


AUDIT_APPLICATION_CORRECTION_REQUIRED_FIELDS = (
    AUDIT_SOURCE_FIELDS
    + AUDIT_CORRECTION_FIELDS
    + ("actually_applied",)
)


AUDIT_APPLICATION_QUALITY_REQUIRED_FIELDS = (
    AUDIT_SOURCE_FIELDS
    + (
        "application_status",
        "proposed_correction_count",
        "applied_correction_count",
        "before_decision",
        "proposed_decision",
        "actual_after_decision",
        "before_flags",
        "proposed_flags",
        "actual_after_flags",
        "before_reasons",
        "actual_after_reasons",
        "before_flag_count",
        "proposed_flag_count",
        "actual_after_flag_count",
        "actual_flag_reduction",
        "source_verified",
    )
)


AUDIT_POSITIVE_INTEGER_FIELDS = frozenset({
    "page_number",
    "sequence",
    "correction_count",
    "proposed_correction_count",
})


AUDIT_NONNEGATIVE_INTEGER_FIELDS = frozenset({
    "start_offset",
    "end_offset",
    "applied_correction_count",
    "before_flag_count",
    "after_flag_count",
    "proposed_flag_count",
    "actual_after_flag_count",
})


AUDIT_SIGNED_INTEGER_FIELDS = frozenset({
    "flag_count_reduction",
    "actual_flag_reduction",
})


AUDIT_BOOLEAN_FIELDS = frozenset({
    "source_verified",
    "eligible",
    "actually_applied",
})


AUDIT_ARRAY_FIELDS = frozenset({
    "before_flags",
    "after_flags",
    "proposed_flags",
    "actual_after_flags",
    "before_reasons",
    "after_reasons",
    "actual_after_reasons",
})


AUDIT_APPLICATION_STATUSES = frozenset({
    "Applied",
    "Blocked",
})


# ------------------------------------------------------------
# Shared audit normalization and validation helpers
# ------------------------------------------------------------


def _audit_require(condition, message):
    """Raise a consistent dashboard validation error."""

    if not condition:
        raise ReviewDataError(message)


def _audit_require_fields(record, required_fields):
    """Validate the record container and required schema."""

    _audit_require(
        isinstance(record, dict),
        "Audit record must be a dictionary.",
    )

    missing = [
        field
        for field in required_fields
        if field not in record
    ]

    _audit_require(
        not missing,
        "Audit record is missing required fields: "
        + ", ".join(missing),
    )


def _audit_text(value, field, *, nonempty=False):
    """Validate text without changing its original content."""

    _audit_require(
        isinstance(value, str),
        f"Audit field {field!r} must be a string.",
    )

    if nonempty:
        _audit_require(
            bool(value.strip()),
            f"Audit field {field!r} must not be blank.",
        )

    return value


def _audit_signed_integer(value, field):
    """Normalize an explicitly represented signed integer."""

    if type(value) is int:
        return value

    if isinstance(value, str):
        text = value.strip()

        if re.fullmatch(r"-?[0-9]+", text):
            try:
                return int(text)
            except ValueError as exc:
                raise ReviewDataError(
                    f"Invalid audit integer {field!r}: "
                    f"{value!r}"
                ) from exc

    raise ReviewDataError(
        f"Invalid audit integer {field!r}: {value!r}"
    )


def _audit_boolean(value, field):
    """Require a definite Boolean rather than an unknown state."""

    normalized = normalize_boolean(value)

    _audit_require(
        type(normalized) is bool,
        f"Audit field {field!r} requires a definite Boolean.",
    )

    return normalized


def _audit_string_array(value, field):
    """Read a JSON string array without deduplication."""

    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError, RecursionError) as exc:
            raise ReviewDataError(
                f"Invalid JSON array in audit field {field!r}."
            ) from exc

    _audit_require(
        isinstance(value, list),
        f"Audit field {field!r} must contain a list.",
    )

    for item in value:
        _audit_require(
            isinstance(item, str),
            f"Audit field {field!r} must contain only strings.",
        )

    return list(value)


def _audit_normalize_source_metadata(record):
    """Validate and normalize common source metadata."""

    _audit_require_fields(record, AUDIT_SOURCE_FIELDS)

    normalized = {}

    for field in AUDIT_SOURCE_FIELDS:
        value = record[field]

        if field == "page_number":
            normalized[field] = normalize_page_number(
                value,
                allow_zero=False,
            )
        else:
            normalized[field] = _audit_text(
                value,
                field,
                nonempty=(field != "source_excerpt"),
            )

    _audit_require(
        normalized["question_language"]
        in SUPPORTED_DRAFT_LANGUAGES,
        "Unsupported audit question language.",
    )

    digest = normalized["source_sha256"]

    _audit_require(
        len(digest) == 64
        and all(
            character in _HEXADECIMAL_CHARACTERS
            for character in digest
        ),
        "Invalid audit source SHA-256 hash.",
    )

    normalized["source_sha256"] = digest.lower()

    return normalized


def _audit_normalize_fields(record, required_fields):
    """Normalize only known schema fields in an independent copy."""

    _audit_require_fields(record, required_fields)

    normalized = deepcopy(record)

    normalized.update(
        _audit_normalize_source_metadata(record)
    )

    for field in required_fields:
        value = record[field]

        if field in AUDIT_POSITIVE_INTEGER_FIELDS:
            normalized[field] = normalize_page_number(
                value,
                allow_zero=False,
            )

        elif field in AUDIT_NONNEGATIVE_INTEGER_FIELDS:
            normalized[field] = normalize_page_number(
                value,
                allow_zero=True,
            )

        elif field in AUDIT_SIGNED_INTEGER_FIELDS:
            normalized[field] = _audit_signed_integer(
                value,
                field,
            )

        elif field in AUDIT_BOOLEAN_FIELDS:
            normalized[field] = _audit_boolean(
                value,
                field,
            )

        elif field in AUDIT_ARRAY_FIELDS:
            normalized[field] = _audit_string_array(
                value,
                field,
            )

        else:
            _audit_text(value, field)

    _audit_require(
        normalized["source_verified"] is False,
        "Audit records must remain source-unverified.",
    )

    return normalized


def _audit_correction_projection(record):
    """Extract only the correction framework's record fields."""

    return {
        field: deepcopy(record[field])
        for field in AUDIT_CORRECTION_FIELDS
    }


def _audit_metadata_projection(record):
    """Extract normalized source metadata for comparisons."""

    return _audit_normalize_source_metadata(record)


def _audit_rule_id(reason):
    """Match the scientific benchmark's rule extraction logic."""

    prefix, separator, _ = reason.partition(":")

    if not separator:
        return "unknown"

    return prefix.strip() or "unknown"


def _audit_validate_pending_review(record):
    _audit_require(
        record["review_status"] == "Pending",
        "Audit review status must be Pending.",
    )


def _audit_validate_quality_decision(value, field):
    _audit_require(
        isinstance(value, str)
        and value in QUALITY_DECISION_RANK,
        f"Invalid audit quality decision in {field!r}.",
    )


def _audit_validate_flag_count(record, flags_field, count_field):
    _audit_require(
        len(record[flags_field]) == record[count_field],
        f"Audit flag count {count_field!r} does not match "
        f"{flags_field!r}.",
    )


def _audit_validate_application_counts(record):
    """Enforce the benchmark's all-or-nothing application."""

    status = record["application_status"]

    _audit_require(
        status in AUDIT_APPLICATION_STATUSES,
        f"Unsupported audit application status: {status!r}",
    )

    proposed = record["proposed_correction_count"]
    applied = record["applied_correction_count"]

    expected = proposed if status == "Applied" else 0

    _audit_require(
        applied == expected,
        "Audit applied correction count does not match "
        "the application outcome.",
    )


def _audit_validate_applied_quality(
    before,
    after,
    before_flags,
    after_flags,
):
    """Enforce existing application quality safeguards."""

    _audit_require(
        after != "reject",
        "Applied audit corrections cannot be rejected.",
    )

    _audit_require(
        QUALITY_DECISION_RANK[after]
        >= QUALITY_DECISION_RANK[before],
        "Applied audit corrections deteriorate "
        "the quality decision.",
    )

    _audit_require(
        not (Counter(after_flags) - Counter(before_flags)),
        "Applied audit corrections introduce new "
        "or additional quality flags.",
    )


# ------------------------------------------------------------
# Correction proposal records
# ------------------------------------------------------------


def normalize_correction_proposal_record(record):
    """Validate and normalize one correction proposal."""

    normalized = _audit_normalize_fields(
        record,
        AUDIT_PROPOSAL_REQUIRED_FIELDS,
    )

    validate_correction_record(
        _audit_correction_projection(normalized)
    )

    _audit_require(
        normalized["rule_id"]
        == _audit_rule_id(normalized["reason"]),
        "Correction proposal rule ID does not match "
        "its recorded reason.",
    )

    _audit_validate_pending_review(normalized)

    _audit_require(
        normalized["validation_status"] == "Not validated",
        "Correction proposals must remain Not validated.",
    )

    return normalized


def validate_correction_proposal_record(record):
    """Validate a correction proposal without modifying it."""

    normalize_correction_proposal_record(record)


# ------------------------------------------------------------
# Correction quality records
# ------------------------------------------------------------


def normalize_correction_quality_record(record):
    """Validate and normalize proposed correction quality."""

    normalized = _audit_normalize_fields(
        record,
        AUDIT_CORRECTION_QUALITY_REQUIRED_FIELDS,
    )

    _audit_validate_pending_review(normalized)

    for field in (
        "before_decision",
        "after_decision",
    ):
        _audit_validate_quality_decision(
            normalized[field],
            field,
        )

    _audit_validate_flag_count(
        normalized,
        "before_flags",
        "before_flag_count",
    )

    _audit_validate_flag_count(
        normalized,
        "after_flags",
        "after_flag_count",
    )

    expected_reduction = (
        normalized["before_flag_count"]
        - normalized["after_flag_count"]
    )

    _audit_require(
        normalized["flag_count_reduction"]
        == expected_reduction,
        "Correction quality flag reduction is inconsistent.",
    )

    return normalized


def validate_correction_quality_record(record):
    """Validate a correction quality record."""

    normalize_correction_quality_record(record)


# ------------------------------------------------------------
# Application comparison records
# ------------------------------------------------------------


def normalize_application_comparison_record(record):
    """Validate original, proposed and actual content."""

    normalized = _audit_normalize_fields(
        record,
        AUDIT_APPLICATION_COMPARISON_REQUIRED_FIELDS,
    )

    _audit_validate_pending_review(normalized)

    _audit_validate_application_counts(normalized)

    _audit_text(
        normalized["application_reason"],
        "application_reason",
        nonempty=True,
    )

    applied = (
        normalized["application_status"] == "Applied"
    )

    _audit_require(
        normalized["eligible"] is applied,
        "Application comparison eligibility does not "
        "match its application outcome.",
    )

    expected_prefix = (
        "proposed" if applied else "original"
    )

    for field in ("question", "answer"):
        _audit_require(
            normalized[f"actual_{field}"]
            == normalized[f"{expected_prefix}_{field}"],
            f"Application comparison actual {field} "
            "does not match its expected content.",
        )

    fingerprint = normalized["correction_fingerprint"]

    _audit_require(
        re.fullmatch(r"[0-9a-f]{64}", fingerprint)
        is not None,
        "Invalid application comparison fingerprint.",
    )

    return normalized


def validate_application_comparison_record(record):
    """Validate an application comparison record."""

    normalize_application_comparison_record(record)


# ------------------------------------------------------------
# Application correction records
# ------------------------------------------------------------


def normalize_application_correction_record(record):
    """Validate and normalize an individual application edit."""

    normalized = _audit_normalize_fields(
        record,
        AUDIT_APPLICATION_CORRECTION_REQUIRED_FIELDS,
    )

    validate_correction_record(
        _audit_correction_projection(normalized)
    )

    return normalized


def validate_application_correction_record(record):
    """Validate an individual application correction."""

    normalize_application_correction_record(record)


# ------------------------------------------------------------
# Application quality records
# ------------------------------------------------------------


def normalize_application_quality_record(record):
    """Validate original, proposed and actual quality states."""

    normalized = _audit_normalize_fields(
        record,
        AUDIT_APPLICATION_QUALITY_REQUIRED_FIELDS,
    )

    _audit_validate_application_counts(normalized)

    for field in (
        "before_decision",
        "proposed_decision",
        "actual_after_decision",
    ):
        _audit_validate_quality_decision(
            normalized[field],
            field,
        )

    for flags_field, count_field in (
        ("before_flags", "before_flag_count"),
        ("proposed_flags", "proposed_flag_count"),
        ("actual_after_flags", "actual_after_flag_count"),
    ):
        _audit_validate_flag_count(
            normalized,
            flags_field,
            count_field,
        )

    expected_reduction = (
        normalized["before_flag_count"]
        - normalized["actual_after_flag_count"]
    )

    _audit_require(
        normalized["actual_flag_reduction"]
        == expected_reduction,
        "Application quality flag reduction is inconsistent.",
    )

    applied = (
        normalized["application_status"] == "Applied"
    )

    expected_prefix = (
        "proposed" if applied else "before"
    )

    _audit_require(
        normalized["actual_after_decision"]
        == normalized[f"{expected_prefix}_decision"],
        "Actual quality decision does not match "
        "the application outcome.",
    )

    _audit_require(
        normalized["actual_after_flags"]
        == normalized[f"{expected_prefix}_flags"],
        "Actual quality flags do not match "
        "the application outcome.",
    )

    if applied:
        _audit_validate_applied_quality(
            normalized["before_decision"],
            normalized["proposed_decision"],
            normalized["before_flags"],
            normalized["proposed_flags"],
        )

    else:
        _audit_require(
            normalized["actual_after_reasons"]
            == normalized["before_reasons"],
            "Blocked application quality reasons "
            "must remain unchanged.",
        )

    return normalized


def validate_application_quality_record(record):
    """Validate an application quality record."""

    normalize_application_quality_record(record)


# ------------------------------------------------------------
# Audit report collection validation
# ------------------------------------------------------------


def _audit_validate_collection(
    records,
    normalizer,
    *,
    category,
    correction_rows=False,
    application_rows=False,
):
    """Validate collection identities and correction sequences."""

    _audit_require(
        isinstance(records, list),
        f"Audit collection {category!r} must be a list.",
    )

    normalized_records = []
    identities = set()
    metadata_by_draft = {}
    sequences_by_draft = {}
    outcomes_by_draft = {}

    for position, record in enumerate(records, start=1):
        try:
            normalized = normalizer(record)

            draft_id = normalized["draft_id"]

            if correction_rows:
                identity = (
                    draft_id,
                    normalized["sequence"],
                )
            else:
                identity = draft_id

            _audit_require(
                identity not in identities,
                f"Duplicate audit identity: {identity!r}",
            )

            identities.add(identity)

            metadata = _audit_metadata_projection(
                normalized
            )

            if draft_id in metadata_by_draft:
                _audit_require(
                    metadata_by_draft[draft_id] == metadata,
                    f"Inconsistent audit source metadata "
                    f"for draft {draft_id!r}.",
                )
            else:
                metadata_by_draft[draft_id] = metadata

            if correction_rows:
                sequences_by_draft.setdefault(
                    draft_id,
                    [],
                ).append(normalized["sequence"])

            if application_rows:
                outcome = normalized["actually_applied"]

                if draft_id in outcomes_by_draft:
                    _audit_require(
                        outcomes_by_draft[draft_id]
                        is outcome,
                        f"Inconsistent correction application "
                        f"outcomes for draft {draft_id!r}.",
                    )
                else:
                    outcomes_by_draft[draft_id] = outcome

            normalized_records.append(normalized)

        except ReviewDataError as exc:
            raise ReviewDataError(
                f"Invalid {category} record at "
                f"position {position}: {exc}"
            ) from exc

    for draft_id, sequences in sequences_by_draft.items():
        expected = list(
            range(1, len(sequences) + 1)
        )

        _audit_require(
            sorted(sequences) == expected,
            f"Nonconsecutive correction sequences "
            f"for draft {draft_id!r} in {category}.",
        )

    return normalized_records


def validate_correction_proposal_records(records):
    _audit_validate_collection(
        records,
        normalize_correction_proposal_record,
        category="correction_proposals",
        correction_rows=True,
    )


def validate_correction_quality_records(records):
    _audit_validate_collection(
        records,
        normalize_correction_quality_record,
        category="correction_quality",
    )


def validate_application_comparison_records(records):
    _audit_validate_collection(
        records,
        normalize_application_comparison_record,
        category="application_comparison",
    )


def validate_application_correction_records(records):
    _audit_validate_collection(
        records,
        normalize_application_correction_record,
        category="application_corrections",
        correction_rows=True,
        application_rows=True,
    )


def validate_application_quality_records(records):
    _audit_validate_collection(
        records,
        normalize_application_quality_record,
        category="application_quality",
    )


# ------------------------------------------------------------
# Cross-report relationship helpers
# ------------------------------------------------------------


def _audit_index_by_draft(records):
    return {
        record["draft_id"]: record
        for record in records
    }


def _audit_group_corrections(records):
    grouped = {}

    for record in records:
        grouped.setdefault(
            record["draft_id"],
            [],
        ).append(record)

    for corrections in grouped.values():
        corrections.sort(
            key=lambda record: record["sequence"]
        )

    return grouped


def _audit_compare_metadata(expected, actual, label):
    _audit_require(
        _audit_metadata_projection(expected)
        == _audit_metadata_projection(actual),
        f"Audit source metadata mismatch: {label}",
    )


def _audit_compare_fields(
    expected,
    actual,
    field_pairs,
    label,
):
    """Compare explicitly corresponding record fields."""

    for expected_field, actual_field in field_pairs:
        _audit_require(
            expected[expected_field]
            == actual[actual_field],
            f"Audit field mismatch in {label}: "
            f"{expected_field!r} / {actual_field!r}",
        )


def _audit_validate_parent_sessions(
    sessions,
    proposals_by_draft,
    comparisons_by_draft,
):
    """Check the scientific correction JSONL parent records."""

    validate_correction_sessions(sessions)

    affected = {
        record["draft_id"]: record
        for record in sessions
        if record["has_corrections"]
    }

    _audit_require(
        set(affected) == set(proposals_by_draft),
        "Correction session membership does not match "
        "the audit proposals.",
    )

    for draft_id, session in affected.items():
        proposals = proposals_by_draft[draft_id]
        comparison = comparisons_by_draft[draft_id]

        _audit_compare_metadata(
            session,
            comparison,
            draft_id,
        )

        history = [
            _audit_correction_projection(record)
            for record in proposals
        ]

        _audit_require(
            session["corrections"] == history,
            f"Parent correction history mismatch: {draft_id}",
        )

        _audit_require(
            session["correction_count"] == len(history),
            f"Parent correction count mismatch: {draft_id}",
        )

        _audit_compare_fields(
            session,
            comparison,
            (
                ("original_question", "original_question"),
                ("original_answer", "original_answer"),
                ("corrected_question", "proposed_question"),
                ("corrected_answer", "proposed_answer"),
                ("source_verified", "source_verified"),
                ("review_status", "review_status"),
            ),
            draft_id,
        )

    return affected


def _audit_validate_parent_applications(
    applications,
    corrections_by_draft,
    comparisons_by_draft,
    quality_by_draft,
):
    """Check apply-mode JSONL records and their fingerprints."""

    validate_application_records(applications)

    for record in applications:
        _audit_require(
            record["application_mode"] == "apply",
            "Application audit parent records must "
            "belong to apply mode.",
        )

    affected = {
        record["draft_id"]: record
        for record in applications
        if record["has_corrections"]
    }

    _audit_require(
        set(affected) == set(comparisons_by_draft),
        "Application parent membership does not "
        "match the audit reports.",
    )

    for draft_id, application in affected.items():
        comparison = comparisons_by_draft[draft_id]
        quality = quality_by_draft.get(draft_id)
        corrections = corrections_by_draft[draft_id]

        _audit_compare_metadata(
            application,
            comparison,
            draft_id,
        )

        history = [
            _audit_correction_projection(record)
            for record in corrections
        ]

        _audit_require(
            application["corrections"] == history,
            f"Parent application history mismatch: {draft_id}",
        )

        _audit_compare_fields(
            application,
            comparison,
            (
                ("original_question", "original_question"),
                ("original_answer", "original_answer"),
                ("corrected_question", "proposed_question"),
                ("corrected_answer", "proposed_answer"),
                ("question", "actual_question"),
                ("answer", "actual_answer"),
                ("correction_count", "proposed_correction_count"),
                (
                    "applied_correction_count",
                    "applied_correction_count",
                ),
                ("application_status", "application_status"),
                ("application_reason", "application_reason"),
                (
                    "correction_fingerprint",
                    "correction_fingerprint",
                ),
                ("source_verified", "source_verified"),
                ("review_status", "review_status"),
            ),
            draft_id,
        )

        eligible = (
            application["validation_status"]
            in APPLICATION_ELIGIBLE_VALIDATION_STATUSES
        )

        _audit_require(
            comparison["eligible"] is eligible,
            f"Parent application eligibility mismatch: {draft_id}",
        )

        # Historical quality reports cover Gujarati drafts.
        # Other languages still require full parent validation,
        # but do not require a separate quality report row.
        if comparison["question_language"] == "guj":
            _audit_require(
                quality is not None,
                f"Missing parent application quality record: "
                f"{draft_id}",
            )

            _audit_compare_fields(
                application,
                quality,
                (
                    ("quality_decision_before", "before_decision"),
                    ("quality_decision_after", "proposed_decision"),
                    ("quality_flags_before", "before_flags"),
                    ("quality_flags_after", "proposed_flags"),
                ),
                draft_id,
            )

        else:
            _audit_require(
                quality is None,
                f"Unexpected non-Gujarati quality record: "
                f"{draft_id}",
            )

        for correction in corrections:
            _audit_require(
                correction["actually_applied"]
                is application["correction_applied"],
                f"Parent correction outcome mismatch: {draft_id}",
            )

    return affected


# ------------------------------------------------------------
# Complete audit report relationship validation
# ------------------------------------------------------------


def validate_audit_report_relationships(
    proposal_records,
    correction_quality_records,
    application_comparison_records,
    application_correction_records,
    application_quality_records,
    *,
    correction_sessions=None,
    application_records=None,
):
    """Validate five related audit reports without modifying them.

    Parent JSONL collections are optional. When provided,
    their stored histories and application fingerprints
    are also validated through the existing framework.

    These checks establish structural and historical
    consistency, not independent source verification.
    """

    proposals = _audit_validate_collection(
        proposal_records,
        normalize_correction_proposal_record,
        category="correction_proposals",
        correction_rows=True,
    )

    correction_quality = _audit_validate_collection(
        correction_quality_records,
        normalize_correction_quality_record,
        category="correction_quality",
    )

    comparisons = _audit_validate_collection(
        application_comparison_records,
        normalize_application_comparison_record,
        category="application_comparison",
    )

    corrections = _audit_validate_collection(
        application_correction_records,
        normalize_application_correction_record,
        category="application_corrections",
        correction_rows=True,
        application_rows=True,
    )

    application_quality = _audit_validate_collection(
        application_quality_records,
        normalize_application_quality_record,
        category="application_quality",
    )

    proposals_by_draft = _audit_group_corrections(
        proposals
    )

    corrections_by_draft = _audit_group_corrections(
        corrections
    )

    correction_quality_by_draft = _audit_index_by_draft(
        correction_quality
    )

    comparisons_by_draft = _audit_index_by_draft(
        comparisons
    )

    application_quality_by_draft = _audit_index_by_draft(
        application_quality
    )

    draft_ids = set(proposals_by_draft)

    _audit_require(
        draft_ids
        == set(corrections_by_draft)
        == set(comparisons_by_draft),
        "Audit correction and application draft "
        "membership is inconsistent.",
    )

    # Scientific quality reports cover affected Gujarati
    # drafts. Other supported languages may have
    # correction histories without these quality rows.
    quality_draft_ids = {
        draft_id
        for draft_id, comparison
        in comparisons_by_draft.items()
        if comparison["question_language"] == "guj"
    }

    _audit_require(
        quality_draft_ids
        == set(correction_quality_by_draft)
        == set(application_quality_by_draft),
        "Audit quality report draft membership "
        "is inconsistent.",
    )

    for draft_id in sorted(draft_ids):
        proposal_group = proposals_by_draft[draft_id]
        correction_group = corrections_by_draft[draft_id]
        comparison = comparisons_by_draft[draft_id]

        _audit_require(
            len(proposal_group) == len(correction_group),
            f"Audit correction membership mismatch: {draft_id}",
        )

        _audit_require(
            len(proposal_group)
            == comparison["proposed_correction_count"],
            f"Audit proposed correction count mismatch: {draft_id}",
        )

        applied = (
            comparison["application_status"] == "Applied"
        )

        history = []

        for proposal, correction in zip(
            proposal_group,
            correction_group,
        ):
            _audit_compare_metadata(
                comparison,
                proposal,
                draft_id,
            )

            _audit_compare_metadata(
                comparison,
                correction,
                draft_id,
            )

            proposal_history = (
                _audit_correction_projection(proposal)
            )

            correction_history = (
                _audit_correction_projection(correction)
            )

            _audit_require(
                proposal_history == correction_history,
                f"Audit correction history mismatch: "
                f"{draft_id}, sequence "
                f"{proposal['sequence']}",
            )

            _audit_require(
                correction["actually_applied"] is applied,
                f"Audit correction application mismatch: "
                f"{draft_id}",
            )

            history.append(proposal_history)

        actual_applied_count = sum(
            record["actually_applied"]
            for record in correction_group
        )

        _audit_require(
            actual_applied_count
            == comparison["applied_correction_count"],
            f"Audit applied correction count mismatch: {draft_id}",
        )

        replayed_question, replayed_answer = (
            replay_correction_history(
                comparison["original_question"],
                comparison["original_answer"],
                history,
            )
        )

        _audit_require(
            replayed_question
            == comparison["proposed_question"]
            and replayed_answer
            == comparison["proposed_answer"],
            f"Audit correction replay mismatch: {draft_id}",
        )

        if draft_id not in quality_draft_ids:
            continue

        quality = correction_quality_by_draft[draft_id]

        actual_quality = (
            application_quality_by_draft[draft_id]
        )

        _audit_compare_metadata(
            comparison,
            quality,
            draft_id,
        )

        _audit_compare_metadata(
            comparison,
            actual_quality,
            draft_id,
        )

        _audit_require(
            quality["correction_count"] == len(history),
            f"Audit quality correction count mismatch: {draft_id}",
        )

        _audit_compare_fields(
            comparison,
            actual_quality,
            (
                ("application_status", "application_status"),
                (
                    "proposed_correction_count",
                    "proposed_correction_count",
                ),
                (
                    "applied_correction_count",
                    "applied_correction_count",
                ),
                ("source_verified", "source_verified"),
            ),
            draft_id,
        )

        _audit_compare_fields(
            quality,
            actual_quality,
            (
                ("before_decision", "before_decision"),
                ("after_decision", "proposed_decision"),
                ("before_flags", "before_flags"),
                ("after_flags", "proposed_flags"),
                ("before_reasons", "before_reasons"),
                ("before_flag_count", "before_flag_count"),
                ("after_flag_count", "proposed_flag_count"),
                ("source_verified", "source_verified"),
            ),
            draft_id,
        )

        expected_reasons = (
            quality["after_reasons"]
            if applied
            else quality["before_reasons"]
        )

        _audit_require(
            actual_quality["actual_after_reasons"]
            == expected_reasons,
            f"Audit actual quality reasons mismatch: {draft_id}",
        )

    affected_sessions = None
    affected_applications = None

    if correction_sessions is not None:
        affected_sessions = _audit_validate_parent_sessions(
            correction_sessions,
            proposals_by_draft,
            comparisons_by_draft,
        )

    if application_records is not None:
        affected_applications = (
            _audit_validate_parent_applications(
                application_records,
                corrections_by_draft,
                comparisons_by_draft,
                application_quality_by_draft,
            )
        )

    if (
        affected_sessions is not None
        and affected_applications is not None
    ):
        _audit_require(
            set(affected_sessions)
            == set(affected_applications),
            "Parent correction and application "
            "membership mismatch.",
        )

        for draft_id in affected_sessions:
            _audit_require(
                affected_sessions[draft_id]["corrections"]
                == affected_applications[draft_id]["corrections"],
                f"Parent correction history mismatch: {draft_id}",
            )


# ============================================================
# End correction and application audit report validation
# ============================================================

# ============================================================
# Synthetic approval test record validation
# ============================================================

SYNTHETIC_APPROVAL_TEST_CASES = frozenset({
    "valid_synthetic_approval",
    "incorrect_draft_id",
    "incorrect_fingerprint",
    "source_verification_not_confirmed",
    "review_not_approved",
    "missing_reviewer_identity",
    "missing_approval",
})


SYNTHETIC_APPROVAL_BOOLEAN_FIELDS = (
    "synthetic_test",
    "genuine_source_verification",
    "expected_application",
    "observed_application",
    "simulated_verified_status",
    "passed",
)


SYNTHETIC_APPROVAL_TEXT_FIELDS = (
    "draft_id",
    "test_case",
    "simulated_review_status",
    "application_status",
    "application_reason",
)


SYNTHETIC_APPROVAL_REQUIRED_FIELDS = (
    SYNTHETIC_APPROVAL_BOOLEAN_FIELDS
    + SYNTHETIC_APPROVAL_TEXT_FIELDS
)


def validate_synthetic_approval_test_record(record):
    """Validate a successfully exported synthetic approval test.

    Synthetic approval results must never be interpreted as
    genuine source verification or genuine reviewer approval.
    """

    if not isinstance(record, dict):
        raise ReviewDataError(
            "Synthetic approval test record must be a dictionary."
        )

    missing = [
        field
        for field in SYNTHETIC_APPROVAL_REQUIRED_FIELDS
        if field not in record
    ]

    if missing:
        raise ReviewDataError(
            "Missing synthetic approval test fields: "
            + ", ".join(missing)
        )

    for field in SYNTHETIC_APPROVAL_TEXT_FIELDS:
        value = record[field]

        if not isinstance(value, str) or not value.strip():
            raise ReviewDataError(
                f"Synthetic approval field {field!r} "
                "must be a non-empty string."
            )

    for field in SYNTHETIC_APPROVAL_BOOLEAN_FIELDS:
        if type(record[field]) is not bool:
            raise ReviewDataError(
                f"Synthetic approval field {field!r} "
                "must be a native Boolean."
            )

    draft_id = record["draft_id"]
    test_case = record["test_case"]

    if test_case not in SYNTHETIC_APPROVAL_TEST_CASES:
        raise ReviewDataError(
            f"Unknown synthetic approval test case: "
            f"{test_case!r} for {draft_id}."
        )

    if record["synthetic_test"] is not True:
        raise ReviewDataError(
            f"Synthetic test marker must be True: "
            f"{draft_id} / {test_case}."
        )

    if record["genuine_source_verification"] is not False:
        raise ReviewDataError(
            "Synthetic approval tests cannot claim genuine "
            f"source verification: {draft_id} / {test_case}."
        )

    if record["passed"] is not True:
        raise ReviewDataError(
            f"Synthetic approval test did not pass: "
            f"{draft_id} / {test_case}."
        )

    expected = record["expected_application"]

    if (
        test_case != "valid_synthetic_approval"
        and expected is not False
    ):
        raise ReviewDataError(
            "Invalid approval scenarios must expect a blocked "
            f"application: {draft_id} / {test_case}."
        )

    if record["observed_application"] is not expected:
        raise ReviewDataError(
            "Observed application does not match expected "
            f"application: {draft_id} / {test_case}."
        )

    if record["simulated_verified_status"] is not expected:
        raise ReviewDataError(
            "Simulated verification does not match expected "
            f"application: {draft_id} / {test_case}."
        )

    expected_review_status = (
        "Approved" if expected else "Pending"
    )

    if (
        record["simulated_review_status"]
        != expected_review_status
    ):
        raise ReviewDataError(
            "Inconsistent simulated review status: "
            f"{draft_id} / {test_case}."
        )

    expected_application_status = (
        "Applied" if expected else "Blocked"
    )

    if (
        record["application_status"]
        != expected_application_status
    ):
        raise ReviewDataError(
            "Inconsistent synthetic application status: "
            f"{draft_id} / {test_case}."
        )


def normalize_synthetic_approval_test_record(record):
    """Return an independent validated copy without coercion."""

    validate_synthetic_approval_test_record(record)

    return deepcopy(record)


def validate_synthetic_approval_test_records(records):
    """Validate unique identities and complete scenario coverage.

    Every represented draft must contain exactly one record
    for each supported synthetic approval test case.

    Empty collections are permitted.
    """

    if not isinstance(records, list):
        raise ReviewDataError(
            "Synthetic approval test records must be a list."
        )

    identities = set()
    cases_by_draft = {}

    for record in records:
        validate_synthetic_approval_test_record(record)

        draft_id = record["draft_id"]
        test_case = record["test_case"]

        identity = (draft_id, test_case)

        if identity in identities:
            raise ReviewDataError(
                "Duplicate synthetic approval test identity: "
                f"{draft_id} / {test_case}."
            )

        identities.add(identity)

        cases_by_draft.setdefault(
            draft_id,
            set(),
        ).add(test_case)

    for draft_id, observed_cases in cases_by_draft.items():
        missing_cases = (
            SYNTHETIC_APPROVAL_TEST_CASES
            - observed_cases
        )

        if missing_cases:
            raise ReviewDataError(
                "Incomplete synthetic approval scenario "
                f"coverage for {draft_id}: "
                + ", ".join(sorted(missing_cases))
            )

# --------------------------------------------------
# Summary and runtime metadata validation
# --------------------------------------------------

SUMMARY_REQUIRED_FIELDS = (
    "input_label",
    "input_files",
    "pages_by_language",
    "pages_by_method",
    "drafts_by_language",
    "drafts_total",
    "drafts_flagged",
    "flag_counts",
    "unresolved_issues",
    "input_file_count",
)

RUN_METADATA_REQUIRED_FIELDS = (
    "command",
    "elapsed_seconds",
    "ocr_engine",
    "python",
    "platform",
    "libraries",
    "language_pack_sha256",
    "settings",
)

CORRECTION_SUMMARY_REQUIRED_FIELDS = (
    "total_drafts",
    "affected_drafts",
    "unchanged_drafts",
    "total_proposals",
    "source_verified_proposals",
    "drafts_by_language",
    "affected_by_language",
    "proposals_by_language",
    "proposals_by_field",
    "proposals_by_rule",
    "quality",
    "integrity",
    "quality_scope",
    "source_verification_required",
    "limitations",
)

APPLICATION_SUMMARY_REQUIRED_FIELDS = (
    "benchmark_type",
    "total_drafts",
    "drafts_by_language",
    "affected_drafts",
    "eligible_drafts",
    "actually_corrected_drafts",
    "blocked_affected_drafts",
    "preserved_unaffected_drafts",
    "total_proposals",
    "actually_applied_corrections",
    "unapplied_proposals",
    "correction_application_percent",
    "genuine_source_verified_drafts",
    "genuine_source_verified_corrections",
    "application_modes",
    "quality",
    "previous_benchmark_comparison",
    "synthetic_approval_testing",
    "integrity",
    "limitations",
)

_SUMMARY_DRAFT_LANGUAGES = frozenset(
    {"eng", "hin", "guj"}
)

_SUMMARY_PAGE_LANGUAGES = frozenset(
    {"eng", "hin", "guj", "unknown"}
)

_SUMMARY_DECISIONS = frozenset(
    {"accept", "review", "reject"}
)

_SUMMARY_LIBRARY_FIELDS = (
    "pypdf",
    "pypdfium2",
    "Pillow",
    "tesserocr",
    "pytest",
)

_SUMMARY_SETTING_TEXT_FIELDS = (
    "tessdata_dir",
    "ocr_backend",
    "tesseract_cmd",
    "ocr_mode",
    "csv_encoding",
)

_SUMMARY_SETTING_INTEGER_FIELDS = (
    "dpi",
    "psm",
    "min_text_chars",
    "max_answer_chars",
)

_SUMMARY_SETTING_NUMBER_FIELDS = (
    "garbled_char_ratio",
    "min_script_ratio",
    "low_confidence",
    "unreadable_confidence",
)

_SUMMARY_CORRECTION_QUALITY_FIELDS = (
    "evaluated_drafts",
    "decisions_before",
    "decisions_after",
    "flags_before",
    "flags_after",
    "total_flags_before",
    "total_flags_after",
    "fewer_flags",
    "more_flags",
    "same_flag_count",
    "flag_reduction_percent",
)

_SUMMARY_CORRECTION_INTEGRITY_FIELDS = (
    "input_sha256_before",
    "input_sha256_after",
    "input_unchanged",
    "original_content_mismatches",
    "source_metadata_mismatches",
    "original_field_mismatches",
    "audit_replay_checked",
    "audit_replay_failures",
    "audit_replay_failed_drafts",
    "idempotence_checked",
    "idempotence_failures",
    "idempotence_failed_drafts",
    "all_checks_passed",
)

_SUMMARY_APPLICATION_QUALITY_FIELDS = (
    "evaluated_drafts",
    "decisions_before",
    "decisions_proposed",
    "decisions_actual_after",
    "flags_before",
    "flags_proposed",
    "flags_actual_after",
    "total_flags_before",
    "total_flags_proposed",
    "total_flags_actual_after",
    "actual_flag_reduction",
    "actual_flag_reduction_percent",
    "drafts_with_fewer_flags",
    "drafts_with_more_flags",
    "drafts_with_same_flag_count",
)

_SUMMARY_APPLICATION_INTEGRITY_FIELDS = (
    "input_sha256_before",
    "input_sha256_after",
    "input_unchanged",
    "previous_reports_unchanged",
    "previous_sessions_matched",
    "audit_replay_checked",
    "audit_replay_failures",
    "idempotence_checked",
    "idempotence_failures",
    "application_checks",
    "application_check_failures",
    "original_content_mismatches",
    "original_metadata_mismatches",
    "session_mutation_failures",
    "all_checks_passed",
)


# --------------------------------------------------
# Shared summary validation helpers
# --------------------------------------------------

def _summary_require(condition, message):
    if not condition:
        raise ReviewDataError(message)


def _summary_require_fields(value, fields, label):
    _summary_require(
        isinstance(value, dict),
        f"{label} must be a dictionary.",
    )

    missing = [
        field
        for field in fields
        if field not in value
    ]

    _summary_require(
        not missing,
        f"{label} missing required fields: {missing}",
    )


def _summary_text(value, label, allow_empty=False):
    _summary_require(
        isinstance(value, str),
        f"{label} must be a string.",
    )

    if not allow_empty:
        _summary_require(
            bool(value.strip()),
            f"{label} must not be empty.",
        )

    return value


def _summary_integer(value, label, signed=False):
    _summary_require(
        type(value) is int,
        f"{label} must be an integer.",
    )

    if not signed:
        _summary_require(
            value >= 0,
            f"{label} must not be negative.",
        )

    return value


def _summary_number(value, label, signed=False):
    _summary_require(
        type(value) in (int, float),
        f"{label} must be a number.",
    )

    if type(value) is float:
        _summary_require(
            math.isfinite(value),
            f"{label} must be finite.",
        )

    if not signed:
        _summary_require(
            value >= 0,
            f"{label} must not be negative.",
        )

    return value


def _summary_boolean(value, label):
    _summary_require(
        type(value) is bool,
        f"{label} must be a boolean.",
    )

    return value


def _summary_hash(value, label):
    _summary_text(value, label)

    _summary_require(
        len(value) == 64
        and all(
            character in "0123456789abcdefABCDEF"
            for character in value
        ),
        f"{label} must be a valid SHA-256 hash.",
    )

    return value


def _summary_string_list(
    value,
    label,
    allowed=None,
    unique=False,
):
    _summary_require(
        isinstance(value, list),
        f"{label} must be a list.",
    )

    for index, item in enumerate(value):
        _summary_text(
            item,
            f"{label}[{index}]",
        )

        if allowed is not None:
            _summary_require(
                item in allowed,
                f"{label} contains unsupported value: {item}",
            )

    if unique:
        _summary_require(
            len(value) == len(set(value)),
            f"{label} contains duplicate values.",
        )

    return value


def _summary_count_map(value, label, allowed=None):
    _summary_require(
        isinstance(value, dict),
        f"{label} must be a dictionary.",
    )

    for key, count in value.items():
        _summary_text(
            key,
            f"{label} key",
        )

        if allowed is not None:
            _summary_require(
                key in allowed,
                f"{label} contains unsupported key: {key}",
            )

        _summary_integer(
            count,
            f"{label}.{key}",
        )

    return value


def _summary_counts(document, fields, label):
    for field in fields:
        _summary_integer(
            document[field],
            f"{label}.{field}",
        )


def _summary_equal(actual, expected, label):
    _summary_require(
        actual == expected,
        (
            f"{label} mismatch: "
            f"expected {expected!r}, got {actual!r}."
        ),
    )


def _summary_distribution(
    document,
    field,
    total,
    label,
    allowed=None,
):
    distribution = _summary_count_map(
        document[field],
        f"{label}.{field}",
        allowed,
    )

    _summary_equal(
        sum(distribution.values()),
        total,
        f"{label}.{field} total",
    )

    return distribution


def _summary_percent(
    value,
    numerator,
    denominator,
    label,
):
    _summary_number(
        value,
        label,
        signed=True,
    )

    expected = (
        round(numerator / denominator * 100, 2)
        if denominator
        else 0.0
    )

    _summary_equal(
        value,
        expected,
        label,
    )


def _summary_hash_integrity(integrity, label):
    before = _summary_hash(
        integrity["input_sha256_before"],
        f"{label}.input_sha256_before",
    )

    after = _summary_hash(
        integrity["input_sha256_after"],
        f"{label}.input_sha256_after",
    )

    unchanged = _summary_boolean(
        integrity["input_unchanged"],
        f"{label}.input_unchanged",
    )

    _summary_equal(
        unchanged,
        before == after,
        f"{label}.input_unchanged",
    )


# --------------------------------------------------
# Extraction summary
# --------------------------------------------------

def validate_summary(document):
    label = "summary"

    _summary_require_fields(
        document,
        SUMMARY_REQUIRED_FIELDS,
        label,
    )

    _summary_text(
        document["input_label"],
        f"{label}.input_label",
        allow_empty=True,
    )

    _summary_counts(
        document,
        (
            "drafts_total",
            "drafts_flagged",
            "input_file_count",
        ),
        label,
    )

    total_drafts = document["drafts_total"]
    flagged_drafts = document["drafts_flagged"]

    _summary_distribution(
        document,
        "drafts_by_language",
        total_drafts,
        label,
        _SUMMARY_DRAFT_LANGUAGES,
    )

    _summary_require(
        flagged_drafts <= total_drafts,
        "Flagged drafts exceed total drafts.",
    )

    flag_counts = _summary_count_map(
        document["flag_counts"],
        f"{label}.flag_counts",
    )

    _summary_require(
        sum(flag_counts.values()) >= flagged_drafts,
        "Flag occurrences are fewer than flagged drafts.",
    )

    _summary_require(
        flagged_drafts != 0
        or sum(flag_counts.values()) == 0,
        "Flag occurrences exist without flagged drafts.",
    )

    page_languages = _summary_count_map(
        document["pages_by_language"],
        f"{label}.pages_by_language",
        _SUMMARY_PAGE_LANGUAGES,
    )

    page_methods = _summary_count_map(
        document["pages_by_method"],
        f"{label}.pages_by_method",
    )

    total_pages = sum(page_languages.values())

    _summary_equal(
        sum(page_methods.values()),
        total_pages,
        "Page method distribution",
    )

    input_files = document["input_files"]

    _summary_require(
        isinstance(input_files, list),
        "summary.input_files must be a list.",
    )

    file_pages = 0
    aggregate_methods = {}
    represented_languages = set()

    for index, record in enumerate(input_files):
        item_label = f"summary.input_files[{index}]"

        _summary_require_fields(
            record,
            (
                "source_filename",
                "sha256",
                "pages",
                "languages",
                "methods",
            ),
            item_label,
        )

        _summary_text(
            record["source_filename"],
            f"{item_label}.source_filename",
        )

        _summary_hash(
            record["sha256"],
            f"{item_label}.sha256",
        )

        pages = _summary_integer(
            record["pages"],
            f"{item_label}.pages",
        )

        languages = _summary_string_list(
            record["languages"],
            f"{item_label}.languages",
            allowed=_SUMMARY_PAGE_LANGUAGES,
            unique=True,
        )

        methods = _summary_count_map(
            record["methods"],
            f"{item_label}.methods",
        )

        _summary_equal(
            sum(methods.values()),
            pages,
            f"{item_label} method total",
        )

        if pages == 0:
            _summary_require_fields(
                record,
                ("failed",),
                item_label,
            )

            _summary_text(
                record["failed"],
                f"{item_label}.failed",
            )

            _summary_require(
                not languages and not methods,
                f"{item_label} zero-page file has page data.",
            )

        else:
            _summary_require(
                bool(languages)
                and len(languages) <= pages,
                f"{item_label} invalid language distribution.",
            )

            _summary_require(
                "failed" not in record,
                f"{item_label} extracted file marked failed.",
            )

        file_pages += pages
        represented_languages.update(languages)

        for method, count in methods.items():
            aggregate_methods[method] = (
                aggregate_methods.get(method, 0)
                + count
            )

    _summary_equal(
        file_pages,
        total_pages,
        "Input file page total",
    )

    _summary_equal(
        aggregate_methods,
        page_methods,
        "Aggregate file methods",
    )

    _summary_equal(
        represented_languages,
        {
            language
            for language, count
            in page_languages.items()
            if count > 0
        },
        "Represented page languages",
    )

    unresolved = document["unresolved_issues"]

    _summary_require(
        isinstance(unresolved, list),
        "summary.unresolved_issues must be a list.",
    )

    for index, record in enumerate(unresolved):
        item_label = (
            f"summary.unresolved_issues[{index}]"
        )

        _summary_require_fields(
            record,
            (
                "source_filename",
                "page_number",
                "issue_type",
                "severity",
                "details",
            ),
            item_label,
        )

        for field in (
            "source_filename",
            "issue_type",
            "severity",
        ):
            _summary_text(
                record[field],
                f"{item_label}.{field}",
            )

        _summary_integer(
            record["page_number"],
            f"{item_label}.page_number",
        )

        _summary_text(
            record["details"],
            f"{item_label}.details",
            allow_empty=True,
        )

        _summary_require(
            record["severity"] in {
                "info",
                "warning",
                "error",
            },
            f"{item_label} invalid severity.",
        )


def normalize_summary(document):
    validate_summary(document)
    return deepcopy(document)


# --------------------------------------------------
# Runtime metadata
# --------------------------------------------------

def validate_run_metadata(document):
    label = "run_metadata"

    _summary_require_fields(
        document,
        RUN_METADATA_REQUIRED_FIELDS,
        label,
    )

    for field in (
        "command",
        "ocr_engine",
        "python",
        "platform",
    ):
        _summary_text(
            document[field],
            f"{label}.{field}",
        )

    _summary_number(
        document["elapsed_seconds"],
        f"{label}.elapsed_seconds",
    )

    libraries = document["libraries"]

    _summary_require_fields(
        libraries,
        _SUMMARY_LIBRARY_FIELDS,
        f"{label}.libraries",
    )

    for field in _SUMMARY_LIBRARY_FIELDS:
        _summary_text(
            libraries[field],
            f"{label}.libraries.{field}",
        )

    packs = document["language_pack_sha256"]

    _summary_require_fields(
        packs,
        _SUMMARY_DRAFT_LANGUAGES,
        f"{label}.language_pack_sha256",
    )

    for language in _SUMMARY_DRAFT_LANGUAGES:
        value = packs[language]

        if value != "missing":
            _summary_hash(
                value,
                f"{label}.language_pack_sha256.{language}",
            )

    settings = document["settings"]

    _summary_require_fields(
        settings,
        (
            _SUMMARY_SETTING_TEXT_FIELDS
            + _SUMMARY_SETTING_INTEGER_FIELDS
            + _SUMMARY_SETTING_NUMBER_FIELDS
        ),
        f"{label}.settings",
    )

    for field in _SUMMARY_SETTING_TEXT_FIELDS:
        _summary_text(
            settings[field],
            f"{label}.settings.{field}",
        )

    for field in _SUMMARY_SETTING_INTEGER_FIELDS:
        _summary_integer(
            settings[field],
            f"{label}.settings.{field}",
        )

    for field in _SUMMARY_SETTING_NUMBER_FIELDS:
        _summary_number(
            settings[field],
            f"{label}.settings.{field}",
        )


def normalize_run_metadata(document):
    validate_run_metadata(document)
    return deepcopy(document)


# --------------------------------------------------
# Scientific correction summary
# --------------------------------------------------

def validate_correction_summary(document):
    label = "correction_summary"

    _summary_require_fields(
        document,
        CORRECTION_SUMMARY_REQUIRED_FIELDS,
        label,
    )

    _summary_counts(
        document,
        (
            "total_drafts",
            "affected_drafts",
            "unchanged_drafts",
            "total_proposals",
            "source_verified_proposals",
        ),
        label,
    )

    total = document["total_drafts"]
    affected = document["affected_drafts"]
    proposals = document["total_proposals"]

    _summary_equal(
        affected + document["unchanged_drafts"],
        total,
        "Correction draft partition",
    )

    _summary_require(
        proposals >= affected,
        "Proposal count is fewer than affected drafts.",
    )

    _summary_require(
        affected != 0 or proposals == 0,
        "Proposals exist without affected drafts.",
    )

    _summary_equal(
        document["source_verified_proposals"],
        0,
        "Source-verified proposals",
    )

    draft_languages = _summary_distribution(
        document,
        "drafts_by_language",
        total,
        label,
        _SUMMARY_DRAFT_LANGUAGES,
    )

    affected_languages = _summary_distribution(
        document,
        "affected_by_language",
        affected,
        label,
        _SUMMARY_DRAFT_LANGUAGES,
    )

    proposal_languages = _summary_distribution(
        document,
        "proposals_by_language",
        proposals,
        label,
        _SUMMARY_DRAFT_LANGUAGES,
    )

    for language in _SUMMARY_DRAFT_LANGUAGES:
        draft_count = draft_languages.get(language, 0)
        affected_count = affected_languages.get(language, 0)
        proposal_count = proposal_languages.get(language, 0)

        _summary_require(
            affected_count <= draft_count,
            f"Affected {language} drafts exceed total drafts.",
        )

        _summary_require(
            proposal_count >= affected_count,
            f"Insufficient {language} proposals.",
        )

        _summary_require(
            affected_count != 0 or proposal_count == 0,
            f"{language} proposals have no affected drafts.",
        )

    _summary_distribution(
        document,
        "proposals_by_field",
        proposals,
        label,
        {"question", "answer"},
    )

    _summary_distribution(
        document,
        "proposals_by_rule",
        proposals,
        label,
    )

    quality = document["quality"]

    _summary_require_fields(
        quality,
        _SUMMARY_CORRECTION_QUALITY_FIELDS,
        f"{label}.quality",
    )

    _summary_counts(
        quality,
        (
            "evaluated_drafts",
            "total_flags_before",
            "total_flags_after",
            "fewer_flags",
            "more_flags",
            "same_flag_count",
        ),
        f"{label}.quality",
    )

    evaluated = quality["evaluated_drafts"]
    before = quality["total_flags_before"]
    after = quality["total_flags_after"]

    _summary_equal(
        evaluated,
        affected_languages.get("guj", 0),
        "Scientific quality scope",
    )

    for field in (
        "decisions_before",
        "decisions_after",
    ):
        _summary_distribution(
            quality,
            field,
            evaluated,
            f"{label}.quality",
            _SUMMARY_DECISIONS,
        )

    _summary_distribution(
        quality,
        "flags_before",
        before,
        f"{label}.quality",
    )

    _summary_distribution(
        quality,
        "flags_after",
        after,
        f"{label}.quality",
    )

    _summary_equal(
        (
            quality["fewer_flags"]
            + quality["more_flags"]
            + quality["same_flag_count"]
        ),
        evaluated,
        "Scientific quality outcome total",
    )

    _summary_percent(
        quality["flag_reduction_percent"],
        before - after,
        before,
        "Scientific flag reduction percentage",
    )

    integrity = document["integrity"]

    _summary_require_fields(
        integrity,
        _SUMMARY_CORRECTION_INTEGRITY_FIELDS,
        f"{label}.integrity",
    )

    _summary_hash_integrity(
        integrity,
        f"{label}.integrity",
    )

    failure_fields = (
        "original_content_mismatches",
        "source_metadata_mismatches",
        "original_field_mismatches",
        "audit_replay_failures",
        "idempotence_failures",
    )

    _summary_counts(
        integrity,
        failure_fields
        + (
            "audit_replay_checked",
            "idempotence_checked",
        ),
        f"{label}.integrity",
    )

    for prefix in (
        "audit_replay",
        "idempotence",
    ):
        checked = integrity[f"{prefix}_checked"]
        failures = integrity[f"{prefix}_failures"]

        failed_drafts = _summary_string_list(
            integrity[f"{prefix}_failed_drafts"],
            f"{label}.integrity.{prefix}_failed_drafts",
            unique=True,
        )

        _summary_equal(
            checked,
            total,
            f"{prefix} checked total",
        )

        _summary_equal(
            len(failed_drafts),
            failures,
            f"{prefix} failure total",
        )

        _summary_require(
            failures <= checked,
            f"{prefix} failures exceed checked drafts.",
        )

    passed = _summary_boolean(
        integrity["all_checks_passed"],
        f"{label}.integrity.all_checks_passed",
    )

    expected_passed = (
        integrity["input_unchanged"]
        and all(
            integrity[field] == 0
            for field in failure_fields
        )
    )

    _summary_equal(
        passed,
        expected_passed,
        "Scientific integrity outcome",
    )

    _summary_text(
        document["quality_scope"],
        f"{label}.quality_scope",
    )

    _summary_require(
        _summary_boolean(
            document["source_verification_required"],
            f"{label}.source_verification_required",
        ) is True,
        "Scientific source verification must be required.",
    )

    _summary_string_list(
        document["limitations"],
        f"{label}.limitations",
    )


def normalize_correction_summary(document):
    validate_correction_summary(document)
    return deepcopy(document)


# --------------------------------------------------
# Correction application summary
# --------------------------------------------------

def validate_application_summary(document):
    label = "application_summary"

    _summary_require_fields(
        document,
        APPLICATION_SUMMARY_REQUIRED_FIELDS,
        label,
    )

    _summary_text(
        document["benchmark_type"],
        f"{label}.benchmark_type",
    )

    _summary_counts(
        document,
        (
            "total_drafts",
            "affected_drafts",
            "eligible_drafts",
            "actually_corrected_drafts",
            "blocked_affected_drafts",
            "preserved_unaffected_drafts",
            "total_proposals",
            "actually_applied_corrections",
            "unapplied_proposals",
            "genuine_source_verified_drafts",
            "genuine_source_verified_corrections",
        ),
        label,
    )

    total = document["total_drafts"]
    affected = document["affected_drafts"]
    eligible = document["eligible_drafts"]
    corrected = document["actually_corrected_drafts"]
    blocked = document["blocked_affected_drafts"]
    unchanged = document["preserved_unaffected_drafts"]
    proposals = document["total_proposals"]
    applied = document["actually_applied_corrections"]
    unapplied = document["unapplied_proposals"]

    draft_languages = _summary_distribution(
        document,
        "drafts_by_language",
        total,
        label,
        _SUMMARY_DRAFT_LANGUAGES,
    )

    _summary_equal(
        affected + unchanged,
        total,
        "Application draft partition",
    )

    _summary_equal(
        eligible,
        corrected,
        "Eligible draft count",
    )

    _summary_equal(
        corrected + blocked,
        affected,
        "Affected draft partition",
    )

    _summary_equal(
        applied + unapplied,
        proposals,
        "Application proposal partition",
    )

    _summary_require(
        applied >= corrected,
        "Applied corrections fewer than corrected drafts.",
    )

    _summary_require(
        unapplied >= blocked,
        "Unapplied proposals fewer than blocked drafts.",
    )

    _summary_require(
        corrected != 0 or applied == 0,
        "Applied corrections exist without corrected drafts.",
    )

    _summary_require(
        blocked != 0 or unapplied == 0,
        "Unapplied proposals exist without blocked drafts.",
    )

    _summary_percent(
        document["correction_application_percent"],
        applied,
        proposals,
        "Correction application percentage",
    )

    for field in (
        "genuine_source_verified_drafts",
        "genuine_source_verified_corrections",
    ):
        _summary_equal(
            document[field],
            0,
            field,
        )

    # Application mode statistics.

    modes = document["application_modes"]

    _summary_require_fields(
        modes,
        ("apply", "propose", "verified"),
        f"{label}.application_modes",
    )

    expected_modes = {
        "apply": (
            {
                "Applied": corrected,
                "Blocked": blocked,
                "Unchanged": unchanged,
            },
            applied,
        ),
        "propose": (
            {
                "Proposed": affected,
                "Unchanged": unchanged,
            },
            0,
        ),
        "verified": (
            {
                "Blocked": affected,
                "Unchanged": unchanged,
            },
            0,
        ),
    }

    for mode_name, expected in expected_modes.items():
        mode = modes[mode_name]
        mode_label = (
            f"{label}.application_modes.{mode_name}"
        )

        expected_statuses, expected_applied = expected

        _summary_require_fields(
            mode,
            (
                "total_drafts",
                "status_counts",
                "applied_corrections",
            ),
            mode_label,
        )

        _summary_counts(
            mode,
            (
                "total_drafts",
                "applied_corrections",
            ),
            mode_label,
        )

        _summary_equal(
            mode["total_drafts"],
            total,
            f"{mode_label}.total_drafts",
        )

        statuses = _summary_distribution(
            mode,
            "status_counts",
            total,
            mode_label,
            set(expected_statuses),
        )

        for status, expected_count in expected_statuses.items():
            _summary_equal(
                statuses.get(status, 0),
                expected_count,
                f"{mode_label}.{status}",
            )

        _summary_equal(
            mode["applied_corrections"],
            expected_applied,
            f"{mode_label}.applied_corrections",
        )

    # Application quality statistics.

    quality = document["quality"]

    _summary_require_fields(
        quality,
        _SUMMARY_APPLICATION_QUALITY_FIELDS,
        f"{label}.quality",
    )

    _summary_counts(
        quality,
        (
            "evaluated_drafts",
            "total_flags_before",
            "total_flags_proposed",
            "total_flags_actual_after",
            "drafts_with_fewer_flags",
            "drafts_with_more_flags",
            "drafts_with_same_flag_count",
        ),
        f"{label}.quality",
    )

    evaluated = quality["evaluated_drafts"]
    before = quality["total_flags_before"]
    proposed = quality["total_flags_proposed"]
    after = quality["total_flags_actual_after"]

    _summary_require(
        evaluated <= affected,
        "Quality evaluation exceeds affected drafts.",
    )

    _summary_require(
        evaluated <= draft_languages.get("guj", 0),
        "Quality evaluation exceeds Gujarati drafts.",
    )

    for field in (
        "decisions_before",
        "decisions_proposed",
        "decisions_actual_after",
    ):
        _summary_distribution(
            quality,
            field,
            evaluated,
            f"{label}.quality",
            _SUMMARY_DECISIONS,
        )

    for field, expected_total in (
        ("flags_before", before),
        ("flags_proposed", proposed),
        ("flags_actual_after", after),
    ):
        _summary_distribution(
            quality,
            field,
            expected_total,
            f"{label}.quality",
        )

    _summary_equal(
        (
            quality["drafts_with_fewer_flags"]
            + quality["drafts_with_more_flags"]
            + quality["drafts_with_same_flag_count"]
        ),
        evaluated,
        "Application quality outcome total",
    )

    _summary_integer(
        quality["actual_flag_reduction"],
        f"{label}.quality.actual_flag_reduction",
        signed=True,
    )

    _summary_equal(
        quality["actual_flag_reduction"],
        before - after,
        "Actual flag reduction",
    )

    _summary_percent(
        quality["actual_flag_reduction_percent"],
        before - after,
        before,
        "Actual flag reduction percentage",
    )

    # Previous benchmark comparison.

    previous = document["previous_benchmark_comparison"]

    _summary_require_fields(
        previous,
        (
            "previous_total_drafts",
            "previous_total_proposals",
            "previous_affected_drafts",
            "previous_proposed_flag_reduction_percent",
            "current_actual_flag_reduction_percent",
        ),
        f"{label}.previous_benchmark_comparison",
    )

    for field, expected in (
        ("previous_total_drafts", total),
        ("previous_total_proposals", proposals),
        ("previous_affected_drafts", affected),
    ):
        _summary_integer(
            previous[field],
            f"{label}.{field}",
        )

        _summary_equal(
            previous[field],
            expected,
            field,
        )

    _summary_percent(
        previous["previous_proposed_flag_reduction_percent"],
        before - proposed,
        before,
        "Previous proposed flag reduction percentage",
    )

    _summary_number(
        previous["current_actual_flag_reduction_percent"],
        "Current actual flag reduction percentage",
        signed=True,
    )

    _summary_equal(
        previous["current_actual_flag_reduction_percent"],
        quality["actual_flag_reduction_percent"],
        "Current actual flag reduction percentage",
    )

    # Synthetic approval testing.

    synthetic = document["synthetic_approval_testing"]

    _summary_require_fields(
        synthetic,
        (
            "synthetic_only",
            "genuine_source_verification",
            "total_tests",
            "passed",
            "failed",
            "simulated_successful_approvals",
        ),
        f"{label}.synthetic_approval_testing",
    )

    for field, expected in (
        ("synthetic_only", True),
        ("genuine_source_verification", False),
    ):
        _summary_boolean(
            synthetic[field],
            f"{label}.{field}",
        )

        _summary_equal(
            synthetic[field],
            expected,
            field,
        )

    _summary_counts(
        synthetic,
        (
            "total_tests",
            "passed",
            "failed",
            "simulated_successful_approvals",
        ),
        f"{label}.synthetic_approval_testing",
    )

    _summary_equal(
        synthetic["total_tests"],
        affected * 7,
        "Synthetic test count",
    )

    _summary_equal(
        synthetic["passed"] + synthetic["failed"],
        synthetic["total_tests"],
        "Synthetic test outcome total",
    )

    _summary_equal(
        synthetic["failed"],
        0,
        "Synthetic test failures",
    )

    _summary_equal(
        synthetic["simulated_successful_approvals"],
        eligible,
        "Simulated successful approvals",
    )

    # Application integrity.

    integrity = document["integrity"]

    _summary_require_fields(
        integrity,
        _SUMMARY_APPLICATION_INTEGRITY_FIELDS,
        f"{label}.integrity",
    )

    _summary_hash_integrity(
        integrity,
        f"{label}.integrity",
    )

    for field in (
        "input_unchanged",
        "previous_reports_unchanged",
        "all_checks_passed",
    ):
        _summary_boolean(
            integrity[field],
            f"{label}.integrity.{field}",
        )

        _summary_require(
            integrity[field] is True,
            f"Application integrity failed: {field}",
        )

    for field, expected in (
        ("previous_sessions_matched", total),
        ("audit_replay_checked", total),
        ("idempotence_checked", total),
        ("application_checks", total * 3),
    ):
        _summary_integer(
            integrity[field],
            f"{label}.integrity.{field}",
        )

        _summary_equal(
            integrity[field],
            expected,
            field,
        )

    for field in (
        "application_check_failures",
        "audit_replay_failures",
        "idempotence_failures",
        "original_content_mismatches",
        "original_metadata_mismatches",
        "session_mutation_failures",
    ):
        _summary_integer(
            integrity[field],
            f"{label}.integrity.{field}",
        )

        _summary_equal(
            integrity[field],
            0,
            field,
        )

    _summary_string_list(
        document["limitations"],
        f"{label}.limitations",
    )


def normalize_application_summary(document):
    validate_application_summary(document)
    return deepcopy(document)

# --------------------------------------------------
# Unified dashboard dataset loader
# --------------------------------------------------

def _loader_collection_handlers():
    """Return collection validators and normalizers."""

    return {
        "drafts": (
            validate_draft_records,
            normalize_draft_record,
        ),
        "historical_drafts": (
            validate_draft_records,
            normalize_draft_record,
        ),
        "pages": (
            validate_page_records,
            normalize_page_record,
        ),
        "issues": (
            validate_issue_records,
            normalize_issue_record,
        ),
        "question_comparison": (
            lambda records: validate_comparison_records(
                records,
                category="question_comparison",
            ),
            normalize_comparison_record,
        ),
        "filtered_questions": (
            lambda records: validate_comparison_records(
                records,
                category="filtered_questions",
            ),
            normalize_comparison_record,
        ),
        "retained_questions": (
            lambda records: validate_comparison_records(
                records,
                category="retained_questions",
            ),
            normalize_comparison_record,
        ),
        "manual_review": (
            validate_manual_review_records,
            normalize_manual_review_record,
        ),
        "completed_manual_review": (
            validate_manual_review_records,
            normalize_manual_review_record,
        ),
        "scientific_review": (
            validate_scientific_review_records,
            normalize_scientific_review_record,
        ),
        "correction_sessions": (
            validate_correction_sessions,
            normalize_correction_session,
        ),
        "correction_proposals": (
            validate_correction_proposal_records,
            normalize_correction_proposal_record,
        ),
        "correction_quality": (
            validate_correction_quality_records,
            normalize_correction_quality_record,
        ),
        "application_apply": (
            validate_application_records,
            normalize_application_record,
        ),
        "application_propose": (
            validate_application_records,
            normalize_application_record,
        ),
        "application_verified": (
            validate_application_records,
            normalize_application_record,
        ),
        "application_comparison": (
            validate_application_comparison_records,
            normalize_application_comparison_record,
        ),
        "application_corrections": (
            validate_application_correction_records,
            normalize_application_correction_record,
        ),
        "application_quality": (
            validate_application_quality_records,
            normalize_application_quality_record,
        ),
        "synthetic_approval_tests": (
            validate_synthetic_approval_test_records,
            normalize_synthetic_approval_test_record,
        ),
    }


def _loader_document_handlers():
    """Return summary document validators and normalizers."""

    return {
        "summary": (
            validate_summary,
            normalize_summary,
        ),
        "run_metadata": (
            validate_run_metadata,
            normalize_run_metadata,
        ),
        "correction_summary": (
            validate_correction_summary,
            normalize_correction_summary,
        ),
        "application_summary": (
            validate_application_summary,
            normalize_application_summary,
        ),
    }


def _loader_read_file(path):
    """Read a supported file using its existing parser."""

    suffix = path.suffix.lower()

    if suffix == ".csv":
        return read_csv_records(path)

    if suffix == ".json":
        return read_json_data(path)

    if suffix == ".jsonl":
        return read_jsonl_records(path)

    raise ReviewDataError(
        f"Unsupported data format: {suffix}"
    )


def load_data_file(
    root: str | Path,
    relative_path: str | Path,
) -> Any:
    """Safely load, validate and normalize one data file."""

    path = resolve_data_path(
        root,
        relative_path,
    )

    category = classify_data_file(relative_path)

    if category is None:
        raise ReviewDataError(
            f"Unsupported data file: {relative_path}"
        )

    collection_handlers = _loader_collection_handlers()
    document_handlers = _loader_document_handlers()

    raw = _loader_read_file(path)

    if category in collection_handlers:
        validate, normalize = collection_handlers[category]

        validate(raw)

        normalized = [
            normalize(record)
            for record in raw
        ]

        expected_modes = {
            "application_apply": "apply",
            "application_propose": "propose",
            "application_verified": "verified",
        }

        if category in expected_modes:
            expected_mode = expected_modes[category]

            for record in normalized:
                if record["application_mode"] != expected_mode:
                    raise ReviewDataError(
                        f"Unexpected application mode in "
                        f"{relative_path}: "
                        f"{record['application_mode']}"
                    )

        return normalized

    if category in document_handlers:
        validate, normalize = document_handlers[category]

        validate(raw)

        return normalize(raw)

    raise ReviewDataError(
        f"No loader registered for category: {category}"
    )


def validate_dataset_relationships(dataset):
    """Validate available related report collections."""

    if not isinstance(dataset, dict):
        raise ReviewDataError(
            "Dataset must be a dictionary."
        )

    data = dataset.get("data")

    if not isinstance(data, dict):
        raise ReviewDataError(
            "Dataset data must be a dictionary."
        )

    comparison_categories = (
        "question_comparison",
        "filtered_questions",
        "retained_questions",
    )

    if all(
        category in data
        for category in comparison_categories
    ):
        validate_comparison_report_relationships(
            data["question_comparison"],
            data["filtered_questions"],
            data["retained_questions"],
        )

    audit_categories = (
        "correction_proposals",
        "correction_quality",
        "application_comparison",
        "application_corrections",
        "application_quality",
    )

    if all(
        category in data
        for category in audit_categories
    ):
        validate_audit_report_relationships(
            data["correction_proposals"],
            data["correction_quality"],
            data["application_comparison"],
            data["application_corrections"],
            data["application_quality"],
            correction_sessions=data.get(
                "correction_sessions"
            ),
            application_records=data.get(
                "application_apply"
            ),
        )


def load_dataset(
    root: str | Path,
    dataset_id: str,
) -> dict[str, Any]:
    """Load recognized files belonging to one dataset."""

    if (
        not isinstance(dataset_id, str)
        or not dataset_id.strip()
    ):
        raise ReviewDataError(
            "Dataset ID must be a non-empty string."
        )

    discovered = discover_datasets(root)

    selected = next(
        (
            dataset
            for dataset in discovered
            if dataset["dataset_id"] == dataset_id
        ),
        None,
    )

    if selected is None:
        raise ReviewDataError(
            f"Unknown dataset ID: {dataset_id}"
        )

    result = {
        "dataset_id": selected["dataset_id"],
        "name": selected["name"],
        "file_count": selected["file_count"],
        "size_bytes": selected["size_bytes"],
        "data": {},
        "errors": [],
    }

    for filename, metadata in sorted(
        selected["files"].items()
    ):
        category = metadata["category"]
        relative_path = metadata["relative_path"]

        try:
            if category in result["data"]:
                raise ReviewDataError(
                    f"Duplicate dataset category: {category}"
                )

            result["data"][category] = load_data_file(
                root,
                relative_path,
            )

        except (ReviewDataError, OSError) as exc:
            result["errors"].append(
                {
                    "filename": filename,
                    "relative_path": relative_path,
                    "category": category,
                    "error": str(exc),
                }
            )

    try:
        validate_dataset_relationships(result)

    except ReviewDataError as exc:
        result["errors"].append(
            {
                "filename": None,
                "relative_path": None,
                "category": "dataset_relationships",
                "error": str(exc),
            }
        )

    return result

# --------------------------------------------------
# Essential dashboard statistics
# --------------------------------------------------

def _stats_get_collection(data, category):
    """Distinguish unavailable and empty collections."""

    if category not in data:
        return None

    records = data[category]

    if not isinstance(records, list):
        raise ReviewDataError(
            f"Statistics collection must be a list: {category}"
        )

    if any(
        not isinstance(record, dict)
        for record in records
    ):
        raise ReviewDataError(
            f"Invalid statistics record in: {category}"
        )

    return records


def _stats_count_values(records, field):
    """Count occurrences of a normalized record field."""

    from collections import Counter

    return dict(
        sorted(
            Counter(
                record[field]
                for record in records
            ).items()
        )
    )


def _stats_percentage(numerator, denominator):
    """Calculate a percentage with safe zero handling."""

    if denominator == 0:
        return 0.0

    return round(
        numerator / denominator * 100,
        2,
    )


def _stats_draft_summary(records):
    """Calculate statistics for one draft collection."""

    from collections import Counter

    if records is None:
        return None

    total = len(records)

    flagged = sum(
        bool(record["flags"])
        for record in records
    )

    flag_counts = Counter()

    for record in records:
        flag_counts.update(record["flags"])

    return {
        "total": total,
        "flagged": flagged,
        "unflagged": total - flagged,
        "flagged_percent": _stats_percentage(
            flagged,
            total,
        ),
        "by_language": _stats_count_values(
            records,
            "question_language",
        ),
        "by_question_type": _stats_count_values(
            records,
            "question_type",
        ),
        "by_status": _stats_count_values(
            records,
            "status",
        ),
        "by_reuse_status": _stats_count_values(
            records,
            "reuse_status",
        ),
        "flag_counts": dict(
            sorted(flag_counts.items())
        ),
    }


def _stats_page_summary(records):
    """Calculate extraction page statistics."""

    if records is None:
        return None

    return {
        "total": len(records),
        "by_language": _stats_count_values(
            records,
            "language",
        ),
        "by_method": _stats_count_values(
            records,
            "extraction_method",
        ),
    }


def _stats_issue_summary(records):
    """Calculate extraction and generation issue statistics."""

    if records is None:
        return None

    return {
        "total": len(records),
        "by_severity": _stats_count_values(
            records,
            "severity",
        ),
        "by_stage": _stats_count_values(
            records,
            "stage",
        ),
        "by_status": _stats_count_values(
            records,
            "status",
        ),
    }


def _stats_correction_summary(records):
    """Calculate proposed correction statistics."""

    if records is None:
        return None

    total = len(records)

    affected = sum(
        record["has_corrections"] is True
        for record in records
    )

    proposals = sum(
        record["correction_count"]
        for record in records
    )

    return {
        "total_drafts": total,
        "affected_drafts": affected,
        "unchanged_drafts": total - affected,
        "total_proposals": proposals,
    }


def _stats_application_summary(records):
    """Calculate statistics for one application mode."""

    if records is None:
        return None

    return {
        "total_drafts": len(records),
        "total_proposals": sum(
            record["correction_count"]
            for record in records
        ),
        "applied_corrections": sum(
            record["applied_correction_count"]
            for record in records
        ),
        "source_verified_drafts": sum(
            record["source_verified"] is True
            for record in records
        ),
        "by_status": _stats_count_values(
            records,
            "application_status",
        ),
    }


def _stats_manual_review_summary(records):
    """Calculate statistics for one manual review collection."""

    if records is None:
        return None

    return {
        "total": len(records),
        "by_status": _stats_count_values(
            records,
            "manual_review_status",
        ),
    }


def _stats_scientific_review_summary(records):
    """Count findings and distinct affected drafts."""

    if records is None:
        return None

    affected_drafts = {
        record["draft_id"]
        for record in records
    }

    return {
        "total_findings": len(records),
        "affected_drafts": len(affected_drafts),
        "by_status": _stats_count_values(
            records,
            "review_status",
        ),
    }


def build_dataset_statistics(
    dataset: dict[str, Any],
) -> dict[str, Any]:
    """Build read-only statistics from normalized dataset data."""

    if not isinstance(dataset, dict):
        raise ReviewDataError(
            "Statistics dataset must be a dictionary."
        )

    data = dataset.get("data")

    if not isinstance(data, dict):
        raise ReviewDataError(
            "Statistics dataset data must be a dictionary."
        )

    required_fields = (
        "dataset_id",
        "name",
        "file_count",
        "size_bytes",
        "errors",
    )

    for field in required_fields:
        if field not in dataset:
            raise ReviewDataError(
                f"Missing statistics dataset field: {field}"
            )

    for field in ("dataset_id", "name"):
        value = dataset[field]

        if (
            not isinstance(value, str)
            or not value.strip()
        ):
            raise ReviewDataError(
                f"Invalid statistics dataset field: {field}"
            )

    for field in ("file_count", "size_bytes"):
        value = dataset[field]

        if type(value) is not int or value < 0:
            raise ReviewDataError(
                f"Invalid statistics dataset field: {field}"
            )

    if not isinstance(dataset["errors"], list):
        raise ReviewDataError(
            "Statistics dataset errors must be a list."
        )

    if any(
        not isinstance(category, str)
        for category in data
    ):
        raise ReviewDataError(
            "Statistics category names must be strings."
        )

    applications = {}

    application_categories = {
        "apply": "application_apply",
        "propose": "application_propose",
        "verified": "application_verified",
    }

    try:
        for mode, category in application_categories.items():
            records = _stats_get_collection(
                data,
                category,
            )

            if records is not None:
                applications[mode] = (
                    _stats_application_summary(records)
                )

        return {
            "dataset_id": dataset["dataset_id"],
            "name": dataset["name"],
            "overview": {
                "file_count": dataset["file_count"],
                "loaded_files": len(data),
                "size_bytes": dataset["size_bytes"],
                "error_count": len(dataset["errors"]),
                "available_categories": sorted(data),
            },
            "drafts": _stats_draft_summary(
                _stats_get_collection(data, "drafts")
            ),
            "historical_drafts": _stats_draft_summary(
                _stats_get_collection(
                    data,
                    "historical_drafts",
                )
            ),
            "pages": _stats_page_summary(
                _stats_get_collection(data, "pages")
            ),
            "issues": _stats_issue_summary(
                _stats_get_collection(data, "issues")
            ),
            "corrections": _stats_correction_summary(
                _stats_get_collection(
                    data,
                    "correction_sessions",
                )
            ),
            "applications": applications,
            "manual_review": _stats_manual_review_summary(
                _stats_get_collection(
                    data,
                    "manual_review",
                )
            ),
            "completed_manual_review": (
                _stats_manual_review_summary(
                    _stats_get_collection(
                        data,
                        "completed_manual_review",
                    )
                )
            ),
            "scientific_review": (
                _stats_scientific_review_summary(
                    _stats_get_collection(
                        data,
                        "scientific_review",
                    )
                )
            ),
        }

    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, ReviewDataError):
            raise

        raise ReviewDataError(
            f"Invalid normalized data for statistics: {exc}"
        ) from exc