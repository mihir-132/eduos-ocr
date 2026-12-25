
"""Source-backed worked example extraction for EduOS.

Preserves exact cleaned source text and provenance.
Does not reconstruct missing diagrams or chemical structures.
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


WORKED_EXAMPLE_SCHEMA_VERSION = "1.0"

WORKED_EXAMPLE_PROFILE_ID = (
    "CBSE-CHEM-U07-ENG-EXAMPLES-V1"
)


# Half-open Unicode character offsets.
# Restricted to the fingerprint-verified pilot.
#
# Question and solution spans are candidates.
# Unresolved fragments must not be assigned
# automatically to either body.

WORKED_EXAMPLE_PROFILE = {
    "7.1": {
        "page": 6,
        "question": [(1169, 1214)],
        "solution": [(463, 579)],
        "unresolved": [
            (579, 591),
            (612, 703),
        ],
        "solution_markers": [(603, 611)],
        "question_status": "partial",
        "solution_status": "partial",
        "flags": [
            "displaced_question_body",
            "displaced_solution_body",
            "ambiguous_structure_fragments",
            "visual_context_required",
        ],
    },
    "7.2": {
        "page": 9,
        "question": [(542, 815)],
        "solution": [
            (915, 923),
            (1365, 1369),
        ],
        "unresolved": [],
        "solution_markers": [(873, 915)],
        "question_status": "text_available",
        "solution_status": "fragmentary",
        "flags": [
            "displaced_question_body",
            "discontinuous_solution_body",
            "missing_product_structures",
            "visual_context_required",
        ],
    },
    "7.3": {
        "page": 12,
        "question": [(463, 672)],
        "solution": [(672, 799)],
        "unresolved": [],
        "solution_markers": [(857, 865)],
        "question_status": "text_available",
        "solution_status": "text_available",
        "flags": [
            "displaced_question_body",
            "displaced_solution_body",
        ],
    },
    "7.4": {
        "page": 15,
        "question": [(616, 785)],
        "solution": [(785, 879)],
        "unresolved": [],
        "solution_markers": [(937, 945)],
        "question_status": "text_available",
        "solution_status": "text_available",
        "flags": [
            "displaced_question_body",
            "displaced_solution_body",
        ],
    },
    "7.5": {
        "page": 20,
        "question": [(717, 909)],
        "solution": [(909, 1002)],
        "unresolved": [],
        "solution_markers": [(1060, 1068)],
        "question_status": "text_available",
        "solution_status": "partial",
        "flags": [
            "displaced_question_body",
            "displaced_solution_body",
            "missing_product_structures",
            "visual_context_required",
        ],
    },
    "7.6": {
        "page": 24,
        "question": [(489, 707)],
        "solution": [
            (707, 912),
            (977, 982),
        ],
        "unresolved": [],
        "solution_markers": [(968, 976)],
        "question_status": "partial",
        "solution_status": "partial",
        "flags": [
            "displaced_question_body",
            "displaced_solution_body",
            "discontinuous_solution_body",
            "missing_reaction_context",
            "visual_context_required",
        ],
    },
    "7.7": {
        "page": 27,
        "question": [(243, 332)],
        "solution": [],
        "unresolved": [(398, 428)],
        "solution_markers": [(389, 397)],
        "question_status": "partial",
        "solution_status": "unresolved",
        "flags": [
            "displaced_question_body",
            "ambiguous_structure_fragments",
            "missing_reactant_structures",
            "missing_product_structures",
            "visual_context_required",
        ],
    },
}


def extract_source_parts(page, intervals):
    """Extract exact text from half-open source intervals."""

    parts = []

    for start, end in intervals:

        span = make_source_span(
            page,
            start,
            end,
        )

        parts.append({
            "text": page["cleaned_text"][start:end],
            "source_span": span,
        })

    return parts


def combine_source_parts(parts):
    """Concatenate exact source fragments.

    No synthetic characters or separators are inserted.
    Individual source spans remain available.
    """

    return "".join(
        part["text"]
        for part in parts
    )


def make_worked_example(
    page,
    boundary,
    profile,
):
    """Create a source-backed worked example candidate."""

    number = boundary["source_question_number"]

    question_parts = extract_source_parts(
        page,
        profile["question"],
    )

    solution_parts = extract_source_parts(
        page,
        profile["solution"],
    )

    unresolved_parts = extract_source_parts(
        page,
        profile["unresolved"],
    )

    solution_marker_parts = extract_source_parts(
        page,
        profile["solution_markers"],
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
        "question_solution_association_unverified"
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

    return {
        "schema_version": (
            WORKED_EXAMPLE_SCHEMA_VERSION
        ),
        "question_id": boundary["candidate_id"],
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": WORKED_EXAMPLE_PROFILE_ID,
        "question_origin": "textbook_existing",
        "question_category": "worked_example",
        "source_question_number": number,
        "topic_id": None,
        "topic_assignment_status": "unresolved",
        "question_text": combine_source_parts(
            question_parts
        ),
        "solution_text": (
            combine_source_parts(solution_parts)
            if solution_parts
            else None
        ),
        "question_parts": question_parts,
        "solution_parts": solution_parts,
        "unresolved_parts": unresolved_parts,
        "example_marker": {
            "text": boundary["marker_text"],
            "source_span": boundary["source_span"],
        },
        "solution_marker_parts": (
            solution_marker_parts
        ),
        "question_content_status": (
            profile["question_status"]
        ),
        "solution_content_status": (
            profile["solution_status"]
        ),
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


def verify_worked_examples(pages, examples):
    """Verify exact text, provenance and non-overlap."""

    validate_boundary_profile(pages)

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    expected_numbers = set(
        WORKED_EXAMPLE_PROFILE
    )

    seen_numbers = set()
    seen_ids = set()

    question_statuses = Counter()
    solution_statuses = Counter()

    intervals_by_page = {}

    source_part_count = 0
    extracted_characters = 0

    for example in examples:

        number = example["source_question_number"]
        question_id = example["question_id"]

        if number not in expected_numbers:
            raise ValueError(
                f"Unexpected example: {number}"
            )

        if number in seen_numbers:
            raise ValueError(
                f"Duplicate example number: {number}"
            )

        if question_id in seen_ids:
            raise ValueError(
                f"Duplicate example ID: {question_id}"
            )

        expected_id = (
            f"{PILOT_CHAPTER_ID}-EXM-{number}"
        )

        if question_id != expected_id:
            raise ValueError(
                "Invalid deterministic example ID"
            )

        seen_numbers.add(number)
        seen_ids.add(question_id)

        profile = WORKED_EXAMPLE_PROFILE[number]

        if example["review_status"] != "pending":
            raise ValueError(
                "Unexpected review status"
            )

        if (
            example["generation_eligibility"]
            != "pending"
        ):
            raise ValueError(
                "Unexpected generation eligibility"
            )

        if example["answer_link_status"] != "pending":
            raise ValueError(
                "Unexpected answer link status"
            )

        if example["body_boundary_status"] != "candidate":
            raise ValueError(
                "Unexpected boundary status"
            )

        if (
            example["question_content_status"]
            != profile["question_status"]
        ):
            raise ValueError(
                "Unexpected question content status"
            )

        if (
            example["solution_content_status"]
            != profile["solution_status"]
        ):
            raise ValueError(
                "Unexpected solution content status"
            )

        if not example["question_parts"]:
            raise ValueError(
                "Question has no source parts"
            )

        if example["question_text"] != combine_source_parts(
            example["question_parts"]
        ):
            raise ValueError(
                "Question text reconstruction failed"
            )

        expected_solution = (
            combine_source_parts(
                example["solution_parts"]
            )
            if example["solution_parts"]
            else None
        )

        if example["solution_text"] != expected_solution:
            raise ValueError(
                "Solution text reconstruction failed"
            )

        # Verify that body intervals match the
        # approved fingerprint-specific profile.

        part_groups = {
            "question_parts": "question",
            "solution_parts": "solution",
            "unresolved_parts": "unresolved",
            "solution_marker_parts": "solution_markers",
        }

        for field, profile_field in part_groups.items():

            observed = [
                (
                    part["source_span"]["start_offset"],
                    part["source_span"]["end_offset"],
                )
                for part in example[field]
            ]

            if observed != profile[profile_field]:
                raise ValueError(
                    f"Profile interval mismatch: {field}"
                )

        all_parts = (
            example["question_parts"]
            + example["solution_parts"]
            + example["unresolved_parts"]
            + example["solution_marker_parts"]
            + [example["example_marker"]]
        )

        for part in all_parts:

            span = part["source_span"]

            page_number = span["page_number"]

            if page_number != profile["page"]:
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
                    "Invalid source span metadata"
                )

            if (
                part["text"]
                != page["cleaned_text"][start:end]
            ):
                raise ValueError(
                    "Source text mismatch"
                )

            intervals_by_page.setdefault(
                page_number,
                [],
            ).append((start, end))

            source_part_count += 1
            extracted_characters += end - start

        question_statuses[
            example["question_content_status"]
        ] += 1

        solution_statuses[
            example["solution_content_status"]
        ] += 1

    if seen_numbers != expected_numbers:
        raise ValueError(
            "Missing worked example candidates"
        )

    for page_number, intervals in intervals_by_page.items():

        previous_end = 0

        for start, end in sorted(intervals):

            if start < previous_end:
                raise ValueError(
                    "Overlapping example source spans "
                    f"on page {page_number}"
                )

            previous_end = end

    return {
        "worked_example_candidates": len(examples),
        "question_content_status_counts": dict(
            sorted(question_statuses.items())
        ),
        "solution_content_status_counts": dict(
            sorted(solution_statuses.items())
        ),
        "questions_with_source_text": sum(
            bool(example["question_text"])
            for example in examples
        ),
        "solutions_with_source_fragments": sum(
            example["solution_text"] is not None
            for example in examples
        ),
        "examples_with_unresolved_fragments": sum(
            bool(example["unresolved_parts"])
            for example in examples
        ),
        "source_part_count": source_part_count,
        "extracted_source_characters": (
            extracted_characters
        ),
        "duplicate_question_ids": 0,
        "overlapping_source_spans": 0,
        "invalid_source_spans": 0,
        "automatically_approved_examples": 0,
        "exact_source_text_verified": True,
        "full_question_completeness_verified": False,
        "scientific_correctness_verified": False,
        "answer_associations_verified": False,
    }


def extract_worked_examples(pages):
    """Extract seven worked example candidates."""

    original_fingerprint = (
        validate_boundary_profile(pages)
    )

    boundary_result = detect_question_boundaries(
        pages
    )

    boundaries = [
        candidate
        for candidate in
        boundary_result["boundary_candidates"]
        if candidate["category"] == "worked_example"
    ]

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    examples = []

    for boundary in boundaries:

        number = boundary["source_question_number"]

        profile = WORKED_EXAMPLE_PROFILE[number]

        page_number = boundary["source_span"][
            "page_number"
        ]

        if page_number != profile["page"]:
            raise ValueError(
                "Worked example page mismatch"
            )

        example = make_worked_example(
            page_map[page_number],
            boundary,
            profile,
        )

        examples.append(example)

    report = verify_worked_examples(
        pages,
        examples,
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
        "schema_version": (
            WORKED_EXAMPLE_SCHEMA_VERSION
        ),
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": WORKED_EXAMPLE_PROFILE_ID,
        "cleaned_input_sha256": original_fingerprint,
        "worked_examples": examples,
        "extraction_report": report,
    }
