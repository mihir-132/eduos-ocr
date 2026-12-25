
"""Unified existing question index for EduOS.

Integrates source-backed question candidates,
textbook answers, unresolved contexts and continuation
assessments without approving educational content.

The current profile is specific to the verified
CBSE Class 12 Chemistry Unit 7 English pilot.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy

from .content_structuring import (
    PILOT_CHAPTER_ID,
    fingerprint_cleaned_pages,
    make_source_span,
)

from .question_boundaries import (
    validate_boundary_profile,
)

from .worked_examples import (
    extract_worked_examples,
    combine_source_parts,
)

from .intext_questions import (
    extract_intext_questions,
)

from .exercise_questions import (
    extract_exercise_questions,
)

from .textbook_answers import (
    extract_textbook_answers,
)

from .continuation_review import (
    review_cross_page_continuation,
)


INDEX_SCHEMA_VERSION = "1.0"

INDEX_PROFILE_ID = (
    "CBSE-CHEM-U07-ENG-QUESTION-INDEX-V1"
)


EXPECTED_QUESTION_COUNTS = {
    "worked_example": 7,
    "intext_question": 12,
    "exercise_question": 33,
}


EXPECTED_CONTENT_COUNTS = {
    "text_available": 38,
    "partial": 14,
}


def collect_index_inputs(pages):
    """Collect independent verified extraction results."""

    validate_boundary_profile(pages)

    return {
        "worked": extract_worked_examples(pages),
        "intext": extract_intext_questions(pages),
        "exercises": extract_exercise_questions(pages),
        "answers": extract_textbook_answers(pages),
        "continuation": (
            review_cross_page_continuation(pages)
        ),
    }


def collect_question_records(inputs):
    """Collect the original 52 question candidates."""

    questions = (
        inputs["worked"]["worked_examples"]
        + inputs["intext"]["intext_questions"]
        + inputs["exercises"]["exercise_questions"]
    )

    if len(questions) != 52:
        raise ValueError(
            "Unexpected original question count"
        )

    return questions


def build_reference_maps(inputs):
    """Build non-owning reference maps."""

    answer_map = defaultdict(list)

    continuation_map = defaultdict(list)

    for answer in inputs["answers"][
        "textbook_answers"
    ]:

        answer_map[
            answer["candidate_question_id"]
        ].append(
            answer["answer_id"]
        )

    for assessment in inputs["continuation"][
        "continuation_assessments"
    ]:

        continuation_map[
            assessment["record_id"]
        ].append(
            assessment["assessment_id"]
        )

    return answer_map, continuation_map


def get_question_marker(record):
    """Normalize category-specific marker fields."""

    if record["question_category"] == (
        "worked_example"
    ):
        return deepcopy(
            record["example_marker"]
        )

    return deepcopy(
        record["question_marker"]
    )


def normalize_question(
    record,
    page_map,
    answer_map,
    continuation_map,
):
    """Normalize one source-backed question record."""

    question_id = record["question_id"]

    category = record["question_category"]

    marker = get_question_marker(record)

    page_number = marker["source_span"][
        "page_number"
    ]

    page = page_map[page_number]

    if category not in EXPECTED_QUESTION_COUNTS:
        raise ValueError(
            f"Unsupported question category: {category}"
        )

    if record["review_status"] != "pending":
        raise ValueError(
            "Unexpected original review status"
        )

    if record["generation_eligibility"] != "pending":
        raise ValueError(
            "Unexpected original generation status"
        )

    candidate_answer_ids = sorted(
        answer_map.get(question_id, [])
    )

    if (
        candidate_answer_ids
        and category != "intext_question"
    ):
        raise ValueError(
            "Incorrect candidate answer category"
        )

    question_parts = deepcopy(
        record["question_parts"]
    )

    solution_parts = deepcopy(
        record.get("solution_parts", [])
    )

    unresolved_parts = deepcopy(
        record.get("unresolved_parts", [])
    )

    solution_marker_parts = deepcopy(
        record.get("solution_marker_parts", [])
    )

    return {
        "schema_version": INDEX_SCHEMA_VERSION,
        "question_id": question_id,
        "chapter_id": record["chapter_id"],
        "index_profile_id": INDEX_PROFILE_ID,
        "extraction_profile_id": record["profile_id"],

        "board": page["board"],
        "standard": page["standard"],
        "medium": page["medium"],
        "language": page["language"],
        "subject": page["subject"],
        "chapter_number": page["chapter_number"],
        "chapter_name": page["chapter_name"],

        "topic_id": record["topic_id"],
        "topic_assignment_status": record[
            "topic_assignment_status"
        ],

        "question_origin": record["question_origin"],
        "question_category": category,
        "source_question_number": record[
            "source_question_number"
        ],

        "question_text": record["question_text"],
        "question_parts": question_parts,
        "question_marker": marker,
        "question_content_status": record[
            "question_content_status"
        ],

        "solution_text": record.get(
            "solution_text"
        ),
        "solution_parts": solution_parts,
        "solution_marker_parts": (
            solution_marker_parts
        ),
        "solution_content_status": record.get(
            "solution_content_status",
            "not_applicable",
        ),

        "unresolved_parts": unresolved_parts,

        "answer_text": None,
        "answer_parts": [],
        "answer_availability": "unknown",
        "answer_link_status": "pending",

        "candidate_answer_ids": (
            candidate_answer_ids
        ),

        "question_block_ids": [],
        "answer_block_ids": [],
        "block_link_status": "pending",

        "unresolved_context_ids": sorted(
            record.get(
                "unresolved_context_ids",
                [],
            )
        ),

        "continuation_assessment_ids": sorted(
            continuation_map.get(
                question_id,
                [],
            )
        ),

        "body_boundary_status": record[
            "body_boundary_status"
        ],

        "original_continuation_status": record.get(
            "continuation_status",
            "not_assessed",
        ),

        "context_required": record[
            "context_required"
        ],

        "context_types": deepcopy(
            record["context_types"]
        ),

        "inherited_quality_flags": deepcopy(
            record["inherited_quality_flags"]
        ),

        "extraction_flags": deepcopy(
            record["extraction_flags"]
        ),

        "review_status": "pending",
        "generation_eligibility": "pending",
    }


def build_index_payload(pages, inputs):
    """Build independent normalized collections."""

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    original_questions = (
        collect_question_records(inputs)
    )

    answer_map, continuation_map = (
        build_reference_maps(inputs)
    )

    questions = [
        normalize_question(
            record,
            page_map,
            answer_map,
            continuation_map,
        )
        for record in original_questions
    ]

    questions.sort(
        key=lambda record: (
            record["question_marker"][
                "source_span"
            ]["page_number"],
            record["question_marker"][
                "source_span"
            ]["start_offset"],
            record["question_id"],
        )
    )

    for position, question in enumerate(
        questions,
        start=1,
    ):
        question["index_order"] = position

    answers = deepcopy(
        inputs["answers"]["textbook_answers"]
    )

    for answer in answers:

        answer["continuation_assessment_ids"] = (
            sorted(
                continuation_map.get(
                    answer["answer_id"],
                    [],
                )
            )
        )

    contexts = deepcopy(
        inputs["intext"]["unresolved_contexts"]
        + inputs["answers"]["unresolved_contexts"]
    )

    contexts.sort(
        key=lambda record: record["context_id"]
    )

    assessments = deepcopy(
        inputs["continuation"][
            "continuation_assessments"
        ]
    )

    return {
        "schema_version": INDEX_SCHEMA_VERSION,
        "chapter_id": PILOT_CHAPTER_ID,
        "profile_id": INDEX_PROFILE_ID,
        "cleaned_input_sha256": (
            fingerprint_cleaned_pages(pages)
        ),
        "questions": questions,
        "textbook_answers": answers,
        "unresolved_contexts": contexts,
        "continuation_assessments": assessments,
    }


def get_owned_question_parts(question):
    """Return owning source parts, not references."""

    parts = [
        question["question_marker"]
    ]

    for key in (
        "question_parts",
        "solution_parts",
        "solution_marker_parts",
        "unresolved_parts",
        "answer_parts",
    ):

        parts.extend(question[key])

    return parts


def verify_index_payload(
    pages,
    payload,
    inputs,
):
    """Verify references, provenance and safeguards."""

    expected = build_index_payload(
        pages,
        inputs,
    )

    if payload != expected:
        raise ValueError(
            "Existing question index payload mismatch"
        )

    questions = payload["questions"]

    answers = payload["textbook_answers"]

    contexts = payload["unresolved_contexts"]

    assessments = payload[
        "continuation_assessments"
    ]

    if (
        len(questions) != 52
        or len(answers) != 9
        or len(contexts) != 5
        or len(assessments) != 7
    ):
        raise ValueError(
            "Unexpected unified collection counts"
        )

    question_map = {
        item["question_id"]: item
        for item in questions
    }

    answer_map = {
        item["answer_id"]: item
        for item in answers
    }

    context_map = {
        item["context_id"]: item
        for item in contexts
    }

    assessment_map = {
        item["assessment_id"]: item
        for item in assessments
    }

    all_ids = (
        [item["question_id"] for item in questions]
        + [item["answer_id"] for item in answers]
        + [item["context_id"] for item in contexts]
        + [
            item["assessment_id"]
            for item in assessments
        ]
    )

    if len(set(all_ids)) != len(all_ids):
        raise ValueError(
            "Duplicate unified index ID"
        )

    category_counts = Counter(
        item["question_category"]
        for item in questions
    )

    content_counts = Counter(
        item["question_content_status"]
        for item in questions
    )

    if dict(category_counts) != (
        EXPECTED_QUESTION_COUNTS
    ):
        raise ValueError(
            "Unexpected question category distribution"
        )

    if dict(content_counts) != (
        EXPECTED_CONTENT_COUNTS
    ):
        raise ValueError(
            "Unexpected question content distribution"
        )

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    owned_intervals = defaultdict(list)

    source_part_count = 0

    source_characters = 0

    def register(part, owner_id):

        nonlocal source_part_count
        nonlocal source_characters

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
                "Invalid unified source provenance"
            )

        if part["text"] != (
            page["cleaned_text"][start:end]
        ):
            raise ValueError(
                "Unified source text mismatch"
            )

        owned_intervals[
            page_number
        ].append((
            start,
            end,
            owner_id,
        ))

        source_part_count += 1

        source_characters += end - start

    linked_answer_ids = []

    linked_assessment_ids = []

    question_context_links = 0

    answer_context_links = 0

    for question in questions:

        question_id = question["question_id"]

        if question["chapter_id"] != PILOT_CHAPTER_ID:
            raise ValueError(
                "Incorrect question chapter"
            )

        if question["question_text"] != (
            combine_source_parts(
                question["question_parts"]
            )
        ):
            raise ValueError(
                "Question text reconstruction failed"
            )

        if question["solution_parts"]:

            if question["solution_text"] != (
                combine_source_parts(
                    question["solution_parts"]
                )
            ):
                raise ValueError(
                    "Solution reconstruction failed"
                )

        elif question["solution_text"] is not None:

            raise ValueError(
                "Solution text without source parts"
            )

        if (
            question["answer_text"] is not None
            or question["answer_parts"]
            or question["answer_availability"] != "unknown"
            or question["answer_link_status"] != "pending"
        ):
            raise ValueError(
                "Premature verified answer assignment"
            )

        if (
            question["topic_id"] is not None
            or question["topic_assignment_status"]
            != "unresolved"
        ):
            raise ValueError(
                "Premature topic assignment"
            )

        if (
            question["question_block_ids"]
            or question["answer_block_ids"]
            or question["block_link_status"] != "pending"
        ):
            raise ValueError(
                "Premature content block association"
            )

        for part in get_owned_question_parts(
            question
        ):
            register(
                part,
                question_id,
            )

        for answer_id in question[
            "candidate_answer_ids"
        ]:

            if answer_id not in answer_map:
                raise ValueError(
                    "Broken candidate answer reference"
                )

            answer = answer_map[answer_id]

            if (
                question["question_category"]
                != "intext_question"
                or answer["candidate_question_id"]
                != question_id
            ):
                raise ValueError(
                    "Incorrect candidate answer association"
                )

            linked_answer_ids.append(
                answer_id
            )

        for context_id in question[
            "unresolved_context_ids"
        ]:

            if context_id not in context_map:
                raise ValueError(
                    "Broken question context reference"
                )

            context = context_map[context_id]

            if question_id not in context[
                "candidate_question_ids"
            ]:
                raise ValueError(
                    "Incorrect question context reference"
                )

            question_context_links += 1

        for assessment_id in question[
            "continuation_assessment_ids"
        ]:

            if assessment_id not in assessment_map:
                raise ValueError(
                    "Broken question continuation reference"
                )

            if assessment_map[assessment_id][
                "record_id"
            ] != question_id:
                raise ValueError(
                    "Incorrect continuation owner"
                )

            linked_assessment_ids.append(
                assessment_id
            )

    for answer in answers:

        answer_id = answer["answer_id"]

        question_id = answer[
            "candidate_question_id"
        ]

        if question_id not in question_map:
            raise ValueError(
                "Broken answer question reference"
            )

        question = question_map[question_id]

        if answer_id not in question[
            "candidate_answer_ids"
        ]:
            raise ValueError(
                "Missing reverse answer reference"
            )

        if answer["association_status"] != "pending":
            raise ValueError(
                "Premature answer association"
            )

        register(
            answer["answer_marker"],
            answer_id,
        )

        for part in answer["answer_parts"]:

            register(
                part,
                answer_id,
            )

        if answer["answer_parts"]:

            if answer["answer_text"] != (
                combine_source_parts(
                    answer["answer_parts"]
                )
            ):
                raise ValueError(
                    "Answer reconstruction failed"
                )

        elif answer["answer_text"] is not None:

            raise ValueError(
                "Answer text without source parts"
            )

        for context_id in answer[
            "unresolved_context_ids"
        ]:

            if context_id not in context_map:
                raise ValueError(
                    "Broken answer context reference"
                )

            context = context_map[context_id]

            if answer_id not in context.get(
                "candidate_answer_ids",
                [],
            ):
                raise ValueError(
                    "Incorrect answer context reference"
                )

            answer_context_links += 1

        for assessment_id in answer[
            "continuation_assessment_ids"
        ]:

            if assessment_id not in assessment_map:
                raise ValueError(
                    "Broken answer continuation reference"
                )

            if assessment_map[assessment_id][
                "record_id"
            ] != answer_id:
                raise ValueError(
                    "Incorrect answer continuation owner"
                )

            linked_assessment_ids.append(
                assessment_id
            )

    for context in contexts:

        context_id = context["context_id"]

        if context["association_status"] != "unresolved":
            raise ValueError(
                "Premature context association"
            )

        if context["text"] != (
            combine_source_parts(
                context["source_parts"]
            )
        ):
            raise ValueError(
                "Context reconstruction failed"
            )

        for part in context["source_parts"]:

            register(
                part,
                context_id,
            )

        for question_id in context[
            "candidate_question_ids"
        ]:

            if question_id not in question_map:
                raise ValueError(
                    "Broken context question reference"
                )

            if "candidate_answer_ids" not in context:

                if context_id not in question_map[
                    question_id
                ]["unresolved_context_ids"]:
                    raise ValueError(
                        "Missing reverse question context"
                    )

        for answer_id in context.get(
            "candidate_answer_ids",
            [],
        ):

            if answer_id not in answer_map:
                raise ValueError(
                    "Broken context answer reference"
                )

            if context_id not in answer_map[
                answer_id
            ]["unresolved_context_ids"]:
                raise ValueError(
                    "Missing reverse answer context"
                )

    for assessment in assessments:

        owner_id = assessment["record_id"]

        if (
            owner_id not in question_map
            and owner_id not in answer_map
        ):
            raise ValueError(
                "Broken continuation owner reference"
            )

        if assessment["automatic_merge_performed"]:
            raise ValueError(
                "Unauthorized continuation merge"
            )

        if assessment["source_ownership_changed"]:
            raise ValueError(
                "Unauthorized source ownership change"
            )

        if assessment["content_completeness_verified"]:
            raise ValueError(
                "Premature completeness verification"
            )

        if assessment["scientific_correctness_verified"]:
            raise ValueError(
                "Premature scientific verification"
            )

    if Counter(linked_answer_ids) != Counter(
        answer_map.keys()
    ):
        raise ValueError(
            "Missing or duplicate answer references"
        )

    if Counter(linked_assessment_ids) != Counter(
        assessment_map.keys()
    ):
        raise ValueError(
            "Missing or duplicate continuation references"
        )

    # Validate global ownership across all collections.
    # Continuation evidence is non-owning and excluded.

    for page_number, intervals in (
        owned_intervals.items()
    ):

        intervals.sort()

        previous_end = 0

        for start, end, owner_id in intervals:

            if start < previous_end:
                raise ValueError(
                    "Global source ownership overlap "
                    f"on page {page_number}: {owner_id}"
                )

            previous_end = end

    for record in (
        questions
        + answers
        + contexts
        + assessments
    ):

        if record["review_status"] != "pending":
            raise ValueError(
                "Premature unified record approval"
            )

        if record["generation_eligibility"] != "pending":
            raise ValueError(
                "Premature generation eligibility"
            )

    if (
        source_part_count != 145
        or source_characters != 9463
    ):
        raise ValueError(
            "Unified source extraction totals mismatch"
        )

    return {
        "question_records": len(questions),
        "question_category_counts": dict(
            sorted(category_counts.items())
        ),
        "question_content_status_counts": dict(
            sorted(content_counts.items())
        ),
        "textbook_answer_records": len(answers),
        "unresolved_context_records": len(contexts),
        "continuation_assessment_records": (
            len(assessments)
        ),
        "total_index_records": len(all_ids),
        "unique_index_ids": len(set(all_ids)),
        "candidate_answer_links": len(
            linked_answer_ids
        ),
        "verified_answer_links": 0,
        "continuation_links": len(
            linked_assessment_ids
        ),
        "question_context_links": (
            question_context_links
        ),
        "answer_context_links": (
            answer_context_links
        ),
        "questions_with_candidate_answers": sum(
            bool(item["candidate_answer_ids"])
            for item in questions
        ),
        "questions_without_candidate_answers": sum(
            not item["candidate_answer_ids"]
            for item in questions
        ),
        "questions_with_source_solutions": sum(
            bool(item["solution_parts"])
            for item in questions
        ),
        "questions_with_continuation_assessments": sum(
            bool(item["continuation_assessment_ids"])
            for item in questions
        ),
        "answers_with_continuation_assessments": sum(
            bool(item["continuation_assessment_ids"])
            for item in answers
        ),
        "source_part_count": source_part_count,
        "extracted_source_characters": (
            source_characters
        ),
        "duplicate_ids": 0,
        "broken_references": 0,
        "global_source_ownership_overlaps": 0,
        "invalid_source_spans": 0,
        "automatically_approved_records": 0,
        "topic_assignments_completed": 0,
        "content_block_links_completed": 0,
        "exact_source_text_verified": True,
        "index_integrity_verified": True,
        "scientific_correctness_verified": False,
        "full_content_completeness_verified": False,
        "answer_associations_verified": False,
    }


def build_existing_question_index(pages):
    """Build the unified existing question index."""

    original_fingerprint = (
        validate_boundary_profile(pages)
    )

    inputs = collect_index_inputs(pages)

    original_inputs = deepcopy(inputs)

    payload = build_index_payload(
        pages,
        inputs,
    )

    report = verify_index_payload(
        pages,
        payload,
        inputs,
    )

    report["original_extraction_records_unchanged"] = (
        inputs == original_inputs
    )

    report["original_input_unchanged"] = (
        fingerprint_cleaned_pages(pages)
        == original_fingerprint
    )

    if not report[
        "original_extraction_records_unchanged"
    ]:
        raise ValueError(
            "Original extraction records were modified"
        )

    if not report["original_input_unchanged"]:
        raise ValueError(
            "Original cleaned input was modified"
        )

    payload["index_report"] = report

    return payload


def verify_existing_question_index(
    pages,
    index,
):
    """Reject modified or inconsistent unified indexes."""

    expected = build_existing_question_index(
        pages
    )

    if index != expected:
        raise ValueError(
            "Existing question index mismatch"
        )

    return deepcopy(
        expected["index_report"]
    )
