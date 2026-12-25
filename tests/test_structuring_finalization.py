
"""Integration tests for the EduOS structuring pilot."""

import json

from copy import deepcopy
from pathlib import Path

import pytest

from eduos_ocr.structuring_finalization import (
    finalize_content_structuring,
    verify_finalized_outputs,
    verify_boundary_correspondence,
    verify_owned_intervals,
    verify_source_span,
    build_block_lookup,
    link_source_part,
)

from eduos_ocr.question_boundaries import (
    detect_question_boundaries,
)

from eduos_ocr.existing_question_index import (
    build_existing_question_index,
)


PILOT_PATH = (
    Path(__file__).resolve().parents[1]
    / "output"
    / "development_pilot"
    / "chemistry_eng_cleaned_v11"
    / "cleaned_pages.json"
)


@pytest.fixture(scope="module")
def pages():

    if not PILOT_PATH.exists():

        pytest.skip(
            "Local fingerprint-specific pilot unavailable"
        )

    return json.loads(
        PILOT_PATH.read_text(encoding="utf-8")
    )


@pytest.fixture(scope="module")
def outputs(pages):

    return finalize_content_structuring(pages)


def test_expected_deliverables(outputs):

    assert set(outputs) == {
        "chapter_manifest",
        "structured_content",
        "existing_questions",
        "structuring_report",
    }


def test_pilot_counts(outputs):

    report = outputs["structuring_report"]

    assert report["counts"] == {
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

    assert report["total_index_records"] == 73


def test_complete_source_coverage(outputs):

    report = outputs["structuring_report"]

    assert report[
        "cleaned_source_coverage_percent"
    ] == 100.0

    assert report[
        "remaining_source_characters"
    ] == 39633


def test_boundary_correspondence(outputs):

    report = outputs["structuring_report"]

    assert report[
        "boundary_to_record_matches"
    ] == 61

    assert report["missing_boundary_records"] == 0


def test_global_ownership(outputs):

    report = outputs["structuring_report"][
        "provenance_integration"
    ]

    assert report[
        "global_source_ownership_overlaps"
    ] == 0

    assert report["reserved_heading_overlaps"] == 0

    assert report["invalid_source_spans"] == 0

    assert report["unmapped_owned_characters"] == 0


def test_all_question_block_links(outputs):

    questions = outputs[
        "existing_questions"
    ]["questions"]

    assert len(questions) == 52

    assert all(
        q["question_block_ids"]
        for q in questions
    )

    assert all(
        q["block_link_status"]
        == "exact_source_linked"
        for q in questions
    )


def test_all_owning_records_linked(outputs):

    report = outputs["structuring_report"][
        "provenance_integration"
    ]

    assert report["owning_records_linked"] == 66

    assert report[
        "continuation_records_linked"
    ] == 7


def test_review_safeguards(outputs):

    report = outputs["structuring_report"]

    assert report["review_status_counts"] == {
        "pending": 73
    }

    assert report["generation_status_counts"] == {
        "pending": 73
    }

    assert report[
        "automatically_approved_records"
    ] == 0

    assert not report[
        "scientific_correctness_verified"
    ]


def test_no_premature_answer_assignment(outputs):

    questions = outputs[
        "existing_questions"
    ]["questions"]

    for question in questions:

        assert question["answer_text"] is None

        assert question["answer_parts"] == []

        assert question["answer_block_ids"] == []

        assert question["answer_link_status"] == "pending"

        assert question["topic_id"] is None


def test_candidate_answer_count(outputs):

    questions = outputs[
        "existing_questions"
    ]["questions"]

    assert sum(
        len(q["candidate_answer_ids"])
        for q in questions
    ) == 9


def test_unresolved_continuations(outputs):

    assessments = outputs[
        "existing_questions"
    ]["continuation_assessments"]

    unresolved = [
        item
        for item in assessments
        if item["continuation_status"]
        == "continuation_unresolved"
    ]

    assert len(unresolved) == 2

    assert all(
        not item["automatic_merge_performed"]
        for item in assessments
    )


def test_json_round_trip(outputs):

    encoded = json.dumps(
        outputs,
        ensure_ascii=False,
        allow_nan=False,
    )

    assert json.loads(encoded) == outputs


def test_deterministic_output(pages, outputs):

    assert finalize_content_structuring(
        pages
    ) == outputs


def test_original_input_preserved(pages):

    original = deepcopy(pages)

    finalize_content_structuring(pages)

    assert pages == original


def test_valid_finalized_output(pages, outputs):

    report = verify_finalized_outputs(
        pages,
        outputs,
    )

    assert report["structural_integrity_verified"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("generation_eligibility", "eligible"),
        ("review_status", "approved"),
        ("question_text", "Invented question"),
        ("question_block_ids", ["INVALID-BLOCK"]),
        ("answer_text", "Unverified answer"),
    ],
)
def test_modified_output_rejected(
    pages,
    outputs,
    field,
    value,
):

    modified = deepcopy(outputs)

    modified["existing_questions"][
        "questions"
    ][0][field] = value

    with pytest.raises(
        ValueError,
        match="Finalized structuring output mismatch",
    ):

        verify_finalized_outputs(
            pages,
            modified,
        )


def test_duplicate_block_rejected(pages, outputs):

    blocks = deepcopy(
        outputs["structured_content"][
            "content_blocks"
        ]
    )

    blocks.append(deepcopy(blocks[0]))

    with pytest.raises(
        ValueError,
        match="Duplicate content block ID",
    ):

        build_block_lookup(pages, blocks)


def test_missing_block_rejected(pages, outputs):

    blocks = deepcopy(
        outputs["structured_content"][
            "content_blocks"
        ]
    )

    blocks.pop(0)

    with pytest.raises(ValueError):

        build_block_lookup(pages, blocks)


def test_invalid_source_hash_rejected(pages, outputs):

    page_map = {
        p["page_number"]: p
        for p in pages
    }

    span = deepcopy(
        outputs["existing_questions"][
            "questions"
        ][0]["question_parts"][0]["source_span"]
    )

    span["source_sha256"] = "invalid"

    with pytest.raises(
        ValueError,
        match="Source provenance mismatch",
    ):

        verify_source_span(span, page_map)


def test_invalid_source_offset_rejected(
    pages,
    outputs,
):

    page_map = {
        p["page_number"]: p
        for p in pages
    }

    span = deepcopy(
        outputs["existing_questions"][
            "questions"
        ][0]["question_parts"][0]["source_span"]
    )

    span["start_offset"] = -1

    with pytest.raises(
        ValueError,
        match="Invalid source interval",
    ):

        verify_source_span(span, page_map)


def test_modified_boundary_rejected(pages):

    boundaries = detect_question_boundaries(pages)

    index = build_existing_question_index(pages)

    boundaries["boundary_candidates"][0][
        "marker_text"
    ] = "INVALID"

    with pytest.raises(
        ValueError,
        match="Boundary marker provenance mismatch",
    ):

        verify_boundary_correspondence(
            boundaries,
            index,
        )


def test_source_part_mismatch_rejected(
    pages,
    outputs,
):

    blocks = outputs["structured_content"][
        "content_blocks"
    ]

    lookup = build_block_lookup(
        pages,
        blocks,
    )

    page_map = {
        p["page_number"]: p
        for p in pages
    }

    part = deepcopy(
        outputs["existing_questions"][
            "questions"
        ][0]["question_parts"][0]
    )

    part["text"] = "Modified source text"

    with pytest.raises(
        ValueError,
        match="Source part text mismatch",
    ):

        link_source_part(
            part,
            page_map,
            lookup,
        )


def test_overlapping_ownership_rejected():

    owned = {
        1: [
            (0, 10, "question-a"),
            (5, 15, "question-b"),
        ]
    }

    with pytest.raises(
        ValueError,
        match="Global source ownership overlap",
    ):

        verify_owned_intervals(owned, {})


def test_reserved_heading_overlap_rejected():

    owned = {
        1: [(5, 15, "question-a")]
    }

    reserved = {
        1: [(10, 20, "topic_heading")]
    }

    with pytest.raises(
        ValueError,
        match="Protected topic_heading overlap",
    ):

        verify_owned_intervals(owned, reserved)


def test_adjacent_intervals_accepted():

    owned = {
        1: [
            (0, 10, "question-a"),
            (10, 20, "question-b"),
        ]
    }

    reserved = {
        1: [(20, 30, "topic_heading")]
    }

    verify_owned_intervals(
        owned,
        reserved,
    )
