
"""Finalize the EduOS content structuring pilot.

Preserves exact cleaned source text and links extracted
question records to lossless structured content blocks.

No scientific approval or automatic answer verification
is performed by this module.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy

from .content_structuring import (
    fingerprint_cleaned_pages,
    make_source_span,
    segment_cleaned_pages,
)

from .question_boundaries import (
    detect_question_boundaries,
    validate_boundary_profile,
)

from .existing_question_index import (
    build_existing_question_index,
    get_owned_question_parts,
)


SCHEMA_VERSION = "1.0"

EXPECTED_COUNTS = {
    "pages": 34,
    "characters": 49096,
    "blocks": 110,
    "headings": 16,
    "boundaries": 61,
    "questions": 52,
    "answers": 9,
    "contexts": 5,
    "assessments": 7,
    "owned_parts": 145,
    "owned_characters": 9463,
}


def require(condition, message):
    """Raise an explicit validation error."""

    if not condition:
        raise ValueError(message)


def verify_source_span(span, page_map):
    """Verify exact source identity and offsets."""

    page_number = span["page_number"]

    require(
        page_number in page_map,
        "Unknown source page",
    )

    page = page_map[page_number]

    start = span["start_offset"]
    end = span["end_offset"]

    require(
        type(start) is int
        and type(end) is int
        and 0 <= start < end
        <= len(page["cleaned_text"]),
        "Invalid source interval",
    )

    require(
        span == make_source_span(page, start, end),
        "Source provenance mismatch",
    )

    return page["cleaned_text"][start:end]


def build_block_lookup(pages, blocks):
    """Build and verify lossless block interval lookup."""

    page_map = {
        p["page_number"]: p
        for p in pages
    }

    lookup = defaultdict(list)

    block_ids = set()

    for block in blocks:

        block_id = block["block_id"]

        require(
            block_id not in block_ids,
            "Duplicate content block ID",
        )

        block_ids.add(block_id)

        reconstructed = []

        for span in block["source_spans"]:

            reconstructed.append(
                verify_source_span(span, page_map)
            )

            lookup[span["page_number"]].append({
                "block_id": block_id,
                "start": span["start_offset"],
                "end": span["end_offset"],
            })

        require(
            "".join(reconstructed) == block["text"],
            "Content block reconstruction mismatch",
        )

        require(
            block["review_status"] == "pending"
            and block["generation_eligibility"]
            == "pending",
            "Premature content block approval",
        )

    for page_number, page in page_map.items():

        intervals = sorted(
            lookup[page_number],
            key=lambda x: (
                x["start"],
                x["end"],
                x["block_id"],
            ),
        )

        cursor = 0

        for interval in intervals:

            require(
                interval["start"] == cursor,
                "Content block gap or overlap "
                f"on page {page_number}",
            )

            cursor = interval["end"]

        require(
            cursor == len(page["cleaned_text"]),
            "Incomplete cleaned page coverage",
        )

        lookup[page_number] = intervals

    return lookup


def link_source_part(part, page_map, block_lookup):
    """Map a source part to exact block intersections.

    A content block may contain additional unrelated text.
    Only the intersection is linked to the source part.
    """

    span = part["source_span"]

    text = verify_source_span(span, page_map)

    require(
        text == part["text"],
        "Source part text mismatch",
    )

    page_number = span["page_number"]

    start = span["start_offset"]
    end = span["end_offset"]

    links = []

    cursor = start

    for block in block_lookup[page_number]:

        left = max(start, block["start"])
        right = min(end, block["end"])

        if left >= right:
            continue

        require(
            left == cursor,
            "Source-to-block coverage gap or overlap",
        )

        links.append({
            "block_id": block["block_id"],
            "source_span": make_source_span(
                page_map[page_number],
                left,
                right,
            ),
        })

        cursor = right

    require(
        cursor == end,
        "Incomplete source-to-block mapping",
    )

    reconstructed = "".join(
        verify_source_span(
            link["source_span"],
            page_map,
        )
        for link in links
    )

    require(
        reconstructed == part["text"],
        "Block link reconstruction mismatch",
    )

    return links


def get_record_parts(record, collection):
    """Return role-labelled owning source parts."""

    if collection == "questions":

        yield "question_marker", record[
            "question_marker"
        ]

        for role in (
            "question_parts",
            "solution_parts",
            "solution_marker_parts",
            "unresolved_parts",
            "answer_parts",
        ):
            for part in record[role]:
                yield role, part

    elif collection == "textbook_answers":

        yield "answer_marker", record["answer_marker"]

        for part in record["answer_parts"]:
            yield "answer_parts", part

    elif collection == "unresolved_contexts":

        for part in record["source_parts"]:
            yield "source_parts", part


def get_record_id(record, collection):

    keys = {
        "questions": "question_id",
        "textbook_answers": "answer_id",
        "unresolved_contexts": "context_id",
    }

    return record[keys[collection]]


def verify_boundary_correspondence(boundaries, index):
    """Cross-check original markers against index records."""

    candidates = boundaries["boundary_candidates"]

    marker_map = {}

    for question in index["questions"]:

        marker_map[question["question_id"]] = (
            question["question_marker"],
            question["question_category"],
        )

    for answer in index["textbook_answers"]:

        marker_map[answer["answer_id"]] = (
            answer["answer_marker"],
            "textbook_answer",
        )

    require(
        len(marker_map) == len(candidates) == 61,
        "Boundary and record count mismatch",
    )

    seen = set()

    for candidate in candidates:

        candidate_id = candidate["candidate_id"]

        require(
            candidate_id not in seen,
            "Duplicate boundary candidate",
        )

        seen.add(candidate_id)

        require(
            candidate_id in marker_map,
            "Boundary without indexed record",
        )

        marker, category = marker_map[candidate_id]

        require(
            category == candidate["category"],
            "Boundary category mismatch",
        )

        require(
            marker["text"] == candidate["marker_text"]
            and marker["source_span"]
            == candidate["source_span"],
            "Boundary marker provenance mismatch",
        )

    require(
        seen == set(marker_map),
        "Indexed record without boundary",
    )

    return len(seen)


def build_reserved_intervals(manifest, boundaries):
    """Collect protected heading and section intervals."""

    reserved = defaultdict(list)

    for heading in manifest["heading_occurrences"]:

        reserved[heading["page_number"]].append((
            heading["start_offset"],
            heading["end_offset"],
            "topic_heading",
        ))

    for marker in boundaries["answer_section_markers"]:

        span = marker["source_span"]

        reserved[span["page_number"]].append((
            span["start_offset"],
            span["end_offset"],
            "answer_section_heading",
        ))

    # Known exercise section heading in this pilot.
    reserved[30].append((
        0,
        10,
        "exercise_section_heading",
    ))

    return reserved


def verify_owned_intervals(owned, reserved):
    """Reject overlapping ownership or protected headings."""

    for page_number, intervals in owned.items():

        previous_end = 0

        for start, end, owner in sorted(intervals):

            require(
                start >= previous_end,
                "Global source ownership overlap: "
                f"page {page_number}, {owner}",
            )

            previous_end = end

            for left, right, name in reserved.get(
                page_number,
                [],
            ):

                require(
                    not (
                        start < right
                        and left < end
                    ),
                    f"Protected {name} overlap: {owner}",
                )


def integrate_block_provenance(
    pages,
    blocks,
    index,
    reserved,
):
    """Add non-owning exact content block references."""

    result = deepcopy(index)

    page_map = {
        page["page_number"]: page
        for page in pages
    }

    block_lookup = build_block_lookup(
        pages,
        blocks,
    )

    owned = defaultdict(list)

    total_parts = 0
    total_characters = 0
    total_links = 0

    linked_records = 0

    for collection in (
        "questions",
        "textbook_answers",
        "unresolved_contexts",
    ):

        for record in result[collection]:

            owner = get_record_id(
                record,
                collection,
            )

            mappings = []

            role_ids = defaultdict(set)

            for role, part in get_record_parts(
                record,
                collection,
            ):

                links = link_source_part(
                    part,
                    page_map,
                    block_lookup,
                )

                mappings.append({
                    "source_role": role,
                    "source_span": deepcopy(
                        part["source_span"]
                    ),
                    "block_intersections": links,
                })

                for link in links:

                    role_ids[role].add(
                        link["block_id"]
                    )

                span = part["source_span"]

                start = span["start_offset"]
                end = span["end_offset"]

                owned[span["page_number"]].append((
                    start,
                    end,
                    owner,
                ))

                total_parts += 1
                total_characters += end - start
                total_links += len(links)

            require(
                bool(mappings),
                "Owning record without source mappings",
            )

            record["source_block_mappings"] = mappings

            record["source_block_ids"] = sorted({
                link["block_id"]
                for mapping in mappings
                for link in mapping[
                    "block_intersections"
                ]
            })

            record["block_link_status"] = (
                "exact_source_linked"
            )

            if collection == "questions":

                record["question_block_ids"] = sorted(
                    role_ids["question_parts"]
                )

                record["solution_block_ids"] = sorted(
                    role_ids["solution_parts"]
                )

                # Candidate answers remain independent.
                record["answer_block_ids"] = []

            linked_records += 1

    verify_owned_intervals(
        owned,
        reserved,
    )

    # Continuation assessments contain non-owning evidence.
    # They must not be counted as additional owned text.

    for assessment in result[
        "continuation_assessments"
    ]:

        span = assessment["page_end_source_span"]

        part = {
            "text": assessment["page_end_text"],
            "source_span": span,
        }

        assessment["page_end_block_links"] = (
            link_source_part(
                part,
                page_map,
                block_lookup,
            )
        )

        prefix_span = assessment[
            "next_page_prefix_span"
        ]

        assessment["next_page_prefix_block_links"] = []

        if prefix_span is not None:

            prefix_part = {
                "text": assessment[
                    "next_page_prefix_text"
                ],
                "source_span": prefix_span,
            }

            assessment[
                "next_page_prefix_block_links"
            ] = link_source_part(
                prefix_part,
                page_map,
                block_lookup,
            )

        assessment["block_link_status"] = (
            "non_owning_evidence_linked"
        )

    return result, {
        "owning_records_linked": linked_records,
        "continuation_records_linked": len(
            result["continuation_assessments"]
        ),
        "owned_source_parts": total_parts,
        "owned_source_characters": total_characters,
        "owned_block_intersections": total_links,
        "global_source_ownership_overlaps": 0,
        "reserved_heading_overlaps": 0,
        "invalid_source_spans": 0,
        "unmapped_owned_characters": 0,
    }


def verify_preservation(original, enriched):
    """Ensure integration changes only approved link fields."""

    allowed_fields = {
        "source_block_mappings",
        "source_block_ids",
        "block_link_status",
        "question_block_ids",
        "solution_block_ids",
        "answer_block_ids",
        "page_end_block_links",
        "next_page_prefix_block_links",
    }

    for collection in (
        "questions",
        "textbook_answers",
        "unresolved_contexts",
        "continuation_assessments",
    ):

        before = original[collection]
        after = enriched[collection]

        require(
            len(before) == len(after),
            "Record count changed during integration",
        )

        for old, new in zip(before, after):

            for key, value in old.items():

                if key not in allowed_fields:

                    require(
                        key in new and new[key] == value,
                        f"Original field modified: {key}",
                    )

            require(
                set(new) - set(old) <= allowed_fields,
                "Unexpected integration field",
            )

            require(
                new["review_status"] == "pending"
                and new["generation_eligibility"]
                == "pending",
                "Premature educational approval",
            )

    for question in enriched["questions"]:

        require(
            question["answer_text"] is None
            and question["answer_parts"] == []
            and question["answer_block_ids"] == []
            and question["answer_link_status"]
            == "pending",
            "Premature answer assignment",
        )

        require(
            question["topic_id"] is None
            and question["topic_assignment_status"]
            == "unresolved",
            "Premature topic assignment",
        )


def finalize_content_structuring(pages):
    """Generate all final pilot structuring deliverables."""

    fingerprint = validate_boundary_profile(pages)

    original_pages = deepcopy(pages)

    structured = segment_cleaned_pages(pages)

    manifest = structured["chapter_manifest"]

    blocks = structured["content_blocks"]

    boundaries = detect_question_boundaries(pages)

    original_index = build_existing_question_index(
        pages
    )

    boundary_count = verify_boundary_correspondence(
        boundaries,
        original_index,
    )

    require(
        pages[29]["cleaned_text"][:10]
        == "Exercises\n",
        "Unexpected exercise section heading",
    )

    reserved = build_reserved_intervals(
        manifest,
        boundaries,
    )

    enriched, link_report = (
        integrate_block_provenance(
            pages,
            blocks,
            original_index,
            reserved,
        )
    )

    verify_preservation(
        original_index,
        enriched,
    )

    total_characters = sum(
        len(page["cleaned_text"])
        for page in pages
    )

    counts = {
        "pages": len(pages),
        "characters": total_characters,
        "blocks": len(blocks),
        "headings": len(
            manifest["heading_occurrences"]
        ),
        "boundaries": boundary_count,
        "questions": len(enriched["questions"]),
        "answers": len(
            enriched["textbook_answers"]
        ),
        "contexts": len(
            enriched["unresolved_contexts"]
        ),
        "assessments": len(
            enriched["continuation_assessments"]
        ),
        "owned_parts": link_report[
            "owned_source_parts"
        ],
        "owned_characters": link_report[
            "owned_source_characters"
        ],
    }

    require(
        counts == EXPECTED_COUNTS,
        f"Unexpected final pilot counts: {counts}",
    )

    require(
        pages == original_pages
        and fingerprint_cleaned_pages(pages)
        == fingerprint,
        "Original cleaned dataset modified",
    )

    records = (
        enriched["questions"]
        + enriched["textbook_answers"]
        + enriched["unresolved_contexts"]
        + enriched["continuation_assessments"]
    )

    report = {
        "schema_version": SCHEMA_VERSION,
        "chapter_id": original_index["chapter_id"],
        "cleaned_input_sha256": fingerprint,
        "pilot_specific": True,
        "counts": counts,
        "total_index_records": len(records),
        "remaining_source_characters": (
            total_characters
            - counts["owned_characters"]
        ),
        "question_related_source_percent": round(
            counts["owned_characters"]
            / total_characters * 100,
            4,
        ),
        "cleaned_source_coverage_percent": 100.0,
        "boundary_to_record_matches": boundary_count,
        "missing_boundary_records": 0,
        "original_index_report": deepcopy(
            original_index["index_report"]
        ),
        "provenance_integration": link_report,
        "review_status_counts": dict(
            Counter(
                record["review_status"]
                for record in records
            )
        ),
        "generation_status_counts": dict(
            Counter(
                record["generation_eligibility"]
                for record in records
            )
        ),
        "questions_with_block_links": sum(
            bool(q["question_block_ids"])
            for q in enriched["questions"]
        ),
        "verified_answer_associations": 0,
        "automatically_approved_records": 0,
        "original_input_unchanged": True,
        "original_record_content_preserved": True,
        "structural_integrity_verified": True,
        "scientific_correctness_verified": False,
        "visual_completeness_verified": False,
        "full_content_completeness_verified": False,
        "topic_assignments_verified": False,
        "limitations": [
            "Fingerprint-specific English Chemistry pilot",
            "Partial scientific content remains unresolved",
            "Candidate answers are not verified answers",
            "Exact block links do not establish semantic "
            "or scientific correctness",
            "Topic assignments remain unresolved",
        ],
    }

    # The original index report describes the pre-link
    # stage. Preserve it separately to avoid stale claims.

    enriched["pre_integration_index_report"] = (
        enriched.pop("index_report")
    )

    enriched["integration_report"] = deepcopy(
        link_report
    )

    enriched["finalization_status"] = (
        "structurally_verified_pending_review"
    )

    return {
        "chapter_manifest": manifest,
        "structured_content": structured,
        "existing_questions": enriched,
        "structuring_report": report,
    }


def verify_finalized_outputs(pages, outputs):
    """Verify finalized outputs against deterministic rebuild."""

    expected = finalize_content_structuring(pages)

    require(
        outputs == expected,
        "Finalized structuring output mismatch",
    )

    return deepcopy(
        expected["structuring_report"]
    )
