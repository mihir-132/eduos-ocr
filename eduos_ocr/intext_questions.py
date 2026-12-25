
"""Auditable intext question extraction for EduOS.

Extracts source-backed question candidates from the
fingerprint-verified Chemistry pilot.

Missing visual content is not reconstructed.
Textbook answer linking is deferred.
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

from .worked_examples import (
    extract_source_parts,
    combine_source_parts,
    extract_worked_examples,
)

from .content_structuring import detect_topic_headings

from .source_ownership import (
    subtract_intervals,
    build_heading_interval_map,
    verify_no_reserved_overlap,
)

INTEXT_SCHEMA_VERSION = "1.0"

INTEXT_PROFILE_ID = (
    "CBSE-CHEM-U07-ENG-INTEXT-V1"
)


# Half-open Unicode character offsets.
# The start offset includes the printed number.
# The body begins after the verified number marker.
#
# Shared unresolved fragments are stored separately
# to prevent duplicate source ownership.

INTEXT_PROFILE = {
    "7.1": {
        "page": 3,
        "start": 448,
        "end": 520,
        "status": "partial",
        "flags": [
            "missing_compound_structures",
            "visual_context_required",
            "shared_context_unresolved",
        ],
    },
    "7.2": {
        "page": 3,
        "start": 520,
        "end": 573,
        "status": "partial",
        "flags": [
            "depends_on_previous_question_context",
            "visual_context_required",
            "shared_context_unresolved",
        ],
    },
    "7.3": {
        "page": 6,
        "start": 703,
        "end": 764,
        "status": "partial",
        "flags": [
            "missing_compound_structures",
            "displaced_subquestion_labels",
            "visual_context_required",
        ],
    },
    "7.4": {
        "page": 11,
        "start": 1065,
        "end": 1175,
        "status": "partial",
        "flags": [
            "missing_alcohol_structures",
            "visual_context_required",
            "shared_context_unresolved",
        ],
    },
    "7.5": {
        "page": 11,
        "start": 1175,
        "end": 1241,
        "status": "partial",
        "flags": [
            "missing_reaction_structures",
            "visual_context_required",
            "shared_context_unresolved",
        ],
    },
    "7.6": {
        "page": 21,
        "start": 627,
        "end": 806,
        "status": "text_available",
        "flags": [],
    },
    "7.7": {
        "page": 21,
        "start": 806,
        "end": 914,
        "status": "text_available",
        "flags": [],
    },
    "7.8": {
        "page": 21,
        "start": 914,
        "end": 1042,
        "status": "text_available",
        "flags": [],
    },
    "7.9": {
        "page": 21,
        "start": 1042,
        "end": 1156,
        "status": "text_available",
        "flags": [],
    },
    "7.10": {
        "page": 28,
        "start": 17,
        "end": 141,
        "status": "text_available",
        "flags": [],
    },
    "7.11": {
        "page": 28,
        "start": 141,
        "end": 270,
        "status": "partial",
        "flags": [
            "missing_reactant_options",
            "visual_context_required",
        ],
    },
    "7.12": {
        "page": 29,
        "start": 0,
        "end": 139,
        "status": "partial",
        "flags": [
            "damaged_scientific_content",
            "displaced_subquestion_labels",
            "visual_context_required",
        ],
    },
}


# Fragments that cannot safely be assigned to
# individual question bodies.
#
# These are stored once and referenced by ID.

UNRESOLVED_CONTEXT_PROFILE = {
    "CTX-INT-001": {
        "page": 3,
        "intervals": [(311, 448)],
        "questions": ["7.1", "7.2"],
        "reason": "ambiguous_compound_structures",
    },
    "CTX-INT-002": {
        "page": 6,
        "intervals": [(780, 804)],
        "questions": ["7.3"],
        "reason": "displaced_subquestion_labels",
    },
    "CTX-INT-003": {
        "page": 11,
        "intervals": [(1258, 1273)],
        "questions": ["7.4", "7.5"],
        "reason": "ambiguous_subquestion_labels",
    },
    "CTX-INT-004": {
        "page": 29,
        "intervals": [(2441, 2445)],
        "questions": ["7.12"],
        "reason": "displaced_subquestion_label",
    },
}


def make_context_id(local_id):
    """Create a deterministic context identifier."""

    return f"{PILOT_CHAPTER_ID}-{local_id}"


def make_intext_question_id(number):
    """Create a deterministic question identifier."""

    return f"{PILOT_CHAPTER_ID}-INT-{number}"



def extract_unresolved_contexts(page_map):
    """Preserve ambiguous fragments without headings."""

    contexts = []

    pages = [
        page_map[number]
        for number in sorted(page_map)
    ]

    validate_boundary_profile(pages)

    manifest = detect_topic_headings(pages)

    heading_intervals = build_heading_interval_map(
        manifest
    )

    for local_id, profile in (
        UNRESOLVED_CONTEXT_PROFILE.items()
    ):

        page_number = profile["page"]
        page = page_map[page_number]

        original_intervals = profile["intervals"]

        corrected_intervals = subtract_intervals(
            original_intervals,
            heading_intervals.get(
                page_number,
                [],
            ),
        )

        if not corrected_intervals:
            raise ValueError(
                "Context contains no remaining "
                f"source fragments: {local_id}"
            )

        parts = extract_source_parts(
            page,
            corrected_intervals,
        )

        original_characters = sum(
            end - start
            for start, end in original_intervals
        )

        retained_characters = sum(
            end - start
            for start, end in corrected_intervals
        )

        excluded_heading_characters = (
            original_characters
            - retained_characters
        )

        ownership_flags = []

        if excluded_heading_characters:
            ownership_flags.append(
                "topic_heading_excluded"
            )

        if len(corrected_intervals) > 1:
            ownership_flags.append(
                "discontiguous_source_context"
            )

        contexts.append({
            "schema_version": INTEXT_SCHEMA_VERSION,
            "context_id": make_context_id(local_id),
            "chapter_id": PILOT_CHAPTER_ID,
            "context_type": "unresolved_source_fragment",
            "text": combine_source_parts(parts),
            "source_parts": parts,
            "candidate_question_ids": [
                make_intext_question_id(number)
                for number in profile["questions"]
            ],
            "reason": profile["reason"],
            "association_status": "unresolved",
            "ownership_flags": ownership_flags,
            "excluded_heading_characters": (
                excluded_heading_characters
            ),
            "inherited_quality_flags": sorted(
                set(page["quality_flags"])
            ),
            "review_status": "pending",
            "generation_eligibility": "pending",
        })

    return contexts


def make_intext_question(
    page,
    boundary,
    profile,
):
    """Extract an individual intext question."""

    number = boundary["source_question_number"]

    marker_span = boundary["source_span"]

    if marker_span["page_number"] != profile["page"]:
        raise ValueError(
            "Intext question page mismatch"
        )

    if marker_span["start_offset"] != profile["start"]:
        raise ValueError(
            "Intext question marker offset mismatch"
        )

    body_start = marker_span["end_offset"]
    body_end = profile["end"]

    if body_start >= body_end:
        raise ValueError(
            "Invalid question body interval"
        )

    question_parts = extract_source_parts(
        page,
        [(body_start, body_end)],
    )

    flags = set(profile["flags"])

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

    if set(inherited_flags).intersection({
        "scientific_context_review_required",
        "split_hybridisation_notation",
        "ambiguous_ligature_or_reaction_symbol",
        "private_use_symbol",
    }):
        context_types.add("scientific")

    context_ids = [
        make_context_id(local_id)
        for local_id, context_profile
        in UNRESOLVED_CONTEXT_PROFILE.items()
        if number in context_profile["questions"]
    ]

    return {
        "schema_version": INTEXT_SCHEMA_VERSION,
        "question_id": boundary["candidate_id"],
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": INTEXT_PROFILE_ID,
        "question_origin": "textbook_existing",
        "question_category": "intext_question",
        "source_question_number": number,
        "topic_id": None,
        "topic_assignment_status": "unresolved",
        "question_text": combine_source_parts(
            question_parts
        ),
        "question_parts": question_parts,
        "question_marker": {
            "text": boundary["marker_text"],
            "source_span": marker_span,
        },
        "question_content_status": profile["status"],
        "unresolved_context_ids": context_ids,
        "answer_text": None,
        "answer_parts": [],
        "answer_availability": "unknown",
        "answer_link_status": "pending",
        "body_boundary_status": "candidate",
        "context_required": (
            True if context_types else None
        ),
        "context_types": sorted(context_types),
        "inherited_quality_flags": inherited_flags,
        "extraction_flags": sorted(flags),
        "review_status": "pending",
        "generation_eligibility": "pending",
    }


def verify_intext_questions(
    pages,
    questions,
    contexts,
):
    """Verify provenance and extraction safeguards."""

    validate_boundary_profile(pages)

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    boundary_result = detect_question_boundaries(
        pages
    )

    boundary_map = {
        candidate["source_question_number"]: candidate
        for candidate in
        boundary_result["boundary_candidates"]
        if candidate["category"] == "intext_question"
    }

    expected_numbers = set(INTEXT_PROFILE)

    seen_numbers = set()
    seen_ids = set()
    seen_context_ids = set()

    statuses = Counter()

    intervals_by_page = {}

    source_part_count = 0
    extracted_characters = 0

    def register_part(part, expected_page):

        nonlocal source_part_count
        nonlocal extracted_characters

        span = part["source_span"]

        page_number = span["page_number"]

        if page_number != expected_page:
            raise ValueError(
                "Unexpected source page"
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

    for question in questions:

        number = question["source_question_number"]
        question_id = question["question_id"]

        if number not in expected_numbers:
            raise ValueError(
                "Unexpected intext question number"
            )

        if number in seen_numbers:
            raise ValueError(
                "Duplicate intext question number"
            )

        if question_id in seen_ids:
            raise ValueError(
                "Duplicate question ID"
            )

        if question_id != make_intext_question_id(
            number
        ):
            raise ValueError(
                "Invalid deterministic question ID"
            )

        seen_numbers.add(number)
        seen_ids.add(question_id)

        profile = INTEXT_PROFILE[number]

        boundary = boundary_map[number]

        # Rebuild the expected record from the
        # protected source and profile.

        expected = make_intext_question(
            page_map[profile["page"]],
            boundary,
            profile,
        )

        if question != expected:
            raise ValueError(
                f"Intext record mismatch: {number}"
            )

        if not question["question_text"].strip():
            raise ValueError(
                "Empty question body"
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

        register_part(
            question["question_marker"],
            profile["page"],
        )

        for part in question["question_parts"]:

            register_part(
                part,
                profile["page"],
            )

        statuses[
            question["question_content_status"]
        ] += 1

    if seen_numbers != expected_numbers:
        raise ValueError(
            "Missing intext question candidates"
        )

    expected_contexts = {
        context["context_id"]: context
        for context in
        extract_unresolved_contexts(page_map)
    }

    for context in contexts:

        context_id = context["context_id"]

        if context_id in seen_context_ids:
            raise ValueError(
                "Duplicate unresolved context ID"
            )

        seen_context_ids.add(context_id)

        if context_id not in expected_contexts:
            raise ValueError(
                "Unexpected unresolved context"
            )

        if context != expected_contexts[context_id]:
            raise ValueError(
                "Unresolved context record mismatch"
            )

        for question_id in (
            context["candidate_question_ids"]
        ):
            if question_id not in seen_ids:
                raise ValueError(
                    "Broken context question reference"
                )

        for part in context["source_parts"]:

            register_part(
                part,
                part["source_span"]["page_number"],
            )

    if seen_context_ids != set(expected_contexts):
        raise ValueError(
            "Missing unresolved context records"
        )

    for question in questions:

        for context_id in (
            question["unresolved_context_ids"]
        ):
            if context_id not in seen_context_ids:
                raise ValueError(
                    "Broken question context reference"
                )

    # Verify non-overlap within intext extraction.

    for page_number, intervals in (
        intervals_by_page.items()
    ):

        previous_end = 0

        for start, end in sorted(intervals):

            if start < previous_end:
                raise ValueError(
                    "Overlapping intext source spans "
                    f"on page {page_number}"
                )

            previous_end = end

    # Verify independent topic heading ownership.

    manifest = detect_topic_headings(pages)

    heading_intervals = build_heading_interval_map(
        manifest
    )

    verify_no_reserved_overlap(
        intervals_by_page,
        heading_intervals,
        reserved_name="topic heading",
    )
    # Verify that intext spans do not claim any
    # source characters already owned by worked
    # example records.

    worked_result = extract_worked_examples(
        pages
    )

    worked_intervals = {}

    for example in worked_result["worked_examples"]:

        parts = (
            example["question_parts"]
            + example["solution_parts"]
            + example["unresolved_parts"]
            + example["solution_marker_parts"]
            + [example["example_marker"]]
        )

        for part in parts:

            span = part["source_span"]

            worked_intervals.setdefault(
                span["page_number"],
                [],
            ).append((
                span["start_offset"],
                span["end_offset"],
            ))

    for page_number, intervals in (
        intervals_by_page.items()
    ):

        for start, end in intervals:

            for other_start, other_end in (
                worked_intervals.get(
                    page_number,
                    [],
                )
            ):

                if (
                    start < other_end
                    and end > other_start
                ):
                    raise ValueError(
                        "Intext and worked example "
                        "source spans overlap "
                        f"on page {page_number}"
                    )

    if dict(statuses) != {
        "partial": 7,
        "text_available": 5,
    }:
        raise ValueError(
            "Unexpected content status counts"
        )

    return {
        "intext_question_candidates": len(questions),
        "question_content_status_counts": dict(
            sorted(statuses.items())
        ),
        "questions_with_source_text": sum(
            bool(question["question_text"].strip())
            for question in questions
        ),
        "unresolved_context_records": len(contexts),
        "questions_with_unresolved_context": sum(
            bool(question["unresolved_context_ids"])
            for question in questions
        ),
        "source_part_count": source_part_count,
        "extracted_source_characters": (
            extracted_characters
        ),
        "duplicate_question_ids": 0,
        "duplicate_context_ids": 0,
        "broken_context_references": 0,
        "overlapping_source_spans": 0,
        "worked_example_span_overlaps": 0,
        "topic_heading_span_overlaps": 0,
        "topic_heading_ownership_verified": True,
        "excluded_heading_characters": sum(
            context["excluded_heading_characters"]
            for context in contexts
        ),
        "discontiguous_context_records": sum(
            len(context["source_parts"]) > 1
            for context in contexts
        ),
        "invalid_source_spans": 0,
        "automatically_approved_questions": 0,
        "answers_assigned": 0,
        "exact_source_text_verified": True,
        "full_question_completeness_verified": False,
        "scientific_correctness_verified": False,
        "answer_associations_verified": False,
    }


def extract_intext_questions(pages):
    """Extract all twelve intext question candidates."""

    original_fingerprint = (
        validate_boundary_profile(pages)
    )

    boundary_result = detect_question_boundaries(
        pages
    )

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    questions = []

    for boundary in (
        boundary_result["boundary_candidates"]
    ):

        if boundary["category"] != "intext_question":
            continue

        number = boundary["source_question_number"]

        profile = INTEXT_PROFILE[number]

        page = page_map[profile["page"]]

        questions.append(
            make_intext_question(
                page,
                boundary,
                profile,
            )
        )

    contexts = extract_unresolved_contexts(
        page_map
    )

    report = verify_intext_questions(
        pages,
        questions,
        contexts,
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
        "schema_version": INTEXT_SCHEMA_VERSION,
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": INTEXT_PROFILE_ID,
        "cleaned_input_sha256": original_fingerprint,
        "intext_questions": questions,
        "unresolved_contexts": contexts,
        "extraction_report": report,
    }
