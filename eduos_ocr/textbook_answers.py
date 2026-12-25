
"""Source-backed textbook answer extraction for EduOS.

Preserves original answer text, source provenance,
ambiguous answer groups and pending associations.

This profile is specific to the verified CBSE
Class 12 Chemistry Unit 7 English pilot.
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
)

from .intext_questions import (
    extract_intext_questions,
)

from .exercise_questions import (
    extract_exercise_questions,
    collect_previous_question_intervals,
)

from .source_ownership import (
    build_heading_interval_map,
    verify_no_reserved_overlap,
)


ANSWER_SCHEMA_VERSION = "1.0"

ANSWER_PROFILE_ID = (
    "CBSE-CHEM-U07-ENG-ANSWERS-V1"
)


# Page, marker start, marker end,
# provisional body end, content status.

ANSWER_PROFILE = {
    "7.1": (33, 33, 36, 126, "text_available"),
    "7.2": (33, 126, 129, 161, "text_available"),
    "7.3": (33, 161, 164, 328, "text_available"),
    "7.4": (33, 328, 331, 332, "unresolved"),
    "7.5": (33, 332, 335, 400, "unresolved"),
    "7.7": (33, 400, 403, 562, "text_available"),
    "7.10": (33, 562, 566, 700, "partial"),
    "7.11": (
        34, 0, 4, 10,
        "option_identifier_only",
    ),
    "7.12": (34, 10, 14, 87, "partial"),
}


EXPECTED_STATUS_COUNTS = {
    "text_available": 4,
    "partial": 2,
    "unresolved": 2,
    "option_identifier_only": 1,
}


AMBIGUOUS_ANSWER_NUMBERS = frozenset({
    "7.4",
    "7.5",
})


SHARED_CONTEXT_ID = (
    f"{PILOT_CHAPTER_ID}-CTX-ANS-001"
)


ANSWER_SPECIFIC_FLAGS = {
    "7.1": [
        "question_visual_context_required",
    ],
    "7.2": [
        "question_visual_context_required",
    ],
    "7.3": [
        "question_visual_context_required",
    ],
    "7.4": [
        "independent_answer_body_unresolved",
        "shared_answer_context_unresolved",
        "visual_context_required",
    ],
    "7.5": [
        "independent_answer_body_unresolved",
        "shared_answer_context_unresolved",
        "visual_context_required",
    ],
    "7.10": [
        "damaged_scientific_content",
        "reaction_notation_requires_review",
        "page_end_boundary_requires_review",
    ],
    "7.11": [
        "answer_option_identifier_only",
        "question_options_required",
        "visual_context_required",
    ],
    "7.12": [
        "damaged_scientific_content",
        "private_use_symbols_preserved",
        "visual_context_required",
        "page_end_boundary_requires_review",
    ],
}


def make_answer_id(number):
    """Create a deterministic textbook answer ID."""

    return f"{PILOT_CHAPTER_ID}-ANS-{number}"


def make_candidate_question_id(number):
    """Create an unverified intext association."""

    return f"{PILOT_CHAPTER_ID}-INT-{number}"


def make_shared_answer_context(page):
    """Preserve ambiguous answer fragments independently."""

    parts = extract_source_parts(
        page,
        [
            (331, 332),
            (335, 400),
        ],
    )

    text = combine_source_parts(parts)

    if len(text) != 66:
        raise ValueError(
            "Unexpected shared answer context length"
        )

    return {
        "schema_version": ANSWER_SCHEMA_VERSION,
        "context_id": SHARED_CONTEXT_ID,
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": ANSWER_PROFILE_ID,
        "context_type": "unresolved_answer_fragment",
        "text": text,
        "source_parts": parts,
        "candidate_answer_ids": [
            make_answer_id("7.4"),
            make_answer_id("7.5"),
        ],
        "candidate_question_ids": [
            make_candidate_question_id("7.4"),
            make_candidate_question_id("7.5"),
        ],
        "reason": "ambiguous_answer_group",
        "association_status": "unresolved",
        "ownership_flags": [
            "discontiguous_source_context",
            "shared_answer_context",
        ],
        "inherited_quality_flags": sorted(
            set(page["quality_flags"])
        ),
        "review_status": "pending",
        "generation_eligibility": "pending",
    }


def make_answer_record(page, boundary):
    """Create an exact source-backed answer candidate."""

    number = boundary["source_question_number"]

    if number not in ANSWER_PROFILE:
        raise ValueError(
            f"Unexpected answer number: {number}"
        )

    (
        expected_page,
        marker_start,
        marker_end,
        body_end,
        content_status,
    ) = ANSWER_PROFILE[number]

    span = boundary["source_span"]

    if (
        page["page_number"] != expected_page
        or span["page_number"] != expected_page
        or span["start_offset"] != marker_start
        or span["end_offset"] != marker_end
    ):
        raise ValueError(
            f"Unexpected answer boundary: {number}"
        )

    if boundary["candidate_id"] != make_answer_id(
        number
    ):
        raise ValueError(
            f"Unexpected answer ID: {number}"
        )

    if number in AMBIGUOUS_ANSWER_NUMBERS:

        answer_parts = []
        answer_text = None
        context_ids = [SHARED_CONTEXT_ID]

    else:

        answer_parts = extract_source_parts(
            page,
            [(marker_end, body_end)],
        )

        answer_text = combine_source_parts(
            answer_parts
        )

        context_ids = []

        if not answer_text.strip():
            raise ValueError(
                f"Empty answer body: {number}"
            )

    flags = set(
        boundary["boundary_flags"]
    )

    flags.update(
        ANSWER_SPECIFIC_FLAGS.get(number, [])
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

    inherited_flags = sorted(
        set(page["quality_flags"])
    )

    context_types = set()

    if set(flags).intersection({
        "visual_context_required",
        "question_visual_context_required",
    }):
        context_types.add("visual")

    if (
        "damaged_scientific_content" in flags
        or set(inherited_flags).intersection({
            "scientific_context_review_required",
            "private_use_symbol",
            "ambiguous_ligature_or_reaction_symbol",
            "split_hybridisation_notation",
        })
    ):
        context_types.add("scientific")

    if "question_options_required" in flags:
        context_types.add("question_options")

    return {
        "schema_version": ANSWER_SCHEMA_VERSION,
        "answer_id": boundary["candidate_id"],
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": ANSWER_PROFILE_ID,
        "answer_origin": "textbook_existing",
        "answer_category": "intext_answer",
        "source_question_number": number,
        "candidate_question_id": (
            make_candidate_question_id(number)
        ),
        "answer_text": answer_text,
        "answer_parts": answer_parts,
        "answer_marker": {
            "text": boundary["marker_text"],
            "source_span": span,
        },
        "answer_content_status": content_status,
        "unresolved_context_ids": context_ids,
        "association_status": "pending",
        "body_boundary_status": "candidate",
        "continuation_status": (
            "pending_review"
            if number in {"7.10", "7.12"}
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


def build_answer_records(pages):
    """Build answer records from verified markers."""

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    if len(page_map[33]["cleaned_text"]) != 700:
        raise ValueError(
            "Unexpected answer page 33 length"
        )

    if len(page_map[34]["cleaned_text"]) != 87:
        raise ValueError(
            "Unexpected answer page 34 length"
        )

    boundaries = detect_question_boundaries(
        pages
    )

    markers = [
        item
        for item in boundaries["boundary_candidates"]
        if item["category"] == "textbook_answer"
    ]

    markers.sort(
        key=lambda item: (
            item["source_span"]["page_number"],
            item["source_span"]["start_offset"],
        )
    )

    observed_numbers = tuple(
        item["source_question_number"]
        for item in markers
    )

    if observed_numbers != tuple(ANSWER_PROFILE):
        raise ValueError(
            "Unexpected textbook answer sequence"
        )

    answers = []

    for boundary in markers:

        page_number = boundary["source_span"][
            "page_number"
        ]

        answers.append(
            make_answer_record(
                page_map[page_number],
                boundary,
            )
        )

    contexts = [
        make_shared_answer_context(
            page_map[33]
        )
    ]

    return answers, contexts


def verify_textbook_answers(
    pages,
    answers,
    contexts,
):
    """Verify exact provenance and answer ownership."""

    validate_boundary_profile(pages)

    expected_answers, expected_contexts = (
        build_answer_records(pages)
    )

    if answers != expected_answers:
        raise ValueError(
            "Textbook answer record mismatch"
        )

    if contexts != expected_contexts:
        raise ValueError(
            "Unresolved answer context mismatch"
        )

    if len(answers) != 9:
        raise ValueError(
            "Expected nine textbook answers"
        )

    if len(contexts) != 1:
        raise ValueError(
            "Expected one shared answer context"
        )

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    intext_result = extract_intext_questions(
        pages
    )

    valid_question_ids = {
        item["question_id"]
        for item in intext_result[
            "intext_questions"
        ]
    }

    seen_answer_ids = set()
    seen_context_ids = set()
    seen_candidate_question_ids = set()

    statuses = Counter()

    intervals_by_page = {}

    source_part_count = 0
    extracted_characters = 0
    answer_body_characters = 0
    answer_marker_characters = 0
    unresolved_context_characters = 0

    def register(part):

        nonlocal source_part_count
        nonlocal extracted_characters

        span = part["source_span"]

        page_number = span["page_number"]

        if page_number not in {33, 34}:
            raise ValueError(
                "Unexpected answer source page"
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
                "Invalid answer source provenance"
            )

        if (
            part["text"]
            != page["cleaned_text"][start:end]
        ):
            raise ValueError(
                "Exact answer source text mismatch"
            )

        intervals_by_page.setdefault(
            page_number,
            [],
        ).append((start, end))

        source_part_count += 1
        extracted_characters += end - start

    for answer in answers:

        answer_id = answer["answer_id"]

        number = answer["source_question_number"]

        if answer_id in seen_answer_ids:
            raise ValueError(
                "Duplicate answer ID"
            )

        seen_answer_ids.add(answer_id)

        if answer_id != make_answer_id(number):
            raise ValueError(
                "Invalid deterministic answer ID"
            )

        candidate_id = answer[
            "candidate_question_id"
        ]

        if candidate_id != make_candidate_question_id(
            number
        ):
            raise ValueError(
                "Incorrect answer association category"
            )

        if candidate_id not in valid_question_ids:
            raise ValueError(
                "Broken candidate question reference"
            )

        if candidate_id in seen_candidate_question_ids:
            raise ValueError(
                "Duplicate candidate association"
            )

        seen_candidate_question_ids.add(
            candidate_id
        )

        if answer["association_status"] != "pending":
            raise ValueError(
                "Premature answer association"
            )

        if answer["review_status"] != "pending":
            raise ValueError(
                "Premature answer approval"
            )

        if answer["generation_eligibility"] != "pending":
            raise ValueError(
                "Premature generation eligibility"
            )

        status = answer["answer_content_status"]

        statuses[status] += 1

        marker = answer["answer_marker"]

        register(marker)

        answer_marker_characters += len(
            marker["text"]
        )

        parts = answer["answer_parts"]

        if number in AMBIGUOUS_ANSWER_NUMBERS:

            if parts or answer["answer_text"] is not None:
                raise ValueError(
                    "Ambiguous answer was assigned text"
                )

            if answer["unresolved_context_ids"] != [
                SHARED_CONTEXT_ID
            ]:
                raise ValueError(
                    "Missing shared context reference"
                )

        else:

            if not parts:
                raise ValueError(
                    "Missing answer source parts"
                )

            if answer["unresolved_context_ids"]:
                raise ValueError(
                    "Unexpected unresolved context"
                )

            if answer["answer_text"] != combine_source_parts(
                parts
            ):
                raise ValueError(
                    "Answer reconstruction failed"
                )

        for part in parts:

            register(part)

            answer_body_characters += len(
                part["text"]
            )

    if dict(statuses) != EXPECTED_STATUS_COUNTS:
        raise ValueError(
            "Unexpected answer content distribution"
        )

    answer_map = {
        answer["answer_id"]: answer
        for answer in answers
    }

    for context in contexts:

        context_id = context["context_id"]

        if context_id in seen_context_ids:
            raise ValueError(
                "Duplicate answer context ID"
            )

        seen_context_ids.add(context_id)

        if context["association_status"] != "unresolved":
            raise ValueError(
                "Premature context association"
            )

        if context["review_status"] != "pending":
            raise ValueError(
                "Premature context approval"
            )

        if context["generation_eligibility"] != "pending":
            raise ValueError(
                "Premature context generation eligibility"
            )

        if context["text"] != combine_source_parts(
            context["source_parts"]
        ):
            raise ValueError(
                "Context reconstruction failed"
            )

        expected_question_ids = []

        for answer_id in context[
            "candidate_answer_ids"
        ]:

            if answer_id not in answer_map:
                raise ValueError(
                    "Broken candidate answer reference"
                )

            answer = answer_map[answer_id]

            if context_id not in answer[
                "unresolved_context_ids"
            ]:
                raise ValueError(
                    "Missing reverse context reference"
                )

            expected_question_ids.append(
                answer["candidate_question_id"]
            )

        if context["candidate_question_ids"] != (
            expected_question_ids
        ):
            raise ValueError(
                "Incorrect context question references"
            )

        for part in context["source_parts"]:

            register(part)

            unresolved_context_characters += len(
                part["text"]
            )

    for answer in answers:

        for context_id in answer[
            "unresolved_context_ids"
        ]:

            if context_id not in seen_context_ids:
                raise ValueError(
                    "Broken answer context reference"
                )

    # Verify the independently reserved answer heading.

    boundary_result = detect_question_boundaries(
        pages
    )

    section_markers = boundary_result[
        "answer_section_markers"
    ]

    if len(section_markers) != 1:
        raise ValueError(
            "Unexpected answer section marker count"
        )

    section = section_markers[0]

    if section["marker_text"] != (
        "Answers to Some Intext Questions"
    ):
        raise ValueError(
            "Unexpected answer section heading"
        )

    if section["source_span"] != make_source_span(
        page_map[33],
        0,
        32,
    ):
        raise ValueError(
            "Invalid answer section provenance"
        )

    if page_map[33]["cleaned_text"][:33] != (
        "Answers to Some Intext Questions\n"
    ):
        raise ValueError(
            "Unexpected answer section prefix"
        )

    verify_no_reserved_overlap(
        intervals_by_page,
        {33: [(0, 33)]},
        reserved_name="answer section prefix",
    )

    # Verify complete answer-region coverage.

    if set(intervals_by_page) != {33, 34}:
        raise ValueError(
            "Incomplete answer source pages"
        )

    for page_number in (33, 34):

        cursor = 33 if page_number == 33 else 0

        for start, end in sorted(
            intervals_by_page[page_number]
        ):

            if start != cursor:
                raise ValueError(
                    "Gap or overlap in answer region "
                    f"on page {page_number}"
                )

            cursor = end

        if cursor != len(
            page_map[page_number]["cleaned_text"]
        ):
            raise ValueError(
                "Incomplete answer-region coverage"
            )

    # Protect topic heading ownership.

    manifest = detect_topic_headings(pages)

    heading_intervals = build_heading_interval_map(
        manifest
    )

    verify_no_reserved_overlap(
        intervals_by_page,
        heading_intervals,
        reserved_name="topic heading",
    )

    # Protect all previously extracted question records.

    previous_intervals = (
        collect_previous_question_intervals(pages)
    )

    exercise_result = extract_exercise_questions(
        pages
    )

    for question in exercise_result[
        "exercise_questions"
    ]:

        parts = (
            [question["question_marker"]]
            + question["question_parts"]
        )

        for part in parts:

            span = part["source_span"]

            previous_intervals.setdefault(
                span["page_number"],
                [],
            ).append((
                span["start_offset"],
                span["end_offset"],
            ))

    verify_no_reserved_overlap(
        intervals_by_page,
        previous_intervals,
        reserved_name="previous question content",
    )

    # Verify expected pilot totals.

    if (
        source_part_count != 18
        or extracted_characters != 754
        or answer_body_characters != 658
        or answer_marker_characters != 30
        or unresolved_context_characters != 66
    ):
        raise ValueError(
            "Unexpected answer extraction totals"
        )

    missing_answer_markers = sorted(
        valid_question_ids
        - seen_candidate_question_ids,
        key=lambda item: int(
            item.rsplit(".", 1)[-1]
        ),
    )

    return {
        "textbook_answer_candidates": len(answers),
        "answer_content_status_counts": dict(
            sorted(statuses.items())
        ),
        "answers_with_source_text": sum(
            bool(answer["answer_text"])
            for answer in answers
        ),
        "unresolved_context_records": len(contexts),
        "answers_with_unresolved_context": sum(
            bool(answer["unresolved_context_ids"])
            for answer in answers
        ),
        "candidate_intext_associations": len(
            seen_candidate_question_ids
        ),
        "intext_questions_without_answer_markers": (
            len(missing_answer_markers)
        ),
        "source_part_count": source_part_count,
        "extracted_source_characters": (
            extracted_characters
        ),
        "answer_body_characters": (
            answer_body_characters
        ),
        "answer_marker_characters": (
            answer_marker_characters
        ),
        "unresolved_context_characters": (
            unresolved_context_characters
        ),
        "reserved_section_characters": 33,
        "total_answer_page_characters": 787,
        "page_end_candidates": sum(
            answer["continuation_status"]
            == "pending_review"
            for answer in answers
        ),
        "duplicate_answer_ids": 0,
        "duplicate_context_ids": 0,
        "broken_context_references": 0,
        "broken_question_references": 0,
        "incorrect_exercise_associations": 0,
        "overlapping_source_spans": 0,
        "topic_heading_span_overlaps": 0,
        "section_marker_span_overlaps": 0,
        "previous_question_span_overlaps": 0,
        "missing_answer_region_characters": 0,
        "invalid_source_spans": 0,
        "automatically_approved_answers": 0,
        "verified_answer_associations": 0,
        "answer_region_coverage_percent": 100.0,
        "exact_source_text_verified": True,
        "full_answer_completeness_verified": False,
        "cross_page_continuation_verified": False,
        "scientific_correctness_verified": False,
        "answer_associations_verified": False,
    }


def extract_textbook_answers(pages):
    """Extract independent textbook answer candidates."""

    original_fingerprint = (
        validate_boundary_profile(pages)
    )

    answers, contexts = build_answer_records(
        pages
    )

    report = verify_textbook_answers(
        pages,
        answers,
        contexts,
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
        "schema_version": ANSWER_SCHEMA_VERSION,
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": ANSWER_PROFILE_ID,
        "cleaned_input_sha256": original_fingerprint,
        "textbook_answers": answers,
        "unresolved_contexts": contexts,
        "extraction_report": report,
    }
