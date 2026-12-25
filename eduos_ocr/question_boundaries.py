
"""Auditable question boundary detection for EduOS.

Detects candidate markers without modifying cleaned content.
Candidate detection does not establish question completeness
or scientific correctness.
"""

from __future__ import annotations

import re
from collections import Counter

from .content_structuring import (
    PILOT_CHAPTER_ID,
    PILOT_SOURCE_SHA256,
    fingerprint_cleaned_pages,
    validate_page_completeness,
    detect_topic_headings,
    make_source_span,
)


BOUNDARY_SCHEMA_VERSION = "1.0"

BOUNDARY_PROFILE_ID = (
    "CBSE-CHEM-U07-ENG-BOUNDARIES-V1"
)

EXPECTED_CLEANED_FINGERPRINT = (
    "43c199c5e41eb5c7e8e6dfb8706798d365"
    "5f454a78b4015ed468b891940e23d5"
)


NUMBER_PATTERN = re.compile(
    r"(?m)^[ \t]*(7\.\d{1,2})(?![\d.])"
    r"(?=[ \t\n]|$)"
)


EXAMPLE_PATTERN = re.compile(
    r"(?m)^[ \t]*Example[ \t]+"
    r"(7\.\d{1,2})(?![\d.])"
    r"(?:[ \t]*Example[ \t]+\1"
    r"(?![\d.]))*"
)


ANSWER_SECTION_PATTERN = re.compile(
    r"(?mi)^[ \t]*Answers[ \t\n]+"
    r"to[ \t\n]+"
    r"(?:Some[ \t\n]+)?"
    r"Intext[ \t\n]+Questions\b"
)


CATEGORY_PREFIXES = {
    "worked_example": "EXM",
    "intext_question": "INT",
    "exercise_question": "EXR",
    "textbook_answer": "ANS",
}


EXPECTED_CATEGORY_COUNTS = {
    "worked_example": 7,
    "intext_question": 12,
    "exercise_question": 33,
    "textbook_answer": 9,
}


# Verified page windows for the current pilot.
# These are not universal textbook rules.

INTEXT_PAGE_PROFILE = {
    3: ("7.1", "7.2"),
    6: ("7.3",),
    11: ("7.4", "7.5"),
    21: ("7.6", "7.7", "7.8", "7.9"),
    28: ("7.10", "7.11"),
    29: ("7.12",),
}


EXAMPLE_PAGE_PROFILE = {
    6: "7.1",
    9: "7.2",
    12: "7.3",
    15: "7.4",
    20: "7.5",
    24: "7.6",
    27: "7.7",
}


EXERCISE_PAGE_PROFILE = {
    30: tuple(
        f"7.{n}" for n in range(1, 13)
    ),
    31: tuple(
        f"7.{n}" for n in range(13, 23)
    ),
    32: tuple(
        f"7.{n}" for n in range(23, 34)
    ),
}


ANSWER_PAGE_PROFILE = {
    33: (
        "7.1", "7.2", "7.3",
        "7.4", "7.5", "7.7", "7.10",
    ),
    34: ("7.11", "7.12"),
}


def validate_boundary_profile(pages):
    """Reject incompatible source datasets."""

    validate_page_completeness(pages)

    if pages[0]["source_sha256"] != PILOT_SOURCE_SHA256:
        raise ValueError(
            "Unsupported question boundary source"
        )

    fingerprint = fingerprint_cleaned_pages(pages)

    if fingerprint != EXPECTED_CLEANED_FINGERPRINT:
        raise ValueError(
            "Cleaned dataset fingerprint mismatch"
        )

    return fingerprint


def make_candidate_id(category, number):
    """Create a deterministic category-specific ID."""

    if category not in CATEGORY_PREFIXES:
        raise ValueError(
            f"Unsupported category: {category}"
        )

    prefix = CATEGORY_PREFIXES[category]

    return (
        f"{PILOT_CHAPTER_ID}-{prefix}-{number}"
    )


def make_boundary_candidate(
    page,
    category,
    number,
    start,
    end,
    flags=None,
    repeated_label_count=1,
):
    """Create an exact source-backed marker candidate."""

    text = page["cleaned_text"]

    span = make_source_span(
        page,
        start,
        end,
    )

    candidate_flags = set(flags or [])

    candidate_flags.add(
        "body_boundary_not_verified"
    )

    return {
        "schema_version": BOUNDARY_SCHEMA_VERSION,
        "candidate_id": make_candidate_id(
            category,
            number,
        ),
        "chapter_id": PILOT_CHAPTER_ID,
        "boundary_profile_id": BOUNDARY_PROFILE_ID,
        "category": category,
        "source_question_number": number,
        "marker_text": text[start:end],
        "source_span": span,
        "repeated_label_count": repeated_label_count,
        "inherited_quality_flags": sorted(
            set(page["quality_flags"])
        ),
        "boundary_flags": sorted(candidate_flags),
        "boundary_status": "candidate",
        "review_status": "pending",
        "generation_eligibility": "pending",
    }


def overlaps_heading(
    start,
    end,
    heading_intervals,
):
    """Prevent topic headings becoming questions."""

    return any(
        start < heading_end
        and end > heading_start
        for heading_start, heading_end
        in heading_intervals
    )


def detect_number_candidates(
    page,
    heading_intervals,
):
    """Detect numbered markers excluding headings."""

    candidates = []

    for match in NUMBER_PATTERN.finditer(
        page["cleaned_text"]
    ):
        start = match.start()
        end = match.end()

        if overlaps_heading(
            start,
            end,
            heading_intervals,
        ):
            continue

        candidates.append({
            "number": match.group(1),
            "start": start,
            "end": end,
        })

    return candidates


def get_number_category(page_number):
    """Determine category from verified page context."""

    if page_number in INTEXT_PAGE_PROFILE:
        return (
            "intext_question",
            INTEXT_PAGE_PROFILE[page_number],
        )

    if page_number in EXERCISE_PAGE_PROFILE:
        return (
            "exercise_question",
            EXERCISE_PAGE_PROFILE[page_number],
        )

    if page_number in ANSWER_PAGE_PROFILE:
        return (
            "textbook_answer",
            ANSWER_PAGE_PROFILE[page_number],
        )

    return None, ()


def get_boundary_flags(category, number):
    """Record known marker and context limitations."""

    flags = set()

    if category == "worked_example":
        flags.add(
            "example_body_location_requires_review"
        )

    if category == "intext_question":
        if number in {
            "7.1", "7.2", "7.3",
            "7.4", "7.5", "7.11", "7.12",
        }:
            flags.add(
                "question_context_requires_review"
            )

    if category == "textbook_answer":

        flags.add(
            "answer_association_unverified"
        )

        if number in {"7.4", "7.5"}:
            flags.add(
                "ambiguous_answer_group"
            )

        if number in {"7.10", "7.12"}:
            flags.add(
                "damaged_scientific_content"
            )

        if number == "7.11":
            flags.add(
                "answer_option_identifier_only"
            )

    return flags


def detect_question_boundaries(pages):
    """Detect pilot question and answer markers."""

    original_fingerprint = (
        validate_boundary_profile(pages)
    )

    manifest = detect_topic_headings(pages)

    heading_intervals = {}

    for heading in manifest["heading_occurrences"]:
        page_number = heading["page_number"]

        heading_intervals.setdefault(
            page_number,
            [],
        ).append((
            heading["start_offset"],
            heading["end_offset"],
        ))

    candidates = []
    unresolved_numbers = []
    excluded_heading_numbers = 0
    raw_number_count = 0

    answer_section_markers = []

    for page in pages:

        page_number = page["page_number"]
        text = page["cleaned_text"]

        intervals = heading_intervals.get(
            page_number,
            [],
        )

        raw_number_count += len(
            list(NUMBER_PATTERN.finditer(text))
        )

        for match in ANSWER_SECTION_PATTERN.finditer(
            text
        ):
            answer_section_markers.append({
                "marker_text": match.group(),
                "source_span": make_source_span(
                    page,
                    match.start(),
                    match.end(),
                ),
                "review_status": "pending",
            })

        # Detect worked examples separately.

        example_matches = list(
            EXAMPLE_PATTERN.finditer(text)
        )

        expected_example = (
            EXAMPLE_PAGE_PROFILE.get(page_number)
        )

        observed_examples = [
            match.group(1)
            for match in example_matches
        ]

        expected_examples = (
            [expected_example]
            if expected_example is not None
            else []
        )

        if observed_examples != expected_examples:
            raise ValueError(
                "Unexpected worked example markers "
                f"on page {page_number}: "
                f"{observed_examples}"
            )

        for match in example_matches:

            number = match.group(1)

            repetitions = len(
                re.findall(
                    r"Example[ \t]+"
                    + re.escape(number)
                    + r"(?![\d.])",
                    match.group(),
                )
            )

            flags = get_boundary_flags(
                "worked_example",
                number,
            )

            if repetitions > 1:
                flags.add(
                    "repeated_example_label"
                )

            candidates.append(
                make_boundary_candidate(
                    page,
                    "worked_example",
                    number,
                    match.start(),
                    match.end(),
                    flags,
                    repetitions,
                )
            )

        # Detect numbered questions and answers.

        numbered = detect_number_candidates(
            page,
            intervals,
        )

        excluded_heading_numbers += (
            len(list(NUMBER_PATTERN.finditer(text)))
            - len(numbered)
        )

        category, expected_numbers = (
            get_number_category(page_number)
        )

        observed_numbers = []

        for item in numbered:

            number = item["number"]

            if (
                category is None
                or number not in expected_numbers
            ):
                unresolved_numbers.append({
                    "number": number,
                    "source_span": make_source_span(
                        page,
                        item["start"],
                        item["end"],
                    ),
                    "review_status": "pending",
                })

                continue

            observed_numbers.append(number)

            candidates.append(
                make_boundary_candidate(
                    page,
                    category,
                    number,
                    item["start"],
                    item["end"],
                    get_boundary_flags(
                        category,
                        number,
                    ),
                )
            )

        if observed_numbers != list(expected_numbers):
            raise ValueError(
                "Unexpected numbered marker sequence "
                f"on page {page_number}: "
                f"{observed_numbers}"
            )

    if len(answer_section_markers) != 1:
        raise ValueError(
            "Expected one textbook answer section"
        )

    if (
        answer_section_markers[0]["source_span"]
        ["page_number"] != 33
    ):
        raise ValueError(
            "Unexpected answer section location"
        )

    candidates.sort(
        key=lambda item: (
            item["source_span"]["page_number"],
            item["source_span"]["start_offset"],
        )
    )

    for order, candidate in enumerate(
        candidates,
        start=1,
    ):
        candidate["extraction_order"] = order

    report = verify_boundary_candidates(
        pages,
        candidates,
    )

    report.update({
        "raw_number_candidates": raw_number_count,
        "excluded_heading_numbers": (
            excluded_heading_numbers
        ),
        "unresolved_number_candidates": len(
            unresolved_numbers
        ),
        "answer_section_markers": len(
            answer_section_markers
        ),
        "original_input_unchanged": (
            fingerprint_cleaned_pages(pages)
            == original_fingerprint
        ),
    })

    if not report["original_input_unchanged"]:
        raise ValueError(
            "Cleaned input records were modified"
        )

    if raw_number_count != 60:
        raise ValueError(
            "Unexpected raw number candidate count"
        )

    if excluded_heading_numbers != 6:
        raise ValueError(
            "Unexpected excluded heading count"
        )

    if unresolved_numbers:
        raise ValueError(
            "Unresolved numbered markers detected"
        )

    return {
        "schema_version": BOUNDARY_SCHEMA_VERSION,
        "chapter_id": PILOT_CHAPTER_ID,
        "boundary_profile_id": BOUNDARY_PROFILE_ID,
        "cleaned_input_sha256": original_fingerprint,
        "boundary_candidates": candidates,
        "answer_section_markers": (
            answer_section_markers
        ),
        "unresolved_number_candidates": (
            unresolved_numbers
        ),
        "boundary_report": report,
    }


def verify_boundary_candidates(pages, candidates):
    """Verify marker provenance and candidate integrity."""

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    seen_ids = set()
    intervals = {}
    counts = Counter()

    for candidate in candidates:

        candidate_id = candidate["candidate_id"]
        category = candidate["category"]
        number = candidate["source_question_number"]

        if candidate_id in seen_ids:
            raise ValueError(
                f"Duplicate candidate ID: {candidate_id}"
            )

        seen_ids.add(candidate_id)

        if candidate_id != make_candidate_id(
            category,
            number,
        ):
            raise ValueError(
                "Invalid deterministic candidate ID"
            )

        span = candidate["source_span"]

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
                "Invalid candidate source provenance"
            )

        if (
            page["cleaned_text"][start:end]
            != candidate["marker_text"]
        ):
            raise ValueError(
                "Candidate marker text mismatch"
            )

        if candidate["review_status"] != "pending":
            raise ValueError(
                "Unexpected candidate review status"
            )

        if (
            candidate["generation_eligibility"]
            != "pending"
        ):
            raise ValueError(
                "Unexpected generation eligibility"
            )

        if candidate["boundary_status"] != "candidate":
            raise ValueError(
                "Unexpected boundary status"
            )

        intervals.setdefault(
            page_number,
            [],
        ).append((start, end))

        counts[category] += 1

    for page_number, spans in intervals.items():

        previous_end = 0

        for start, end in sorted(spans):

            if start < previous_end:
                raise ValueError(
                    "Overlapping boundary markers "
                    f"on page {page_number}"
                )

            previous_end = end

    if dict(counts) != EXPECTED_CATEGORY_COUNTS:
        raise ValueError(
            f"Unexpected category counts: {dict(counts)}"
        )

    question_count = sum(
        count
        for category, count in counts.items()
        if category != "textbook_answer"
    )

    return {
        "total_boundary_candidates": len(candidates),
        "question_candidates": question_count,
        "answer_candidates": counts["textbook_answer"],
        "category_counts": dict(sorted(counts.items())),
        "duplicate_candidate_ids": 0,
        "overlapping_markers": 0,
        "invalid_source_spans": 0,
        "automatically_approved_candidates": 0,
        "exact_marker_provenance_verified": True,
        "full_question_bodies_verified": False,
        "answer_associations_verified": False,
    }