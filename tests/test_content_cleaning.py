
"""Tests for conservative educational content cleaning."""

from copy import deepcopy

import pytest

from eduos_ocr.content_cleaning import (
    clean_page,
    clean_pages,
    SCHEMA_VERSION,
    replay_changes,
)


PILOT_SHA256 = (
    "e7aedb4059f435db596bd76015684fa1186"
    "be8d6bee4ee4a6c3f2e81f58585be"
)


@pytest.fixture
def metadata():
    return {
        "board": "CBSE",
        "standard": 12,
        "medium": "English",
        "subject": "Chemistry",
        "chapter_number": 7,
        "chapter_name": "Alcohols, Phenols and Ethers",
    }


@pytest.fixture
def page():
    return {
        "source_filename": "lech202.pdf",
        "sha256": PILOT_SHA256,
        "page_number": 2,
        "language": "eng",
        "extraction_method": "pypdf",
        "text": "Alcohols contain hydroxyl groups.",
        "issues": [],
    }


def test_schema_version(page, metadata):
    result = clean_page(page, metadata)
    assert result["schema_version"] == SCHEMA_VERSION


def test_raw_text_preserved(page, metadata):
    page["text"] = "The prep aration of alcohols."
    result = clean_page(page, metadata)
    assert result["raw_text"] == page["text"]


def test_input_not_modified(page, metadata):
    page["text"] = "UnitUnitUnitUnitUnit"
    original = deepcopy(page)
    clean_page(page, metadata)
    assert page == original


def test_provenance_preserved(page, metadata):
    result = clean_page(page, metadata)
    assert result["source_filename"] == page["source_filename"]
    assert result["source_sha256"] == page["sha256"]
    assert result["page_number"] == page["page_number"]
    assert result["language"] == page["language"]
    assert result["extraction_method"] == page["extraction_method"]


def test_metadata_preserved(page, metadata):
    result = clean_page(page, metadata)
    for key, value in metadata.items():
        assert result[key] == value


def test_line_ending_normalization(page, metadata):
    page["text"] = "First line\r\nSecond line\rThird line"
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == (
        "First line\nSecond line\nThird line"
    )


@pytest.mark.parametrize(
    "header",
    [
        "194Chemistry\n",
        "195 Alcohols, Phenols and Ethers\n",
    ],
)
def test_running_header_removal(page, metadata, header):
    page["text"] = header + "Educational content."
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == "Educational content."


def test_footer_removal(page, metadata):
    page["text"] = "Educational content.\nReprint 2026-27\n"
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == "Educational content.\n"


def test_internal_footer_text_preserved(page, metadata):
    page["text"] = "Reprint 2026-27\nEducational content."
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == page["text"]


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("UnitUnitUnitUnitUnit", "Unit"),
        ("Summary SummarySummary", "Summary"),
        ("Solution SolutionSolution", "Solution"),
        (
            "Intext QuestionsIntext Questions",
            "Intext Questions",
        ),
    ],
)
def test_known_heading_correction(
    page, metadata, raw, expected
):
    page["text"] = raw
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("prep aration", "preparation"),
        ("pr eparation", "preparation"),
        ("lear nt", "learnt"),
        ("mor e", "more"),
        ("r eactions", "reactions"),
        ("IUP AC", "IUPAC"),
        ("gr oups", "groups"),
    ],
)
def test_controlled_prose_correction(
    page, metadata, raw, expected
):
    page["text"] = raw
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == expected


def test_word_boundary_protection(page, metadata):
    page["text"] = "xprep arationy"
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == page["text"]


def test_unknown_source_protection(page, metadata):
    page["sha256"] = "a" * 64
    page["text"] = (
        "194Chemistry\n"
        "UnitUnitUnit\n"
        "prep aration\n"
        "Reprint 2026-27\n"
    )
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == page["text"]


def test_non_english_source_protection(page, metadata):
    page["language"] = "guj"
    page["text"] = "UnitUnitUnit\nprep aration"
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == page["text"]


@pytest.mark.parametrize(
    "text",
    [
        "CH3OH",
        "C6H5OH",
        "CH3-O-CH3",
        "HO-CH2-CH2-OH",
        "H2SO4 + H2O",
        "2,4,6-trinitrophenol",
        "HI > HBr > HCl",
        "Temperature: 443 K",
        "CH 3OH",
    ],
)
def test_scientific_content_preserved(page, metadata, text):
    page["text"] = text
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == text


def test_internal_spacing_preserved(page, metadata):
    page["text"] = "CH3   OH"
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == page["text"]


def test_trailing_whitespace_removed(page, metadata):
    page["text"] = "First line   \nSecond line\t"
    result = clean_page(page, metadata)
    assert result["cleaned_text"] == "First line\nSecond line"


@pytest.mark.parametrize(
    "text, flag",
    [
        ("\ue000", "private_use_symbol"),
        ("\x02", "unexpected_control_character"),
        ("\ufffd", "replacement_character"),
        ("sp\n3", "split_hybridisation_notation"),
        ("\ufb01", "ambiguous_ligature_or_reaction_symbol"),
        (
            "Name the following compounds.",
            "visual_context_review_required",
        ),
        (
            "Table 7.1: Common names",
            "table_context_review_required",
        ),
        (
            "7.1 7.1 Classification",
            "repeated_section_number",
        ),
        (
            "AlcoholsAlcoholsAlcohols",
            "repeated_text_artifact",
        ),
        ("", "empty_cleaned_text"),
    ],
)
def test_quality_flags(page, metadata, text, flag):
    page["text"] = text
    result = clean_page(page, metadata)
    assert flag in result["quality_flags"]


def test_existing_issues_preserved(page, metadata):
    page["issues"] = ["low_confidence"]
    result = clean_page(page, metadata)
    assert result["original_issues"] == page["issues"]
    assert "existing_extraction_issues" in result["quality_flags"]


def test_existing_issues_are_independent(page, metadata):
    page["issues"] = ["low_confidence"]
    result = clean_page(page, metadata)
    result["original_issues"].append("new_issue")
    assert page["issues"] == ["low_confidence"]


def test_audit_record(page, metadata):
    page["text"] = "The prep aration of alcohols."
    result = clean_page(page, metadata)

    assert result["applied_changes"] == [
        {
            "rule_id": "CLN-004",
            "before": "prep aration",
            "after": "preparation",
            "offset_before_rule": 4,
            "offset_before_change": 4,
        }
    ]


def test_no_change_audit(page, metadata):
    result = clean_page(page, metadata)
    assert result["applied_changes"] == []


def test_review_status_pending(page, metadata):
    result = clean_page(page, metadata)
    assert result["review_status"] == "pending"
    assert result["generation_eligibility"] == "pending"


@pytest.mark.parametrize(
    "field",
    [
        "source_filename",
        "sha256",
        "page_number",
        "language",
        "extraction_method",
        "text",
        "issues",
    ],
)
def test_missing_required_field(page, metadata, field):
    del page[field]
    with pytest.raises(ValueError):
        clean_page(page, metadata)


@pytest.mark.parametrize(
    "number",
    [0, -1, True, "1", 1.5],
)
def test_invalid_page_number(page, metadata, number):
    page["page_number"] = number
    with pytest.raises(ValueError):
        clean_page(page, metadata)


def test_invalid_hash(page, metadata):
    page["sha256"] = "invalid_hash"
    with pytest.raises(ValueError):
        clean_page(page, metadata)


def test_invalid_text(page, metadata):
    page["text"] = None
    with pytest.raises(ValueError):
        clean_page(page, metadata)


def test_batch_cleaning(page, metadata):
    second = deepcopy(page)
    second["page_number"] = 3

    results = clean_pages([page, second], metadata)

    assert len(results) == 2
    assert [r["page_number"] for r in results] == [2, 3]


def test_empty_batch(metadata):
    assert clean_pages([], metadata) == []


def test_invalid_batch(metadata):
    with pytest.raises(ValueError):
        clean_pages({}, metadata)


def test_cleaned_text_stability(page, metadata):
    page["text"] = (
        "194Chemistry\n"
        "UnitUnitUnit\n"
        "The prep aration of alcohols.\n"
        "Reprint 2026-27\n"
    )

    first = clean_page(page, metadata)

    second_page = deepcopy(page)
    second_page["text"] = first["cleaned_text"]

    second = clean_page(second_page, metadata)

    assert second["cleaned_text"] == first["cleaned_text"]
    assert second["applied_changes"] == []


def test_multiple_replacements_replay(page, metadata):
    page["text"] = "IUP AC and IUP AC and prep aration"
    result = clean_page(page, metadata)
    assert replay_changes(page["text"], result["applied_changes"]) == result["cleaned_text"]


def test_bad_audit_offset(page, metadata):
    page["text"] = "IUP AC"
    result = clean_page(page, metadata)
    result["applied_changes"][0]["offset_before_change"] = 1
    with pytest.raises(ValueError):
        replay_changes(page["text"], result["applied_changes"])


def test_figure_flag(page, metadata):
    page["text"] = "Fig. 7.1"
    assert "visual_context_review_required" in clean_page(page, metadata)["quality_flags"]


def test_reviewed_page_flag(page, metadata):
    page["page_number"] = 13
    assert "scientific_context_review_required" in clean_page(page, metadata)["quality_flags"]
