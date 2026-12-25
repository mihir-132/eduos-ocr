
"""Non-destructive cross-page continuation assessment.

Assess physical page boundaries using verified source
markers without merging or approving educational content.
"""

from __future__ import annotations

from collections import Counter

from .content_structuring import (
    PILOT_CHAPTER_ID,
    fingerprint_cleaned_pages,
    make_source_span,
)

from .question_boundaries import (
    detect_question_boundaries,
    validate_boundary_profile,
)

from .worked_examples import extract_worked_examples
from .intext_questions import extract_intext_questions
from .exercise_questions import extract_exercise_questions
from .textbook_answers import extract_textbook_answers


CONTINUATION_SCHEMA_VERSION = "1.0"

CONTINUATION_PROFILE_ID = (
    "CBSE-CHEM-U07-ENG-CONTINUATION-V1"
)


EXPECTED_FLAGGED_IDS = {
    f"{PILOT_CHAPTER_ID}-EXR-7.12",
    f"{PILOT_CHAPTER_ID}-EXR-7.22",
    f"{PILOT_CHAPTER_ID}-EXR-7.33",
    f"{PILOT_CHAPTER_ID}-ANS-7.10",
    f"{PILOT_CHAPTER_ID}-ANS-7.12",
}


def collect_records(pages):
    """Collect verified records without modifying them."""

    worked = extract_worked_examples(pages)
    intext = extract_intext_questions(pages)
    exercises = extract_exercise_questions(pages)
    answers = extract_textbook_answers(pages)

    records = (
        worked["worked_examples"]
        + intext["intext_questions"]
        + exercises["exercise_questions"]
        + answers["textbook_answers"]
    )

    if len(records) != 61:
        raise ValueError(
            "Unexpected continuation input count"
        )

    return records


def get_record_id(record):
    """Return the category-specific record ID."""

    if "question_id" in record:
        return record["question_id"]

    return record["answer_id"]


def get_record_parts(record):
    """Collect independently owned source parts."""

    parts = []

    for key in (
        "question_parts",
        "solution_parts",
        "unresolved_parts",
        "solution_marker_parts",
        "answer_parts",
    ):
        parts.extend(record.get(key, []))

    for key in (
        "question_marker",
        "example_marker",
        "answer_marker",
    ):
        if key in record:
            parts.append(record[key])

    return parts


def get_page_end_parts(record, page_map):
    """Find all owned parts ending at a page boundary."""

    candidates = []

    for part in get_record_parts(record):

        span = part["source_span"]

        page_number = span["page_number"]

        page = page_map[page_number]

        start = span["start_offset"]
        end = span["end_offset"]

        if span != make_source_span(
            page,
            start,
            end,
        ):
            raise ValueError(
                "Invalid continuation source span"
            )

        if part["text"] != (
            page["cleaned_text"][start:end]
        ):
            raise ValueError(
                "Continuation source text mismatch"
            )

        if end == len(page["cleaned_text"]):
            candidates.append(part)

    return candidates


def build_next_page_events(boundary_result):
    """Index verified question and section markers."""

    events = {}

    for marker in boundary_result[
        "boundary_candidates"
    ]:

        span = marker["source_span"]

        events.setdefault(
            span["page_number"],
            [],
        ).append({
            "event_type": "record_marker",
            "category": marker["category"],
            "record_id": marker["candidate_id"],
            "text": marker["marker_text"],
            "source_span": span,
        })

    for marker in boundary_result[
        "answer_section_markers"
    ]:

        span = marker["source_span"]

        events.setdefault(
            span["page_number"],
            [],
        ).append({
            "event_type": "section_marker",
            "category": "textbook_answer_section",
            "record_id": None,
            "text": marker["marker_text"],
            "source_span": span,
        })

    for page_events in events.values():

        page_events.sort(
            key=lambda event: (
                event["source_span"]["start_offset"],
                event["source_span"]["end_offset"],
            )
        )

    return events


def assess_page_boundary(
    record,
    part,
    page_map,
    events,
):
    """Assess a page boundary without merging content."""

    record_id = get_record_id(record)

    span = part["source_span"]

    page_number = span["page_number"]

    next_page_number = page_number + 1

    next_event = None
    prefix_text = None
    prefix_span = None

    if next_page_number not in page_map:

        if page_number != max(page_map):
            raise ValueError(
                "Unexpected missing physical page"
            )

        status = "end_of_document"

        reason = "final_physical_page"

        next_page_number = None

    else:

        next_page = page_map[next_page_number]

        next_text = next_page["cleaned_text"]

        next_events = events.get(
            next_page_number,
            [],
        )

        if next_events:

            next_event = next_events[0]

            event_span = next_event["source_span"]

            start = event_span["start_offset"]
            end = event_span["end_offset"]

            if event_span != make_source_span(
                next_page,
                start,
                end,
            ):
                raise ValueError(
                    "Invalid next-page marker provenance"
                )

            if next_event["text"] != next_text[start:end]:
                raise ValueError(
                    "Next-page marker text mismatch"
                )

            prefix_text = next_text[:start]

            if start > 0:
                prefix_span = make_source_span(
                    next_page,
                    0,
                    start,
                )

            if prefix_text.strip():

                status = "continuation_unresolved"

                reason = (
                    "unclassified_text_before_next_marker"
                )

            elif next_event["event_type"] == (
                "section_marker"
            ):

                status = "section_transition"

                reason = (
                    "next_page_starts_with_section_marker"
                )

            else:

                status = "new_record_boundary"

                reason = (
                    "next_page_starts_with_record_marker"
                )

        else:

            status = "continuation_unresolved"

            reason = "no_verified_next_page_marker"

            prefix_text = next_text

            if next_text:
                prefix_span = make_source_span(
                    next_page,
                    0,
                    len(next_text),
                )

    content_status = record.get(
        "answer_content_status",
        record.get("question_content_status"),
    )

    return {
        "schema_version": CONTINUATION_SCHEMA_VERSION,
        "assessment_id": (
            f"{record_id}-CONT-P{page_number:03d}"
            f"-{span['start_offset']}"
        ),
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": CONTINUATION_PROFILE_ID,
        "record_id": record_id,
        "record_category": record.get(
            "question_category",
            record.get("answer_category"),
        ),
        "source_question_number": record[
            "source_question_number"
        ],
        "source_page": page_number,
        "next_page": next_page_number,
        "page_end_source_span": span,
        "page_end_text": part["text"],
        "next_page_event": next_event,
        "next_page_prefix_text": prefix_text,
        "next_page_prefix_span": prefix_span,
        "continuation_status": status,
        "assessment_reason": reason,
        "original_content_status": content_status,
        "previously_flagged": (
            record.get("continuation_status")
            == "pending_review"
        ),
        "automatic_merge_performed": False,
        "source_ownership_changed": False,
        "content_completeness_verified": False,
        "scientific_correctness_verified": False,
        "review_status": "pending",
        "generation_eligibility": "pending",
    }


def build_continuation_assessments(pages):
    """Independently scan all question and answer records."""

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    records = collect_records(pages)

    record_ids = [
        get_record_id(record)
        for record in records
    ]

    if len(set(record_ids)) != len(record_ids):
        raise ValueError(
            "Duplicate continuation input record ID"
        )

    flagged_ids = {
        get_record_id(record)
        for record in records
        if record.get("continuation_status")
        == "pending_review"
    }

    if flagged_ids != EXPECTED_FLAGGED_IDS:
        raise ValueError(
            "Unexpected flagged continuation records"
        )

    boundary_result = detect_question_boundaries(
        pages
    )

    events = build_next_page_events(
        boundary_result
    )

    assessments = []

    for record in records:

        parts = get_page_end_parts(
            record,
            page_map,
        )

        for part in parts:

            assessments.append(
                assess_page_boundary(
                    record,
                    part,
                    page_map,
                    events,
                )
            )

    assessments.sort(
        key=lambda item: (
            item["source_page"],
            item["page_end_source_span"][
                "start_offset"
            ],
            item["record_id"],
        )
    )

    return assessments


def verify_continuation_assessments(
    pages,
    assessments,
):
    """Verify assessment integrity and safety."""

    validate_boundary_profile(pages)

    expected = build_continuation_assessments(
        pages
    )

    if assessments != expected:
        raise ValueError(
            "Continuation assessment mismatch"
        )

    seen_ids = set()
    assessed_record_ids = set()
    assessed_flagged_ids = set()

    statuses = Counter()

    for assessment in assessments:

        assessment_id = assessment["assessment_id"]

        if assessment_id in seen_ids:
            raise ValueError(
                "Duplicate continuation assessment ID"
            )

        seen_ids.add(assessment_id)

        record_id = assessment["record_id"]

        assessed_record_ids.add(record_id)

        if assessment["previously_flagged"]:
            assessed_flagged_ids.add(record_id)

        statuses[
            assessment["continuation_status"]
        ] += 1

        for key in (
            "automatic_merge_performed",
            "source_ownership_changed",
            "content_completeness_verified",
            "scientific_correctness_verified",
        ):

            if assessment[key] is not False:
                raise ValueError(
                    f"Unsafe continuation field: {key}"
                )

        if assessment["review_status"] != "pending":
            raise ValueError(
                "Premature continuation approval"
            )

        if assessment[
            "generation_eligibility"
        ] != "pending":
            raise ValueError(
                "Premature generation eligibility"
            )

    if assessed_flagged_ids != EXPECTED_FLAGGED_IDS:
        raise ValueError(
            "Missing flagged continuation assessment"
        )

    return {
        "records_scanned": 61,
        "previously_flagged_records": len(
            EXPECTED_FLAGGED_IDS
        ),
        "previously_flagged_records_assessed": len(
            assessed_flagged_ids
        ),
        "page_end_assessments": len(assessments),
        "unique_page_end_records": len(
            assessed_record_ids
        ),
        "additional_page_end_records": len(
            assessed_record_ids
            - EXPECTED_FLAGGED_IDS
        ),
        "continuation_status_counts": dict(
            sorted(statuses.items())
        ),
        "duplicate_assessment_ids": 0,
        "missing_flagged_assessments": 0,
        "automatic_merges_performed": 0,
        "source_ownership_changes": 0,
        "automatically_approved_records": 0,
        "assessment_integrity_verified": True,
        "full_cross_page_completeness_verified": False,
        "scientific_correctness_verified": False,
    }


def review_cross_page_continuation(pages):
    """Produce an independent continuation review report."""

    original_fingerprint = (
        validate_boundary_profile(pages)
    )

    assessments = build_continuation_assessments(
        pages
    )

    report = verify_continuation_assessments(
        pages,
        assessments,
    )

    report["original_input_unchanged"] = (
        fingerprint_cleaned_pages(pages)
        == original_fingerprint
    )

    if not report["original_input_unchanged"]:
        raise ValueError(
            "Original cleaned input was modified"
        )

    return {
        "schema_version": CONTINUATION_SCHEMA_VERSION,
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": CONTINUATION_PROFILE_ID,
        "cleaned_input_sha256": original_fingerprint,
        "continuation_assessments": assessments,
        "continuation_report": report,
    }
