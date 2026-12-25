
"""Source-backed exercise question extraction for EduOS.

Uses verified sequential question markers.
Preserves original scientific notation and source text.
Does not reconstruct missing diagrams or answers.
"""

from __future__ import annotations

from collections import Counter

from .content_structuring import (
    PILOT_CHAPTER_ID,
    fingerprint_cleaned_pages,
    detect_topic_headings,
    make_source_span,
)

from .question_boundaries import (
    detect_question_boundaries,
    validate_boundary_profile,
)

from .worked_examples import (
    extract_source_parts,
    combine_source_parts,
    extract_worked_examples,
)

from .intext_questions import (
    extract_intext_questions,
)

from .source_ownership import (
    build_heading_interval_map,
    verify_no_reserved_overlap,
)


EXERCISE_SCHEMA_VERSION = "1.0"

EXERCISE_PROFILE_ID = (
    "CBSE-CHEM-U07-ENG-EXERCISES-V1"
)


EXPECTED_PAGE_NUMBERS = {
    30: tuple(
        f"7.{number}"
        for number in range(1, 13)
    ),
    31: tuple(
        f"7.{number}"
        for number in range(13, 23)
    ),
    32: tuple(
        f"7.{number}"
        for number in range(23, 34)
    ),
}


PARTIAL_QUESTIONS = frozenset({
    "7.1",
    "7.23",
    "7.32",
    "7.33",
})


QUESTION_SPECIFIC_FLAGS = {
    "7.1": [
        "missing_compound_structures",
        "visual_context_required",
    ],
    "7.3": [
        "source_question_reference_requires_review",
    ],
    "7.20": [
        "damaged_conversion_arrows",
        "scientific_context_required",
    ],
    "7.23": [
        "missing_ether_structures",
        "visual_context_required",
    ],
    "7.32": [
        "fragmented_alcohol_structures",
        "visual_context_required",
    ],
    "7.33": [
        "missing_reaction_context",
        "unclosed_hint_parenthesis",
        "visual_context_required",
    ],
}


def make_exercise_question_id(number):
    """Create a deterministic exercise question ID."""

    return f"{PILOT_CHAPTER_ID}-EXR-{number}"


def get_exercise_boundaries(pages):
    """Group verified exercise markers by page."""

    result = detect_question_boundaries(pages)

    grouped = {}

    for candidate in result["boundary_candidates"]:

        if candidate["category"] != "exercise_question":
            continue

        page_number = candidate["source_span"][
            "page_number"
        ]

        grouped.setdefault(
            page_number,
            [],
        ).append(candidate)

    if set(grouped) != set(EXPECTED_PAGE_NUMBERS):
        raise ValueError(
            "Unexpected exercise source pages"
        )

    for page_number, boundaries in grouped.items():

        boundaries.sort(
            key=lambda item: item["source_span"][
                "start_offset"
            ]
        )

        observed = tuple(
            item["source_question_number"]
            for item in boundaries
        )

        if observed != EXPECTED_PAGE_NUMBERS[
            page_number
        ]:
            raise ValueError(
                "Unexpected exercise question sequence "
                f"on page {page_number}"
            )

    return grouped


def make_exercise_question(
    page,
    boundary,
    body_end,
    is_last_on_page,
):
    """Create an exact source-backed exercise candidate."""

    number = boundary["source_question_number"]

    marker_span = boundary["source_span"]

    body_start = marker_span["end_offset"]

    if body_start >= body_end:
        raise ValueError(
            f"Empty exercise body: {number}"
        )

    question_parts = extract_source_parts(
        page,
        [(body_start, body_end)],
    )

    question_text = combine_source_parts(
        question_parts
    )

    if not question_text.strip():
        raise ValueError(
            f"Blank exercise body: {number}"
        )

    flags = set(
        QUESTION_SPECIFIC_FLAGS.get(
            number,
            [],
        )
    )

    flags.update(
        boundary["boundary_flags"]
    )

    flags.discard(
        "body_boundary_not_verified"
    )

    flags.add(
        "body_boundaries_candidate"
    )

    flags.add(
        "answer_association_unverified"
    )

    if is_last_on_page:
        flags.add(
            "page_end_boundary_requires_review"
        )

    inherited_flags = sorted(
        set(page["quality_flags"])
    )

    context_types = set()

    if "visual_context_required" in flags:
        context_types.add("visual")

    if (
        "visual_context_review_required"
        in inherited_flags
    ):
        context_types.add("visual")

    if (
        "table_context_review_required"
        in inherited_flags
    ):
        context_types.add("table")

    if (
        "scientific_context_required" in flags
        or set(inherited_flags).intersection({
            "scientific_context_review_required",
            "split_hybridisation_notation",
            "ambiguous_ligature_or_reaction_symbol",
            "private_use_symbol",
        })
    ):
        context_types.add("scientific")

    content_status = (
        "partial"
        if number in PARTIAL_QUESTIONS
        else "text_available"
    )

    return {
        "schema_version": EXERCISE_SCHEMA_VERSION,
        "question_id": boundary["candidate_id"],
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": EXERCISE_PROFILE_ID,
        "question_origin": "textbook_existing",
        "question_category": "exercise_question",
        "source_question_number": number,
        "topic_id": None,
        "topic_assignment_status": "unresolved",
        "question_text": question_text,
        "question_parts": question_parts,
        "question_marker": {
            "text": boundary["marker_text"],
            "source_span": marker_span,
        },
        "question_content_status": content_status,
        "unresolved_context_ids": [],
        "answer_text": None,
        "answer_parts": [],
        "answer_availability": "unknown",
        "answer_link_status": "pending",
        "body_boundary_status": "candidate",
        "continuation_status": (
            "pending_review"
            if is_last_on_page
            else "not_assessed"
        ),
        "context_required": (
            True if context_types else None
        ),
        "context_types": sorted(context_types),
        "inherited_quality_flags": inherited_flags,
        "extraction_flags": sorted(flags),
        "review_status": "pending",
        "generation_eligibility": "pending",
    }


def build_exercise_records(pages):
    """Derive body boundaries from consecutive markers."""

    grouped = get_exercise_boundaries(pages)

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    questions = []

    for page_number in sorted(grouped):

        page = page_map[page_number]

        boundaries = grouped[page_number]

        for index, boundary in enumerate(boundaries):

            is_last = (
                index == len(boundaries) - 1
            )

            if is_last:

                body_end = len(
                    page["cleaned_text"]
                )

            else:

                body_end = boundaries[index + 1][
                    "source_span"
                ]["start_offset"]

            question = make_exercise_question(
                page,
                boundary,
                body_end,
                is_last,
            )

            questions.append(question)

    return questions


def collect_previous_question_intervals(pages):
    """Collect previously owned question source spans."""

    worked = extract_worked_examples(pages)

    intext = extract_intext_questions(pages)

    intervals = {}

    def register(part):

        span = part["source_span"]

        intervals.setdefault(
            span["page_number"],
            [],
        ).append((
            span["start_offset"],
            span["end_offset"],
        ))

    for example in worked["worked_examples"]:

        parts = (
            example["question_parts"]
            + example["solution_parts"]
            + example["unresolved_parts"]
            + example["solution_marker_parts"]
            + [example["example_marker"]]
        )

        for part in parts:
            register(part)

    for question in intext["intext_questions"]:

        parts = (
            question["question_parts"]
            + [question["question_marker"]]
        )

        for part in parts:
            register(part)

    for context in intext["unresolved_contexts"]:

        for part in context["source_parts"]:
            register(part)

    return intervals


def verify_exercise_questions(pages, questions):
    """Verify exercise provenance and ownership."""

    validate_boundary_profile(pages)

    expected_records = build_exercise_records(
        pages
    )

    if len(questions) != 33:
        raise ValueError(
            "Expected exactly 33 exercise questions"
        )

    expected_map = {
        question["question_id"]: question
        for question in expected_records
    }

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    seen_ids = set()

    statuses = Counter()

    page_counts = Counter()

    intervals_by_page = {}

    source_part_count = 0

    extracted_characters = 0

    question_body_characters = 0

    for question in questions:

        question_id = question["question_id"]

        number = question["source_question_number"]

        if question_id in seen_ids:
            raise ValueError(
                f"Duplicate exercise ID: {question_id}"
            )

        seen_ids.add(question_id)

        if question_id != make_exercise_question_id(
            number
        ):
            raise ValueError(
                "Invalid deterministic exercise ID"
            )

        if question_id not in expected_map:
            raise ValueError(
                "Unexpected exercise question"
            )

        if question != expected_map[question_id]:
            raise ValueError(
                f"Exercise record mismatch: {number}"
            )

        if question["review_status"] != "pending":
            raise ValueError(
                "Unexpected review status"
            )

        if (
            question["generation_eligibility"]
            != "pending"
        ):
            raise ValueError(
                "Unexpected generation eligibility"
            )

        if question["answer_text"] is not None:
            raise ValueError(
                "Premature answer assignment"
            )

        if question["answer_parts"]:
            raise ValueError(
                "Premature answer source assignment"
            )

        if question["answer_link_status"] != "pending":
            raise ValueError(
                "Unexpected answer link status"
            )

        if question["question_text"] != combine_source_parts(
            question["question_parts"]
        ):
            raise ValueError(
                "Question reconstruction failed"
            )

        marker = question["question_marker"]

        page_number = marker["source_span"][
            "page_number"
        ]

        page_counts[page_number] += 1

        statuses[
            question["question_content_status"]
        ] += 1

        parts = (
            [marker]
            + question["question_parts"]
        )

        for part in parts:

            span = part["source_span"]

            if span["page_number"] != page_number:
                raise ValueError(
                    "Unexpected exercise source page"
                )

            page = page_map[page_number]

            start = span["start_offset"]
            end = span["end_offset"]

            if span != make_source_span(
                page,
                start,
                end,
            ):
                raise ValueError(
                    "Invalid source provenance"
                )

            if (
                part["text"]
                != page["cleaned_text"][start:end]
            ):
                raise ValueError(
                    "Exact source text mismatch"
                )

            intervals_by_page.setdefault(
                page_number,
                [],
            ).append((start, end))

            source_part_count += 1

            extracted_characters += end - start

        question_body_characters += len(
            question["question_text"]
        )

    if seen_ids != set(expected_map):
        raise ValueError(
            "Missing exercise question IDs"
        )

    if dict(page_counts) != {
        30: 12,
        31: 10,
        32: 11,
    }:
        raise ValueError(
            "Unexpected exercise page counts"
        )

    if dict(statuses) != {
        "partial": 4,
        "text_available": 29,
    }:
        raise ValueError(
            "Unexpected content status counts"
        )

    # Verify contiguous ownership of the exercise
    # regions, including markers and whitespace.

    for page_number, intervals in (
        intervals_by_page.items()
    ):

        ordered = sorted(intervals)

        cursor = ordered[0][0]

        expected_start = (
            10 if page_number == 30 else 0
        )

        if cursor != expected_start:
            raise ValueError(
                "Unexpected exercise region start"
            )

        for start, end in ordered:

            if start != cursor:
                raise ValueError(
                    "Gap or overlap in exercise "
                    f"source ownership on page "
                    f"{page_number}"
                )

            cursor = end

        if cursor != len(
            page_map[page_number]["cleaned_text"]
        ):
            raise ValueError(
                "Incomplete exercise region coverage"
            )

    # Reserve the independent Exercises heading.

    if (
        page_map[30]["cleaned_text"][:10]
        != "Exercises\n"
    ):
        raise ValueError(
            "Unexpected exercise section marker"
        )

    verify_no_reserved_overlap(
        intervals_by_page,
        {30: [(0, 10)]},
        reserved_name="exercise section marker",
    )

    # Prevent ownership conflicts with topic headings.

    manifest = detect_topic_headings(pages)

    heading_intervals = build_heading_interval_map(
        manifest
    )

    verify_no_reserved_overlap(
        intervals_by_page,
        heading_intervals,
        reserved_name="topic heading",
    )

    # Prevent conflicts with previous question records.

    previous_intervals = (
        collect_previous_question_intervals(pages)
    )

    verify_no_reserved_overlap(
        intervals_by_page,
        previous_intervals,
        reserved_name="previous question content",
    )

    return {
        "exercise_question_candidates": len(questions),
        "question_content_status_counts": dict(
            sorted(statuses.items())
        ),
        "question_counts_by_page": dict(
            sorted(page_counts.items())
        ),
        "questions_with_source_text": sum(
            bool(question["question_text"].strip())
            for question in questions
        ),
        "source_part_count": source_part_count,
        "extracted_source_characters": (
            extracted_characters
        ),
        "question_body_characters": (
            question_body_characters
        ),
        "question_marker_characters": (
            extracted_characters
            - question_body_characters
        ),
        "page_end_candidates": sum(
            question["continuation_status"]
            == "pending_review"
            for question in questions
        ),
        "duplicate_question_ids": 0,
        "overlapping_source_spans": 0,
        "missing_exercise_region_characters": 0,
        "topic_heading_span_overlaps": 0,
        "section_marker_span_overlaps": 0,
        "previous_question_span_overlaps": 0,
        "invalid_source_spans": 0,
        "automatically_approved_questions": 0,
        "answers_assigned": 0,
        "exercise_region_coverage_percent": 100.0,
        "exact_source_text_verified": True,
        "full_question_completeness_verified": False,
        "cross_page_continuation_verified": False,
        "scientific_correctness_verified": False,
        "answer_associations_verified": False,
    }


def extract_exercise_questions(pages):
    """Extract all 33 exercise question candidates."""

    original_fingerprint = (
        validate_boundary_profile(pages)
    )

    questions = build_exercise_records(pages)

    report = verify_exercise_questions(
        pages,
        questions,
    )

    report["original_input_unchanged"] = (
        fingerprint_cleaned_pages(pages)
        == original_fingerprint
    )

    if not report["original_input_unchanged"]:
        raise ValueError(
            "Cleaned input records were modified"
        )

    return {
        "schema_version": EXERCISE_SCHEMA_VERSION,
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": EXERCISE_PROFILE_ID,
        "cleaned_input_sha256": original_fingerprint,
        "exercise_questions": questions,
        "extraction_report": report,
    }
