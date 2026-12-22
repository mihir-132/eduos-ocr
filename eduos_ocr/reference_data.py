
"""Independent bilingual reference dataset infrastructure.

Reference records are maintained independently of generated
question drafts. Structural validation does not establish
educational correctness or genuine source verification.
"""

from __future__ import annotations

import csv
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any


# ============================================================
# Reference schema
# ============================================================

REFERENCE_FIELDS = (
    "reference_id",
    "bilingual_pair_id",
    "concept_id",
    "parent_question_id",
    "standard",
    "subject",
    "chapter_number",
    "chapter_name",
    "language",
    "question_origin",
    "question_type",
    "source_filename",
    "source_sha256",
    "page_number",
    "source_question_number",
    "source_excerpt",
    "reference_question",
    "reference_answer",
    "context_required",
    "context_type",
    "context_reference",
    "answer_source",
    "source_verified",
    "answer_verified",
    "review_status",
    "reviewer_notes",
    "eligibility_status",
    "exclusion_reason",
    "equivalence_status",
    "dataset_split",
)


# ============================================================
# Controlled values
# ============================================================

LANGUAGES = frozenset({
    "eng",
    "guj",
})

QUESTION_ORIGINS = frozenset({
    "explicit",
    "content_derived",
})

QUESTION_TYPES = frozenset({
    "definition",
    "reason",
    "factual",
    "explanation",
    "classification",
    "identification",
    "comparison",
    "difference",
    "numerical",
    "formula_based",
    "chemical_reaction",
    "reaction_mechanism",
    "multiple_choice",
    "fill_in_the_blanks",
    "true_or_false",
    "diagram_based",
    "table_based",
    "short_descriptive",
    "long_descriptive",
})

CONTEXT_TYPES = frozenset({
    "diagram",
    "table",
    "formula",
    "chemical_structure",
    "chemical_reaction",
    "paragraph",
    "preceding_question",
    "passage",
    "graph",
    "other",
})

REVIEW_STATUSES = frozenset({
    "pending",
    "in_review",
    "accepted",
    "needs_correction",
    "rejected",
})

ELIGIBILITY_STATUSES = frozenset({
    "pending",
    "eligible",
    "excluded",
})

EQUIVALENCE_STATUSES = frozenset({
    "pending",
    "exact",
    "partial",
    "unmatched",
})

DATASET_SPLITS = frozenset({
    "development",
    "unseen_test",
})

ANSWER_SOURCE_TYPES = frozenset({
    "textbook_answer",
    "textbook_content",
    "official_answer_key",
    "independently_solved",
    "multiple_sources",
})

VALIDATION_MODES = frozenset({
    "record",
    "dataset",
    "benchmark_ready",
})

SUBJECT_CODES = {
    "chemistry": "CHEM",
    "physics": "PHY",
    "biology": "BIO",
    "mathematics": "MATH",
}


# ============================================================
# Nested reference structures
# ============================================================

CONTEXT_REFERENCE_FIELDS = (
    "context_type",
    "source_filename",
    "source_sha256",
    "page_number",
    "locator",
    "description",
    "content",
)

ANSWER_SOURCE_FIELDS = (
    "source_type",
    "source_filename",
    "source_sha256",
    "page_number",
    "locator",
    "verification_notes",
)


# ============================================================
# Identifier patterns
# ============================================================

_NAMESPACE_PATTERN = (
    r"STD(?P<standard>0[1-9]|1[0-2])"
    r"-(?P<subject>CHEM|PHY|BIO|MATH)"
    r"-U(?P<chapter>[0-9]{2,})"
)

REFERENCE_ID_PATTERN = re.compile(
    r"REF-"
    + _NAMESPACE_PATTERN
    + r"-(?P<language>ENG|GUJ)"
    + r"-(?P<sequence>[0-9]{6})"
)

BILINGUAL_PAIR_ID_PATTERN = re.compile(
    r"PAIR-"
    + _NAMESPACE_PATTERN
    + r"-(?P<sequence>[0-9]{6})"
)

CONCEPT_ID_PATTERN = re.compile(
    r"CON-"
    + _NAMESPACE_PATTERN
    + r"-(?P<sequence>[0-9]{6})"
)

SHA256_PATTERN = re.compile(
    r"[0-9a-f]{64}"
)


# ============================================================
# Detailed validation errors
# ============================================================

class ReferenceDataError(ValueError):
    """Base exception for reference dataset operations."""


class ReferenceValidationError(ReferenceDataError):
    """A reference record failed a validation requirement."""

    def __init__(
        self,
        reference_id: str,
        field: str,
        reason: str,
    ) -> None:

        self.reference_id = reference_id
        self.field = field
        self.reason = reason

        super().__init__(
            f"Reference {reference_id!r}, "
            f"field {field!r}: {reason}"
        )


# ============================================================
# Read-only validation helpers
# ============================================================

def _fail(
    reference_id: str,
    field: str,
    reason: str,
) -> None:
    """Raise a detailed reference validation error."""

    raise ReferenceValidationError(
        reference_id,
        field,
        reason,
    )


def _get_reference_id(
    record: Any,
) -> str:
    """Obtain a safe identifier for validation errors."""

    if isinstance(record, dict):
        value = record.get("reference_id")

        if isinstance(value, str) and value.strip():
            return value

    return "<unknown>"


def _validate_fields(
    value: Any,
    expected_fields: tuple[str, ...],
    reference_id: str,
    field: str,
) -> None:
    """Reject missing or unexpected object fields."""

    if type(value) is not dict:
        _fail(
            reference_id,
            field,
            "Expected a dictionary object.",
        )

    if any(type(key) is not str for key in value):
        _fail(
            reference_id,
            field,
            "All object keys must be strings.",
        )

    expected = set(expected_fields)
    actual = set(value)

    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)

    if missing or unexpected:
        details = []

        if missing:
            details.append(
                "Missing fields: " + ", ".join(missing)
            )

        if unexpected:
            details.append(
                "Unexpected fields: "
                + ", ".join(unexpected)
            )

        _fail(
            reference_id,
            field,
            "; ".join(details),
        )


def _validate_string(
    value: Any,
    reference_id: str,
    field: str,
    *,
    allow_empty: bool = False,
    allow_none: bool = False,
) -> None:
    """Validate text without modifying its content."""

    if value is None and allow_none:
        return

    if type(value) is not str:
        _fail(
            reference_id,
            field,
            "Expected a string.",
        )

    if not allow_empty and not value.strip():
        _fail(
            reference_id,
            field,
            "String must not be empty or whitespace-only.",
        )

    try:
        value.encode("utf-8", errors="strict")

    except UnicodeError as exc:
        _fail(
            reference_id,
            field,
            f"Invalid Unicode text: {exc}",
        )


def _validate_boolean(
    value: Any,
    reference_id: str,
    field: str,
) -> None:
    """Require an actual Boolean value."""

    if type(value) is not bool:
        _fail(
            reference_id,
            field,
            "Expected an actual Boolean value.",
        )


def _validate_positive_integer(
    value: Any,
    reference_id: str,
    field: str,
    *,
    maximum: int | None = None,
) -> None:
    """Require a positive integer without coercion."""

    if type(value) is not int:
        _fail(
            reference_id,
            field,
            "Expected an actual integer.",
        )

    if value < 1:
        _fail(
            reference_id,
            field,
            "Integer must be greater than zero.",
        )

    if maximum is not None and value > maximum:
        _fail(
            reference_id,
            field,
            f"Integer must not exceed {maximum}.",
        )


def _validate_choice(
    value: Any,
    permitted: frozenset[str],
    reference_id: str,
    field: str,
) -> None:
    """Require an explicitly permitted string value."""

    _validate_string(
        value,
        reference_id,
        field,
    )

    if value not in permitted:
        _fail(
            reference_id,
            field,
            f"Unsupported value {value!r}. "
            f"Permitted values: "
            f"{', '.join(sorted(permitted))}.",
        )


def _validate_sha256(
    value: Any,
    reference_id: str,
    field: str,
) -> None:
    """Validate a canonical SHA-256 representation."""

    _validate_string(
        value,
        reference_id,
        field,
    )

    if SHA256_PATTERN.fullmatch(value) is None:
        _fail(
            reference_id,
            field,
            "Expected exactly 64 lowercase "
            "hexadecimal characters.",
        )


def _validate_source_filename(
    value: Any,
    reference_id: str,
    field: str,
) -> None:
    """Require a filename rather than an external path."""

    _validate_string(
        value,
        reference_id,
        field,
    )

    if value in {".", ".."}:
        _fail(
            reference_id,
            field,
            "Invalid source filename.",
        )

    forbidden = '<>:"/\\|?*'

    if any(character in forbidden for character in value):
        _fail(
            reference_id,
            field,
            "Source filename contains forbidden "
            "path or filename characters.",
        )

    if any(ord(character) < 32 for character in value):
        _fail(
            reference_id,
            field,
            "Source filename contains control characters.",
        )

    if value.endswith((" ", ".")):
        _fail(
            reference_id,
            field,
            "Source filename must not end with "
            "a space or period.",
        )


def _validate_identifier(
    value: Any,
    pattern: re.Pattern[str],
    reference_id: str,
    field: str,
) -> dict[str, str]:
    """Validate an identifier and return its components."""

    _validate_string(
        value,
        reference_id,
        field,
    )

    match = pattern.fullmatch(value)

    if match is None:
        _fail(
            reference_id,
            field,
            f"Invalid identifier format: {value!r}.",
        )

    components = match.groupdict()

    chapter = int(components["chapter"])
    sequence = int(components["sequence"])

    if chapter < 1:
        _fail(
            reference_id,
            field,
            "Identifier chapter must be positive.",
        )

    if components["chapter"] != f"{chapter:02d}":
        _fail(
            reference_id,
            field,
            "Identifier chapter is not in canonical format.",
        )

    if sequence < 1:
        _fail(
            reference_id,
            field,
            "Identifier sequence must be positive.",
        )

    return components


def _validate_identifier_metadata(
    components: dict[str, str],
    record: dict[str, Any],
    reference_id: str,
    field: str,
) -> None:
    """Check identifier consistency with record metadata."""

    if int(components["standard"]) != record["standard"]:
        _fail(
            reference_id,
            field,
            "Identifier standard does not match metadata.",
        )

    subject = record["subject"].strip().casefold()
    expected_subject = SUBJECT_CODES.get(subject)

    if expected_subject is None:
        _fail(
            reference_id,
            "subject",
            f"Unsupported subject: {record['subject']!r}.",
        )

    if components["subject"] != expected_subject:
        _fail(
            reference_id,
            field,
            "Identifier subject does not match metadata.",
        )

    if int(components["chapter"]) != record["chapter_number"]:
        _fail(
            reference_id,
            field,
            "Identifier chapter does not match metadata.",
        )

    if "language" in components:
        if components["language"].lower() != record["language"]:
            _fail(
                reference_id,
                field,
                "Identifier language does not match metadata.",
            )



# ============================================================
# Supporting context validation
# ============================================================

def _validate_context_reference(
    value: Any,
    reference_id: str,
    field: str,
) -> None:
    """Validate one supporting context reference."""

    _validate_fields(
        value,
        CONTEXT_REFERENCE_FIELDS,
        reference_id,
        field,
    )

    _validate_choice(
        value["context_type"],
        CONTEXT_TYPES,
        reference_id,
        f"{field}.context_type",
    )

    _validate_source_filename(
        value["source_filename"],
        reference_id,
        f"{field}.source_filename",
    )

    _validate_sha256(
        value["source_sha256"],
        reference_id,
        f"{field}.source_sha256",
    )

    _validate_positive_integer(
        value["page_number"],
        reference_id,
        f"{field}.page_number",
    )

    _validate_string(
        value["locator"],
        reference_id,
        f"{field}.locator",
    )

    _validate_string(
        value["description"],
        reference_id,
        f"{field}.description",
    )

    _validate_string(
        value["content"],
        reference_id,
        f"{field}.content",
        allow_none=True,
    )


def _validate_context(
    record: dict[str, Any],
    reference_id: str,
) -> None:
    """Validate context declarations and supporting references."""

    required = record["context_required"]
    context_types = record["context_type"]
    references = record["context_reference"]

    _validate_boolean(
        required,
        reference_id,
        "context_required",
    )

    if type(context_types) is not list:
        _fail(
            reference_id,
            "context_type",
            "Expected a list of context categories.",
        )

    if type(references) is not list:
        _fail(
            reference_id,
            "context_reference",
            "Expected a list of context reference objects.",
        )

    declared_types = set()

    for index, context_type in enumerate(context_types):

        _validate_choice(
            context_type,
            CONTEXT_TYPES,
            reference_id,
            f"context_type[{index}]",
        )

        if context_type in declared_types:
            _fail(
                reference_id,
                f"context_type[{index}]",
                f"Duplicate context type: {context_type!r}.",
            )

        declared_types.add(context_type)

    if not required:

        if context_types or references:
            _fail(
                reference_id,
                "context_required",
                "Context declarations and references must "
                "be empty when context is not required.",
            )

        return

    if not declared_types:
        _fail(
            reference_id,
            "context_type",
            "At least one context type is required.",
        )

    referenced_types = set()
    reference_keys = set()

    for index, context_reference in enumerate(references):

        field = f"context_reference[{index}]"

        _validate_context_reference(
            context_reference,
            reference_id,
            field,
        )

        context_type = context_reference["context_type"]

        if context_type not in declared_types:
            _fail(
                reference_id,
                f"{field}.context_type",
                "Context reference type is not declared "
                "in context_type.",
            )

        referenced_types.add(context_type)

        key = (
            context_type,
            context_reference["source_sha256"],
            context_reference["page_number"],
            context_reference["locator"],
        )

        if key in reference_keys:
            _fail(
                reference_id,
                field,
                "Duplicate supporting context reference.",
            )

        reference_keys.add(key)

    if record["review_status"] == "accepted":

        if not references:
            _fail(
                reference_id,
                "context_reference",
                "Accepted context-dependent questions "
                "must have supporting references.",
            )

        missing_types = declared_types - referenced_types

        if missing_types:
            _fail(
                reference_id,
                "context_reference",
                "Missing references for context types: "
                + ", ".join(sorted(missing_types)),
            )


# ============================================================
# Answer provenance validation
# ============================================================

def _validate_answer_source(
    record: dict[str, Any],
    reference_id: str,
) -> None:
    """Validate the declared provenance of a reference answer."""

    value = record["answer_source"]
    answer_verified = record["answer_verified"]
    accepted = record["review_status"] == "accepted"

    _validate_boolean(
        answer_verified,
        reference_id,
        "answer_verified",
    )

    if value is None:

        if answer_verified or accepted:
            _fail(
                reference_id,
                "answer_source",
                "Verified or accepted answers must "
                "have answer provenance.",
            )

        return

    _validate_fields(
        value,
        ANSWER_SOURCE_FIELDS,
        reference_id,
        "answer_source",
    )

    source_type = value["source_type"]

    _validate_choice(
        source_type,
        ANSWER_SOURCE_TYPES,
        reference_id,
        "answer_source.source_type",
    )

    _validate_string(
        value["locator"],
        reference_id,
        "answer_source.locator",
        allow_none=True,
    )

    _validate_string(
        value["verification_notes"],
        reference_id,
        "answer_source.verification_notes",
        allow_empty=True,
    )

    document_fields = (
        "source_filename",
        "source_sha256",
        "page_number",
    )

    present_fields = [
        name
        for name in document_fields
        if value[name] is not None
    ]

    if present_fields and len(present_fields) != len(
        document_fields
    ):
        _fail(
            reference_id,
            "answer_source",
            "Document filename, SHA-256 and page number "
            "must be supplied together.",
        )

    has_document = len(present_fields) == len(
        document_fields
    )

    if has_document:

        _validate_source_filename(
            value["source_filename"],
            reference_id,
            "answer_source.source_filename",
        )

        _validate_sha256(
            value["source_sha256"],
            reference_id,
            "answer_source.source_sha256",
        )

        _validate_positive_integer(
            value["page_number"],
            reference_id,
            "answer_source.page_number",
        )

    document_source_types = {
        "textbook_answer",
        "textbook_content",
        "official_answer_key",
    }

    if source_type in document_source_types:

        if not has_document:
            _fail(
                reference_id,
                "answer_source",
                "Document-based answers require complete "
                "document provenance.",
            )

        if value["locator"] is None:
            _fail(
                reference_id,
                "answer_source.locator",
                "Document-based answers require "
                "a source locator.",
            )


    if source_type == "independently_solved":

        if not value["verification_notes"].strip():
            _fail(
                reference_id,
                "answer_source.verification_notes",
                "Independently solved answers must "
                "document their derivation or verification "
                "basis in the notes.",
            )

    if source_type == "multiple_sources":

        if not value["verification_notes"].strip():
            _fail(
                reference_id,
                "answer_source.verification_notes",
                "Multiple-source answers must identify "
                "their supporting sources in the notes.",
            )


    if answer_verified or accepted:

        if not value["verification_notes"].strip():
            _fail(
                reference_id,
                "answer_source.verification_notes",
                "Verified answers require nonempty "
                "verification notes.",
            )

        _validate_string(
            record["reference_answer"],
            reference_id,
            "reference_answer",
        )



# ============================================================
# Record identifier validation
# ============================================================

def _validate_record_identifiers(
    record: dict[str, Any],
    reference_id: str,
) -> None:
    """Validate all reference identifiers and their metadata."""

    components = _validate_identifier(
        record["reference_id"],
        REFERENCE_ID_PATTERN,
        reference_id,
        "reference_id",
    )

    _validate_identifier_metadata(
        components,
        record,
        reference_id,
        "reference_id",
    )

    components = _validate_identifier(
        record["concept_id"],
        CONCEPT_ID_PATTERN,
        reference_id,
        "concept_id",
    )

    _validate_identifier_metadata(
        components,
        record,
        reference_id,
        "concept_id",
    )

    pair_id = record["bilingual_pair_id"]

    if pair_id is not None:

        components = _validate_identifier(
            pair_id,
            BILINGUAL_PAIR_ID_PATTERN,
            reference_id,
            "bilingual_pair_id",
        )

        _validate_identifier_metadata(
            components,
            record,
            reference_id,
            "bilingual_pair_id",
        )

    parent_id = record["parent_question_id"]

    if parent_id is not None:

        components = _validate_identifier(
            parent_id,
            REFERENCE_ID_PATTERN,
            reference_id,
            "parent_question_id",
        )

        _validate_identifier_metadata(
            components,
            record,
            reference_id,
            "parent_question_id",
        )

        if parent_id == reference_id:
            _fail(
                reference_id,
                "parent_question_id",
                "A reference cannot be its own parent.",
            )


# ============================================================
# Equivalence validation
# ============================================================

def _validate_equivalence(
    record: dict[str, Any],
    reference_id: str,
) -> None:
    """Validate bilingual equivalence declarations."""

    status = record["equivalence_status"]
    pair_id = record["bilingual_pair_id"]

    if status in {"exact", "partial"}:

        if pair_id is None:
            _fail(
                reference_id,
                "bilingual_pair_id",
                "Exact or partial equivalence requires "
                "a bilingual pair identifier.",
            )

    if status == "unmatched":

        if pair_id is not None:
            _fail(
                reference_id,
                "bilingual_pair_id",
                "Unmatched questions must not have "
                "a bilingual pair identifier.",
            )


# ============================================================
# Eligibility and verification gating
# ============================================================

def _validate_verification(
    record: dict[str, Any],
    reference_id: str,
) -> None:
    """Enforce eligibility and reference acceptance rules."""

    review_status = record["review_status"]
    eligibility_status = record["eligibility_status"]

    source_verified = record["source_verified"]
    answer_verified = record["answer_verified"]

    exclusion_reason = record["exclusion_reason"]

    if eligibility_status == "excluded":

        _validate_string(
            exclusion_reason,
            reference_id,
            "exclusion_reason",
        )

        if review_status != "rejected":
            _fail(
                reference_id,
                "review_status",
                "Excluded references must have "
                "rejected review status.",
            )

    elif exclusion_reason is not None:

        _fail(
            reference_id,
            "exclusion_reason",
            "Only excluded references may contain "
            "an exclusion reason.",
        )

    if review_status == "rejected":

        if eligibility_status != "excluded":
            _fail(
                reference_id,
                "eligibility_status",
                "Rejected references must be excluded.",
            )

    if source_verified:

        _validate_string(
            record["source_excerpt"],
            reference_id,
            "source_excerpt",
        )

        _validate_string(
            record["reference_question"],
            reference_id,
            "reference_question",
        )

        _validate_string(
            record["reviewer_notes"],
            reference_id,
            "reviewer_notes",
        )

    if answer_verified:

        _validate_string(
            record["reference_answer"],
            reference_id,
            "reference_answer",
        )

    if review_status != "accepted":
        return

    if eligibility_status != "eligible":
        _fail(
            reference_id,
            "eligibility_status",
            "Accepted references must be eligible.",
        )

    if not source_verified:
        _fail(
            reference_id,
            "source_verified",
            "Accepted references require "
            "source verification.",
        )

    if not answer_verified:
        _fail(
            reference_id,
            "answer_verified",
            "Accepted references require "
            "answer verification.",
        )

    _validate_string(
        record["reference_question"],
        reference_id,
        "reference_question",
    )

    _validate_string(
        record["reference_answer"],
        reference_id,
        "reference_answer",
    )

    _validate_string(
        record["source_excerpt"],
        reference_id,
        "source_excerpt",
    )

    _validate_string(
        record["reviewer_notes"],
        reference_id,
        "reviewer_notes",
    )

    if record["answer_source"] is None:
        _fail(
            reference_id,
            "answer_source",
            "Accepted references require "
            "answer provenance.",
        )

    if record["context_required"]:

        if not record["context_reference"]:
            _fail(
                reference_id,
                "context_reference",
                "Accepted context-dependent references "
                "require supporting context.",
            )


# ============================================================
# Complete reference record validation
# ============================================================

def validate_reference_record(
    record: Any,
) -> None:
    """Validate one canonical reference record.

    Validation is read-only and does not normalize or
    modify the supplied record.

    A successful validation returns None.

    Invalid records raise ReferenceValidationError.

    Structural validity does not establish actual source
    verification, scientific correctness, or educational
    equivalence.
    """

    reference_id = _get_reference_id(record)

    # --------------------------------------------------------
    # Exact schema validation
    # --------------------------------------------------------

    _validate_fields(
        record,
        REFERENCE_FIELDS,
        reference_id,
        "record",
    )

    # --------------------------------------------------------
    # Educational metadata
    # --------------------------------------------------------

    _validate_positive_integer(
        record["standard"],
        reference_id,
        "standard",
        maximum=12,
    )

    _validate_string(
        record["subject"],
        reference_id,
        "subject",
    )

    if record["subject"].strip().casefold() not in SUBJECT_CODES:
        _fail(
            reference_id,
            "subject",
            "Unsupported subject.",
        )

    _validate_positive_integer(
        record["chapter_number"],
        reference_id,
        "chapter_number",
    )

    _validate_string(
        record["chapter_name"],
        reference_id,
        "chapter_name",
    )

    _validate_choice(
        record["language"],
        LANGUAGES,
        reference_id,
        "language",
    )

    # --------------------------------------------------------
    # Question classification
    # --------------------------------------------------------

    _validate_choice(
        record["question_origin"],
        QUESTION_ORIGINS,
        reference_id,
        "question_origin",
    )

    _validate_choice(
        record["question_type"],
        QUESTION_TYPES,
        reference_id,
        "question_type",
    )

    # --------------------------------------------------------
    # Source traceability
    # --------------------------------------------------------

    _validate_source_filename(
        record["source_filename"],
        reference_id,
        "source_filename",
    )

    _validate_sha256(
        record["source_sha256"],
        reference_id,
        "source_sha256",
    )

    _validate_positive_integer(
        record["page_number"],
        reference_id,
        "page_number",
    )

    _validate_string(
        record["source_question_number"],
        reference_id,
        "source_question_number",
        allow_none=True,
    )

    _validate_string(
        record["source_excerpt"],
        reference_id,
        "source_excerpt",
        allow_empty=True,
    )

    # --------------------------------------------------------
    # Reference question and answer
    # --------------------------------------------------------

    _validate_string(
        record["reference_question"],
        reference_id,
        "reference_question",
        allow_empty=True,
    )

    _validate_string(
        record["reference_answer"],
        reference_id,
        "reference_answer",
        allow_none=True,
    )

    # --------------------------------------------------------
    # Verification metadata
    # --------------------------------------------------------

    _validate_boolean(
        record["source_verified"],
        reference_id,
        "source_verified",
    )

    _validate_boolean(
        record["answer_verified"],
        reference_id,
        "answer_verified",
    )

    _validate_choice(
        record["review_status"],
        REVIEW_STATUSES,
        reference_id,
        "review_status",
    )

    _validate_string(
        record["reviewer_notes"],
        reference_id,
        "reviewer_notes",
        allow_empty=True,
    )

    # --------------------------------------------------------
    # Eligibility and dataset safeguards
    # --------------------------------------------------------

    _validate_choice(
        record["eligibility_status"],
        ELIGIBILITY_STATUSES,
        reference_id,
        "eligibility_status",
    )

    _validate_string(
        record["exclusion_reason"],
        reference_id,
        "exclusion_reason",
        allow_none=True,
    )

    _validate_choice(
        record["equivalence_status"],
        EQUIVALENCE_STATUSES,
        reference_id,
        "equivalence_status",
    )

    _validate_choice(
        record["dataset_split"],
        DATASET_SPLITS,
        reference_id,
        "dataset_split",
    )

    # --------------------------------------------------------
    # Combined validation
    # --------------------------------------------------------

    _validate_record_identifiers(
        record,
        reference_id,
    )

    _validate_equivalence(
        record,
        reference_id,
    )

    _validate_context(
        record,
        reference_id,
    )

    _validate_answer_source(
        record,
        reference_id,
    )

    _validate_verification(
        record,
        reference_id,
    )



# ============================================================
# Dataset identifier uniqueness
# ============================================================

def _build_reference_index(
    records: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Build a unique reference index without modifying records."""

    index = {}

    for record in records:

        reference_id = record["reference_id"]

        if reference_id in index:
            _fail(
                reference_id,
                "reference_id",
                "Duplicate reference identifier.",
            )

        index[reference_id] = record

    return index


# ============================================================
# Bilingual relationship validation
# ============================================================

def _validate_bilingual_pairs(
    records: list[dict[str, Any]],
    *,
    require_complete: bool,
) -> None:
    """Validate bilingual pair membership and consistency."""

    pairs = {}

    for record in records:

        pair_id = record["bilingual_pair_id"]

        if pair_id is None:
            continue

        pairs.setdefault(pair_id, []).append(record)

    for pair_id, members in pairs.items():

        first = members[0]
        reference_id = first["reference_id"]

        languages = set()
        splits = set()
        statuses = set()
        concepts = set()
        origins = set()

        for member in members:

            language = member["language"]

            if language in languages:
                _fail(
                    member["reference_id"],
                    "bilingual_pair_id",
                    f"Pair {pair_id!r} contains duplicate "
                    f"language {language!r}.",
                )

            languages.add(language)
            splits.add(member["dataset_split"])
            statuses.add(member["equivalence_status"])
            concepts.add(member["concept_id"])
            origins.add(member["question_origin"])

        if len(splits) != 1:
            _fail(
                reference_id,
                "dataset_split",
                f"Bilingual pair {pair_id!r} crosses "
                "dataset splits.",
            )

        if len(statuses) != 1:
            _fail(
                reference_id,
                "equivalence_status",
                f"Bilingual pair {pair_id!r} has "
                "inconsistent equivalence statuses.",
            )

        status = first["equivalence_status"]

        if status == "exact":

            if len(concepts) != 1:
                _fail(
                    reference_id,
                    "concept_id",
                    f"Exact bilingual pair {pair_id!r} "
                    "must share one concept identifier.",
                )

            if len(origins) != 1:
                _fail(
                    reference_id,
                    "question_origin",
                    f"Exact bilingual pair {pair_id!r} "
                    "must share one question origin.",
                )

            if require_complete and languages != LANGUAGES:
                _fail(
                    reference_id,
                    "bilingual_pair_id",
                    f"Exact bilingual pair {pair_id!r} "
                    "requires one English and one "
                    "Gujarati reference.",
                )

        if status == "partial":

            if require_complete and languages != LANGUAGES:
                _fail(
                    reference_id,
                    "bilingual_pair_id",
                    f"Partial bilingual pair {pair_id!r} "
                    "requires both language counterparts.",
                )


# ============================================================
# Parent-child relationship validation
# ============================================================

def _validate_parent_relationships(
    index: dict[str, dict[str, Any]],
    *,
    require_complete: bool,
) -> None:
    """Validate parent references and detect circular ancestry."""

    for reference_id, record in index.items():

        parent_id = record["parent_question_id"]

        if parent_id is None:
            continue

        parent = index.get(parent_id)

        if parent is None:

            if require_complete:
                _fail(
                    reference_id,
                    "parent_question_id",
                    f"Referenced parent {parent_id!r} "
                    "does not exist in the dataset.",
                )

            continue

        matching_fields = (
            "standard",
            "chapter_number",
            "language",
            "dataset_split",
            "question_origin",
        )

        for field in matching_fields:

            if record[field] != parent[field]:
                _fail(
                    reference_id,
                    "parent_question_id",
                    f"Parent {parent_id!r} has "
                    f"inconsistent {field!r} metadata.",
                )

        child_subject = record["subject"].strip().casefold()
        parent_subject = parent["subject"].strip().casefold()

        if child_subject != parent_subject:
            _fail(
                reference_id,
                "parent_question_id",
                "Parent and child subjects must match.",
            )

        if record["source_sha256"] != parent["source_sha256"]:
            _fail(
                reference_id,
                "parent_question_id",
                "Parent and child must refer to the "
                "same source document.",
            )

    # Detect cycles without recursive function calls.
    # This also supports deeply nested multipart questions.

    completed = set()

    for reference_id in index:

        if reference_id in completed:
            continue

        current_id = reference_id
        visited = set()

        while current_id is not None:

            if current_id in visited:
                _fail(
                    reference_id,
                    "parent_question_id",
                    f"Circular parent relationship "
                    f"detected at {current_id!r}.",
                )

            if current_id in completed:
                break

            current = index.get(current_id)

            if current is None:
                break

            visited.add(current_id)

            current_id = current["parent_question_id"]

        completed.update(visited)


# ============================================================
# Dataset split and leakage validation
# ============================================================

def _validate_dataset_separation(
    records: list[dict[str, Any]],
) -> None:
    """Detect identifiable leakage between dataset splits."""

    concept_splits = {}
    source_question_splits = {}
    question_text_splits = {}

    for record in records:

        reference_id = record["reference_id"]
        split = record["dataset_split"]
        concept_id = record["concept_id"]

        previous_split = concept_splits.get(concept_id)

        if (
            previous_split is not None
            and previous_split != split
        ):
            _fail(
                reference_id,
                "concept_id",
                f"Concept {concept_id!r} appears in "
                "multiple dataset splits.",
            )

        concept_splits[concept_id] = split

        # Printed source question identifiers provide
        # an additional leakage check for explicit questions.

        question_number = record["source_question_number"]

        if (
            record["question_origin"] == "explicit"
            and question_number is not None
        ):

            source_key = (
                record["source_sha256"],
                record["chapter_number"],
                record["language"],
                question_number.strip(),
            )

            previous_split = source_question_splits.get(
                source_key
            )

            if (
                previous_split is not None
                and previous_split != split
            ):
                _fail(
                    reference_id,
                    "dataset_split",
                    "The same numbered source question "
                    "appears in multiple dataset splits.",
                )

            source_question_splits[source_key] = split

        # Compare normalized question text for exact
        # textual leakage without changing stored text.

        question = " ".join(
            record["reference_question"].split()
        ).casefold()

        if not question:
            continue

        text_key = (
            record["language"],
            question,
        )

        previous_split = question_text_splits.get(
            text_key
        )

        if (
            previous_split is not None
            and previous_split != split
        ):
            _fail(
                reference_id,
                "reference_question",
                "Identical normalized question text "
                "appears in multiple dataset splits.",
            )

        question_text_splits[text_key] = split


# ============================================================
# Complete dataset validation
# ============================================================

def validate_reference_dataset(
    records: Any,
    *,
    require_complete: bool = True,
) -> None:
    """Validate reference records and cross-record relationships.

    Incomplete relationship targets may be permitted during
    candidate construction by setting require_complete=False.

    Duplicate identifiers, conflicting relationships,
    circular ancestry and identifiable dataset leakage
    are rejected in both modes.

    This function never modifies supplied records.

    Successful validation returns None.
    """

    if type(require_complete) is not bool:
        raise ReferenceDataError(
            "require_complete must be an actual Boolean."
        )

    if type(records) is not list:
        raise ReferenceDataError(
            "Reference dataset must be a list of records."
        )

    # Validate every record before constructing indexes.

    for record in records:
        validate_reference_record(record)

    index = _build_reference_index(records)

    _validate_bilingual_pairs(
        records,
        require_complete=require_complete,
    )

    _validate_parent_relationships(
        index,
        require_complete=require_complete,
    )

    _validate_dataset_separation(records)



# ============================================================
# Benchmark readiness validation
# ============================================================

def validate_benchmark_readiness(
    records: Any,
) -> None:
    """Validate a collection selected for benchmark evaluation.

    Every supplied record must be accepted, eligible,
    source-verified and answer-verified.

    Structural readiness does not independently prove
    educational correctness or genuine verification.
    """

    validate_reference_dataset(
        records,
        require_complete=True,
    )

    if not records:
        raise ReferenceDataError(
            "Benchmark dataset must not be empty."
        )

    for record in records:

        reference_id = record["reference_id"]

        if record["review_status"] != "accepted":
            _fail(
                reference_id,
                "review_status",
                "Benchmark references must be accepted.",
            )

        if record["eligibility_status"] != "eligible":
            _fail(
                reference_id,
                "eligibility_status",
                "Benchmark references must be eligible.",
            )

        if record["source_verified"] is not True:
            _fail(
                reference_id,
                "source_verified",
                "Benchmark references require "
                "source verification.",
            )

        if record["answer_verified"] is not True:
            _fail(
                reference_id,
                "answer_verified",
                "Benchmark references require "
                "answer verification.",
            )

        if record["equivalence_status"] == "pending":
            _fail(
                reference_id,
                "equivalence_status",
                "Bilingual equivalence assessment "
                "must be completed before evaluation.",
            )


# ============================================================
# Unified validation interface
# ============================================================

def validate_reference_data(
    data: Any,
    *,
    mode: str = "record",
    require_complete: bool = True,
) -> None:
    """Run the requested reference validation operation."""

    if (
        type(mode) is not str
        or mode not in VALIDATION_MODES
    ):
        raise ReferenceDataError(
            f"Unsupported validation mode: {mode!r}. "
            f"Permitted modes: "
            f"{', '.join(sorted(VALIDATION_MODES))}."
        )

    if type(require_complete) is not bool:
        raise ReferenceDataError(
            "require_complete must be an actual Boolean."
        )

    if mode == "record":

        validate_reference_record(data)
        return

    if mode == "dataset":

        validate_reference_dataset(
            data,
            require_complete=require_complete,
        )
        return

    if not require_complete:
        raise ReferenceDataError(
            "Benchmark readiness requires "
            "complete relationship validation."
        )

    validate_benchmark_readiness(data)


# ============================================================
# Multipart evaluation selection
# ============================================================

def get_atomic_reference_ids(
    records: Any,
    *,
    structural_parent_ids: list[str],
) -> list[str]:
    """Return independently assessable reference identifiers.

    Structural parents are explicitly identified by the
    reviewer after confirming that their assessable content
    is fully represented by their child records.

    Parents are never automatically excluded merely because
    they have children.

    The supplied records and identifiers remain unchanged.
    """

    validate_benchmark_readiness(records)

    if type(structural_parent_ids) is not list:
        raise ReferenceDataError(
            "structural_parent_ids must be a list."
        )

    index = _build_reference_index(records)

    actual_parents = {
        record["parent_question_id"]
        for record in records
        if record["parent_question_id"] is not None
    }

    structural_parents = set()

    for parent_id in structural_parent_ids:

        _validate_identifier(
            parent_id,
            REFERENCE_ID_PATTERN,
            "<dataset>",
            "structural_parent_ids",
        )

        if parent_id in structural_parents:
            _fail(
                parent_id,
                "structural_parent_ids",
                "Duplicate structural parent identifier.",
            )

        if parent_id not in index:
            _fail(
                parent_id,
                "structural_parent_ids",
                "Structural parent does not exist "
                "in the dataset.",
            )

        if parent_id not in actual_parents:
            _fail(
                parent_id,
                "structural_parent_ids",
                "A structural parent must have "
                "at least one child record.",
            )

        structural_parents.add(parent_id)

    # Exact bilingual counterparts must use consistent
    # structural-parent counting decisions.

    pairs = {}

    for record in records:

        if record["equivalence_status"] != "exact":
            continue

        pair_id = record["bilingual_pair_id"]

        pairs.setdefault(pair_id, []).append(record)

    for pair_id, members in pairs.items():

        decisions = {
            member["reference_id"] in structural_parents
            for member in members
        }

        if len(decisions) != 1:
            _fail(
                members[0]["reference_id"],
                "structural_parent_ids",
                f"Exact bilingual pair {pair_id!r} "
                "has inconsistent multipart counting "
                "decisions.",
            )

    return [
        record["reference_id"]
        for record in records
        if record["reference_id"] not in structural_parents
    ]


# ============================================================
# Reference quantity statistics
# ============================================================

def build_reference_statistics(
    records: Any,
    *,
    structural_parent_ids: list[str],
) -> dict[str, Any]:
    """Calculate reference quantities for benchmark evaluation.

    Explicit questions and content-derived questions are
    counted separately.

    Reference counts are benchmark denominators, not
    generated-question recovery or correctness metrics.
    """

    atomic_ids = set(
        get_atomic_reference_ids(
            records,
            structural_parent_ids=structural_parent_ids,
        )
    )

    structural_parents = set(structural_parent_ids)

    def empty_counts() -> dict[str, Any]:

        return {
            "total_records": 0,
            "structural_parent_records": 0,
            "atomic_questions": 0,
            "explicit_questions": 0,
            "content_derived_questions": 0,
            "root_explicit_records": 0,
            "exact_equivalent_questions": 0,
            "partial_equivalent_questions": 0,
            "unmatched_questions": 0,
            "question_types": {
                name: 0
                for name in sorted(QUESTION_TYPES)
            },
        }

    by_language = {
        language: empty_counts()
        for language in sorted(LANGUAGES)
    }

    by_split = {
        split: {
            language: empty_counts()
            for language in sorted(LANGUAGES)
        }
        for split in sorted(DATASET_SPLITS)
    }

    def update_counts(
        counts: dict[str, Any],
        record: dict[str, Any],
    ) -> None:

        reference_id = record["reference_id"]

        counts["total_records"] += 1

        if (
            record["question_origin"] == "explicit"
            and record["parent_question_id"] is None
        ):
            counts["root_explicit_records"] += 1

        if reference_id in structural_parents:
            counts["structural_parent_records"] += 1

        if reference_id not in atomic_ids:
            return

        counts["atomic_questions"] += 1

        if record["question_origin"] == "explicit":
            counts["explicit_questions"] += 1
        else:
            counts["content_derived_questions"] += 1

        equivalence = record["equivalence_status"]

        if equivalence == "exact":
            counts["exact_equivalent_questions"] += 1

        elif equivalence == "partial":
            counts["partial_equivalent_questions"] += 1

        elif equivalence == "unmatched":
            counts["unmatched_questions"] += 1

        counts["question_types"][
            record["question_type"]
        ] += 1

    exact_pairs = set()

    exact_pairs_by_split = {
        split: set()
        for split in DATASET_SPLITS
    }

    for record in records:

        language = record["language"]
        split = record["dataset_split"]

        update_counts(
            by_language[language],
            record,
        )

        update_counts(
            by_split[split][language],
            record,
        )

        if (
            record["reference_id"] in atomic_ids
            and record["equivalence_status"] == "exact"
        ):

            pair_id = record["bilingual_pair_id"]

            exact_pairs.add(pair_id)
            exact_pairs_by_split[split].add(pair_id)

    english_count = by_language["eng"]["atomic_questions"]
    gujarati_count = by_language["guj"]["atomic_questions"]

    split_statistics = {}

    for split in sorted(DATASET_SPLITS):

        english = by_split[split]["eng"]["atomic_questions"]
        gujarati = by_split[split]["guj"]["atomic_questions"]

        split_statistics[split] = {
            "by_language": by_split[split],
            "atomic_questions": english + gujarati,
            "absolute_quantity_gap": abs(
                english - gujarati
            ),
            "exact_bilingual_pairs": len(
                exact_pairs_by_split[split]
            ),
        }

    return {
        "total_records": len(records),
        "structural_parent_records": len(
            structural_parents
        ),
        "atomic_questions": len(atomic_ids),
        "exact_bilingual_pairs": len(exact_pairs),
        "absolute_quantity_gap": abs(
            english_count - gujarati_count
        ),
        "by_language": by_language,
        "by_split": split_statistics,
    }



# ============================================================
# Strict JSON parsing
# ============================================================

def _reject_duplicate_json_keys(
    pairs: list[tuple[str, Any]],
) -> dict[str, Any]:
    """Reject duplicate keys in any JSON object."""

    result = {}

    for key, value in pairs:

        if key in result:
            raise ReferenceDataError(
                f"Duplicate JSON object key: {key!r}."
            )

        result[key] = value

    return result


def _reject_json_constant(
    value: str,
) -> Any:
    """Reject nonstandard JSON numeric constants."""

    raise ReferenceDataError(
        f"Nonstandard JSON constant: {value!r}."
    )


def _parse_reference_json(
    text: str,
) -> dict[str, Any]:
    """Parse exactly one strict JSON reference object."""

    record = json.loads(
        text,
        object_pairs_hook=_reject_duplicate_json_keys,
        parse_constant=_reject_json_constant,
    )

    if type(record) is not dict:
        raise ReferenceDataError(
            "Each JSONL record must be a JSON object."
        )

    return record


# ============================================================
# Canonical JSONL reading
# ============================================================

def read_reference_jsonl(
    path: str | Path,
    *,
    require_complete: bool = True,
    benchmark_ready: bool = False,
    expected_split: str | None = None,
) -> list[dict[str, Any]]:
    """Read and validate a canonical UTF-8 JSONL dataset.

    Every physical line must contain one JSON object.

    Duplicate JSON keys, nonstandard numeric constants,
    malformed JSON, invalid UTF-8 and invalid reference
    records are rejected.

    Empty files are permitted during dataset construction
    but are not permitted for benchmark evaluation.

    The source file and parsed records are never modified.
    """

    if type(require_complete) is not bool:
        raise ReferenceDataError(
            "require_complete must be an actual Boolean."
        )

    if type(benchmark_ready) is not bool:
        raise ReferenceDataError(
            "benchmark_ready must be an actual Boolean."
        )

    if benchmark_ready and not require_complete:
        raise ReferenceDataError(
            "Benchmark readiness requires "
            "complete relationship validation."
        )

    if expected_split is not None:

        _validate_choice(
            expected_split,
            DATASET_SPLITS,
            "<dataset>",
            "expected_split",
        )

    file_path = Path(path)

    records = []
    seen_ids = set()

    try:

        with file_path.open(
            "r",
            encoding="utf-8",
            errors="strict",
        ) as file:

            for line_number, line in enumerate(
                file,
                start=1,
            ):

                if not line.strip():
                    raise ReferenceDataError(
                        f"Blank JSONL record at line "
                        f"{line_number} in {file_path}."
                    )

                try:

                    record = _parse_reference_json(line)

                    validate_reference_record(record)

                    reference_id = record["reference_id"]

                    if reference_id in seen_ids:
                        _fail(
                            reference_id,
                            "reference_id",
                            "Duplicate reference identifier.",
                        )

                    if expected_split is not None:

                        if (
                            record["dataset_split"]
                            != expected_split
                        ):
                            _fail(
                                reference_id,
                                "dataset_split",
                                f"Expected dataset split "
                                f"{expected_split!r}, "
                                f"found "
                                f"{record['dataset_split']!r}.",
                            )

                except (
                    ValueError,
                    RecursionError,
                ) as exc:

                    raise ReferenceDataError(
                        f"Invalid reference JSONL record "
                        f"at line {line_number} "
                        f"in {file_path}: {exc}"
                    ) from exc

                seen_ids.add(reference_id)
                records.append(record)

    except (OSError, UnicodeError) as exc:

        raise ReferenceDataError(
            f"Unable to read reference JSONL file "
            f"{file_path}: {exc}"
        ) from exc

    try:

        if benchmark_ready:

            validate_benchmark_readiness(records)

        else:

            validate_reference_dataset(
                records,
                require_complete=require_complete,
            )

    except ReferenceDataError as exc:

        raise ReferenceDataError(
            f"Dataset validation failed for "
            f"{file_path}: {exc}"
        ) from exc

    return records




# ============================================================
# Canonical JSONL serialization
# ============================================================

def _serialize_reference_record(
    record: dict[str, Any],
) -> str:
    """Serialize one record using canonical field ordering."""

    ordered_record = {
        field: record[field]
        for field in REFERENCE_FIELDS
    }

    return json.dumps(
        ordered_record,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )


# ============================================================
# Transactional JSONL writing
# ============================================================

def write_reference_jsonl(
    path: str | Path,
    records: Any,
    *,
    require_complete: bool = True,
    benchmark_ready: bool = False,
    expected_split: str | None = None,
    overwrite: bool = False,
) -> None:
    """Validate and transactionally publish a JSONL dataset.

    Records are validated before any destination changes.

    A temporary file is created in the destination directory,
    written using strict UTF-8, flushed, synchronized and
    independently read back for validation.

    The destination is published only after successful
    validation and exact record comparison.

    Existing destinations are protected by default.

    This function never modifies supplied reference records
    or automatically changes verification statuses.
    """

    # --------------------------------------------------------
    # Validate writer options
    # --------------------------------------------------------

    if type(require_complete) is not bool:
        raise ReferenceDataError(
            "require_complete must be an actual Boolean."
        )

    if type(benchmark_ready) is not bool:
        raise ReferenceDataError(
            "benchmark_ready must be an actual Boolean."
        )

    if type(overwrite) is not bool:
        raise ReferenceDataError(
            "overwrite must be an actual Boolean."
        )

    if benchmark_ready and not require_complete:
        raise ReferenceDataError(
            "Benchmark readiness requires "
            "complete relationship validation."
        )

    if expected_split is not None:

        _validate_choice(
            expected_split,
            DATASET_SPLITS,
            "<dataset>",
            "expected_split",
        )

    # --------------------------------------------------------
    # Validate all records before writing
    # --------------------------------------------------------

    if benchmark_ready:

        validate_benchmark_readiness(records)

    else:

        validate_reference_dataset(
            records,
            require_complete=require_complete,
        )

    if expected_split is not None:

        for record in records:

            if record["dataset_split"] != expected_split:
                _fail(
                    record["reference_id"],
                    "dataset_split",
                    f"Expected dataset split "
                    f"{expected_split!r}, found "
                    f"{record['dataset_split']!r}.",
                )

    # --------------------------------------------------------
    # Protect the destination
    # --------------------------------------------------------

    file_path = Path(path)

    if not file_path.parent.is_dir():
        raise ReferenceDataError(
            f"Destination directory does not exist: "
            f"{file_path.parent}."
        )

    if file_path.is_symlink():
        raise ReferenceDataError(
            f"Symbolic link destinations are not allowed: "
            f"{file_path}."
        )

    if file_path.exists():

        if not file_path.is_file():
            raise ReferenceDataError(
                f"Destination is not a regular file: "
                f"{file_path}."
            )

        if not overwrite:
            raise ReferenceDataError(
                f"Destination already exists: {file_path}. "
                "Explicit overwrite permission is required."
            )

    temporary_path = None

    try:

        # ----------------------------------------------------
        # Write to an isolated temporary file
        # ----------------------------------------------------

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            errors="strict",
            newline="\n",
            prefix=f".{file_path.name}.",
            suffix=".tmp",
            dir=file_path.parent,
            delete=False,
        ) as temporary_file:

            temporary_path = Path(temporary_file.name)

            for record in records:

                serialized = _serialize_reference_record(
                    record
                )

                temporary_file.write(serialized)
                temporary_file.write("\n")

            temporary_file.flush()

            os.fsync(temporary_file.fileno())

        # ----------------------------------------------------
        # Independently validate persisted records
        # ----------------------------------------------------

        persisted_records = read_reference_jsonl(
            temporary_path,
            require_complete=require_complete,
            benchmark_ready=benchmark_ready,
            expected_split=expected_split,
        )

        if len(persisted_records) != len(records):
            raise ReferenceDataError(
                "Persisted record count does not match "
                "the supplied record count."
            )

        if persisted_records != records:
            raise ReferenceDataError(
                "Persisted records differ from "
                "the supplied reference records."
            )

        # ----------------------------------------------------
        # Recheck destination before publication
        # ----------------------------------------------------

        if file_path.is_symlink():
            raise ReferenceDataError(
                f"Destination became a symbolic link: "
                f"{file_path}."
            )

        if overwrite:

            os.replace(
                temporary_path,
                file_path,
            )

            temporary_path = None

        else:

            # Hard-link publication prevents accidental
            # replacement if another process creates the
            # destination during temporary-file validation.

            os.link(
                temporary_path,
                file_path,
            )

    except (
        OSError,
        UnicodeError,
        ValueError,
    ) as exc:

        raise ReferenceDataError(
            f"Unable to publish reference JSONL dataset "
            f"{file_path}: {exc}"
        ) from exc

    finally:

        # ----------------------------------------------------
        # Remove temporary files after success or failure
        # ----------------------------------------------------

        if temporary_path is not None:

            try:

                temporary_path.unlink(
                    missing_ok=True
                )

            except OSError as exc:

                raise ReferenceDataError(
                    f"Unable to remove temporary reference "
                    f"file {temporary_path}: {exc}"
                ) from exc



# ============================================================
# CSV field serialization
# ============================================================

def _serialize_reference_csv_value(
    value: Any,
) -> str:
    """Serialize a reference value for spreadsheet review."""

    if value is None:
        return ""

    if type(value) is bool:
        return "true" if value else "false"

    if type(value) is int:
        return str(value)

    if type(value) in (list, dict):
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

    if type(value) is str:
        return value

    raise ReferenceDataError(
        f"Unsupported CSV value type: "
        f"{type(value).__name__}."
    )


def _protect_csv_cell(
    value: str,
) -> str:
    """Reduce spreadsheet formula-injection risk.

    Potential formula expressions are exported as text.
    The canonical JSONL record remains unchanged.
    """

    stripped = value.lstrip()

    if stripped.startswith(
        ("=", "+", "-", "@")
    ):
        return "'" + value

    if value.startswith(
        ("\t", "\r", "\n")
    ):
        return "'" + value

    return value


def _build_reference_csv_row(
    record: dict[str, Any],
) -> list[str]:
    """Build a CSV row using the canonical field order."""

    return [
        _protect_csv_cell(
            _serialize_reference_csv_value(
                record[field]
            )
        )
        for field in REFERENCE_FIELDS
    ]


# ============================================================
# CSV persistence verification
# ============================================================

def _verify_reference_csv(
    path: Path,
    expected_rows: list[list[str]],
) -> None:
    """Verify the persisted CSV header and every field."""

    with path.open(
        "r",
        encoding="utf-8-sig",
        errors="strict",
        newline="",
    ) as file:

        reader = csv.reader(
            file,
            strict=True,
        )

        actual_header = next(
            reader,
            None,
        )

        expected_header = list(
            REFERENCE_FIELDS
        )

        if actual_header != expected_header:
            raise ReferenceDataError(
                "Persisted CSV header does not match "
                "the canonical reference schema."
            )

        actual_rows = list(reader)

    if len(actual_rows) != len(expected_rows):
        raise ReferenceDataError(
            "Persisted CSV row count does not match "
            "the expected reference count."
        )

    for index, (
        actual_row,
        expected_row,
    ) in enumerate(
        zip(actual_rows, expected_rows),
        start=2,
    ):

        if len(actual_row) != len(
            REFERENCE_FIELDS
        ):
            raise ReferenceDataError(
                f"Invalid CSV field count at "
                f"logical row {index}."
            )

        if actual_row != expected_row:
            raise ReferenceDataError(
                f"Persisted CSV values differ from "
                f"expected values at logical row "
                f"{index}."
            )


# ============================================================
# Transactional reference CSV export
# ============================================================

def export_reference_csv(
    path: str | Path,
    records: Any,
    *,
    require_complete: bool = True,
    benchmark_ready: bool = False,
    expected_split: str | None = None,
    overwrite: bool = False,
) -> None:
    """Export validated reference records for manual review.

    JSONL remains the canonical reference format.

    CSV uses UTF-8 with BOM for spreadsheet compatibility,
    canonical field ordering and JSON-encoded nested values.

    Potential spreadsheet formulas are escaped as text.

    The export is validated before publication and never
    modifies the supplied reference records.
    """

    if type(require_complete) is not bool:
        raise ReferenceDataError(
            "require_complete must be an actual Boolean."
        )

    if type(benchmark_ready) is not bool:
        raise ReferenceDataError(
            "benchmark_ready must be an actual Boolean."
        )

    if type(overwrite) is not bool:
        raise ReferenceDataError(
            "overwrite must be an actual Boolean."
        )

    if benchmark_ready and not require_complete:
        raise ReferenceDataError(
            "Benchmark readiness requires "
            "complete relationship validation."
        )

    if expected_split is not None:

        _validate_choice(
            expected_split,
            DATASET_SPLITS,
            "<dataset>",
            "expected_split",
        )

    # --------------------------------------------------------
    # Validate all supplied records
    # --------------------------------------------------------

    if benchmark_ready:

        validate_benchmark_readiness(records)

    else:

        validate_reference_dataset(
            records,
            require_complete=require_complete,
        )

    if expected_split is not None:

        for record in records:

            if record["dataset_split"] != expected_split:
                _fail(
                    record["reference_id"],
                    "dataset_split",
                    f"Expected dataset split "
                    f"{expected_split!r}, found "
                    f"{record['dataset_split']!r}.",
                )

    expected_rows = [
        _build_reference_csv_row(record)
        for record in records
    ]

    # --------------------------------------------------------
    # Protect the destination
    # --------------------------------------------------------

    file_path = Path(path)

    if file_path.suffix.casefold() != ".csv":
        raise ReferenceDataError(
            "CSV export destination must use "
            "the .csv extension."
        )

    if not file_path.parent.is_dir():
        raise ReferenceDataError(
            f"Destination directory does not exist: "
            f"{file_path.parent}."
        )

    if file_path.is_symlink():
        raise ReferenceDataError(
            f"Symbolic link destinations are not allowed: "
            f"{file_path}."
        )

    if file_path.exists():

        if not file_path.is_file():
            raise ReferenceDataError(
                f"Destination is not a regular file: "
                f"{file_path}."
            )

        if not overwrite:
            raise ReferenceDataError(
                f"Destination already exists: {file_path}. "
                "Explicit overwrite permission is required."
            )

    temporary_path = None

    try:

        # ----------------------------------------------------
        # Write an isolated temporary CSV file
        # ----------------------------------------------------

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            errors="strict",
            newline="",
            prefix=f".{file_path.name}.",
            suffix=".tmp",
            dir=file_path.parent,
            delete=False,
        ) as temporary_file:

            temporary_path = Path(
                temporary_file.name
            )

            writer = csv.writer(
                temporary_file,
                quoting=csv.QUOTE_ALL,
                lineterminator="\r\n",
            )

            writer.writerow(
                REFERENCE_FIELDS
            )

            writer.writerows(
                expected_rows
            )

            temporary_file.flush()

            os.fsync(
                temporary_file.fileno()
            )

        # ----------------------------------------------------
        # Verify persisted CSV content
        # ----------------------------------------------------

        _verify_reference_csv(
            temporary_path,
            expected_rows,
        )

        # ----------------------------------------------------
        # Publish only after successful verification
        # ----------------------------------------------------

        if file_path.is_symlink():
            raise ReferenceDataError(
                f"Destination became a symbolic link: "
                f"{file_path}."
            )

        if overwrite:

            os.replace(
                temporary_path,
                file_path,
            )

            temporary_path = None

        else:

            os.link(
                temporary_path,
                file_path,
            )

    except (
        OSError,
        UnicodeError,
        ValueError,
        csv.Error,
    ) as exc:

        raise ReferenceDataError(
            f"Unable to publish reference CSV export "
            f"{file_path}: {exc}"
        ) from exc

    finally:

        if temporary_path is not None:

            try:

                temporary_path.unlink(
                    missing_ok=True
                )

            except OSError as exc:

                raise ReferenceDataError(
                    f"Unable to remove temporary CSV "
                    f"file {temporary_path}: {exc}"
                ) from exc