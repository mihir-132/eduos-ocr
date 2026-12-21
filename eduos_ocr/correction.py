
"""Source-preserving automated correction framework.

Corrections are stored separately from original content.
Every proposed replacement creates an audit record.

No correction is automatically source-verified or approved.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class CorrectionRecord:
    """Immutable record of one proposed correction."""

    field: str
    original: str
    replacement: str
    correction_type: str
    method: str
    reason: str
    sequence: int
    start_offset: int
    end_offset: int
    source_verified: bool = False


class CorrectionSession:
    """Maintain original and proposed corrected content."""

    SUPPORTED_LANGUAGES = frozenset({
        "guj",
        "hin",
        "eng",
    })

    ALLOWED_FIELDS = frozenset({
        "question",
        "answer",
    })

    REQUIRED_FIELDS = (
        "draft_id",
        "question_language",
        "question_type",
        "question",
        "answer",
        "source_filename",
        "source_sha256",
        "page_number",
        "source_excerpt",
    )

    RESERVED_EXPORT_FIELDS = frozenset({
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
    })

    def __init__(self, draft: dict[str, Any]):

        missing = [
            field
            for field in self.REQUIRED_FIELDS
            if field not in draft
        ]

        if missing:
            raise ValueError(
                "Missing required draft fields: "
                + ", ".join(missing)
            )

        language = draft["question_language"]

        if language not in self.SUPPORTED_LANGUAGES:
            raise ValueError(
                f"Unsupported language: {language}"
            )

        for field in ("question", "answer"):
            if not isinstance(draft[field], str):
                raise ValueError(
                    f"{field} must be a string."
                )

        # Independent snapshot of the original draft.
        self._original_draft = deepcopy(draft)

        self._corrected_question = draft["question"]
        self._corrected_answer = draft["answer"]

        self._records = []

        self._source_verified = False
        self._validation_status = "Not validated"
        self._review_status = "Pending"

    # Read-only original draft snapshot.

    @property
    def original_draft(self) -> dict[str, Any]:
        """Return an independent copy of the original draft."""

        return deepcopy(self._original_draft)

    # Read-only source metadata.

    @property
    def draft_id(self):
        return self._original_draft["draft_id"]

    @property
    def language(self):
        return self._original_draft[
            "question_language"
        ]

    @property
    def question_type(self):
        return self._original_draft["question_type"]

    @property
    def source_filename(self):
        return self._original_draft["source_filename"]

    @property
    def source_sha256(self):
        return self._original_draft["source_sha256"]

    @property
    def page_number(self):
        return self._original_draft["page_number"]

    @property
    def source_excerpt(self):
        return self._original_draft["source_excerpt"]

    # Original content.

    @property
    def original_question(self):
        return self._original_draft["question"]

    @property
    def original_answer(self):
        return self._original_draft["answer"]

    # Proposed corrected content.

    @property
    def corrected_question(self):
        return self._corrected_question

    @property
    def corrected_answer(self):
        return self._corrected_answer

    # Correction history and verification state.

    @property
    def records(self):
        # Return a separate list to protect audit history.
        return list(self._records)

    @property
    def has_corrections(self):
        return bool(self._records)

    @property
    def source_verified(self):
        return self._source_verified

    @property
    def validation_status(self):
        return self._validation_status

    @property
    def review_status(self):
        return self._review_status

    def propose(
        self,
        *,
        field: str,
        original: str,
        replacement: str,
        correction_type: str,
        method: str,
        reason: str,
    ) -> CorrectionRecord:
        """Propose one exact, unambiguous replacement.

        The original draft is never modified.
        Replacement offsets refer to the current text
        immediately before this correction.
        """

        if field not in self.ALLOWED_FIELDS:
            raise ValueError(
                f"Correction not allowed for field: {field}"
            )

        required_values = {
            "original": original,
            "replacement": replacement,
            "correction_type": correction_type,
            "method": method,
            "reason": reason,
        }

        for name, value in required_values.items():

            if not isinstance(value, str):
                raise ValueError(
                    f"{name} must be a string."
                )

            if not value.strip():
                raise ValueError(
                    f"{name} must not be empty."
                )

        if original == replacement:
            raise ValueError(
                "Correction does not change the content."
            )

        if field == "question":
            current = self._corrected_question
        else:
            current = self._corrected_answer

        start = current.find(original)

        if start == -1:
            raise ValueError(
                "Original expression not found "
                "in the current content."
            )

        # Detect repeated and overlapping occurrences.
        if current.find(original, start + 1) != -1:
            raise ValueError(
                "Ambiguous correction: original expression "
                "appears multiple times."
            )

        end = start + len(original)

        corrected = (
            current[:start]
            + replacement
            + current[end:]
        )

        record = CorrectionRecord(
            field=field,
            original=original,
            replacement=replacement,
            correction_type=correction_type,
            method=method,
            reason=reason,
            sequence=len(self._records) + 1,
            start_offset=start,
            end_offset=end,
            source_verified=False,
        )

        # Apply the proposed change only after validation.
        if field == "question":
            self._corrected_question = corrected
        else:
            self._corrected_answer = corrected

        self._records.append(record)

        # Every new correction requires fresh validation.
        self._source_verified = False
        self._validation_status = "Not validated"
        self._review_status = "Pending"

        return record



    def propose_at(
        self,
        *,
        field: str,
        start_offset: int,
        end_offset: int,
        original: str,
        replacement: str,
        correction_type: str,
        method: str,
        reason: str,
    ) -> CorrectionRecord:
        """Propose a replacement at an explicit occurrence.

        Offsets refer to Unicode character positions
        in the current text immediately before correction.

        The caller must establish contextual evidence
        for the targeted occurrence.

        No correction is automatically source-verified
        or approved.
        """

        # Restrict corrections to question and answer.
        if (
            not isinstance(field, str)
            or field not in self.ALLOWED_FIELDS
        ):
            raise ValueError(
                f"Correction not allowed for field: {field}"
            )

        # Validate all required correction information.
        required_values = {
            "original": original,
            "replacement": replacement,
            "correction_type": correction_type,
            "method": method,
            "reason": reason,
        }

        for name, value in required_values.items():

            if not isinstance(value, str):
                raise ValueError(
                    f"{name} must be a string."
                )

            if not value.strip():
                raise ValueError(
                    f"{name} must not be empty."
                )

        # Reject replacements that change nothing.
        if original == replacement:
            raise ValueError(
                "Correction does not change the content."
            )

        # Require actual integer offsets.
        # Boolean values must not be accepted as integers.
        if (
            type(start_offset) is not int
            or type(end_offset) is not int
        ):
            raise ValueError(
                "Correction offsets must be integers."
            )

        # Retrieve the current proposed content.
        if field == "question":
            current = self._corrected_question
        else:
            current = self._corrected_answer

        # Reject negative, reversed, empty or
        # out-of-range offsets.
        if not (
            0 <= start_offset
            < end_offset
            <= len(current)
        ):
            raise ValueError(
                "Correction offsets are out of range "
                "or incorrectly ordered."
            )

        # Ensure the selected span has the correct length.
        if end_offset - start_offset != len(original):
            raise ValueError(
                "Correction span length does not match "
                "the original expression."
            )

        # Ensure the exact expression exists at the
        # specified location in the current text.
        if current[start_offset:end_offset] != original:
            raise ValueError(
                "Original expression does not match "
                "the specified correction offsets."
            )

        # Replace only the explicitly selected occurrence.
        corrected = (
            current[:start_offset]
            + replacement
            + current[end_offset:]
        )

        # Create an immutable audit record.
        record = CorrectionRecord(
            field=field,
            original=original,
            replacement=replacement,
            correction_type=correction_type,
            method=method,
            reason=reason,
            sequence=len(self._records) + 1,
            start_offset=start_offset,
            end_offset=end_offset,
            source_verified=False,
        )

        # Apply the proposed correction only after
        # all validation checks have passed.
        if field == "question":
            self._corrected_question = corrected
        else:
            self._corrected_answer = corrected

        self._records.append(record)

        # Every correction requires fresh validation
        # and independent source verification.
        self._source_verified = False
        self._validation_status = "Not validated"
        self._review_status = "Pending"

        return record



    def to_dict(self) -> dict[str, Any]:
        """Export original content and correction history."""

        collisions = sorted(
            set(self._original_draft).intersection(
                self.RESERVED_EXPORT_FIELDS
            )
        )

        if collisions:
            raise ValueError(
                "Reserved correction metadata field collision: "
                + ", ".join(collisions)
            )

        result = deepcopy(self._original_draft)

        result.update({
            "original_question": self.original_question,
            "original_answer": self.original_answer,
            "corrected_question": self.corrected_question,
            "corrected_answer": self.corrected_answer,
            "correction_count": len(self._records),
            "has_corrections": self.has_corrections,
            "source_verified": self.source_verified,
            "validation_status": self.validation_status,
            "review_status": self.review_status,
            "corrections": [
                asdict(record)
                for record in self._records
            ],
        })

        return result
