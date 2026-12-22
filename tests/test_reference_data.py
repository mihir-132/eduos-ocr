
"""Tests for bilingual reference data validation and persistence."""

from __future__ import annotations

import csv
import json

from copy import deepcopy
from pathlib import Path

import pytest

import eduos_ocr.reference_data as reference_data

from eduos_ocr.reference_data import (
    REFERENCE_FIELDS,
    ReferenceDataError,
    ReferenceValidationError,
    validate_reference_record,
    validate_reference_dataset,
    validate_benchmark_readiness,
    validate_reference_data,
    get_atomic_reference_ids,
    build_reference_statistics,
    read_reference_jsonl,
    write_reference_jsonl,
    export_reference_csv,
)


# ============================================================
# 1. Reusable synthetic reference helpers
# ============================================================


def make_reference(
    language="eng",
    sequence=1,
    *,
    paired=False,
    accepted=False,
    dataset_split="development",
    **overrides,
):
    """Create an independent synthetic reference record."""

    if language not in ("eng", "guj"):
        raise ValueError(
            "Test helper requires eng or guj."
        )

    namespace = "STD12-CHEM-U07"
    suffix = f"{sequence:06d}"

    if language == "eng":

        question = "Identify the compound."
        answer = "Ethanol"
        filename = "synthetic_eng.pdf"
        source_hash = "a" * 64

    else:

        question = "સંયોજન ઓળખો."
        answer = "ઇથેનોલ"
        filename = "synthetic_guj.pdf"
        source_hash = "b" * 64

    reference_id = (
        f"REF-{namespace}-"
        f"{language.upper()}-{suffix}"
    )

    concept_id = (
        f"CON-{namespace}-{suffix}"
    )

    pair_id = (
        f"PAIR-{namespace}-{suffix}"
        if paired
        else None
    )

    record = {
        "reference_id": reference_id,
        "bilingual_pair_id": pair_id,
        "concept_id": concept_id,
        "parent_question_id": None,
        "standard": 12,
        "subject": "chemistry",
        "chapter_number": 7,
        "chapter_name": "Alcohols",
        "language": language,
        "question_origin": "explicit",
        "question_type": "identification",
        "source_filename": filename,
        "source_sha256": source_hash,
        "page_number": 1,
        "source_question_number": f"7.{sequence}",
        "source_excerpt": question,
        "reference_question": question,
        "reference_answer": answer,
        "context_required": True,
        "context_type": [
            "chemical_structure",
        ],
        "context_reference": [
            {
                "context_type": "chemical_structure",
                "source_filename": filename,
                "source_sha256": source_hash,
                "page_number": 1,
                "locator": f"Structure {sequence}",
                "description": (
                    "Synthetic chemical structure."
                ),
                "content": "CH₃CH₂OH",
            },
        ],
        "answer_source": {
            "source_type": "textbook_answer",
            "source_filename": filename,
            "source_sha256": source_hash,
            "page_number": 2,
            "locator": f"Answer 7.{sequence}",
            "verification_notes": (
                "Synthetic test provenance only."
            ),
        },
        "source_verified": accepted,
        "answer_verified": accepted,
        "review_status": (
            "accepted" if accepted else "pending"
        ),
        "reviewer_notes": (
            "Synthetic acceptance for validation testing."
            if accepted
            else "Synthetic pending reference."
        ),
        "eligibility_status": (
            "eligible" if accepted else "pending"
        ),
        "exclusion_reason": None,
        "equivalence_status": (
            "exact" if paired else "unmatched"
        ),
        "dataset_split": dataset_split,
    }

    record.update(deepcopy(overrides))

    return record


def make_bilingual_pair(
    sequence=1,
    *,
    accepted=False,
    dataset_split="development",
):
    """Create one synthetic English-Gujarati pair."""

    english = make_reference(
        "eng",
        sequence,
        paired=True,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    gujarati = make_reference(
        "guj",
        sequence,
        paired=True,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    return [english, gujarati]


def make_context_free_reference(
    language="eng",
    sequence=1,
    *,
    accepted=False,
    dataset_split="development",
):
    """Create a reference without external context."""

    if language == "eng":

        question = "Define ethanol."
        answer = (
            "Ethanol is an alcohol with "
            "the molecular formula C₂H₆O."
        )

    else:

        question = "ઇથેનોલની વ્યાખ્યા આપો."
        answer = (
            "ઇથેનોલ C₂H₆O અણુસૂત્ર ધરાવતો "
            "એક આલ્કોહોલ છે."
        )

    return make_reference(
        language,
        sequence,
        accepted=accepted,
        dataset_split=dataset_split,
        question_type="definition",
        source_excerpt=question,
        reference_question=question,
        reference_answer=answer,
        context_required=False,
        context_type=[],
        context_reference=[],
    )


def assert_record_rejected(
    record,
    expected_field,
):
    """Assert field-specific rejection without mutation."""

    original = deepcopy(record)

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        validate_reference_record(record)

    assert error.value.field == expected_field

    assert record == original


def assert_dataset_rejected(
    records,
    *,
    require_complete=True,
):
    """Assert dataset rejection without mutation."""

    original = deepcopy(records)

    with pytest.raises(ReferenceDataError):

        validate_reference_dataset(
            records,
            require_complete=require_complete,
        )

    assert records == original



# ============================================================
# 2. Canonical schema and field validation
# ============================================================


EXPECTED_REFERENCE_FIELDS = (
    "reference_id",
    "bilingual_pair_id",
    "concept_id",
    "parent_question_id",
    "standard",
    "subject",
    "chapter_number",
    "chapter_name",
    "language",
    "question_origin",
    "question_type",
    "source_filename",
    "source_sha256",
    "page_number",
    "source_question_number",
    "source_excerpt",
    "reference_question",
    "reference_answer",
    "context_required",
    "context_type",
    "context_reference",
    "answer_source",
    "source_verified",
    "answer_verified",
    "review_status",
    "reviewer_notes",
    "eligibility_status",
    "exclusion_reason",
    "equivalence_status",
    "dataset_split",
)


def test_canonical_reference_schema():

    assert REFERENCE_FIELDS == EXPECTED_REFERENCE_FIELDS

    assert len(REFERENCE_FIELDS) == 30

    assert len(set(REFERENCE_FIELDS)) == 30


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_valid_reference_record(
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_context_free_reference(language):

    record = make_context_free_reference(language)

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "field",
    EXPECTED_REFERENCE_FIELDS,
)
def test_missing_canonical_field_rejected(field):

    record = make_reference()

    del record[field]

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


@pytest.mark.parametrize(
    "unexpected_field",
    [
        "unexpected_field",
        "question",
        "answer",
        "draft_id",
        "confidence",
        "Reference_ID",
        "",
    ],
)
def test_unexpected_reference_field_rejected(
    unexpected_field,
):

    record = make_reference()

    record[unexpected_field] = "Unexpected value"

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


@pytest.mark.parametrize(
    "invalid_record",
    [
        None,
        True,
        False,
        1,
        1.5,
        "",
        "reference",
        [],
        (),
        {},
    ],
)
def test_invalid_record_structure_rejected(
    invalid_record,
):

    original = deepcopy(invalid_record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(invalid_record)

    assert invalid_record == original


@pytest.mark.parametrize(
    "invalid_key",
    [
        1,
        None,
        ("invalid", "key"),
    ],
)
def test_non_string_record_key_rejected(invalid_key):

    record = make_reference()

    record[invalid_key] = "Unexpected value"

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


@pytest.mark.parametrize(
    "field",
    [
        "standard",
        "chapter_number",
        "page_number",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        True,
        False,
        0,
        -1,
        1.0,
        1.5,
        "1",
        "",
        [],
        {},
    ],
)
def test_invalid_positive_integer_field_rejected(
    field,
    invalid_value,
):

    record = make_reference(
        **{field: invalid_value}
    )

    assert_record_rejected(
        record,
        field,
    )


@pytest.mark.parametrize(
    "field",
    [
        "context_required",
        "source_verified",
        "answer_verified",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        0,
        1,
        0.0,
        1.0,
        "True",
        "False",
        "true",
        "false",
        "yes",
        "no",
        "",
        [],
        {},
    ],
)
def test_invalid_boolean_field_rejected(
    field,
    invalid_value,
):

    record = make_reference(
        **{field: invalid_value}
    )

    assert_record_rejected(
        record,
        field,
    )


@pytest.mark.parametrize(
    "invalid_standard",
    [
        13,
        20,
        100,
    ],
)
def test_standard_above_supported_range_rejected(
    invalid_standard,
):

    record = make_reference(
        standard=invalid_standard,
    )

    assert_record_rejected(
        record,
        "standard",
    )



# ------------------------------------------------------------
# 2A. String validation and nullable fields
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "subject",
        "chapter_name",
        "language",
        "question_origin",
        "question_type",
        "review_status",
        "eligibility_status",
        "equivalence_status",
        "dataset_split",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        True,
        False,
        1,
        1.5,
        "",
        " ",
        "\t\n",
        [],
        {},
    ],
)
def test_invalid_required_string_rejected(
    field,
    invalid_value,
):

    record = make_reference()

    record[field] = deepcopy(invalid_value)

    assert_record_rejected(record, field)


@pytest.mark.parametrize(
    "field",
    [
        "source_excerpt",
        "reference_question",
        "reviewer_notes",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        True,
        False,
        1,
        1.5,
        [],
        {},
    ],
)
def test_invalid_pending_text_type_rejected(
    field,
    invalid_value,
):

    record = make_reference(
        **{field: invalid_value}
    )

    assert_record_rejected(record, field)


@pytest.mark.parametrize(
    "field",
    [
        "source_excerpt",
        "reference_question",
        "reviewer_notes",
    ],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", "\t\n"],
)
def test_pending_empty_text_allowed(
    field,
    value,
):

    record = make_reference(
        **{field: value}
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "field",
    [
        "source_question_number",
        "reference_answer",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        True,
        False,
        1,
        1.5,
        "",
        " ",
        "\t\n",
        [],
        {},
    ],
)
def test_invalid_nullable_text_rejected(
    field,
    invalid_value,
):

    record = make_reference(
        **{field: invalid_value}
    )

    assert_record_rejected(record, field)


@pytest.mark.parametrize(
    "field",
    [
        "bilingual_pair_id",
        "parent_question_id",
        "source_question_number",
        "reference_answer",
        "answer_source",
        "exclusion_reason",
    ],
)
def test_nullable_pending_field_allowed(field):

    record = make_reference(
        **{field: None}
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "field",
    [
        "chapter_name",
        "source_excerpt",
        "reference_question",
        "reference_answer",
        "reviewer_notes",
        "source_question_number",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        "\ud800",
        "\udfff",
        "Invalid \ud800 text",
    ],
)
def test_invalid_unicode_string_rejected(
    field,
    invalid_value,
):

    record = make_reference(
        **{field: invalid_value}
    )

    assert_record_rejected(record, field)


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_multilingual_scientific_text_preserved(
    language,
):

    record = make_reference(language)

    record["reference_question"] += (
        "\nCH₃CH₂OH → C₂H₄ + H₂O"
    )

    record["reference_answer"] += (
        "\nC₂H₆O; 25 °C; 10⁻³ mol L⁻¹"
    )

    record["reviewer_notes"] = (
        "English and ગુજરાતી scientific text."
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 2B. Permitted categorical values
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field,invalid_value",
    [
        ("language", "hin"),
        ("language", "unknown"),
        ("language", "ENG"),
        ("language", "GUJ"),
        ("language", "English"),
        ("language", "Gujarati"),
        ("language", " eng "),
        ("subject", "history"),
        ("subject", "unknown"),
        ("question_origin", "generated"),
        ("question_origin", "unknown"),
        ("question_origin", "Explicit"),
        ("question_type", "unknown"),
        ("question_type", "essay"),
        ("question_type", "Definition"),
        ("review_status", "approved"),
        ("review_status", "Pending"),
        ("review_status", "unknown"),
        ("eligibility_status", "unknown"),
        ("eligibility_status", "Eligible"),
        ("eligibility_status", "accepted"),
        ("equivalence_status", "similar"),
        ("equivalence_status", "unknown"),
        ("equivalence_status", "Exact"),
        ("dataset_split", "test"),
        ("dataset_split", "training"),
        ("dataset_split", "validation"),
        ("dataset_split", "Development"),
        ("dataset_split", "unseen"),
    ],
)
def test_unsupported_categorical_value_rejected(
    field,
    invalid_value,
):

    record = make_reference()

    record[field] = deepcopy(invalid_value)

    assert_record_rejected(record, field)


@pytest.mark.parametrize(
    "question_type",
    [
        "definition",
        "reason",
        "factual",
        "explanation",
        "classification",
        "identification",
        "comparison",
        "difference",
        "numerical",
        "formula_based",
        "chemical_reaction",
        "reaction_mechanism",
        "multiple_choice",
        "fill_in_the_blanks",
        "true_or_false",
        "diagram_based",
        "table_based",
        "short_descriptive",
        "long_descriptive",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_supported_question_type_allowed(
    question_type,
    language,
):

    record = make_reference(
        language,
        question_type=question_type,
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "question_origin",
    [
        "explicit",
        "content_derived",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_supported_question_origin_allowed(
    question_origin,
    language,
):

    record = make_reference(
        language,
        question_origin=question_origin,
    )

    assert validate_reference_record(record) is None


@pytest.mark.parametrize(
    "dataset_split",
    [
        "development",
        "unseen_test",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_supported_dataset_split_allowed(
    dataset_split,
    language,
):

    record = make_reference(
        language,
        dataset_split=dataset_split,
    )

    assert validate_reference_record(record) is None


@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
    ],
)
def test_supported_pending_review_status_allowed(
    review_status,
):

    record = make_reference(
        review_status=review_status,
    )

    assert validate_reference_record(record) is None


@pytest.mark.parametrize(
    "subject",
    [
        "chemistry",
        "Chemistry",
        "CHEMISTRY",
        " chemistry ",
    ],
)
def test_supported_subject_normalization(subject):

    record = make_reference(subject=subject)

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 3A. Reference identifier format validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_identifier",
    [
        None,
        True,
        False,
        1,
        1.5,
        [],
        {},
        "",
        " ",
        "REF",
        "ref-STD12-CHEM-U07-ENG-000001",
        "REF-STD00-CHEM-U07-ENG-000001",
        "REF-STD13-CHEM-U07-ENG-000001",
        "REF-STD2-CHEM-U07-ENG-000001",
        "REF-STD012-CHEM-U07-ENG-000001",
        "REF-STD12-HIST-U07-ENG-000001",
        "REF-STD12-chem-U07-ENG-000001",
        "REF-STD12-CHEM-U00-ENG-000001",
        "REF-STD12-CHEM-U7-ENG-000001",
        "REF-STD12-CHEM-U007-ENG-000001",
        "REF-STD12-CHEM-U07-HIN-000001",
        "REF-STD12-CHEM-U07-eng-000001",
        "REF-STD12-CHEM-U07-ENG-000000",
        "REF-STD12-CHEM-U07-ENG-00001",
        "REF-STD12-CHEM-U07-ENG-0000001",
        "REF-STD12-CHEM-U07-ENG-ABCDEF",
        "REF-STD12-CHEM-U07-ENG--00001",
        "REF-STD12-CHEM-U07-ENG-000001-extra",
        " REF-STD12-CHEM-U07-ENG-000001",
        "REF-STD12-CHEM-U07-ENG-000001 ",
        "REF-STD12-CHEM-U07-ENG-000001\n",
    ],
)
def test_invalid_reference_identifier_rejected(
    invalid_identifier,
):

    record = make_reference()

    record["reference_id"] = deepcopy(
        invalid_identifier
    )

    assert_record_rejected(
        record,
        "reference_id",
    )


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "sequence",
    [1, 2, 999, 1000, 999999],
)
def test_valid_reference_identifier_allowed(
    language,
    sequence,
):

    record = make_reference(
        language,
        sequence,
    )

    expected_identifier = (
        f"REF-STD12-CHEM-U07-"
        f"{language.upper()}-{sequence:06d}"
    )

    assert record["reference_id"] == (
        expected_identifier
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 3B. Bilingual pair and concept identifier formats
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field,prefix",
    [
        ("bilingual_pair_id", "PAIR"),
        ("concept_id", "CON"),
    ],
)
@pytest.mark.parametrize(
    "invalid_suffix",
    [
        "",
        "STD00-CHEM-U07-000001",
        "STD13-CHEM-U07-000001",
        "STD2-CHEM-U07-000001",
        "STD12-HIST-U07-000001",
        "STD12-chem-U07-000001",
        "STD12-CHEM-U00-000001",
        "STD12-CHEM-U7-000001",
        "STD12-CHEM-U007-000001",
        "STD12-CHEM-U07-000000",
        "STD12-CHEM-U07-00001",
        "STD12-CHEM-U07-0000001",
        "STD12-CHEM-U07-ABCDEF",
        "STD12-CHEM-U07-ENG-000001",
        "STD12-CHEM-U07-000001-extra",
        "STD12-CHEM-U07-000001 ",
        "STD12-CHEM-U07-000001\n",
    ],
)
def test_invalid_shared_identifier_rejected(
    field,
    prefix,
    invalid_suffix,
):

    record = make_reference(paired=True)

    record[field] = (
        f"{prefix}-{invalid_suffix}"
    )

    assert_record_rejected(record, field)


@pytest.mark.parametrize(
    "field",
    [
        "bilingual_pair_id",
        "concept_id",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        True,
        False,
        1,
        1.5,
        [],
        {},
        "",
        " ",
    ],
)
def test_invalid_shared_identifier_type_rejected(
    field,
    invalid_value,
):

    record = make_reference(paired=True)

    record[field] = deepcopy(invalid_value)

    assert_record_rejected(record, field)


def test_missing_concept_identifier_rejected():

    record = make_reference()

    record["concept_id"] = None

    assert_record_rejected(
        record,
        "concept_id",
    )


@pytest.mark.parametrize(
    "field,invalid_identifier",
    [
        (
            "bilingual_pair_id",
            "CON-STD12-CHEM-U07-000001",
        ),
        (
            "concept_id",
            "PAIR-STD12-CHEM-U07-000001",
        ),
        (
            "reference_id",
            "CON-STD12-CHEM-U07-000001",
        ),
        (
            "reference_id",
            "PAIR-STD12-CHEM-U07-000001",
        ),
        (
            "concept_id",
            "REF-STD12-CHEM-U07-ENG-000001",
        ),
        (
            "bilingual_pair_id",
            "REF-STD12-CHEM-U07-ENG-000001",
        ),
    ],
)
def test_identifier_namespace_confusion_rejected(
    field,
    invalid_identifier,
):

    record = make_reference(paired=True)

    record[field] = invalid_identifier

    assert_record_rejected(record, field)


@pytest.mark.parametrize(
    "sequence",
    [1, 2, 999, 1000, 999999],
)
def test_valid_shared_identifiers_allowed(sequence):

    records = make_bilingual_pair(sequence)

    expected_pair = (
        f"PAIR-STD12-CHEM-U07-{sequence:06d}"
    )

    expected_concept = (
        f"CON-STD12-CHEM-U07-{sequence:06d}"
    )

    for record in records:

        assert record["bilingual_pair_id"] == (
            expected_pair
        )

        assert record["concept_id"] == (
            expected_concept
        )

        original = deepcopy(record)

        assert validate_reference_record(record) is None

        assert record == original

    assert (
        records[0]["reference_id"]
        != records[1]["reference_id"]
    )



# ------------------------------------------------------------
# 3C. Parent question identifier validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_identifier",
    [
        True,
        False,
        1,
        1.5,
        [],
        {},
        "",
        " ",
        "REF",
        "ref-STD12-CHEM-U07-ENG-000002",
        "REF-STD00-CHEM-U07-ENG-000002",
        "REF-STD13-CHEM-U07-ENG-000002",
        "REF-STD12-HIST-U07-ENG-000002",
        "REF-STD12-CHEM-U00-ENG-000002",
        "REF-STD12-CHEM-U7-ENG-000002",
        "REF-STD12-CHEM-U007-ENG-000002",
        "REF-STD12-CHEM-U07-HIN-000002",
        "REF-STD12-CHEM-U07-eng-000002",
        "REF-STD12-CHEM-U07-ENG-000000",
        "REF-STD12-CHEM-U07-ENG-00002",
        "REF-STD12-CHEM-U07-ENG-0000002",
        "REF-STD12-CHEM-U07-ENG-ABCDEF",
        "REF-STD12-CHEM-U07-ENG-000002-extra",
        "REF-STD12-CHEM-U07-ENG-000002 ",
        "REF-STD12-CHEM-U07-ENG-000002\n",
        "PAIR-STD12-CHEM-U07-000002",
        "CON-STD12-CHEM-U07-000002",
    ],
)
def test_invalid_parent_identifier_rejected(
    invalid_identifier,
):

    record = make_reference()

    record["parent_question_id"] = deepcopy(
        invalid_identifier
    )

    assert_record_rejected(
        record,
        "parent_question_id",
    )


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_parent_identifier_allowed(language):

    parent = make_reference(language, 1)

    child = make_reference(language, 2)

    child["parent_question_id"] = (
        parent["reference_id"]
    )

    original = deepcopy(child)

    assert validate_reference_record(child) is None

    assert child == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_self_parent_identifier_rejected(language):

    record = make_reference(language)

    record["parent_question_id"] = (
        record["reference_id"]
    )

    assert_record_rejected(
        record,
        "parent_question_id",
    )


# ------------------------------------------------------------
# 3D. Identifier and metadata consistency
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "reference_id",
        "bilingual_pair_id",
        "concept_id",
        "parent_question_id",
    ],
)
@pytest.mark.parametrize(
    "original_component,replacement_component",
    [
        ("STD12", "STD11"),
        ("STD12", "STD01"),
        ("CHEM", "PHY"),
        ("CHEM", "BIO"),
        ("CHEM", "MATH"),
        ("U07", "U08"),
        ("U07", "U01"),
        ("U07", "U100"),
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_identifier_metadata_mismatch_rejected(
    field,
    original_component,
    replacement_component,
    language,
):

    record = make_reference(
        language,
        paired=True,
    )

    if field == "parent_question_id":

        parent = make_reference(language, 2)

        record[field] = parent["reference_id"]

    original_identifier = record[field]

    record[field] = original_identifier.replace(
        original_component,
        replacement_component,
        1,
    )

    assert record[field] != original_identifier

    assert_record_rejected(record, field)


@pytest.mark.parametrize(
    "field",
    [
        "reference_id",
        "parent_question_id",
    ],
)
@pytest.mark.parametrize(
    "language,incorrect_language",
    [
        ("eng", "GUJ"),
        ("guj", "ENG"),
    ],
)
def test_identifier_language_mismatch_rejected(
    field,
    language,
    incorrect_language,
):

    record = make_reference(language)

    if field == "parent_question_id":

        parent = make_reference(language, 2)

        record[field] = parent["reference_id"]

    record[field] = record[field].replace(
        f"-{language.upper()}-",
        f"-{incorrect_language}-",
        1,
    )

    assert_record_rejected(record, field)


# ------------------------------------------------------------
# 3E. Supported subject namespaces
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "subject,subject_code",
    [
        ("chemistry", "CHEM"),
        ("physics", "PHY"),
        ("biology", "BIO"),
        ("mathematics", "MATH"),
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_supported_subject_namespace_allowed(
    subject,
    subject_code,
    language,
):

    record = make_reference(
        language,
        paired=True,
    )

    record["subject"] = subject

    record["reference_id"] = (
        f"REF-STD12-{subject_code}-U07-"
        f"{language.upper()}-000001"
    )

    record["bilingual_pair_id"] = (
        f"PAIR-STD12-{subject_code}-U07-000001"
    )

    record["concept_id"] = (
        f"CON-STD12-{subject_code}-U07-000001"
    )

    record["parent_question_id"] = (
        f"REF-STD12-{subject_code}-U07-"
        f"{language.upper()}-000002"
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "standard",
    list(range(1, 13)),
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_supported_standard_namespace_allowed(
    standard,
    language,
):

    record = make_reference(
        language,
        paired=True,
    )

    record["standard"] = standard

    for field in (
        "reference_id",
        "bilingual_pair_id",
        "concept_id",
    ):

        record[field] = record[field].replace(
            "STD12",
            f"STD{standard:02d}",
            1,
        )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "chapter_number",
    [1, 9, 10, 99, 100, 999, 1000],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_supported_chapter_namespace_allowed(
    chapter_number,
    language,
):

    record = make_reference(
        language,
        paired=True,
    )

    record["chapter_number"] = chapter_number

    for field in (
        "reference_id",
        "bilingual_pair_id",
        "concept_id",
    ):

        record[field] = record[field].replace(
            "U07",
            f"U{chapter_number:02d}",
            1,
        )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_independent_identifier_sequences_allowed(
    language,
):

    record = make_reference(
        language,
        paired=True,
    )

    record["reference_id"] = (
        f"REF-STD12-CHEM-U07-"
        f"{language.upper()}-000011"
    )

    record["bilingual_pair_id"] = (
        "PAIR-STD12-CHEM-U07-000022"
    )

    record["concept_id"] = (
        "CON-STD12-CHEM-U07-000033"
    )

    record["parent_question_id"] = (
        f"REF-STD12-CHEM-U07-"
        f"{language.upper()}-000044"
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original



# ------------------------------------------------------------
# 4A. Source filename validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_filename",
    [
        None,
        True,
        False,
        1,
        1.5,
        [],
        {},
        "",
        " ",
        "\t\n",
        "\ud800",
        "\udfff",
    ],
)
def test_invalid_source_filename_type_rejected(
    invalid_filename,
):

    record = make_reference()

    record["source_filename"] = deepcopy(
        invalid_filename
    )

    assert_record_rejected(
        record,
        "source_filename",
    )


@pytest.mark.parametrize(
    "invalid_filename",
    [
        ".",
        "..",
        "../textbook.pdf",
        "..\\textbook.pdf",
        "folder/textbook.pdf",
        "folder\\textbook.pdf",
        "/textbook.pdf",
        "C:\\textbook.pdf",
        "D:/textbook.pdf",
        "\\\\server\\textbook.pdf",
        "text<book.pdf",
        "text>book.pdf",
        "text:book.pdf",
        'text"book.pdf',
        "text|book.pdf",
        "text?book.pdf",
        "text*book.pdf",
        "textbook.pdf ",
        "textbook.pdf.",
        "text\x00book.pdf",
        "text\x01book.pdf",
        "text\x1fbook.pdf",
        "text\tbook.pdf",
        "text\nbook.pdf",
        "text\rbook.pdf",
    ],
)
def test_unsafe_source_filename_rejected(
    invalid_filename,
):

    record = make_reference()

    record["source_filename"] = (
        invalid_filename
    )

    assert_record_rejected(
        record,
        "source_filename",
    )


@pytest.mark.parametrize(
    "filename",
    [
        "lech202.pdf",
        "lech205.pdf",
        "Chemistry Part-2.pdf",
        "Std-12_Chemistry Part-2_Gujarati Medium.pdf",
        "ધોરણ 12 રસાયણશાસ્ત્ર.pdf",
        "રસાયણશાસ્ત્ર ભાગ-2.pdf",
        "Physics_2025.pdf",
        "Mathematics (Part 1).pdf",
        "Biology-Unit_07.pdf",
        "Question Paper 2024-25.pdf",
        "Chemistry.PDF",
        "Science & Mathematics.pdf",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_source_filename_preserved(
    filename,
    language,
):

    record = make_reference(language)

    record["source_filename"] = filename

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_filename"] == filename


# ------------------------------------------------------------
# 4B. Source SHA-256 validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_hash",
    [
        None,
        True,
        False,
        1,
        1.5,
        [],
        {},
        "",
        " ",
        "\t\n",
        "\ud800",
        "\udfff",
    ],
)
def test_invalid_source_hash_type_rejected(
    invalid_hash,
):

    record = make_reference()

    record["source_sha256"] = deepcopy(
        invalid_hash
    )

    assert_record_rejected(
        record,
        "source_sha256",
    )


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "a",
        "a" * 31,
        "a" * 32,
        "a" * 40,
        "a" * 63,
        "a" * 65,
        "a" * 128,
        "A" * 64,
        "F" * 64,
        "a" * 63 + "A",
        "g" * 64,
        "z" * 64,
        "a" * 63 + "g",
        "-" * 64,
        "_" * 64,
        " " + "a" * 64,
        "a" * 64 + " ",
        "a" * 64 + "\n",
        "a" * 64 + "\r",
        "a" * 63 + "\t",
        "0x" + "a" * 64,
        "sha256:" + "a" * 64,
        "૦" * 64,
    ],
)
def test_invalid_source_hash_format_rejected(
    invalid_hash,
):

    record = make_reference()

    record["source_sha256"] = invalid_hash

    assert_record_rejected(
        record,
        "source_sha256",
    )


@pytest.mark.parametrize(
    "source_hash",
    [
        "0" * 64,
        "9" * 64,
        "a" * 64,
        "f" * 64,
        "0123456789abcdef" * 4,
        "abcdef0123456789" * 4,
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_source_hash_preserved(
    source_hash,
    language,
):

    record = make_reference(language)

    record["source_sha256"] = source_hash

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_sha256"] == source_hash


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_source_metadata_does_not_auto_verify(
    language,
):

    record = make_reference(language)

    record["source_filename"] = (
        "synthetic_textbook.pdf"
    )

    record["source_sha256"] = (
        "0123456789abcdef" * 4
    )

    record["page_number"] = 10

    original = deepcopy(record)

    assert record["source_verified"] is False

    assert record["answer_verified"] is False

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_verified"] is False

    assert record["answer_verified"] is False

    assert record["review_status"] == "pending"

    assert record["eligibility_status"] == "pending"



# ------------------------------------------------------------
# 4C. Physical source page number validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "page_number",
    [
        1,
        2,
        34,
        56,
        84,
        100,
        139,
        160,
        168,
        1000,
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_physical_page_number_preserved(
    page_number,
    language,
):

    record = make_reference(language)

    record["page_number"] = page_number

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert type(record["page_number"]) is int

    assert record["page_number"] == page_number


# ------------------------------------------------------------
# 4D. Printed source question number preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "question_number",
    [
        None,
        "1",
        "01",
        "001",
        "7.1",
        "7.10",
        "10.24",
        "10.25",
        "1(a)",
        "1(b)",
        "1(a)(i)",
        "Q. 1",
        "Q-12",
        "A",
        "IV",
        "(iii)",
        "7.2 (ii)",
        "૧",
        "૧.૨",
        "૭.૧૦",
        "પ્રશ્ન ૧",
        "૧(અ)",
        "પ્ર. ૧૨",
        " 7.1 ",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_source_question_number_preserved(
    question_number,
    language,
):

    record = make_reference(language)

    record["source_question_number"] = (
        question_number
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_question_number"] == (
        question_number
    )

    if question_number is not None:

        assert type(
            record["source_question_number"]
        ) is str


# ------------------------------------------------------------
# 4E. Source excerpt preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "source_excerpt",
    [
        "Define ethanol.",
        "ઇથેનોલની વ્યાખ્યા આપો.",
        "Question 7.1\nIdentify the compound.",
        "પ્રશ્ન ૭.૧\nસંયોજન ઓળખો.",
        "CH₃CH₂OH → C₂H₄ + H₂O",
        "H₂SO₄ + NaOH",
        "25 °C; 10⁻³ mol L⁻¹",
        "E = mc²",
        "x² + y² = r²",
        "  Original source spacing.  ",
        "First line.\nSecond line.",
        "Column A\tColumn B",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_source_excerpt_preserved_exactly(
    source_excerpt,
    language,
):

    record = make_reference(language)

    record["source_excerpt"] = source_excerpt

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_excerpt"] == (
        source_excerpt
    )


# ------------------------------------------------------------
# 4F. Independent source metadata
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_physical_page_and_question_number_independent(
    language,
):

    record = make_reference(language)

    record["page_number"] = 84

    record["source_question_number"] = "7.10"

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["page_number"] == 84

    assert record["source_question_number"] == (
        "7.10"
    )


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_source_filename_and_hash_independent(
    language,
):

    record = make_reference(language)

    original_hash = record["source_sha256"]

    record["source_filename"] = (
        "renamed_synthetic_textbook.pdf"
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_sha256"] == original_hash

    assert record["source_verified"] is False


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_source_filename_does_not_determine_language(
    language,
):

    record = make_reference(language)

    if language == "eng":

        record["source_filename"] = (
            "Gujarati_Medium_Textbook.pdf"
        )

    else:

        record["source_filename"] = (
            "English_Medium_Textbook.pdf"
        )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["language"] == language

    assert record["source_verified"] is False


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_source_question_number_not_identifier_sequence(
    language,
):

    record = make_reference(
        language,
        sequence=42,
    )

    record["source_question_number"] = "7.10"

    original_identifier = record["reference_id"]

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["reference_id"] == (
        original_identifier
    )

    assert record["reference_id"].endswith(
        "-000042"
    )

    assert record["source_question_number"] == (
        "7.10"
    )


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_unverified_source_metadata_remains_unverified(
    language,
):

    record = make_reference(language)

    record["source_filename"] = (
        "synthetic_nonexistent_document.pdf"
    )

    record["source_sha256"] = "0" * 64

    record["page_number"] = 999999

    record["source_question_number"] = "99.99"

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_verified"] is False

    assert record["answer_verified"] is False

    assert record["review_status"] == "pending"

    assert record["eligibility_status"] == "pending"



# ------------------------------------------------------------
# 5A. Context container validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "context_type",
        "context_reference",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        "",
        "diagram",
        {},
        (),
        ("diagram",),
    ],
)
def test_invalid_context_container_rejected(
    field,
    invalid_value,
):

    record = make_reference()

    record[field] = deepcopy(invalid_value)

    assert_record_rejected(record, field)


# ------------------------------------------------------------
# 5B. Supported context categories
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "context_category",
    [
        "diagram",
        "table",
        "formula",
        "chemical_structure",
        "chemical_reaction",
        "paragraph",
        "preceding_question",
        "passage",
        "graph",
        "other",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_supported_context_category_allowed(
    context_category,
    language,
):

    record = make_reference(language)

    record["context_type"] = [
        context_category
    ]

    record["context_reference"][0][
        "context_type"
    ] = context_category

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "invalid_category",
    [
        None,
        True,
        False,
        1,
        1.5,
        [],
        {},
        "",
        " ",
        "unknown",
        "image",
        "equation",
        "Diagram",
        "TABLE",
        "Chemical_structure",
        " diagram ",
        "chemical structure",
        "\ud800",
        "\udfff",
    ],
)
def test_invalid_context_category_rejected(
    invalid_category,
):

    record = make_reference()

    record["context_type"] = [
        deepcopy(invalid_category)
    ]

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)


# ------------------------------------------------------------
# 5C. Duplicate context category rejection
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "context_category",
    [
        "diagram",
        "table",
        "formula",
        "chemical_structure",
        "chemical_reaction",
        "paragraph",
        "preceding_question",
        "passage",
        "graph",
        "other",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_duplicate_context_category_rejected(
    context_category,
    language,
):

    record = make_reference(language)

    record["context_type"] = [
        context_category,
        context_category,
    ]

    record["context_reference"][0][
        "context_type"
    ] = context_category

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_nonadjacent_duplicate_context_rejected(
    language,
):

    record = make_reference(language)

    record["context_type"] = [
        "chemical_structure",
        "formula",
        "chemical_structure",
    ]

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


# ------------------------------------------------------------
# 5D. Context requirement consistency
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_context_free_record_consistency(
    language,
    accepted,
):

    record = make_context_free_reference(
        language,
        accepted=accepted,
    )

    assert record["context_required"] is False

    assert record["context_type"] == []

    assert record["context_reference"] == []

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_required_context_without_categories_rejected(
    language,
):

    record = make_reference(language)

    record["context_required"] = True

    record["context_type"] = []

    record["context_reference"] = []

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_context_free_record_with_categories_rejected(
    language,
):

    record = make_reference(language)

    record["context_required"] = False

    record["context_reference"] = []

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_context_free_record_with_references_rejected(
    language,
):

    record = make_reference(language)

    record["context_required"] = False

    record["context_type"] = []

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_pending_required_context_without_references_allowed(
    language,
):

    record = make_reference(language)

    record["context_required"] = True

    record["context_reference"] = []

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_verified"] is False

    assert record["review_status"] == "pending"


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_multiple_distinct_context_categories_allowed(
    language,
):

    record = make_reference(language)

    record["context_type"] = [
        "chemical_structure",
        "formula",
        "table",
    ]

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_undeclared_context_reference_rejected(
    language,
):

    record = make_reference(language)

    record["context_type"] = [
        "diagram"
    ]

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original




# ------------------------------------------------------------
# 5E. Nested context reference schema validation
# ------------------------------------------------------------


EXPECTED_CONTEXT_REFERENCE_FIELDS = (
    "context_type",
    "source_filename",
    "source_sha256",
    "page_number",
    "locator",
    "description",
    "content",
)


def assert_context_record_rejected(record):

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


def test_canonical_context_reference_schema():

    assert (
        reference_data.CONTEXT_REFERENCE_FIELDS
        == EXPECTED_CONTEXT_REFERENCE_FIELDS
    )

    assert len(
        EXPECTED_CONTEXT_REFERENCE_FIELDS
    ) == 7

    assert len(
        set(EXPECTED_CONTEXT_REFERENCE_FIELDS)
    ) == 7


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_nested_context_reference_allowed(
    language,
):

    record = make_reference(language)

    context = record["context_reference"][0]

    assert set(context) == set(
        EXPECTED_CONTEXT_REFERENCE_FIELDS
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "invalid_reference",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        "",
        "diagram",
        [],
        (),
        {},
    ],
)
def test_invalid_nested_context_object_rejected(
    invalid_reference,
):

    record = make_reference()

    record["context_reference"] = [
        deepcopy(invalid_reference)
    ]

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "field",
    EXPECTED_CONTEXT_REFERENCE_FIELDS,
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_missing_nested_context_field_rejected(
    field,
    language,
):

    record = make_reference(language)

    del record["context_reference"][0][field]

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "unexpected_field",
    [
        "unexpected_field",
        "image_path",
        "confidence",
        "verified",
        "reference_id",
        "page",
        "",
        1,
        None,
    ],
)
def test_unexpected_nested_context_field_rejected(
    unexpected_field,
):

    record = make_reference()

    record["context_reference"][0][
        unexpected_field
    ] = "unexpected value"

    assert_context_record_rejected(record)


# ------------------------------------------------------------
# 5F. Nested context field type validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "context_type",
        "source_filename",
        "source_sha256",
        "locator",
        "description",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        [],
        {},
        "",
        " ",
        "\t\n",
        "\ud800",
        "\udfff",
    ],
)
def test_invalid_nested_context_string_rejected(
    field,
    invalid_value,
):

    record = make_reference()

    record["context_reference"][0][field] = (
        deepcopy(invalid_value)
    )

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "invalid_page",
    [
        None,
        True,
        False,
        0,
        -1,
        -100,
        1.0,
        1.5,
        "1",
        "",
        [],
        {},
    ],
)
def test_invalid_nested_context_page_rejected(
    invalid_page,
):

    record = make_reference()

    record["context_reference"][0][
        "page_number"
    ] = deepcopy(invalid_page)

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "invalid_content",
    [
        True,
        False,
        0,
        1,
        1.5,
        [],
        {},
        "",
        " ",
        "\t\n",
        "\ud800",
        "\udfff",
    ],
)
def test_invalid_nested_context_content_rejected(
    invalid_content,
):

    record = make_reference()

    record["context_reference"][0][
        "content"
    ] = deepcopy(invalid_content)

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_nullable_nested_context_content_allowed(
    language,
):

    record = make_reference(language)

    record["context_reference"][0][
        "content"
    ] = None

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 5G. Nested context source metadata validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_filename",
    [
        ".",
        "..",
        "../diagram.pdf",
        "..\\diagram.pdf",
        "folder/diagram.pdf",
        "folder\\diagram.pdf",
        "C:\\diagram.pdf",
        "diagram?.pdf",
        "diagram*.pdf",
        "diagram.pdf ",
        "diagram.pdf.",
        "diagram\x00.pdf",
        "diagram\n.pdf",
    ],
)
def test_invalid_nested_context_filename_rejected(
    invalid_filename,
):

    record = make_reference()

    record["context_reference"][0][
        "source_filename"
    ] = invalid_filename

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "g" * 64,
        "a" * 63 + "g",
        "a" * 64 + " ",
        " " + "a" * 64,
        "a" * 64 + "\n",
        "0x" + "a" * 64,
        "sha256:" + "a" * 64,
    ],
)
def test_invalid_nested_context_hash_rejected(
    invalid_hash,
):

    record = make_reference()

    record["context_reference"][0][
        "source_sha256"
    ] = invalid_hash

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "invalid_category",
    [
        "unknown",
        "image",
        "equation",
        "Diagram",
        "TABLE",
        "Chemical_structure",
        " diagram ",
        "chemical structure",
    ],
)
def test_invalid_nested_context_category_rejected(
    invalid_category,
):

    record = make_reference()

    record["context_reference"][0][
        "context_type"
    ] = invalid_category

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_independent_context_source_metadata_allowed(
    language,
):

    record = make_reference(language)

    context = record["context_reference"][0]

    context["source_filename"] = (
        "synthetic_supporting_document.pdf"
    )

    context["source_sha256"] = "c" * 64

    context["page_number"] = 25

    context["locator"] = "Supporting structure 2"

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert (
        context["source_filename"]
        != record["source_filename"]
    )

    assert (
        context["source_sha256"]
        != record["source_sha256"]
    )

    assert (
        context["page_number"]
        != record["page_number"]
    )

    assert record["source_verified"] is False


@pytest.mark.parametrize(
    "page_number",
    [1, 2, 34, 84, 168, 1000],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_nested_context_page_preserved(
    page_number,
    language,
):

    record = make_reference(language)

    record["context_reference"][0][
        "page_number"
    ] = page_number

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original



# ------------------------------------------------------------
# 5H. Exact context content preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [
        None,
        "CH₃CH₂OH",
        "CH₃CH₂OH → C₂H₄ + H₂O",
        "H₂SO₄ + 2NaOH → Na₂SO₄ + 2H₂O",
        "10⁻³ mol L⁻¹",
        "25 °C",
        "E = mc²",
        "F = ma",
        "x² + y² = r²",
        "ΔH = -285.8 kJ mol⁻¹",
        "α + β → γ",
        "આકૃતિ ૭.૧",
        "સંયોજનનું રાસાયણિક બંધારણ",
        "તાપમાન 25 °C",
        "Column A\tColumn B",
        "First line.\nSecond line.",
        "  Original context spacing.  ",
        "A → B ⇌ C",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_nested_context_content_preserved_exactly(
    content,
    language,
):

    record = make_reference(language)

    record["context_reference"][0][
        "content"
    ] = content

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert (
        record["context_reference"][0]["content"]
        == content
    )


@pytest.mark.parametrize(
    "field",
    ["locator", "description"],
)
@pytest.mark.parametrize(
    "value",
    [
        "Figure 7.1",
        "Table 10.2",
        "Structure (a)(ii)",
        "આકૃતિ ૭.૧",
        "કોષ્ટક ૧૦.૨",
        "CH₃CH₂OH structure",
        "  Original spacing.  ",
        "First line.\nSecond line.",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_nested_context_text_preserved_exactly(
    field,
    value,
    language,
):

    record = make_reference(language)

    record["context_reference"][0][field] = value

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 5I. Duplicate context reference rejection
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_identical_context_reference_rejected(
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    duplicate = deepcopy(
        record["context_reference"][0]
    )

    record["context_reference"].append(
        duplicate
    )

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "field,new_value",
    [
        (
            "description",
            "Alternative description.",
        ),
        (
            "content",
            "Alternative extracted content.",
        ),
        (
            "content",
            None,
        ),
        (
            "source_filename",
            "renamed_context_document.pdf",
        ),
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_duplicate_context_identity_rejected(
    field,
    new_value,
    language,
):

    record = make_reference(language)

    duplicate = deepcopy(
        record["context_reference"][0]
    )

    duplicate[field] = new_value

    record["context_reference"].append(
        duplicate
    )

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_nonadjacent_duplicate_context_reference_rejected(
    language,
):

    record = make_reference(language)

    first_context = deepcopy(
        record["context_reference"][0]
    )

    second_context = deepcopy(first_context)

    second_context["locator"] = (
        "Different supporting structure"
    )

    record["context_reference"] = [
        first_context,
        second_context,
        deepcopy(first_context),
    ]

    assert_context_record_rejected(record)


# ------------------------------------------------------------
# 5J. Multiple legitimate context references
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field,new_value",
    [
        ("locator", "Structure 2"),
        ("page_number", 2),
        ("source_sha256", "c" * 64),
        ("context_type", "formula"),
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_distinct_context_references_allowed(
    field,
    new_value,
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    additional_context = deepcopy(
        record["context_reference"][0]
    )

    additional_context[field] = new_value

    if field == "context_type":

        record["context_type"].append(
            new_value
        )

    record["context_reference"].append(
        additional_context
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert len(
        record["context_reference"]
    ) == 2


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_multiple_context_references_preserve_order(
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    first_context = deepcopy(
        record["context_reference"][0]
    )

    second_context = deepcopy(first_context)

    second_context["locator"] = "Structure 3"

    third_context = deepcopy(first_context)

    third_context["locator"] = "Structure 2"

    record["context_reference"] = [
        second_context,
        first_context,
        third_context,
    ]

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 5K. Accepted record context completeness
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_accepted_required_context_without_references_rejected(
    language,
):

    record = make_reference(
        language,
        accepted=True,
    )

    record["context_reference"] = []

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "missing_category",
    [
        "diagram",
        "table",
        "formula",
        "chemical_reaction",
        "paragraph",
        "preceding_question",
        "passage",
        "graph",
        "other",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_accepted_missing_context_category_rejected(
    missing_category,
    language,
):

    record = make_reference(
        language,
        accepted=True,
    )

    record["context_type"].append(
        missing_category
    )

    assert_context_record_rejected(record)


@pytest.mark.parametrize(
    "missing_category",
    [
        "diagram",
        "table",
        "formula",
        "chemical_reaction",
        "paragraph",
        "preceding_question",
        "passage",
        "graph",
        "other",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_pending_missing_context_category_allowed(
    missing_category,
    language,
):

    record = make_reference(language)

    record["context_type"].append(
        missing_category
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_verified"] is False

    assert record["review_status"] == "pending"


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_accepted_all_context_categories_allowed(
    language,
):

    record = make_reference(
        language,
        accepted=True,
    )

    categories = [
        "diagram",
        "table",
        "formula",
        "chemical_structure",
        "chemical_reaction",
        "paragraph",
        "preceding_question",
        "passage",
        "graph",
        "other",
    ]

    template = deepcopy(
        record["context_reference"][0]
    )

    record["context_type"] = categories.copy()

    record["context_reference"] = []

    for index, category in enumerate(
        categories,
        start=1,
    ):

        context = deepcopy(template)

        context["context_type"] = category

        context["locator"] = (
            f"Synthetic context {index}"
        )

        context["description"] = (
            f"Synthetic {category} reference."
        )

        context["content"] = None

        record["context_reference"].append(
            context
        )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert len(record["context_type"]) == 10

    assert len(record["context_reference"]) == 10


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_accepted_nullable_context_content_allowed(
    language,
):

    record = make_reference(
        language,
        accepted=True,
    )

    record["context_reference"][0][
        "content"
    ] = None

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 5L. Context validation must remain read-only
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_validation_does_not_reconstruct_missing_context(
    language,
):

    record = make_reference(language)

    record["context_type"] = [
        "chemical_structure",
        "diagram",
        "table",
    ]

    record["context_reference"] = []

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["context_reference"] == []

    assert record["source_verified"] is False

    assert record["answer_verified"] is False

    assert record["review_status"] == "pending"

    assert record["eligibility_status"] == "pending"



# ------------------------------------------------------------
# 6A. Canonical answer provenance schema
# ------------------------------------------------------------


EXPECTED_ANSWER_SOURCE_FIELDS = (
    "source_type",
    "source_filename",
    "source_sha256",
    "page_number",
    "locator",
    "verification_notes",
)


def assert_answer_source_rejected(record):

    original = deepcopy(record)

    with pytest.raises(ReferenceValidationError):

        validate_reference_record(record)

    assert record == original


def test_canonical_answer_source_schema():

    assert (
        reference_data.ANSWER_SOURCE_FIELDS
        == EXPECTED_ANSWER_SOURCE_FIELDS
    )

    assert len(
        EXPECTED_ANSWER_SOURCE_FIELDS
    ) == 6

    assert len(
        set(EXPECTED_ANSWER_SOURCE_FIELDS)
    ) == 6


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_valid_answer_source_object_allowed(
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    assert set(
        record["answer_source"]
    ) == set(
        EXPECTED_ANSWER_SOURCE_FIELDS
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 6B. Answer provenance container validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_source",
    [
        True,
        False,
        0,
        1,
        1.5,
        "",
        "textbook_answer",
        [],
        (),
        {},
        ["textbook_answer"],
    ],
)
def test_invalid_answer_source_object_rejected(
    invalid_source,
):

    record = make_reference()

    record["answer_source"] = deepcopy(
        invalid_source
    )

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_pending_nullable_answer_source_allowed(
    language,
):

    record = make_reference(language)

    record["answer_source"] = None

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["answer_verified"] is False

    assert record["review_status"] == "pending"


# ------------------------------------------------------------
# 6C. Required and unexpected provenance fields
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    EXPECTED_ANSWER_SOURCE_FIELDS,
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_missing_answer_source_field_rejected(
    field,
    language,
):

    record = make_reference(language)

    del record["answer_source"][field]

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "unexpected_field",
    [
        "unexpected_field",
        "answer",
        "confidence",
        "verified",
        "review_status",
        "reference_id",
        "page",
        "source_url",
        "",
        1,
        None,
    ],
)
def test_unexpected_answer_source_field_rejected(
    unexpected_field,
):

    record = make_reference()

    record["answer_source"][
        unexpected_field
    ] = "unexpected value"

    assert_answer_source_rejected(record)


# ------------------------------------------------------------
# 6D. Supported answer source categories
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "source_type",
    [
        "textbook_answer",
        "textbook_content",
        "official_answer_key",
        "independently_solved",
        "multiple_sources",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_supported_answer_source_category_allowed(
    source_type,
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    record["answer_source"][
        "source_type"
    ] = source_type

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "invalid_source_type",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        [],
        {},
        "",
        " ",
        "unknown",
        "generated",
        "ai_generated",
        "unverified",
        "internet",
        "Textbook_answer",
        "TEXTBOOK_ANSWER",
        "textbook answer",
        " textbook_answer ",
        "\ud800",
        "\udfff",
    ],
)
def test_invalid_answer_source_category_rejected(
    invalid_source_type,
):

    record = make_reference()

    record["answer_source"][
        "source_type"
    ] = deepcopy(invalid_source_type)

    assert_answer_source_rejected(record)


# ------------------------------------------------------------
# 6E. Nested provenance field type validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "source_filename",
        "source_sha256",
        "locator",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        True,
        False,
        0,
        1,
        1.5,
        [],
        {},
        "",
        " ",
        "\t\n",
        "\ud800",
        "\udfff",
    ],
)
def test_invalid_answer_source_string_rejected(
    field,
    invalid_value,
):

    record = make_reference()

    record["answer_source"][field] = (
        deepcopy(invalid_value)
    )

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "invalid_page",
    [
        True,
        False,
        0,
        -1,
        -100,
        1.0,
        1.5,
        "1",
        "",
        [],
        {},
    ],
)
def test_invalid_answer_source_page_rejected(
    invalid_page,
):

    record = make_reference()

    record["answer_source"][
        "page_number"
    ] = deepcopy(invalid_page)

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "invalid_notes",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        [],
        {},
        "\ud800",
        "\udfff",
    ],
)
def test_invalid_answer_verification_notes_rejected(
    invalid_notes,
):

    record = make_reference()

    record["answer_source"][
        "verification_notes"
    ] = deepcopy(invalid_notes)

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "notes",
    [
        "",
        " ",
        "\t\n",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_pending_empty_answer_verification_notes_allowed(
    notes,
    language,
):

    record = make_reference(language)

    record["answer_source"][
        "verification_notes"
    ] = notes

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["answer_verified"] is False

    assert record["review_status"] == "pending"


# ------------------------------------------------------------
# 6F. Exact provenance text preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "notes",
    [
        "Synthetic textbook answer reference.",
        "Verified against the supporting passage.",
        "પાઠ્યપુસ્તકના જવાબ સાથે સરખામણી.",
        "રાસાયણિક સમીકરણની ચકાસણી.",
        "CH₃CH₂OH → C₂H₄ + H₂O",
        "25 °C; 10⁻³ mol L⁻¹",
        "First line.\nSecond line.",
        "  Original verification spacing.  ",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_answer_verification_notes_preserved(
    notes,
    language,
):

    record = make_reference(language)

    record["answer_source"][
        "verification_notes"
    ] = notes

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert (
        record["answer_source"]["verification_notes"]
        == notes
    )

    assert record["answer_verified"] is False



# ------------------------------------------------------------
# 6G. Answer source document metadata validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_filename",
    [
        ".",
        "..",
        "../answers.pdf",
        "..\\answers.pdf",
        "folder/answers.pdf",
        "folder\\answers.pdf",
        "C:\\answers.pdf",
        "D:/answers.pdf",
        "\\\\server\\answers.pdf",
        "answers?.pdf",
        "answers*.pdf",
        "answers|key.pdf",
        "answers:key.pdf",
        "answers.pdf ",
        "answers.pdf.",
        "answers\x00.pdf",
        "answers\n.pdf",
    ],
)
def test_invalid_answer_source_filename_rejected(
    invalid_filename,
):

    record = make_reference()

    record["answer_source"][
        "source_filename"
    ] = invalid_filename

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "a",
        "a" * 32,
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "F" * 64,
        "g" * 64,
        "a" * 63 + "g",
        "a" * 63 + "A",
        "a" * 64 + " ",
        " " + "a" * 64,
        "a" * 64 + "\n",
        "0x" + "a" * 64,
        "sha256:" + "a" * 64,
        "૦" * 64,
    ],
)
def test_invalid_answer_source_hash_rejected(
    invalid_hash,
):

    record = make_reference()

    record["answer_source"][
        "source_sha256"
    ] = invalid_hash

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "filename",
    [
        "Official Answer Key.pdf",
        "Chemistry Part-2 Answers.pdf",
        "ધોરણ 12 જવાબો.pdf",
        "રસાયણશાસ્ત્ર ઉત્તરવહી.pdf",
        "Answer_Key_2025.PDF",
        "Mathematics Solutions (Part 1).pdf",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_answer_source_filename_preserved(
    filename,
    language,
):

    record = make_reference(language)

    record["answer_source"][
        "source_filename"
    ] = filename

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "source_hash",
    [
        "0" * 64,
        "9" * 64,
        "a" * 64,
        "f" * 64,
        "0123456789abcdef" * 4,
        "abcdef0123456789" * 4,
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_answer_source_hash_preserved(
    source_hash,
    language,
):

    record = make_reference(language)

    record["answer_source"][
        "source_sha256"
    ] = source_hash

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


@pytest.mark.parametrize(
    "page_number",
    [1, 2, 34, 84, 168, 1000],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_answer_source_page_preserved(
    page_number,
    language,
):

    record = make_reference(language)

    record["answer_source"][
        "page_number"
    ] = page_number

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 6H. Document-based answer source requirements
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "source_type",
    [
        "textbook_answer",
        "textbook_content",
        "official_answer_key",
    ],
)
@pytest.mark.parametrize(
    "field",
    [
        "source_filename",
        "source_sha256",
        "page_number",
        "locator",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_document_answer_source_missing_metadata_rejected(
    source_type,
    field,
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    record["answer_source"][
        "source_type"
    ] = source_type

    record["answer_source"][field] = None

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "source_type",
    [
        "textbook_answer",
        "textbook_content",
        "official_answer_key",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_document_answer_source_without_document_rejected(
    source_type,
    language,
):

    record = make_reference(language)

    source = record["answer_source"]

    source["source_type"] = source_type

    source["source_filename"] = None

    source["source_sha256"] = None

    source["page_number"] = None

    source["locator"] = None

    assert_answer_source_rejected(record)


# ------------------------------------------------------------
# 6I. Partial document metadata rejection
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "source_type",
    [
        "textbook_answer",
        "textbook_content",
        "official_answer_key",
        "independently_solved",
        "multiple_sources",
    ],
)
@pytest.mark.parametrize(
    "missing_fields",
    [
        ("source_filename",),
        ("source_sha256",),
        ("page_number",),
        (
            "source_filename",
            "source_sha256",
        ),
        (
            "source_filename",
            "page_number",
        ),
        (
            "source_sha256",
            "page_number",
        ),
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_partial_answer_document_metadata_rejected(
    source_type,
    missing_fields,
    language,
):

    record = make_reference(language)

    source = record["answer_source"]

    source["source_type"] = source_type

    for field in missing_fields:

        source[field] = None

    assert_answer_source_rejected(record)


# ------------------------------------------------------------
# 6J. Non-document answer provenance
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "source_type",
    [
        "independently_solved",
        "multiple_sources",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_non_document_answer_source_allowed(
    source_type,
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    source = record["answer_source"]

    source["source_type"] = source_type

    source["source_filename"] = None

    source["source_sha256"] = None

    source["page_number"] = None

    source["locator"] = None

    source["verification_notes"] = (
        "Synthetic independent verification "
        "for structural validation testing."
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 6K. Independent answer source metadata
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "source_type",
    [
        "textbook_answer",
        "textbook_content",
        "official_answer_key",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_independent_answer_document_allowed(
    source_type,
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    source = record["answer_source"]

    source["source_type"] = source_type

    source["source_filename"] = (
        "synthetic_answer_document.pdf"
    )

    source["source_sha256"] = "c" * 64

    source["page_number"] = 25

    source["locator"] = "Answer 7.1"

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert (
        source["source_filename"]
        != record["source_filename"]
    )

    assert (
        source["source_sha256"]
        != record["source_sha256"]
    )

    assert (
        source["page_number"]
        != record["page_number"]
    )


@pytest.mark.parametrize(
    "locator",
    [
        "Answer 7.1",
        "Solution 10.24",
        "Question 1(a)(ii)",
        "Table 7.2",
        "જવાબ ૭.૧",
        "ઉકેલ ૧૦.૨૪",
        "  Original locator spacing.  ",
        "Section A\nAnswer 12",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_answer_source_locator_preserved(
    locator,
    language,
):

    record = make_reference(language)

    record["answer_source"][
        "locator"
    ] = locator

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original



# ------------------------------------------------------------
# 6L. Verified answer provenance requirements
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_verified_answer_without_provenance_rejected(
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    record["answer_verified"] = True

    record["answer_source"] = None

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "source_type",
    [
        "textbook_answer",
        "textbook_content",
        "official_answer_key",
        "independently_solved",
        "multiple_sources",
    ],
)
@pytest.mark.parametrize(
    "notes",
    [
        "",
        " ",
        "\t\n",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_verified_answer_without_notes_rejected(
    source_type,
    notes,
    language,
):

    record = make_reference(language)

    record["answer_verified"] = True

    record["answer_source"][
        "source_type"
    ] = source_type

    record["answer_source"][
        "verification_notes"
    ] = notes

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "source_type",
    [
        "textbook_answer",
        "textbook_content",
        "official_answer_key",
        "independently_solved",
        "multiple_sources",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_verified_answer_without_content_rejected(
    source_type,
    language,
):

    record = make_reference(language)

    record["answer_verified"] = True

    record["reference_answer"] = None

    record["answer_source"][
        "source_type"
    ] = source_type

    assert_answer_source_rejected(record)


# ------------------------------------------------------------
# 6M. Multiple-source verification notes
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "notes",
    [
        "",
        " ",
        "\t\n",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_multiple_sources_without_notes_rejected(
    notes,
    language,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    record["answer_source"][
        "source_type"
    ] = "multiple_sources"

    record["answer_source"][
        "verification_notes"
    ] = notes

    assert_answer_source_rejected(record)


# ------------------------------------------------------------
# 6N. Independently solved answer safeguards
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "notes",
    [
        "",
        " ",
        "\t\n",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_pending_independently_solved_without_notes_rejected(
    notes,
    language,
):

    record = make_reference(language)

    source = record["answer_source"]

    source["source_type"] = (
        "independently_solved"
    )

    source["source_filename"] = None

    source["source_sha256"] = None

    source["page_number"] = None

    source["locator"] = None

    source["verification_notes"] = notes

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "answer_verified",
    [False, True],
)
def test_independently_solved_with_notes_allowed(
    language,
    answer_verified,
):

    record = make_reference(language)

    record["answer_verified"] = (
        answer_verified
    )

    source = record["answer_source"]

    source["source_type"] = (
        "independently_solved"
    )

    source["source_filename"] = None

    source["source_sha256"] = None

    source["page_number"] = None

    source["locator"] = None

    source["verification_notes"] = (
        "Synthetic independent solution "
        "verification for testing."
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original


# ------------------------------------------------------------
# 6O. Independent answer verification status
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "source_type",
    [
        "textbook_answer",
        "textbook_content",
        "official_answer_key",
        "independently_solved",
        "multiple_sources",
    ],
)
@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_valid_answer_provenance_does_not_auto_verify(
    source_type,
    language,
):

    record = make_reference(language)

    record["answer_source"][
        "source_type"
    ] = source_type

    record["answer_source"][
        "verification_notes"
    ] = (
        "Synthetic verification notes "
        "for validation testing."
    )

    original = deepcopy(record)

    assert record["answer_verified"] is False

    assert validate_reference_record(record) is None

    assert record == original

    assert record["answer_verified"] is False

    assert record["source_verified"] is False

    assert record["review_status"] == "pending"

    assert record["eligibility_status"] == "pending"


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_answer_verified_independently_of_question_source(
    language,
):

    record = make_reference(language)

    record["answer_verified"] = True

    record["source_verified"] = False

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["answer_verified"] is True

    assert record["source_verified"] is False

    assert record["review_status"] == "pending"


# ------------------------------------------------------------
# 6P. Missing answer preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_pending_missing_answer_preserved(
    language,
):

    record = make_reference(language)

    record["reference_answer"] = None

    record["answer_source"] = None

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["reference_answer"] is None

    assert record["answer_source"] is None

    assert record["answer_verified"] is False

    assert record["review_status"] == "pending"


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_validation_does_not_generate_missing_answer(
    language,
):

    record = make_reference(language)

    record["reference_answer"] = None

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["reference_answer"] is None

    assert record["answer_verified"] is False


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_accepted_answer_without_provenance_rejected(
    language,
):

    record = make_reference(
        language,
        accepted=True,
    )

    record["answer_source"] = None

    assert_answer_source_rejected(record)


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_accepted_answer_without_content_rejected(
    language,
):

    record = make_reference(
        language,
        accepted=True,
    )

    record["reference_answer"] = None

    assert_answer_source_rejected(record)



# ------------------------------------------------------------
# 7A. Review status and eligibility compatibility
# ------------------------------------------------------------


VALID_REVIEW_ELIGIBILITY_COMBINATIONS = (
    ("pending", "pending"),
    ("pending", "eligible"),
    ("in_review", "pending"),
    ("in_review", "eligible"),
    ("needs_correction", "pending"),
    ("needs_correction", "eligible"),
    ("accepted", "eligible"),
    ("rejected", "excluded"),
)


INVALID_REVIEW_ELIGIBILITY_COMBINATIONS = (
    ("pending", "excluded", "review_status"),
    ("in_review", "excluded", "review_status"),
    ("needs_correction", "excluded", "review_status"),
    ("accepted", "pending", "eligibility_status"),
    ("accepted", "excluded", "review_status"),
    ("rejected", "pending", "eligibility_status"),
    ("rejected", "eligible", "eligibility_status"),
)


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status,eligibility_status",
    VALID_REVIEW_ELIGIBILITY_COMBINATIONS,
)
def test_valid_review_eligibility_combination(
    language,
    review_status,
    eligibility_status,
):

    record = make_reference(
        language,
        accepted=(review_status == "accepted"),
    )

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    if eligibility_status == "excluded":

        record["exclusion_reason"] = (
            "Synthetic exclusion reason "
            "for validation testing."
        )

    else:

        record["exclusion_reason"] = None

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["review_status"] == review_status

    assert record["eligibility_status"] == (
        eligibility_status
    )


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status,eligibility_status,expected_field",
    INVALID_REVIEW_ELIGIBILITY_COMBINATIONS,
)
def test_invalid_review_eligibility_combination(
    language,
    review_status,
    eligibility_status,
    expected_field,
):

    record = make_reference(
        language,
        accepted=(review_status == "accepted"),
    )

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    if eligibility_status == "excluded":

        record["exclusion_reason"] = (
            "Synthetic exclusion reason "
            "for validation testing."
        )

    else:

        record["exclusion_reason"] = None

    assert_record_rejected(
        record,
        expected_field,
    )


# ------------------------------------------------------------
# 7B. Mandatory exclusion reason requirements
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "invalid_reason",
    [
        None,
        "",
        " ",
        "\t",
        "\n",
        "\r\n",
        " \t\n ",
        "\u00a0",
        "\u2003",
    ],
)
def test_excluded_reference_without_reason_rejected(
    language,
    invalid_reason,
):

    record = make_reference(language)

    record["review_status"] = "rejected"

    record["eligibility_status"] = "excluded"

    record["exclusion_reason"] = invalid_reason

    assert_record_rejected(
        record,
        "exclusion_reason",
    )


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "invalid_reason",
    [
        True,
        False,
        0,
        1,
        -1,
        1.5,
        [],
        ["reason"],
        {},
        {"reason": "excluded"},
        b"reason",
        "\ud800",
    ],
)
def test_invalid_exclusion_reason_type_rejected(
    language,
    invalid_reason,
):

    record = make_reference(language)

    record["review_status"] = "rejected"

    record["eligibility_status"] = "excluded"

    record["exclusion_reason"] = deepcopy(
        invalid_reason
    )

    assert_record_rejected(
        record,
        "exclusion_reason",
    )


# ------------------------------------------------------------
# 7C. Exclusion reason prohibited for active references
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status,eligibility_status",
    [
        ("pending", "pending"),
        ("pending", "eligible"),
        ("in_review", "pending"),
        ("in_review", "eligible"),
        ("needs_correction", "pending"),
        ("needs_correction", "eligible"),
        ("accepted", "eligible"),
    ],
)
@pytest.mark.parametrize(
    "reason",
    [
        "Synthetic exclusion reason.",
        "",
        " ",
        "\t\n",
    ],
)
def test_nonexcluded_reference_with_reason_rejected(
    language,
    review_status,
    eligibility_status,
    reason,
):

    record = make_reference(
        language,
        accepted=(review_status == "accepted"),
    )

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    record["exclusion_reason"] = reason

    assert_record_rejected(
        record,
        "exclusion_reason",
    )


# ------------------------------------------------------------
# 7D. Exact exclusion reason preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "reason",
    [
        "Synthetic exclusion reason.",
        "  Leading and trailing spaces.  ",
        "First line.\nSecond line.",
        "Reason:\tSupporting evidence.",
        "Duplicate reference confirmed.",
        "Outside the approved syllabus.",
        "અભ્યાસક્રમની બહારનો પ્રશ્ન.",
        "સંદર્ભ પ્રશ્નની પુનરાવૃત્તિ.",
        "Scientific context: CH₃CH₂OH.",
        "Equation: E = mc².",
        "Reference: page 12, question 7.4.",
        "Mixed language: પ્રશ્ન — Question.",
    ],
)
def test_valid_exclusion_reason_preserved(
    language,
    reason,
):

    record = make_reference(language)

    record["review_status"] = "rejected"

    record["eligibility_status"] = "excluded"

    record["exclusion_reason"] = reason

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["exclusion_reason"] == reason

    assert record["review_status"] == "rejected"

    assert record["eligibility_status"] == "excluded"

    assert record["source_verified"] is False

    assert record["answer_verified"] is False



# ------------------------------------------------------------
# 7E. Mandatory question source verification evidence
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
        "accepted",
    ],
)
@pytest.mark.parametrize(
    "field",
    [
        "source_excerpt",
        "reference_question",
        "reviewer_notes",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        "",
        " ",
        "\t",
        "\n",
        "\r\n",
        " \t\n ",
        "\u00a0",
        "\u2003",
    ],
)
def test_source_verified_requires_nonblank_evidence(
    language,
    review_status,
    field,
    invalid_value,
):

    record = make_reference(
        language,
        accepted=(review_status == "accepted"),
    )

    record["review_status"] = review_status

    record["source_verified"] = True

    record[field] = invalid_value

    assert_record_rejected(
        record,
        field,
    )


# ------------------------------------------------------------
# 7F. Missing source verification evidence
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "field",
    [
        "source_excerpt",
        "reference_question",
        "reviewer_notes",
    ],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
def test_source_verified_null_evidence_rejected(
    language,
    field,
    accepted,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    record["source_verified"] = True

    record[field] = None

    assert_record_rejected(
        record,
        field,
    )


# ------------------------------------------------------------
# 7G. Exact source verification evidence preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "field",
    [
        "source_excerpt",
        "reference_question",
        "reviewer_notes",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        "Synthetic source evidence.",
        "  Evidence with surrounding spaces.  ",
        "First line.\nSecond line.",
        "Evidence:\tQuestion content.",
        "મૂળ પ્રશ્નની ચકાસણી.",
        "સંદર્ભ માહિતી ઉપલબ્ધ છે.",
        "Chemical formula: CH₃CH₂OH.",
        "Equation: E = mc².",
        "Reaction: A → B.",
        "Scientific notation: 6.022 × 10²³.",
        "Mixed language: પ્રશ્ન — Question.",
        "Reference: page 12, question 7.4.",
    ],
)
def test_source_verified_evidence_preserved(
    language,
    field,
    value,
):

    record = make_reference(language)

    record["source_verified"] = True

    record[field] = value

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record[field] == value

    assert record["source_verified"] is True

    assert record["answer_verified"] is False

    assert record["review_status"] == "pending"


# ------------------------------------------------------------
# 7H. Mandatory verified answer content
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
        "accepted",
    ],
)
@pytest.mark.parametrize(
    "invalid_answer",
    [
        None,
        "",
        " ",
        "\t",
        "\n",
        "\r\n",
        " \t\n ",
        "\u00a0",
        "\u2003",
    ],
)
def test_answer_verified_requires_nonblank_content(
    language,
    review_status,
    invalid_answer,
):

    record = make_reference(
        language,
        accepted=(review_status == "accepted"),
    )

    record["review_status"] = review_status

    record["answer_verified"] = True

    record["reference_answer"] = invalid_answer

    assert_record_rejected(
        record,
        "reference_answer",
    )


# ------------------------------------------------------------
# 7I. Verified answer provenance requirements
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
        "accepted",
    ],
)
def test_answer_verified_requires_provenance_field(
    language,
    review_status,
):

    record = make_reference(
        language,
        accepted=(review_status == "accepted"),
    )

    record["review_status"] = review_status

    record["answer_verified"] = True

    record["answer_source"] = None

    assert_record_rejected(
        record,
        "answer_source",
    )


# ------------------------------------------------------------
# 7J. Independent verification flag combinations
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
    ],
)
@pytest.mark.parametrize(
    "eligibility_status",
    [
        "pending",
        "eligible",
    ],
)
@pytest.mark.parametrize(
    "source_verified,answer_verified",
    [
        (False, False),
        (True, False),
        (False, True),
        (True, True),
    ],
)
def test_independent_verification_flags_preserved(
    language,
    review_status,
    eligibility_status,
    source_verified,
    answer_verified,
):

    record = make_reference(language)

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    record["source_verified"] = source_verified

    record["answer_verified"] = answer_verified

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_verified"] is (
        source_verified
    )

    assert record["answer_verified"] is (
        answer_verified
    )

    assert record["review_status"] == review_status

    assert record["eligibility_status"] == (
        eligibility_status
    )


# ------------------------------------------------------------
# 7K. Source verification without recovered answer
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
    ],
)
@pytest.mark.parametrize(
    "eligibility_status",
    [
        "pending",
        "eligible",
    ],
)
def test_source_verified_without_recovered_answer_allowed(
    language,
    review_status,
    eligibility_status,
):

    record = make_reference(language)

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    record["source_verified"] = True

    record["answer_verified"] = False

    record["reference_answer"] = None

    record["answer_source"] = None

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["reference_answer"] is None

    assert record["answer_source"] is None

    assert record["source_verified"] is True

    assert record["answer_verified"] is False

    assert record["review_status"] == review_status

    assert record["eligibility_status"] == (
        eligibility_status
    )


# ------------------------------------------------------------
# 7L. Answer verification without source verification
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
    ],
)
@pytest.mark.parametrize(
    "eligibility_status",
    [
        "pending",
        "eligible",
    ],
)
def test_verified_answer_without_verified_question_source_allowed(
    language,
    review_status,
    eligibility_status,
):

    record = make_reference(language)

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    record["source_verified"] = False

    record["answer_verified"] = True

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_verified"] is False

    assert record["answer_verified"] is True

    assert record["review_status"] == review_status

    assert record["eligibility_status"] == (
        eligibility_status
    )



# ------------------------------------------------------------
# 7M. Accepted reference verification requirements
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "context_required",
    [False, True],
)
@pytest.mark.parametrize(
    "source_verified,answer_verified,expected_field",
    [
        (False, False, "source_verified"),
        (False, True, "source_verified"),
        (True, False, "answer_verified"),
    ],
)
def test_accepted_reference_missing_verification_rejected(
    language,
    context_required,
    source_verified,
    answer_verified,
    expected_field,
):

    if context_required:

        record = make_reference(
            language,
            accepted=True,
        )

    else:

        record = make_context_free_reference(
            language,
            accepted=True,
        )

    record["source_verified"] = source_verified

    record["answer_verified"] = answer_verified

    assert_record_rejected(
        record,
        expected_field,
    )


# ------------------------------------------------------------
# 7N. Complete accepted reference preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "context_required",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    [
        "development",
        "unseen_test",
    ],
)
@pytest.mark.parametrize(
    "question_origin",
    [
        "explicit",
        "content_derived",
    ],
)
def test_complete_accepted_reference_preserved(
    language,
    context_required,
    dataset_split,
    question_origin,
):

    if context_required:

        record = make_reference(
            language,
            accepted=True,
        )

    else:

        record = make_context_free_reference(
            language,
            accepted=True,
        )

    record["dataset_split"] = dataset_split

    record["question_origin"] = question_origin

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_verified"] is True

    assert record["answer_verified"] is True

    assert record["review_status"] == "accepted"

    assert record["eligibility_status"] == "eligible"

    assert record["exclusion_reason"] is None

    assert record["context_required"] is (
        context_required
    )

    assert record["dataset_split"] == dataset_split

    assert record["question_origin"] == question_origin


# ------------------------------------------------------------
# 7O. Accepted reference missing required context
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "context_type",
    [
        "diagram",
        "table",
        "formula",
        "chemical_structure",
        "chemical_reaction",
        "paragraph",
        "preceding_question",
        "passage",
        "graph",
        "other",
    ],
)
def test_accepted_reference_without_required_context_rejected(
    language,
    context_type,
):

    record = make_reference(
        language,
        accepted=True,
    )

    record["context_required"] = True

    record["context_type"] = [
        context_type,
    ]

    record["context_reference"] = []

    assert_record_rejected(
        record,
        "context_reference",
    )


# ------------------------------------------------------------
# 7P. Incomplete active reference preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
    ],
)
@pytest.mark.parametrize(
    "eligibility_status",
    [
        "pending",
        "eligible",
    ],
)
@pytest.mark.parametrize(
    "field,value",
    [
        ("source_excerpt", ""),
        ("source_excerpt", " \t\n "),
        ("reference_question", ""),
        ("reference_question", " \t\n "),
        ("reviewer_notes", ""),
        ("reviewer_notes", " \t\n "),
        ("reference_answer", None),
        ("answer_source", None),
        ("context_reference", []),
        ("source_question_number", None),
    ],
)
def test_incomplete_active_reference_preserved(
    language,
    review_status,
    eligibility_status,
    field,
    value,
):

    record = make_reference(language)

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    record[field] = deepcopy(value)

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record[field] == value

    assert record["source_verified"] is False

    assert record["answer_verified"] is False

    assert record["review_status"] == review_status

    assert record["eligibility_status"] == (
        eligibility_status
    )

    assert record["exclusion_reason"] is None


# ------------------------------------------------------------
# 7Q. Multiple missing fields in active references
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
    ],
)
@pytest.mark.parametrize(
    "eligibility_status",
    [
        "pending",
        "eligible",
    ],
)
@pytest.mark.parametrize(
    "context_required",
    [False, True],
)
def test_multiple_missing_active_reference_fields_preserved(
    language,
    review_status,
    eligibility_status,
    context_required,
):

    if context_required:

        record = make_reference(language)

    else:

        record = make_context_free_reference(
            language,
        )

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    record["source_excerpt"] = ""

    record["reference_question"] = ""

    record["reference_answer"] = None

    record["answer_source"] = None

    record["reviewer_notes"] = ""

    record["source_question_number"] = None

    record["context_reference"] = []

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_verified"] is False

    assert record["answer_verified"] is False

    assert record["review_status"] == review_status

    assert record["eligibility_status"] == (
        eligibility_status
    )

    assert record["exclusion_reason"] is None


# ------------------------------------------------------------
# 7R. Eligible reference with unrecovered answer
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
    ],
)
@pytest.mark.parametrize(
    "question_origin",
    [
        "explicit",
        "content_derived",
    ],
)
@pytest.mark.parametrize(
    "source_verified",
    [False, True],
)
def test_eligible_reference_with_missing_answer_not_excluded(
    language,
    review_status,
    question_origin,
    source_verified,
):

    record = make_reference(language)

    record["review_status"] = review_status

    record["eligibility_status"] = "eligible"

    record["question_origin"] = question_origin

    record["source_verified"] = source_verified

    record["answer_verified"] = False

    record["reference_answer"] = None

    record["answer_source"] = None

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["eligibility_status"] == "eligible"

    assert record["exclusion_reason"] is None

    assert record["reference_answer"] is None

    assert record["answer_source"] is None

    assert record["answer_verified"] is False

    assert record["source_verified"] is (
        source_verified
    )

    assert record["review_status"] == review_status



# ------------------------------------------------------------
# 7S. Rejected reference verification evidence preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "source_verified,answer_verified",
    [
        (False, False),
        (True, False),
        (False, True),
        (True, True),
    ],
)
@pytest.mark.parametrize(
    "dataset_split",
    [
        "development",
        "unseen_test",
    ],
)
@pytest.mark.parametrize(
    "question_origin",
    [
        "explicit",
        "content_derived",
    ],
)
def test_rejected_reference_verification_evidence_preserved(
    language,
    source_verified,
    answer_verified,
    dataset_split,
    question_origin,
):

    record = make_reference(language)

    record["review_status"] = "rejected"

    record["eligibility_status"] = "excluded"

    record["exclusion_reason"] = (
        "Synthetic confirmed duplicate "
        "for validation testing."
    )

    record["source_verified"] = source_verified

    record["answer_verified"] = answer_verified

    record["dataset_split"] = dataset_split

    record["question_origin"] = question_origin

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["review_status"] == "rejected"

    assert record["eligibility_status"] == "excluded"

    assert record["source_verified"] is (
        source_verified
    )

    assert record["answer_verified"] is (
        answer_verified
    )


# ------------------------------------------------------------
# 7T. Incomplete rejected reference preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "context_required",
    [False, True],
)
@pytest.mark.parametrize(
    "field,value",
    [
        ("source_excerpt", ""),
        ("reference_question", ""),
        ("reference_answer", None),
        ("answer_source", None),
        ("reviewer_notes", ""),
        ("context_reference", []),
        ("source_question_number", None),
    ],
)
def test_incomplete_rejected_reference_preserved(
    language,
    context_required,
    field,
    value,
):

    if context_required:

        record = make_reference(language)

    else:

        record = make_context_free_reference(
            language,
        )

    record["review_status"] = "rejected"

    record["eligibility_status"] = "excluded"

    record["exclusion_reason"] = (
        "Synthetic out-of-syllabus reference."
    )

    record[field] = deepcopy(value)

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["review_status"] == "rejected"

    assert record["eligibility_status"] == "excluded"

    assert record["source_verified"] is False

    assert record["answer_verified"] is False


# ------------------------------------------------------------
# 7U. Rejected references cannot bypass source verification
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "field",
    [
        "source_excerpt",
        "reference_question",
        "reviewer_notes",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        "",
        " ",
        "\t\n",
    ],
)
def test_rejected_source_verified_without_evidence_rejected(
    language,
    field,
    invalid_value,
):

    record = make_reference(language)

    record["review_status"] = "rejected"

    record["eligibility_status"] = "excluded"

    record["exclusion_reason"] = (
        "Synthetic exclusion reason."
    )

    record["source_verified"] = True

    record[field] = invalid_value

    assert_record_rejected(
        record,
        field,
    )


# ------------------------------------------------------------
# 7V. Rejected references cannot bypass answer verification
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "field,value,expected_field",
    [
        (
            "reference_answer",
            None,
            "reference_answer",
        ),
        (
            "reference_answer",
            "",
            "reference_answer",
        ),
        (
            "reference_answer",
            " ",
            "reference_answer",
        ),
        (
            "reference_answer",
            "\t\n",
            "reference_answer",
        ),
        (
            "answer_source",
            None,
            "answer_source",
        ),
    ],
)
def test_rejected_answer_verified_without_evidence_rejected(
    language,
    field,
    value,
    expected_field,
):

    record = make_reference(language)

    record["review_status"] = "rejected"

    record["eligibility_status"] = "excluded"

    record["exclusion_reason"] = (
        "Synthetic exclusion reason."
    )

    record["answer_verified"] = True

    record[field] = value

    assert_record_rejected(
        record,
        expected_field,
    )


# ------------------------------------------------------------
# 7W. Prevention of automatic reference acceptance
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
    ],
)
@pytest.mark.parametrize(
    "eligibility_status",
    [
        "pending",
        "eligible",
    ],
)
@pytest.mark.parametrize(
    "context_required",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    [
        "development",
        "unseen_test",
    ],
)
def test_fully_verified_reference_not_automatically_accepted(
    language,
    review_status,
    eligibility_status,
    context_required,
    dataset_split,
):

    if context_required:

        record = make_reference(
            language,
            accepted=True,
        )

    else:

        record = make_context_free_reference(
            language,
            accepted=True,
        )

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    record["dataset_split"] = dataset_split

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["source_verified"] is True

    assert record["answer_verified"] is True

    assert record["review_status"] == review_status

    assert record["review_status"] != "accepted"

    assert record["eligibility_status"] == (
        eligibility_status
    )

    assert record["exclusion_reason"] is None


# ------------------------------------------------------------
# 7X. Repeated validation must remain read-only
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status,eligibility_status",
    VALID_REVIEW_ELIGIBILITY_COMBINATIONS,
)
@pytest.mark.parametrize(
    "context_required",
    [False, True],
)
def test_repeated_verification_validation_is_read_only(
    language,
    review_status,
    eligibility_status,
    context_required,
):

    if context_required:

        record = make_reference(
            language,
            accepted=(review_status == "accepted"),
        )

    else:

        record = make_context_free_reference(
            language,
            accepted=(review_status == "accepted"),
        )

    record["review_status"] = review_status

    record["eligibility_status"] = (
        eligibility_status
    )

    if eligibility_status == "excluded":

        record["exclusion_reason"] = (
            "Synthetic exclusion reason."
        )

    original = deepcopy(record)

    for _ in range(3):

        assert validate_reference_record(record) is None

        assert record == original


# ------------------------------------------------------------
# 7Y. Verification validation error reporting
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "field,invalid_value",
    [
        ("source_verified", False),
        ("answer_verified", False),
        ("eligibility_status", "pending"),
        ("exclusion_reason", "Unexpected reason."),
        ("source_excerpt", ""),
        ("reference_question", ""),
        ("reference_answer", None),
        ("reviewer_notes", ""),
        ("answer_source", None),
        ("context_reference", []),
    ],
)
def test_verification_error_reports_reference_and_field(
    language,
    field,
    invalid_value,
):

    record = make_reference(
        language,
        accepted=True,
    )

    record[field] = deepcopy(invalid_value)

    original = deepcopy(record)

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        validate_reference_record(record)

    assert error.value.reference_id == (
        record["reference_id"]
    )

    assert error.value.field == field

    assert isinstance(
        error.value.reason,
        str,
    )

    assert error.value.reason.strip()

    assert record["reference_id"] in str(
        error.value
    )

    assert field in str(error.value)

    assert record == original



# ------------------------------------------------------------
# 8A. Valid exact and partial equivalence declarations
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
def test_valid_bilingual_equivalence_record(
    language,
    equivalence_status,
    accepted,
    dataset_split,
):

    record = make_reference(
        language,
        paired=True,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    record["equivalence_status"] = (
        equivalence_status
    )

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["bilingual_pair_id"] is not None

    assert record["equivalence_status"] == (
        equivalence_status
    )


# ------------------------------------------------------------
# 8B. Mandatory bilingual pair identifiers
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
def test_bilingual_equivalence_without_pair_id_rejected(
    language,
    equivalence_status,
    accepted,
    dataset_split,
):

    record = make_reference(
        language,
        paired=True,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    record["equivalence_status"] = (
        equivalence_status
    )

    record["bilingual_pair_id"] = None

    assert_record_rejected(
        record,
        "bilingual_pair_id",
    )


# ------------------------------------------------------------
# 8C. Complete exact and partial bilingual pairs
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "question_origin",
    ["explicit", "content_derived"],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
def test_complete_bilingual_pair_preserved(
    equivalence_status,
    accepted,
    dataset_split,
    question_origin,
    reverse_order,
    require_complete,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in records:

        record["equivalence_status"] = (
            equivalence_status
        )

        record["question_origin"] = (
            question_origin
        )

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == 2

    assert {
        record["language"]
        for record in records
    } == {"eng", "guj"}

    assert len({
        record["reference_id"]
        for record in records
    }) == 2

    assert len({
        record["bilingual_pair_id"]
        for record in records
    }) == 1

    assert len({
        record["concept_id"]
        for record in records
    }) == 1

    assert all(
        record["equivalence_status"]
        == equivalence_status
        for record in records
    )


# ------------------------------------------------------------
# 8D. Partial pairs may contain distinct concepts
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
def test_partial_bilingual_pair_distinct_concepts_allowed(
    accepted,
    dataset_split,
    reverse_order,
    require_complete,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in records:

        record["equivalence_status"] = "partial"

    records[1]["concept_id"] = (
        "CON-STD12-CHEM-U07-000002"
    )

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len({
        record["concept_id"]
        for record in records
    }) == 2

    assert len({
        record["bilingual_pair_id"]
        for record in records
    }) == 1


# ------------------------------------------------------------
# 8E. Partial pairs may contain distinct question origins
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "english_origin,gujarati_origin",
    [
        ("explicit", "content_derived"),
        ("content_derived", "explicit"),
    ],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
def test_partial_bilingual_pair_distinct_origins_allowed(
    accepted,
    dataset_split,
    english_origin,
    gujarati_origin,
    require_complete,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in records:

        record["equivalence_status"] = "partial"

        if record["language"] == "eng":

            record["question_origin"] = (
                english_origin
            )

        else:

            record["question_origin"] = (
                gujarati_origin
            )

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert {
        record["question_origin"]
        for record in records
    } == {"explicit", "content_derived"}


# ------------------------------------------------------------
# 8F. Independent bilingual question and answer content
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_bilingual_pair_language_specific_content_preserved(
    equivalence_status,
    accepted,
    dataset_split,
    reverse_order,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in records:

        record["equivalence_status"] = (
            equivalence_status
        )

        if record["language"] == "eng":

            record["reference_question"] = (
                "Identify the compound CH₃CH₂OH."
            )

            record["reference_answer"] = (
                "Ethanol."
            )

        else:

            record["reference_question"] = (
                "CH₃CH₂OH સંયોજન ઓળખો."
            )

            record["reference_answer"] = (
                "ઇથેનોલ."
            )

        record["source_excerpt"] = (
            record["reference_question"]
        )

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=True,
    ) is None

    assert records == original

    by_language = {
        record["language"]: record
        for record in records
    }

    english = by_language["eng"]

    gujarati = by_language["guj"]

    assert english["reference_question"] == (
        "Identify the compound CH₃CH₂OH."
    )

    assert gujarati["reference_question"] == (
        "CH₃CH₂OH સંયોજન ઓળખો."
    )

    assert english["reference_answer"] == (
        "Ethanol."
    )

    assert gujarati["reference_answer"] == (
        "ઇથેનોલ."
    )

    assert english["reference_id"] != (
        gujarati["reference_id"]
    )

    assert english["source_filename"] != (
        gujarati["source_filename"]
    )

    assert english["source_sha256"] != (
        gujarati["source_sha256"]
    )

    assert english["bilingual_pair_id"] == (
        gujarati["bilingual_pair_id"]
    )

    assert english["concept_id"] == (
        gujarati["concept_id"]
    )



# ------------------------------------------------------------
# 8G. Valid unmatched reference declarations
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "question_origin",
    ["explicit", "content_derived"],
)
def test_unmatched_reference_without_pair_preserved(
    language,
    accepted,
    dataset_split,
    question_origin,
):

    record = make_reference(
        language,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    record["question_origin"] = question_origin

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["equivalence_status"] == (
        "unmatched"
    )

    assert record["bilingual_pair_id"] is None


# ------------------------------------------------------------
# 8H. Unmatched references must not contain pair identifiers
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "pair_id",
    [
        "PAIR-STD12-CHEM-U07-000001",
        "PAIR-STD12-CHEM-U07-000002",
        "PAIR-STD12-CHEM-U07-999999",
    ],
)
def test_unmatched_reference_with_pair_id_rejected(
    language,
    accepted,
    dataset_split,
    pair_id,
):

    record = make_reference(
        language,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    record["bilingual_pair_id"] = pair_id

    assert_record_rejected(
        record,
        "bilingual_pair_id",
    )


# ------------------------------------------------------------
# 8I. Pending equivalence declarations
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "paired",
    [False, True],
)
def test_pending_equivalence_declaration_preserved(
    language,
    accepted,
    dataset_split,
    paired,
):

    record = make_reference(
        language,
        accepted=accepted,
        dataset_split=dataset_split,
        paired=paired,
    )

    record["equivalence_status"] = "pending"

    original = deepcopy(record)

    assert validate_reference_record(record) is None

    assert record == original

    assert record["equivalence_status"] == (
        "pending"
    )

    assert (
        record["bilingual_pair_id"] is not None
    ) is paired


# ------------------------------------------------------------
# 8J. Single unmatched or pending reference datasets
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "equivalence_status,paired",
    [
        ("unmatched", False),
        ("pending", False),
        ("pending", True),
    ],
)
def test_single_unmatched_or_pending_reference_allowed(
    language,
    accepted,
    dataset_split,
    require_complete,
    equivalence_status,
    paired,
):

    record = make_reference(
        language,
        accepted=accepted,
        dataset_split=dataset_split,
        paired=paired,
    )

    record["equivalence_status"] = (
        equivalence_status
    )

    records = [record]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == 1

    assert records[0]["language"] == language

    assert records[0]["equivalence_status"] == (
        equivalence_status
    )


# ------------------------------------------------------------
# 8K. Complete provisional bilingual pairs
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "shared_concept",
    [False, True],
)
@pytest.mark.parametrize(
    "shared_origin",
    [False, True],
)
def test_pending_bilingual_pair_preserved(
    accepted,
    dataset_split,
    require_complete,
    shared_concept,
    shared_origin,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in records:

        record["equivalence_status"] = "pending"

    if not shared_concept:

        records[1]["concept_id"] = (
            "CON-STD12-CHEM-U07-000002"
        )

    if not shared_origin:

        records[1]["question_origin"] = (
            "content_derived"
        )

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert all(
        record["equivalence_status"] == "pending"
        for record in records
    )

    assert len({
        record["bilingual_pair_id"]
        for record in records
    }) == 1

    assert len({
        record["concept_id"]
        for record in records
    }) == (1 if shared_concept else 2)

    assert len({
        record["question_origin"]
        for record in records
    }) == (1 if shared_origin else 2)


# ------------------------------------------------------------
# 8L. Shared concepts do not automatically create pairs
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "equivalence_status",
    ["unmatched", "pending"],
)
def test_shared_concept_without_pair_not_automatically_paired(
    accepted,
    dataset_split,
    require_complete,
    equivalence_status,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in records:

        record["bilingual_pair_id"] = None

        record["equivalence_status"] = (
            equivalence_status
        )

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len({
        record["concept_id"]
        for record in records
    }) == 1

    assert all(
        record["bilingual_pair_id"] is None
        for record in records
    )

    assert all(
        record["equivalence_status"]
        == equivalence_status
        for record in records
    )


# ------------------------------------------------------------
# 8M. Unequal bilingual quantities must be preserved
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "english_count,gujarati_count",
    [
        (0, 1),
        (1, 0),
        (1, 2),
        (2, 1),
        (1, 5),
        (5, 1),
        (2, 10),
        (10, 2),
    ],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
def test_unequal_unmatched_bilingual_quantities_preserved(
    english_count,
    gujarati_count,
    accepted,
    dataset_split,
    require_complete,
):

    records = []

    for language, count in (
        ("eng", english_count),
        ("guj", gujarati_count),
    ):

        for sequence in range(1, count + 1):

            record = make_reference(
                language,
                sequence=sequence,
                accepted=accepted,
                dataset_split=dataset_split,
            )

            records.append(record)

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == (
        english_count + gujarati_count
    )

    assert sum(
        record["language"] == "eng"
        for record in records
    ) == english_count

    assert sum(
        record["language"] == "guj"
        for record in records
    ) == gujarati_count

    assert all(
        record["bilingual_pair_id"] is None
        for record in records
    )

    assert all(
        record["equivalence_status"] == "unmatched"
        for record in records
    )

    assert all(
        record["eligibility_status"] != "excluded"
        for record in records
    )


# ------------------------------------------------------------
# 8N. Mixed exact, partial, unmatched and pending records
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_mixed_bilingual_equivalence_dataset_preserved(
    accepted,
    dataset_split,
    require_complete,
    reverse_order,
):

    records = make_bilingual_pair(
        sequence=1,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    partial_pair = make_bilingual_pair(
        sequence=2,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in partial_pair:

        record["equivalence_status"] = "partial"

    records.extend(partial_pair)

    records.append(
        make_reference(
            "eng",
            sequence=3,
            accepted=accepted,
            dataset_split=dataset_split,
        )
    )

    records.append(
        make_reference(
            "guj",
            sequence=4,
            accepted=accepted,
            dataset_split=dataset_split,
        )
    )

    pending_record = make_reference(
        "guj",
        sequence=5,
        paired=True,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    pending_record["equivalence_status"] = (
        "pending"
    )

    records.append(pending_record)

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == 7

    expected_counts = {
        "exact": 2,
        "partial": 2,
        "unmatched": 2,
        "pending": 1,
    }

    actual_counts = {
        status: sum(
            record["equivalence_status"] == status
            for record in records
        )
        for status in expected_counts
    }

    assert actual_counts == expected_counts

    assert sum(
        record["language"] == "eng"
        for record in records
    ) == 3

    assert sum(
        record["language"] == "guj"
        for record in records
    ) == 4



# ------------------------------------------------------------
# 8O. Bilingual relationship rejection helper
# ------------------------------------------------------------


def assert_bilingual_relationship_rejected(
    records,
    expected_field,
    *,
    require_complete=True,
):

    original = deepcopy(records)

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        validate_reference_dataset(
            records,
            require_complete=require_complete,
        )

    assert error.value.field == expected_field

    assert error.value.reference_id in {
        record["reference_id"]
        for record in records
    }

    assert error.value.reason.strip()

    assert records == original


# ------------------------------------------------------------
# 8P. Duplicate languages within bilingual pairs
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial", "pending"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_duplicate_language_within_bilingual_pair_rejected(
    language,
    equivalence_status,
    accepted,
    require_complete,
    reverse_order,
):

    first = make_reference(
        language,
        sequence=1,
        paired=True,
        accepted=accepted,
    )

    second = make_reference(
        language,
        sequence=2,
        paired=True,
        accepted=accepted,
    )

    second["bilingual_pair_id"] = (
        first["bilingual_pair_id"]
    )

    second["concept_id"] = (
        first["concept_id"]
    )

    records = [first, second]

    for record in records:

        record["equivalence_status"] = (
            equivalence_status
        )

        assert validate_reference_record(
            record
        ) is None

    if reverse_order:

        records.reverse()

    assert first["reference_id"] != (
        second["reference_id"]
    )

    assert_bilingual_relationship_rejected(
        records,
        "bilingual_pair_id",
        require_complete=require_complete,
    )


# ------------------------------------------------------------
# 8Q. Excess bilingual pair membership
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "extra_language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial", "pending"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "insertion_position",
    [0, 1, 2],
)
def test_three_members_in_bilingual_pair_rejected(
    extra_language,
    equivalence_status,
    accepted,
    require_complete,
    insertion_position,
):

    records = make_bilingual_pair(
        sequence=1,
        accepted=accepted,
    )

    extra = make_reference(
        extra_language,
        sequence=2,
        paired=True,
        accepted=accepted,
    )

    extra["bilingual_pair_id"] = (
        records[0]["bilingual_pair_id"]
    )

    extra["concept_id"] = (
        records[0]["concept_id"]
    )

    records.insert(
        insertion_position,
        extra,
    )

    for record in records:

        record["equivalence_status"] = (
            equivalence_status
        )

        assert validate_reference_record(
            record
        ) is None

    assert len({
        record["reference_id"]
        for record in records
    }) == 3

    assert_bilingual_relationship_rejected(
        records,
        "bilingual_pair_id",
        require_complete=require_complete,
    )


# ------------------------------------------------------------
# 8R. Exact bilingual concept consistency
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "changed_language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_exact_bilingual_pair_distinct_concepts_rejected(
    accepted,
    dataset_split,
    require_complete,
    changed_language,
    reverse_order,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in records:

        if record["language"] == changed_language:

            record["concept_id"] = (
                "CON-STD12-CHEM-U07-000002"
            )

        assert validate_reference_record(
            record
        ) is None

    if reverse_order:

        records.reverse()

    assert_bilingual_relationship_rejected(
        records,
        "concept_id",
        require_complete=require_complete,
    )


# ------------------------------------------------------------
# 8S. Exact bilingual question origin consistency
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "changed_language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_exact_bilingual_pair_distinct_origins_rejected(
    accepted,
    dataset_split,
    require_complete,
    changed_language,
    reverse_order,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in records:

        if record["language"] == changed_language:

            record["question_origin"] = (
                "content_derived"
            )

        assert validate_reference_record(
            record
        ) is None

    if reverse_order:

        records.reverse()

    assert_bilingual_relationship_rejected(
        records,
        "question_origin",
        require_complete=require_complete,
    )


# ------------------------------------------------------------
# 8T. Inconsistent bilingual equivalence statuses
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "english_status,gujarati_status",
    [
        ("exact", "partial"),
        ("partial", "exact"),
        ("exact", "pending"),
        ("pending", "exact"),
        ("partial", "pending"),
        ("pending", "partial"),
    ],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_inconsistent_bilingual_equivalence_statuses_rejected(
    english_status,
    gujarati_status,
    accepted,
    dataset_split,
    require_complete,
    reverse_order,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in records:

        if record["language"] == "eng":

            record["equivalence_status"] = (
                english_status
            )

        else:

            record["equivalence_status"] = (
                gujarati_status
            )

        assert validate_reference_record(
            record
        ) is None

    if reverse_order:

        records.reverse()

    assert_bilingual_relationship_rejected(
        records,
        "equivalence_status",
        require_complete=require_complete,
    )


# ------------------------------------------------------------
# 8U. Independent pairs may share a concept
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial", "pending"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "interleaved",
    [False, True],
)
def test_independent_bilingual_pairs_sharing_concept_allowed(
    equivalence_status,
    accepted,
    dataset_split,
    require_complete,
    interleaved,
):

    first_pair = make_bilingual_pair(
        sequence=1,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    second_pair = make_bilingual_pair(
        sequence=2,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    if interleaved:

        records = [
            first_pair[0],
            second_pair[0],
            first_pair[1],
            second_pair[1],
        ]

    else:

        records = first_pair + second_pair

    for record in records:

        record["equivalence_status"] = (
            equivalence_status
        )

        record["concept_id"] = (
            first_pair[0]["concept_id"]
        )

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == 4

    assert len({
        record["reference_id"]
        for record in records
    }) == 4

    assert len({
        record["bilingual_pair_id"]
        for record in records
    }) == 2

    assert len({
        record["concept_id"]
        for record in records
    }) == 1

    assert sum(
        record["language"] == "eng"
        for record in records
    ) == 2

    assert sum(
        record["language"] == "guj"
        for record in records
    ) == 2

    for pair_id in {
        record["bilingual_pair_id"]
        for record in records
    }:

        members = [
            record
            for record in records
            if record["bilingual_pair_id"] == pair_id
        ]

        assert len(members) == 2

        assert {
            member["language"]
            for member in members
        } == {"eng", "guj"}



# ------------------------------------------------------------
# 8V. Bilingual pair dataset split consistency
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial", "pending"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "english_split,gujarati_split",
    [
        ("development", "unseen_test"),
        ("unseen_test", "development"),
    ],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_bilingual_pair_crossing_dataset_splits_rejected(
    equivalence_status,
    accepted,
    english_split,
    gujarati_split,
    require_complete,
    reverse_order,
):

    records = make_bilingual_pair(
        accepted=accepted,
    )

    for record in records:

        record["equivalence_status"] = (
            equivalence_status
        )

        if record["language"] == "eng":

            record["dataset_split"] = (
                english_split
            )

        else:

            record["dataset_split"] = (
                gujarati_split
            )

        assert validate_reference_record(
            record
        ) is None

    if reverse_order:

        records.reverse()

    assert_bilingual_relationship_rejected(
        records,
        "dataset_split",
        require_complete=require_complete,
    )


# ------------------------------------------------------------
# 8W. Missing mandatory bilingual counterparts
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "question_origin",
    ["explicit", "content_derived"],
)
def test_complete_dataset_missing_bilingual_counterpart_rejected(
    language,
    equivalence_status,
    accepted,
    dataset_split,
    question_origin,
):

    record = make_reference(
        language,
        paired=True,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    record["equivalence_status"] = (
        equivalence_status
    )

    record["question_origin"] = question_origin

    assert validate_reference_record(
        record
    ) is None

    assert_bilingual_relationship_rejected(
        [record],
        "bilingual_pair_id",
        require_complete=True,
    )


# ------------------------------------------------------------
# 8X. Incomplete bilingual pair construction
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial", "pending"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "question_origin",
    ["explicit", "content_derived"],
)
def test_incomplete_bilingual_pair_construction_preserved(
    language,
    equivalence_status,
    accepted,
    dataset_split,
    question_origin,
):

    record = make_reference(
        language,
        paired=True,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    record["equivalence_status"] = (
        equivalence_status
    )

    record["question_origin"] = question_origin

    records = [record]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=False,
    ) is None

    assert records == original

    assert len(records) == 1

    assert records[0]["language"] == language

    assert records[0]["equivalence_status"] == (
        equivalence_status
    )

    assert records[0]["bilingual_pair_id"] is not None


# ------------------------------------------------------------
# 8Y. Completing a previously incomplete bilingual pair
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "first_language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial", "pending"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
def test_bilingual_pair_completion_preserves_existing_reference(
    first_language,
    equivalence_status,
    accepted,
    dataset_split,
):

    pair = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    for record in pair:

        record["equivalence_status"] = (
            equivalence_status
        )

    first = next(
        record
        for record in pair
        if record["language"] == first_language
    )

    second = next(
        record
        for record in pair
        if record["language"] != first_language
    )

    records = [first]

    original_first = deepcopy(first)

    assert validate_reference_dataset(
        records,
        require_complete=False,
    ) is None

    assert first == original_first

    if equivalence_status in {"exact", "partial"}:

        assert_bilingual_relationship_rejected(
            records,
            "bilingual_pair_id",
            require_complete=True,
        )

    else:

        assert validate_reference_dataset(
            records,
            require_complete=True,
        ) is None

    records.append(second)

    original_pair = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=True,
    ) is None

    assert records == original_pair

    assert first == original_first

    assert len(records) == 2

    assert {
        record["language"]
        for record in records
    } == {"eng", "guj"}


# ------------------------------------------------------------
# 8Z. Unrelated references cannot satisfy missing counterparts
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "equivalence_status",
    ["exact", "partial"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_unrelated_reference_not_used_as_bilingual_counterpart(
    language,
    equivalence_status,
    accepted,
    dataset_split,
    reverse_order,
):

    opposite_language = (
        "guj" if language == "eng" else "eng"
    )

    first = make_reference(
        language,
        sequence=1,
        paired=True,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    first["equivalence_status"] = (
        equivalence_status
    )

    unrelated = make_reference(
        opposite_language,
        sequence=2,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    records = [first, unrelated]

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=False,
    ) is None

    assert records == original

    assert_bilingual_relationship_rejected(
        records,
        "bilingual_pair_id",
        require_complete=True,
    )


# ------------------------------------------------------------
# 8AA. Independent pairs in separate dataset splits
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "development_status",
    ["exact", "partial", "pending"],
)
@pytest.mark.parametrize(
    "unseen_status",
    ["exact", "partial", "pending"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "interleaved",
    [False, True],
)
def test_independent_bilingual_pairs_in_separate_splits_allowed(
    development_status,
    unseen_status,
    accepted,
    require_complete,
    interleaved,
):

    development = make_bilingual_pair(
        sequence=1,
        accepted=accepted,
        dataset_split="development",
    )

    unseen = make_bilingual_pair(
        sequence=2,
        accepted=accepted,
        dataset_split="unseen_test",
    )

    for record in development:

        record["equivalence_status"] = (
            development_status
        )

    for record in unseen:

        record["equivalence_status"] = (
            unseen_status
        )

        if record["language"] == "eng":

            record["reference_question"] = (
                "Identify the compound CH3OH."
            )

            record["reference_answer"] = (
                "Methanol."
            )

        else:

            record["reference_question"] = (
                "CH3OH સંયોજન ઓળખો."
            )

            record["reference_answer"] = (
                "મિથેનોલ."
            )

        record["source_excerpt"] = (
            record["reference_question"]
        )

        record["context_reference"][0]["content"] = (
            "CH3OH"
        )

        record["source_question_number"] = "7.2"

    if interleaved:

        records = [
            development[0],
            unseen[0],
            development[1],
            unseen[1],
        ]

    else:

        records = development + unseen

    original = deepcopy(records)

    for _ in range(3):

        assert validate_reference_dataset(
            records,
            require_complete=require_complete,
        ) is None

        assert records == original

    assert len(records) == 4

    assert len({
        record["bilingual_pair_id"]
        for record in records
    }) == 2

    assert len({
        record["concept_id"]
        for record in records
    }) == 2

    for pair_id in {
        record["bilingual_pair_id"]
        for record in records
    }:

        members = [
            record
            for record in records
            if record["bilingual_pair_id"] == pair_id
        ]

        assert len(members) == 2

        assert len({
            member["dataset_split"]
            for member in members
        }) == 1

        assert {
            member["language"]
            for member in members
        } == {"eng", "guj"}


# ------------------------------------------------------------
# 8AB. Invalid relationship among multiple valid pairs
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_relationship,expected_field",
    [
        ("duplicate_language", "bilingual_pair_id"),
        ("different_concept", "concept_id"),
        ("different_origin", "question_origin"),
        ("different_status", "equivalence_status"),
        ("different_split", "dataset_split"),
    ],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_invalid_relationship_among_valid_pairs_rejected(
    invalid_relationship,
    expected_field,
    accepted,
    require_complete,
    reverse_order,
):

    first_pair = make_bilingual_pair(
        sequence=1,
        accepted=accepted,
    )

    middle_pair = make_bilingual_pair(
        sequence=2,
        accepted=accepted,
    )

    last_pair = make_bilingual_pair(
        sequence=3,
        accepted=accepted,
    )

    if invalid_relationship == "duplicate_language":

        extra = make_reference(
            "eng",
            sequence=4,
            paired=True,
            accepted=accepted,
        )

        extra["bilingual_pair_id"] = (
            middle_pair[0]["bilingual_pair_id"]
        )

        extra["concept_id"] = (
            middle_pair[0]["concept_id"]
        )

        middle_pair.append(extra)

    elif invalid_relationship == "different_concept":

        middle_pair[1]["concept_id"] = (
            "CON-STD12-CHEM-U07-000004"
        )

    elif invalid_relationship == "different_origin":

        middle_pair[1]["question_origin"] = (
            "content_derived"
        )

    elif invalid_relationship == "different_status":

        middle_pair[1]["equivalence_status"] = (
            "partial"
        )

    elif invalid_relationship == "different_split":

        middle_pair[1]["dataset_split"] = (
            "unseen_test"
        )

    records = (
        first_pair
        + middle_pair
        + last_pair
    )

    if reverse_order:

        records.reverse()

    for record in records:

        assert validate_reference_record(
            record
        ) is None

    assert_bilingual_relationship_rejected(
        records,
        expected_field,
        require_complete=require_complete,
    )



# ------------------------------------------------------------
# 9A. Reusable synthetic parent-child hierarchy
# ------------------------------------------------------------


def make_reference_hierarchy(
    language="eng",
    *,
    parent_indices,
    accepted=False,
    dataset_split="development",
    question_origin="explicit",
):

    records = [
        make_reference(
            language,
            sequence=index + 1,
            accepted=accepted,
            dataset_split=dataset_split,
        )
        for index in range(len(parent_indices))
    ]

    for index, parent_index in enumerate(
        parent_indices
    ):

        records[index]["question_origin"] = (
            question_origin
        )

        if parent_index is not None:

            records[index]["parent_question_id"] = (
                records[parent_index]["reference_id"]
            )

    return records


# ------------------------------------------------------------
# 9B. Independent root references
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "root_count",
    [1, 3, 10],
)
def test_independent_root_references_preserved(
    language,
    accepted,
    dataset_split,
    require_complete,
    root_count,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None] * root_count,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == root_count

    assert len({
        record["reference_id"]
        for record in records
    }) == root_count

    assert all(
        record["parent_question_id"] is None
        for record in records
    )


# ------------------------------------------------------------
# 9C. Direct parent-child relationships
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "question_origin",
    ["explicit", "content_derived"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_direct_parent_child_relationship_preserved(
    language,
    accepted,
    dataset_split,
    question_origin,
    require_complete,
    reverse_order,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, 0],
        accepted=accepted,
        dataset_split=dataset_split,
        question_origin=question_origin,
    )

    parent, child = records

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert parent["parent_question_id"] is None

    assert child["parent_question_id"] == (
        parent["reference_id"]
    )

    assert parent["reference_id"] != (
        child["reference_id"]
    )

    assert parent["language"] == child["language"]

    assert parent["source_sha256"] == (
        child["source_sha256"]
    )


# ------------------------------------------------------------
# 9D. Multiple children sharing one parent
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "child_count",
    [2, 5, 10],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_multiple_children_sharing_parent_preserved(
    language,
    accepted,
    require_complete,
    child_count,
    reverse_order,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=(
            [None] + [0] * child_count
        ),
        accepted=accepted,
    )

    parent = records[0]

    children = records[1:]

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == child_count + 1

    assert parent["parent_question_id"] is None

    assert len(children) == child_count

    assert all(
        child["parent_question_id"]
        == parent["reference_id"]
        for child in children
    )

    assert len({
        child["reference_id"]
        for child in children
    }) == child_count


# ------------------------------------------------------------
# 9E. Multiple independent question hierarchies
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "interleaved",
    [False, True],
)
def test_multiple_independent_question_hierarchies_preserved(
    language,
    accepted,
    dataset_split,
    require_complete,
    interleaved,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[
            None,
            0,
            0,
            None,
            3,
            3,
            None,
        ],
        accepted=accepted,
        dataset_split=dataset_split,
    )

    first_parent_id = records[0]["reference_id"]

    second_parent_id = records[3]["reference_id"]

    if interleaved:

        records = [
            records[index]
            for index in [1, 4, 6, 2, 5, 0, 3]
        ]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == 7

    roots = [
        record
        for record in records
        if record["parent_question_id"] is None
    ]

    assert len(roots) == 3

    for parent_id in (
        first_parent_id,
        second_parent_id,
    ):

        children = [
            record
            for record in records
            if record["parent_question_id"]
            == parent_id
        ]

        assert len(children) == 2


# ------------------------------------------------------------
# 9F. Multilevel question hierarchies
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "parent_indices",
    [
        [None, 0, 1],
        [None, 0, 1, 2, 3],
        [None, 0, 0, 1, 1, 2, 2],
        [None, 0, 1, 1, 3, 3, 5],
    ],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_multilevel_question_hierarchy_preserved(
    language,
    accepted,
    require_complete,
    parent_indices,
    reverse_order,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=parent_indices,
        accepted=accepted,
    )

    expected_relationships = {
        record["reference_id"]:
        record["parent_question_id"]
        for record in records
    }

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    for _ in range(3):

        assert validate_reference_dataset(
            records,
            require_complete=require_complete,
        ) is None

        assert records == original

    actual_relationships = {
        record["reference_id"]:
        record["parent_question_id"]
        for record in records
    }

    assert actual_relationships == (
        expected_relationships
    )

    assert len(records) == len(parent_indices)

    assert sum(
        record["parent_question_id"] is None
        for record in records
    ) == 1


# ------------------------------------------------------------
# 9G. Independent English and Gujarati hierarchies
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "paired",
    [False, True],
)
def test_independent_bilingual_question_hierarchies_preserved(
    accepted,
    dataset_split,
    require_complete,
    paired,
):

    english = make_reference_hierarchy(
        "eng",
        parent_indices=[None, 0, 0, 1],
        accepted=accepted,
        dataset_split=dataset_split,
    )

    gujarati = make_reference_hierarchy(
        "guj",
        parent_indices=[None, 0, 0, 1],
        accepted=accepted,
        dataset_split=dataset_split,
    )

    if paired:

        for index, pair in enumerate(
            zip(english, gujarati),
            start=1,
        ):

            for record in pair:

                record["bilingual_pair_id"] = (
                    f"PAIR-STD12-CHEM-U07-{index:06d}"
                )

                record["equivalence_status"] = (
                    "exact"
                )

    records = [
        record
        for pair in zip(english, gujarati)
        for record in pair
    ]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == 8

    index = {
        record["reference_id"]: record
        for record in records
    }

    for language in ["eng", "guj"]:

        members = [
            record
            for record in records
            if record["language"] == language
        ]

        assert len(members) == 4

        assert sum(
            record["parent_question_id"] is None
            for record in members
        ) == 1

        for record in members:

            parent_id = record["parent_question_id"]

            if parent_id is not None:

                assert index[parent_id]["language"] == (
                    language
                )

    assert len({
        record["bilingual_pair_id"]
        for record in records
        if record["bilingual_pair_id"] is not None
    }) == (4 if paired else 0)


# ------------------------------------------------------------
# 9H. Parent and child may occupy different source pages
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "parent_page,child_page",
    [
        (1, 2),
        (10, 11),
        (30, 32),
    ],
)
def test_parent_child_different_source_pages_allowed(
    language,
    accepted,
    require_complete,
    parent_page,
    child_page,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, 0],
        accepted=accepted,
    )

    parent, child = records

    parent["page_number"] = parent_page

    child["page_number"] = child_page

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert parent["page_number"] != (
        child["page_number"]
    )

    assert parent["source_sha256"] == (
        child["source_sha256"]
    )

    assert child["parent_question_id"] == (
        parent["reference_id"]
    )



# ------------------------------------------------------------
# 9I. Parent relationship rejection helper
# ------------------------------------------------------------


def assert_parent_relationship_rejected(
    records,
    *,
    require_complete=True,
    expected_field="parent_question_id",
    expected_reason=None,
):

    original = deepcopy(records)

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        validate_reference_dataset(
            records,
            require_complete=require_complete,
        )

    assert error.value.field == expected_field

    assert error.value.reference_id in {
        record["reference_id"]
        for record in records
    }

    assert error.value.reason.strip()

    if expected_reason is not None:

        assert expected_reason in (
            error.value.reason
        )

    assert records == original


# ------------------------------------------------------------
# 9J. Missing parents in complete datasets
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "child_count",
    [1, 3, 5],
)
def test_missing_parent_in_complete_dataset_rejected(
    language,
    accepted,
    dataset_split,
    child_count,
):

    hierarchy = make_reference_hierarchy(
        language,
        parent_indices=[None] + [0] * child_count,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    records = hierarchy[1:]

    for record in records:

        assert validate_reference_record(
            record
        ) is None

    assert_parent_relationship_rejected(
        records,
        require_complete=True,
        expected_reason="does not exist",
    )


# ------------------------------------------------------------
# 9K. Incomplete parent-child construction
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "child_count",
    [1, 3, 5],
)
def test_missing_parent_during_construction_preserved(
    language,
    accepted,
    dataset_split,
    child_count,
):

    hierarchy = make_reference_hierarchy(
        language,
        parent_indices=[None] + [0] * child_count,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    parent = hierarchy[0]

    records = hierarchy[1:]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=False,
    ) is None

    assert records == original

    assert len(records) == child_count

    assert all(
        record["parent_question_id"]
        == parent["reference_id"]
        for record in records
    )


# ------------------------------------------------------------
# 9L. Completing previously incomplete hierarchies
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "parent_first",
    [False, True],
)
def test_missing_parent_completion_preserves_children(
    language,
    accepted,
    dataset_split,
    parent_first,
):

    hierarchy = make_reference_hierarchy(
        language,
        parent_indices=[None, 0, 0, 1],
        accepted=accepted,
        dataset_split=dataset_split,
    )

    parent = hierarchy[0]

    children = hierarchy[1:]

    original_children = deepcopy(children)

    assert validate_reference_dataset(
        children,
        require_complete=False,
    ) is None

    assert children == original_children

    assert_parent_relationship_rejected(
        children,
        require_complete=True,
        expected_reason="does not exist",
    )

    if parent_first:

        records = [parent] + children

    else:

        records = children + [parent]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=True,
    ) is None

    assert records == original

    assert children == original_children

    assert len(records) == 4


# ------------------------------------------------------------
# 9M. Self-parent relationships
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
def test_self_parent_relationship_rejected(
    language,
    accepted,
    require_complete,
    dataset_split,
):

    record = make_reference(
        language,
        accepted=accepted,
        dataset_split=dataset_split,
    )

    record["parent_question_id"] = (
        record["reference_id"]
    )

    assert_record_rejected(
        record,
        "parent_question_id",
    )

    assert_parent_relationship_rejected(
        [record],
        require_complete=require_complete,
        expected_reason="own parent",
    )


# ------------------------------------------------------------
# 9N. Duplicate reference identifiers in hierarchies
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "duplicate_index",
    [0, 1, 2],
)
def test_duplicate_reference_identifier_in_hierarchy_rejected(
    language,
    accepted,
    require_complete,
    duplicate_index,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, 0, 0],
        accepted=accepted,
    )

    duplicate = deepcopy(
        records[duplicate_index]
    )

    records.append(duplicate)

    for record in records:

        assert validate_reference_record(
            record
        ) is None

    assert_parent_relationship_rejected(
        records,
        require_complete=require_complete,
        expected_field="reference_id",
        expected_reason="Duplicate reference identifier",
    )


# ------------------------------------------------------------
# 9O. Parent identifier namespace consistency
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "mismatch",
    [
        "language",
        "standard",
        "subject",
        "chapter",
    ],
)
def test_parent_identifier_namespace_mismatch_rejected(
    language,
    accepted,
    require_complete,
    mismatch,
):

    record = make_reference(
        language,
        accepted=accepted,
    )

    parent_language = language.upper()

    standard = "12"

    subject = "CHEM"

    chapter = "07"

    if mismatch == "language":

        parent_language = (
            "GUJ" if language == "eng" else "ENG"
        )

    elif mismatch == "standard":

        standard = "11"

    elif mismatch == "subject":

        subject = "PHY"

    elif mismatch == "chapter":

        chapter = "08"

    record["parent_question_id"] = (
        f"REF-STD{standard}-{subject}"
        f"-U{chapter}-{parent_language}-000002"
    )

    assert_record_rejected(
        record,
        "parent_question_id",
    )

    assert_parent_relationship_rejected(
        [record],
        require_complete=require_complete,
    )


# ------------------------------------------------------------
# 9P. Parent-child metadata inconsistency
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
@pytest.mark.parametrize(
    "field,value,expected_reason",
    [
        (
            "dataset_split",
            "unseen_test",
            "dataset_split",
        ),
        (
            "question_origin",
            "content_derived",
            "question_origin",
        ),
        (
            "source_sha256",
            "c" * 64,
            "same source document",
        ),
    ],
)
def test_parent_child_metadata_inconsistency_rejected(
    language,
    accepted,
    require_complete,
    reverse_order,
    field,
    value,
    expected_reason,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, 0],
        accepted=accepted,
    )

    records[1][field] = value

    for record in records:

        assert validate_reference_record(
            record
        ) is None

    if reverse_order:

        records.reverse()

    assert_parent_relationship_rejected(
        records,
        require_complete=require_complete,
        expected_reason=expected_reason,
    )


# ------------------------------------------------------------
# 9Q. Normalized subject consistency
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "parent_subject,child_subject",
    [
        ("Chemistry", "chemistry"),
        ("CHEMISTRY", "Chemistry"),
        (" chemistry ", "CHEMISTRY"),
        ("Chemistry", " chemistry "),
    ],
)
def test_parent_child_normalized_subject_allowed(
    language,
    accepted,
    require_complete,
    parent_subject,
    child_subject,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, 0],
        accepted=accepted,
    )

    records[0]["subject"] = parent_subject

    records[1]["subject"] = child_subject

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert records[0]["subject"] == parent_subject

    assert records[1]["subject"] == child_subject


# ------------------------------------------------------------
# 9R. Identical source hash with different filenames
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_parent_child_same_hash_different_filename_allowed(
    language,
    accepted,
    require_complete,
    reverse_order,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, 0],
        accepted=accepted,
    )

    parent, child = records

    child["source_filename"] = (
        "renamed_source_copy.pdf"
    )

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert parent["source_filename"] != (
        child["source_filename"]
    )

    assert parent["source_sha256"] == (
        child["source_sha256"]
    )

    assert child["parent_question_id"] == (
        parent["reference_id"]
    )



# ------------------------------------------------------------
# 9S. Direct and indirect circular parent relationships
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
@pytest.mark.parametrize(
    "cycle_size",
    [2, 3, 5, 10],
)
def test_circular_parent_relationship_rejected(
    language,
    accepted,
    require_complete,
    reverse_order,
    cycle_size,
):

    parent_indices = (
        [cycle_size - 1]
        + list(range(cycle_size - 1))
    )

    records = make_reference_hierarchy(
        language,
        parent_indices=parent_indices,
        accepted=accepted,
    )

    for record in records:

        assert validate_reference_record(
            record
        ) is None

        assert record["parent_question_id"] != (
            record["reference_id"]
        )

    if reverse_order:

        records.reverse()

    assert_parent_relationship_rejected(
        records,
        require_complete=require_complete,
        expected_reason="Circular parent relationship",
    )


# ------------------------------------------------------------
# 9T. Circular ancestry reached through another child
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_child_leading_into_circular_ancestry_rejected(
    language,
    accepted,
    require_complete,
    reverse_order,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[
            1,
            2,
            3,
            1,
        ],
        accepted=accepted,
    )

    for record in records:

        assert validate_reference_record(
            record
        ) is None

    if reverse_order:

        records.reverse()

    assert_parent_relationship_rejected(
        records,
        require_complete=require_complete,
        expected_reason="Circular parent relationship",
    )


# ------------------------------------------------------------
# 9U. Circular ancestry among valid hierarchies
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_cycle_among_valid_hierarchies_rejected(
    language,
    accepted,
    require_complete,
    reverse_order,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[
            None,
            0,
            0,
            4,
            5,
            3,
            None,
            6,
        ],
        accepted=accepted,
    )

    valid_records = (
        records[:3] + records[6:]
    )

    original_valid = deepcopy(valid_records)

    assert validate_reference_dataset(
        valid_records,
        require_complete=True,
    ) is None

    assert valid_records == original_valid

    for record in records:

        assert validate_reference_record(
            record
        ) is None

    if reverse_order:

        records.reverse()

    assert_parent_relationship_rejected(
        records,
        require_complete=require_complete,
        expected_reason="Circular parent relationship",
    )

    assert valid_records == original_valid


# ------------------------------------------------------------
# 9V. Missing parents must not conceal existing cycles
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_incomplete_hierarchy_does_not_conceal_cycle(
    language,
    accepted,
    reverse_order,
):

    hierarchy = make_reference_hierarchy(
        language,
        parent_indices=[
            None,
            0,
            3,
            2,
        ],
        accepted=accepted,
    )

    records = hierarchy[1:]

    for record in records:

        assert validate_reference_record(
            record
        ) is None

    if reverse_order:

        records.reverse()

    assert_parent_relationship_rejected(
        records,
        require_complete=False,
        expected_reason="Circular parent relationship",
    )


# ------------------------------------------------------------
# 9W. Deep valid question hierarchies
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
@pytest.mark.parametrize(
    "depth",
    [100, 1500],
)
def test_deep_question_hierarchy_preserved(
    language,
    require_complete,
    reverse_order,
    depth,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=(
            [None] + list(range(depth))
        ),
    )

    root_id = records[0]["reference_id"]

    leaf_id = records[-1]["reference_id"]

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original

    assert len(records) == depth + 1

    index = {
        record["reference_id"]: record
        for record in records
    }

    current_id = leaf_id

    visited = set()

    while current_id is not None:

        assert current_id not in visited

        visited.add(current_id)

        current_id = index[current_id][
            "parent_question_id"
        ]

    assert len(visited) == depth + 1

    assert root_id in visited

    assert index[root_id][
        "parent_question_id"
    ] is None


# ------------------------------------------------------------
# 9X. Deep circular question hierarchies
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
@pytest.mark.parametrize(
    "cycle_size",
    [100, 1500],
)
def test_deep_circular_question_hierarchy_rejected(
    language,
    require_complete,
    reverse_order,
    cycle_size,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=(
            [cycle_size - 1]
            + list(range(cycle_size - 1))
        ),
    )

    if reverse_order:

        records.reverse()

    for record in records:

        assert validate_reference_record(
            record
        ) is None

    assert_parent_relationship_rejected(
        records,
        require_complete=require_complete,
        expected_reason="Circular parent relationship",
    )


# ------------------------------------------------------------
# 9Y. Repeated validation preserves valid hierarchies
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_repeated_parent_validation_is_read_only(
    language,
    accepted,
    dataset_split,
    reverse_order,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[
            None,
            0,
            0,
            1,
            1,
            2,
            5,
        ],
        accepted=accepted,
        dataset_split=dataset_split,
    )

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    for require_complete in (
        False,
        True,
        False,
        True,
    ):

        assert validate_reference_dataset(
            records,
            require_complete=require_complete,
        ) is None

        assert records == original


# ------------------------------------------------------------
# 9Z. Failed cycle validation must remain read-only
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "reverse_order",
    [False, True],
)
def test_repeated_cycle_rejection_is_read_only(
    language,
    accepted,
    reverse_order,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[
            2,
            0,
            1,
            2,
        ],
        accepted=accepted,
    )

    if reverse_order:

        records.reverse()

    original = deepcopy(records)

    for require_complete in (
        False,
        True,
        False,
        True,
    ):

        assert_parent_relationship_rejected(
            records,
            require_complete=require_complete,
            expected_reason="Circular parent relationship",
        )

        assert records == original


# ------------------------------------------------------------
# 9AA. Explicit correction of circular ancestry
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
def test_explicit_cycle_correction_restores_valid_hierarchy(
    language,
    accepted,
    require_complete,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[
            2,
            0,
            1,
        ],
        accepted=accepted,
    )

    assert_parent_relationship_rejected(
        records,
        require_complete=require_complete,
        expected_reason="Circular parent relationship",
    )

    expected = deepcopy(records)

    expected[0]["parent_question_id"] = None

    records[0]["parent_question_id"] = None

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == expected

    assert records[0]["parent_question_id"] is None

    assert records[1]["parent_question_id"] == (
        records[0]["reference_id"]
    )

    assert records[2]["parent_question_id"] == (
        records[1]["reference_id"]
    )



# ------------------------------------------------------------
# 10. Focused development and unseen-test separation
# ------------------------------------------------------------


def make_independent_split_references(language):

    development = make_reference(
        language,
        sequence=1,
        dataset_split="development",
    )

    unseen = make_reference(
        language,
        sequence=2,
        dataset_split="unseen_test",
    )

    unseen["reference_question"] = (
        "Describe oxidation."
        if language == "eng"
        else "ઓક્સિડેશન સમજાવો."
    )

    unseen["source_excerpt"] = (
        unseen["reference_question"]
    )

    return [development, unseen]


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
def test_independent_dataset_splits_allowed(
    language,
    require_complete,
):

    records = make_independent_split_references(
        language
    )

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=require_complete,
    ) is None

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
@pytest.mark.parametrize(
    "leakage,expected_field,expected_reason",
    [
        (
            "concept",
            "concept_id",
            "multiple dataset splits",
        ),
        (
            "source_question",
            "dataset_split",
            "same numbered source question",
        ),
        (
            "question_text",
            "reference_question",
            "Identical normalized question text",
        ),
    ],
)
def test_identifiable_dataset_leakage_rejected(
    language,
    require_complete,
    leakage,
    expected_field,
    expected_reason,
):

    records = make_independent_split_references(
        language
    )

    development, unseen = records

    if leakage == "concept":

        unseen["concept_id"] = (
            development["concept_id"]
        )

    elif leakage == "source_question":

        unseen["source_question_number"] = (
            "  "
            + development["source_question_number"]
            + "  "
        )

    elif leakage == "question_text":

        unseen["reference_question"] = (
            "  "
            + development["reference_question"]
            .upper()
            .replace(" ", "   ")
            + "  "
        )

    for record in records:

        assert validate_reference_record(
            record
        ) is None

    assert_parent_relationship_rejected(
        records,
        require_complete=require_complete,
        expected_field=expected_field,
        expected_reason=expected_reason,
    )


@pytest.mark.parametrize(
    "require_complete",
    [False, True],
)
def test_cross_language_concept_leakage_rejected(
    require_complete,
):

    english = make_reference(
        "eng",
        sequence=1,
        dataset_split="development",
    )

    gujarati = make_reference(
        "guj",
        sequence=1,
        dataset_split="unseen_test",
    )

    assert english["concept_id"] == (
        gujarati["concept_id"]
    )

    assert_parent_relationship_rejected(
        [english, gujarati],
        require_complete=require_complete,
        expected_field="concept_id",
        expected_reason="multiple dataset splits",
    )


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_same_split_shared_concept_allowed(
    language,
):

    records = make_independent_split_references(
        language
    )

    records[1]["dataset_split"] = "development"

    records[1]["concept_id"] = (
        records[0]["concept_id"]
    )

    original = deepcopy(records)

    assert validate_reference_dataset(
        records
    ) is None

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_empty_pending_question_text_not_leakage(
    language,
):

    records = make_independent_split_references(
        language
    )

    for record in records:

        record["reference_question"] = ""

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=False,
    ) is None

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_distinct_sources_same_question_number_allowed(
    language,
):

    records = make_independent_split_references(
        language
    )

    development, unseen = records

    unseen["source_question_number"] = (
        development["source_question_number"]
    )

    unseen["source_sha256"] = "c" * 64

    unseen["source_filename"] = (
        "independent_source.pdf"
    )

    original = deepcopy(records)

    assert validate_reference_dataset(
        records
    ) is None

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_dataset_leakage_rejected_in_reverse_order(
    language,
):

    records = make_independent_split_references(
        language
    )

    records[1]["concept_id"] = (
        records[0]["concept_id"]
    )

    records.reverse()

    assert_parent_relationship_rejected(
        records,
        expected_field="concept_id",
        expected_reason="multiple dataset splits",
    )



# ------------------------------------------------------------
# 11. Focused benchmark readiness validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
def test_verified_bilingual_benchmark_ready(
    dataset_split,
):

    records = make_bilingual_pair(
        accepted=True,
        dataset_split=dataset_split,
    )

    original = deepcopy(records)

    assert validate_benchmark_readiness(
        records
    ) is None

    assert validate_reference_data(
        records,
        mode="benchmark_ready",
    ) is None

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_verified_unmatched_reference_benchmark_ready(
    language,
):

    record = make_reference(
        language,
        accepted=True,
    )

    records = [record]

    original = deepcopy(records)

    assert record["equivalence_status"] == (
        "unmatched"
    )

    assert validate_benchmark_readiness(
        records
    ) is None

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "review_status",
    [
        "pending",
        "in_review",
        "needs_correction",
        "rejected",
    ],
)
def test_unaccepted_reference_not_benchmark_ready(
    language,
    review_status,
):

    record = make_reference(language)

    record["review_status"] = review_status

    if review_status == "rejected":

        record["eligibility_status"] = "excluded"

        record["exclusion_reason"] = (
            "Synthetic rejection for testing."
        )

    assert validate_reference_record(
        record
    ) is None

    records = [record]

    original = deepcopy(records)

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        validate_benchmark_readiness(records)

    assert error.value.field == "review_status"

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "verification_field",
    ["source_verified", "answer_verified"],
)
def test_unverified_reference_not_benchmark_ready(
    language,
    verification_field,
):

    record = make_reference(
        language,
        accepted=True,
    )

    record[verification_field] = False

    records = [record]

    original = deepcopy(records)

    with pytest.raises(ReferenceValidationError):

        validate_benchmark_readiness(records)

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_pending_equivalence_not_benchmark_ready(
    language,
):

    record = make_reference(
        language,
        accepted=True,
    )

    record["equivalence_status"] = "pending"

    records = [record]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records
    ) is None

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        validate_benchmark_readiness(records)

    assert error.value.field == (
        "equivalence_status"
    )

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_incomplete_bilingual_benchmark_rejected(
    language,
):

    record = make_reference(
        language,
        paired=True,
        accepted=True,
    )

    records = [record]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=False,
    ) is None

    with pytest.raises(ReferenceValidationError):

        validate_benchmark_readiness(records)

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_incomplete_parent_benchmark_rejected(
    language,
):

    hierarchy = make_reference_hierarchy(
        language,
        parent_indices=[None, 0],
        accepted=True,
    )

    records = [hierarchy[1]]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records,
        require_complete=False,
    ) is None

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        validate_benchmark_readiness(records)

    assert error.value.field == (
        "parent_question_id"
    )

    assert records == original


def test_empty_benchmark_dataset_rejected():

    assert validate_reference_dataset([]) is None

    with pytest.raises(
        ReferenceDataError,
        match="must not be empty",
    ):

        validate_benchmark_readiness([])


def test_mixed_readiness_benchmark_rejected():

    accepted = make_reference(
        "eng",
        sequence=1,
        accepted=True,
    )

    pending = make_reference(
        "eng",
        sequence=2,
    )

    records = [accepted, pending]

    original = deepcopy(records)

    assert validate_reference_dataset(
        records
    ) is None

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        validate_benchmark_readiness(records)

    assert error.value.reference_id == (
        pending["reference_id"]
    )

    assert error.value.field == "review_status"

    assert records == original


@pytest.mark.parametrize(
    "mode",
    ["record", "dataset", "benchmark_ready"],
)
def test_reference_validation_mode_dispatch(mode):

    record = make_reference(
        accepted=True,
    )

    data = record if mode == "record" else [record]

    original = deepcopy(data)

    assert validate_reference_data(
        data,
        mode=mode,
    ) is None

    assert data == original


@pytest.mark.parametrize(
    "mode",
    ["unknown", "", None, 1, True],
)
def test_unsupported_reference_validation_mode_rejected(
    mode,
):

    with pytest.raises(
        ReferenceDataError,
        match="Unsupported validation mode",
    ):

        validate_reference_data(
            make_reference(),
            mode=mode,
        )


@pytest.mark.parametrize(
    "require_complete",
    [None, 0, 1, "True"],
)
def test_invalid_validation_completeness_option_rejected(
    require_complete,
):

    with pytest.raises(
        ReferenceDataError,
        match="actual Boolean",
    ):

        validate_reference_data(
            [],
            mode="dataset",
            require_complete=require_complete,
        )


def test_benchmark_mode_requires_complete_validation():

    records = make_bilingual_pair(
        accepted=True,
    )

    original = deepcopy(records)

    with pytest.raises(
        ReferenceDataError,
        match="complete relationship validation",
    ):

        validate_reference_data(
            records,
            mode="benchmark_ready",
            require_complete=False,
        )

    assert records == original

# ------------------------------------------------------------
# 12. Focused atomic question counting and statistics
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_atomic_counting_preserves_independent_questions(
    language,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, None, None],
        accepted=True,
    )

    original = deepcopy(records)

    assert get_atomic_reference_ids(
        records,
        structural_parent_ids=[],
    ) == [
        record["reference_id"]
        for record in records
    ]

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_atomic_counting_requires_explicit_parent_exclusion(
    language,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, 0, 0],
        accepted=True,
    )

    original = deepcopy(records)

    all_ids = [
        record["reference_id"]
        for record in records
    ]

    assert get_atomic_reference_ids(
        records,
        structural_parent_ids=[],
    ) == all_ids

    structural_ids = [all_ids[0]]

    original_ids = deepcopy(structural_ids)

    assert get_atomic_reference_ids(
        records,
        structural_parent_ids=structural_ids,
    ) == all_ids[1:]

    assert records == original

    assert structural_ids == original_ids


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_atomic_counting_nested_structural_parents(
    language,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, 0, 1, 1],
        accepted=True,
    )

    original = deepcopy(records)

    ids = [
        record["reference_id"]
        for record in records
    ]

    assert get_atomic_reference_ids(
        records,
        structural_parent_ids=ids[:2],
    ) == ids[2:]

    assert records == original


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
@pytest.mark.parametrize(
    "invalid_case",
    [
        "duplicate",
        "missing",
        "leaf",
        "malformed",
    ],
)
def test_invalid_structural_parent_selection_rejected(
    language,
    invalid_case,
):

    records = make_reference_hierarchy(
        language,
        parent_indices=[None, 0],
        accepted=True,
    )

    parent_id = records[0]["reference_id"]

    child_id = records[1]["reference_id"]

    if invalid_case == "duplicate":

        structural_ids = [parent_id, parent_id]

    elif invalid_case == "missing":

        structural_ids = [
            f"REF-STD12-CHEM-U07-"
            f"{language.upper()}-999999"
        ]

    elif invalid_case == "leaf":

        structural_ids = [child_id]

    else:

        structural_ids = ["invalid-reference-id"]

    original = deepcopy(records)

    original_ids = deepcopy(structural_ids)

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        get_atomic_reference_ids(
            records,
            structural_parent_ids=structural_ids,
        )

    assert error.value.field == (
        "structural_parent_ids"
    )

    assert records == original

    assert structural_ids == original_ids


@pytest.mark.parametrize(
    "structural_ids",
    [None, (), {}, "invalid"],
)
def test_invalid_structural_parent_container_rejected(
    structural_ids,
):

    records = make_bilingual_pair(
        accepted=True,
    )

    with pytest.raises(
        ReferenceDataError,
        match="must be a list",
    ):

        get_atomic_reference_ids(
            records,
            structural_parent_ids=structural_ids,
        )


def make_paired_atomic_hierarchy():

    records = []

    for sequence in [1, 2, 3]:

        records.extend(
            make_bilingual_pair(
                sequence=sequence,
                accepted=True,
            )
        )

    english_parent = records[0]["reference_id"]

    gujarati_parent = records[1]["reference_id"]

    for record in records[2:]:

        record["parent_question_id"] = (
            english_parent
            if record["language"] == "eng"
            else gujarati_parent
        )

    return records


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_inconsistent_exact_pair_counting_rejected(
    language,
):

    records = make_paired_atomic_hierarchy()

    parent_id = next(
        record["reference_id"]
        for record in records[:2]
        if record["language"] == language
    )

    original = deepcopy(records)

    with pytest.raises(
        ReferenceValidationError
    ) as error:

        get_atomic_reference_ids(
            records,
            structural_parent_ids=[parent_id],
        )

    assert error.value.field == (
        "structural_parent_ids"
    )

    assert "inconsistent multipart counting" in (
        error.value.reason
    )

    assert records == original


def test_consistent_exact_pair_atomic_counting():

    records = make_paired_atomic_hierarchy()

    original = deepcopy(records)

    structural_ids = [
        record["reference_id"]
        for record in records[:2]
    ]

    assert get_atomic_reference_ids(
        records,
        structural_parent_ids=structural_ids,
    ) == [
        record["reference_id"]
        for record in records[2:]
    ]

    statistics = build_reference_statistics(
        records,
        structural_parent_ids=structural_ids,
    )

    assert statistics["total_records"] == 6

    assert statistics["structural_parent_records"] == 2

    assert statistics["atomic_questions"] == 4

    assert statistics["exact_bilingual_pairs"] == 2

    assert statistics["absolute_quantity_gap"] == 0

    for language in ["eng", "guj"]:

        counts = statistics["by_language"][language]

        assert counts["total_records"] == 3

        assert counts["structural_parent_records"] == 1

        assert counts["atomic_questions"] == 2

        assert counts["explicit_questions"] == 2

        assert counts["content_derived_questions"] == 0

        assert counts["root_explicit_records"] == 1

        assert counts["exact_equivalent_questions"] == 2

        assert counts["partial_equivalent_questions"] == 0

        assert counts["unmatched_questions"] == 0

        assert counts["question_types"]["identification"] == 2

        assert sum(
            counts["question_types"].values()
        ) == 2

    assert records == original


def test_atomic_statistics_preserve_quantity_imbalance():

    records = make_bilingual_pair(
        sequence=1,
        accepted=True,
    )

    records.append(
        make_reference(
            "eng",
            sequence=2,
            accepted=True,
        )
    )

    original = deepcopy(records)

    statistics = build_reference_statistics(
        records,
        structural_parent_ids=[],
    )

    assert statistics["total_records"] == 3

    assert statistics["atomic_questions"] == 3

    assert statistics["exact_bilingual_pairs"] == 1

    assert statistics["absolute_quantity_gap"] == 1

    assert statistics["by_language"]["eng"][
        "atomic_questions"
    ] == 2

    assert statistics["by_language"]["guj"][
        "atomic_questions"
    ] == 1

    assert statistics["by_language"]["eng"][
        "unmatched_questions"
    ] == 1

    assert records == original


def test_atomic_statistics_separate_origins_and_splits():

    records = make_bilingual_pair(
        sequence=1,
        accepted=True,
        dataset_split="development",
    )

    unseen = make_bilingual_pair(
        sequence=2,
        accepted=True,
        dataset_split="unseen_test",
    )

    for record in unseen:

        record["question_origin"] = "content_derived"

        record["question_type"] = "definition"

        if record["language"] == "eng":

            record["reference_question"] = (
                "Define ethanol."
            )

            record["reference_answer"] = (
                "Ethanol is an alcohol."
            )

        else:

            record["reference_question"] = (
                "ઇથેનોલની વ્યાખ્યા આપો."
            )

            record["reference_answer"] = (
                "ઇથેનોલ એક આલ્કોહોલ છે."
            )

        record["source_excerpt"] = (
            record["reference_question"]
        )

    records.extend(unseen)

    original = deepcopy(records)

    statistics = build_reference_statistics(
        records,
        structural_parent_ids=[],
    )

    assert statistics["atomic_questions"] == 4

    assert statistics["exact_bilingual_pairs"] == 2

    assert statistics["absolute_quantity_gap"] == 0

    for language in ["eng", "guj"]:

        counts = statistics["by_language"][language]

        assert counts["explicit_questions"] == 1

        assert counts["content_derived_questions"] == 1

        assert counts["question_types"]["definition"] == 1

        assert counts["question_types"]["identification"] == 1

    for split in ["development", "unseen_test"]:

        counts = statistics["by_split"][split]

        assert counts["atomic_questions"] == 2

        assert counts["exact_bilingual_pairs"] == 1

        assert counts["absolute_quantity_gap"] == 0

        for language in ["eng", "guj"]:

            language_counts = counts["by_language"][language]

            assert language_counts["atomic_questions"] == 1

            assert language_counts["explicit_questions"] == (
                1 if split == "development" else 0
            )

            assert language_counts["content_derived_questions"] == (
                1 if split == "unseen_test" else 0
            )

    assert records == original


def test_atomic_statistics_partial_equivalence():

    records = make_bilingual_pair(
        accepted=True,
    )

    for record in records:

        record["equivalence_status"] = "partial"

    statistics = build_reference_statistics(
        records,
        structural_parent_ids=[],
    )

    assert statistics["atomic_questions"] == 2

    assert statistics["exact_bilingual_pairs"] == 0

    for language in ["eng", "guj"]:

        assert statistics["by_language"][language][
            "partial_equivalent_questions"
        ] == 1


def test_atomic_statistics_empty_language_and_split():

    records = [
        make_reference(
            "eng",
            accepted=True,
        )
    ]

    statistics = build_reference_statistics(
        records,
        structural_parent_ids=[],
    )

    assert statistics["atomic_questions"] == 1

    assert statistics["absolute_quantity_gap"] == 1

    gujarati = statistics["by_language"]["guj"]

    assert gujarati["total_records"] == 0

    assert gujarati["atomic_questions"] == 0

    assert set(gujarati["question_types"]) == (
        reference_data.QUESTION_TYPES
    )

    assert all(
        value == 0
        for value in gujarati["question_types"].values()
    )

    unseen = statistics["by_split"]["unseen_test"]

    assert unseen["atomic_questions"] == 0

    assert unseen["exact_bilingual_pairs"] == 0

    assert unseen["absolute_quantity_gap"] == 0


@pytest.mark.parametrize(
    "operation",
    [
        get_atomic_reference_ids,
        build_reference_statistics,
    ],
)
def test_atomic_operations_require_benchmark_readiness(
    operation,
):

    records = [
        make_reference(
            accepted=False,
        )
    ]

    original = deepcopy(records)

    with pytest.raises(ReferenceValidationError):

        operation(
            records,
            structural_parent_ids=[],
        )

    assert records == original



# ------------------------------------------------------------
# 13. Focused JSONL persistence validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
def test_jsonl_bilingual_exact_roundtrip(
    tmp_path,
    accepted,
    dataset_split,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    original = deepcopy(records)

    path = tmp_path / "references.jsonl"

    write_reference_jsonl(
        path,
        records,
        benchmark_ready=accepted,
        expected_split=dataset_split,
    )

    raw = path.read_bytes()

    assert not raw.startswith(b"\xef\xbb\xbf")

    assert b"\r\n" not in raw

    assert raw.endswith(b"\n")

    assert raw.count(b"\n") == 2

    assert "સંયોજન".encode("utf-8") in raw

    assert "CH₃CH₂OH".encode("utf-8") in raw

    restored = read_reference_jsonl(
        path,
        benchmark_ready=accepted,
        expected_split=dataset_split,
    )

    assert restored == original

    assert records == original

    assert path.read_bytes() == raw

    for line in raw.decode("utf-8").splitlines():

        parsed = json.loads(line)

        assert tuple(parsed) == REFERENCE_FIELDS

    assert list(tmp_path.iterdir()) == [path]


def test_jsonl_empty_construction_dataset(tmp_path):

    path = tmp_path / "empty.jsonl"

    write_reference_jsonl(path, [])

    assert path.read_bytes() == b""

    assert read_reference_jsonl(path) == []

    with pytest.raises(
        ReferenceDataError,
        match="must not be empty",
    ):

        read_reference_jsonl(
            path,
            benchmark_ready=True,
        )


@pytest.mark.parametrize(
    "payload,expected_reason",
    [
        (
            b'{"reference_id":}',
            "Invalid reference JSONL record",
        ),
        (
            b'{"language":"eng","language":"guj"}',
            "Duplicate JSON object key",
        ),
        (
            b'{"context":{"type":"a","type":"b"}}',
            "Duplicate JSON object key",
        ),
        (
            b'{"value":NaN}',
            "Nonstandard JSON constant",
        ),
        (
            b'{"value":Infinity}',
            "Nonstandard JSON constant",
        ),
        (
            b'{"value":-Infinity}',
            "Nonstandard JSON constant",
        ),
        (
            b'\xff\xfe',
            "Unable to read reference JSONL file",
        ),
        (
            b'\xef\xbb\xbf{}',
            "Invalid reference JSONL record",
        ),
        (
            b'\n',
            "Blank JSONL record",
        ),
        (
            b'   \t\n',
            "Blank JSONL record",
        ),
        (
            b'[]',
            "must be a JSON object",
        ),
        (
            b'null',
            "must be a JSON object",
        ),
        (
            b'true',
            "must be a JSON object",
        ),
        (
            b'123',
            "must be a JSON object",
        ),
        (
            b'{}',
            "Invalid reference JSONL record",
        ),
        (
            b'{} {}',
            "Invalid reference JSONL record",
        ),
    ],
)
def test_jsonl_invalid_payload_rejected(
    tmp_path,
    payload,
    expected_reason,
):

    path = tmp_path / "invalid.jsonl"

    path.write_bytes(payload)

    with pytest.raises(
        ReferenceDataError,
        match=expected_reason,
    ):

        read_reference_jsonl(path)

    assert path.read_bytes() == payload


def test_jsonl_duplicate_reference_identifier_rejected(
    tmp_path,
):

    path = tmp_path / "duplicate.jsonl"

    record = make_reference()

    line = json.dumps(
        record,
        ensure_ascii=False,
    )

    payload = (
        line + "\n" + line + "\n"
    ).encode("utf-8")

    path.write_bytes(payload)

    with pytest.raises(
        ReferenceDataError,
        match="Duplicate reference identifier",
    ) as error:

        read_reference_jsonl(path)

    assert "line 2" in str(error.value)

    assert path.read_bytes() == payload


def test_jsonl_malformed_second_record_reports_line(
    tmp_path,
):

    path = tmp_path / "invalid_second.jsonl"

    record = make_reference()

    valid_line = json.dumps(
        record,
        ensure_ascii=False,
    )

    payload = (
        valid_line + "\n" + '{"broken":}\n'
    ).encode("utf-8")

    path.write_bytes(payload)

    with pytest.raises(
        ReferenceDataError,
        match="line 2",
    ):

        read_reference_jsonl(path)

    assert path.read_bytes() == payload


def test_jsonl_reader_enforces_expected_split(tmp_path):

    path = tmp_path / "development.jsonl"

    records = make_bilingual_pair(
        dataset_split="development",
    )

    write_reference_jsonl(path, records)

    original = path.read_bytes()

    with pytest.raises(
        ReferenceDataError,
        match="Expected dataset split",
    ):

        read_reference_jsonl(
            path,
            expected_split="unseen_test",
        )

    assert path.read_bytes() == original


def test_jsonl_writer_enforces_expected_split(tmp_path):

    path = tmp_path / "unseen.jsonl"

    records = make_bilingual_pair(
        dataset_split="development",
    )

    original = deepcopy(records)

    with pytest.raises(
        ReferenceDataError,
        match="Expected dataset split",
    ):

        write_reference_jsonl(
            path,
            records,
            expected_split="unseen_test",
        )

    assert not path.exists()

    assert records == original

    assert list(tmp_path.iterdir()) == []


def test_jsonl_reader_enforces_benchmark_readiness(
    tmp_path,
):

    path = tmp_path / "pending.jsonl"

    records = make_bilingual_pair(
        accepted=False,
    )

    write_reference_jsonl(path, records)

    original = path.read_bytes()

    with pytest.raises(
        ReferenceDataError,
        match="must be accepted",
    ):

        read_reference_jsonl(
            path,
            benchmark_ready=True,
        )

    assert path.read_bytes() == original


def test_jsonl_writer_enforces_benchmark_readiness(
    tmp_path,
):

    path = tmp_path / "pending.jsonl"

    records = make_bilingual_pair(
        accepted=False,
    )

    original = deepcopy(records)

    with pytest.raises(
        ReferenceDataError,
        match="must be accepted",
    ):

        write_reference_jsonl(
            path,
            records,
            benchmark_ready=True,
        )

    assert not path.exists()

    assert records == original

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_jsonl_incomplete_relationship_roundtrip(
    tmp_path,
    language,
):

    path = tmp_path / "incomplete.jsonl"

    records = [
        make_reference(
            language,
            paired=True,
        )
    ]

    original = deepcopy(records)

    write_reference_jsonl(
        path,
        records,
        require_complete=False,
    )

    assert read_reference_jsonl(
        path,
        require_complete=False,
    ) == original

    with pytest.raises(ReferenceDataError):

        read_reference_jsonl(
            path,
            require_complete=True,
        )

    assert records == original


@pytest.mark.parametrize(
    "operation",
    ["reader", "writer"],
)
@pytest.mark.parametrize(
    "option",
    [
        "require_complete",
        "benchmark_ready",
    ],
)
def test_jsonl_invalid_boolean_option_rejected(
    tmp_path,
    operation,
    option,
):

    path = tmp_path / "references.jsonl"

    options = {option: 1}

    with pytest.raises(
        ReferenceDataError,
        match="actual Boolean",
    ):

        if operation == "reader":

            read_reference_jsonl(
                path,
                **options,
            )

        else:

            write_reference_jsonl(
                path,
                [],
                **options,
            )

    assert not path.exists()


@pytest.mark.parametrize(
    "operation",
    ["reader", "writer"],
)
def test_jsonl_benchmark_requires_complete_relationships(
    tmp_path,
    operation,
):

    path = tmp_path / "references.jsonl"

    options = {
        "require_complete": False,
        "benchmark_ready": True,
    }

    with pytest.raises(
        ReferenceDataError,
        match="complete relationship validation",
    ):

        if operation == "reader":

            read_reference_jsonl(
                path,
                **options,
            )

        else:

            write_reference_jsonl(
                path,
                [],
                **options,
            )

    assert not path.exists()




# ------------------------------------------------------------
# 14. Focused CSV export and formula protection
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "accepted",
    [False, True],
)
@pytest.mark.parametrize(
    "dataset_split",
    ["development", "unseen_test"],
)
def test_csv_bilingual_reference_export(
    tmp_path,
    accepted,
    dataset_split,
):

    records = make_bilingual_pair(
        accepted=accepted,
        dataset_split=dataset_split,
    )

    original = deepcopy(records)

    path = tmp_path / "references.csv"

    export_reference_csv(
        path,
        records,
        benchmark_ready=accepted,
        expected_split=dataset_split,
    )

    raw = path.read_bytes()

    assert raw.startswith(b"\xef\xbb\xbf")

    assert raw.endswith(b"\r\n")

    assert "સંયોજન".encode("utf-8") in raw

    assert "CH₃CH₂OH".encode("utf-8") in raw

    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        assert reader.fieldnames == list(
            REFERENCE_FIELDS
        )

        rows = list(reader)

    assert len(rows) == 2

    for row, record in zip(rows, records):

        assert len(row) == 30

        for field in [
            "reference_id",
            "concept_id",
            "bilingual_pair_id",
            "language",
            "source_filename",
            "source_sha256",
            "reference_question",
            "reference_answer",
            "review_status",
            "reviewer_notes",
            "eligibility_status",
            "equivalence_status",
            "dataset_split",
        ]:

            assert row[field] == record[field]

        for field in [
            "context_type",
            "context_reference",
            "answer_source",
        ]:

            assert json.loads(
                row[field]
            ) == record[field]

        for field in [
            "context_required",
            "source_verified",
            "answer_verified",
        ]:

            assert row[field] == (
                "true" if record[field] else "false"
            )

        for field in [
            "standard",
            "chapter_number",
            "page_number",
        ]:

            assert row[field] == str(record[field])

        assert row["parent_question_id"] == ""

        assert row["exclusion_reason"] == ""

    assert records == original

    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "value,expected",
    [
        ("=1+1", "'=1+1"),
        ("+123", "'+123"),
        ("-123", "'-123"),
        ("@SUM(A1:A2)", "'@SUM(A1:A2)"),
        ("  =1+1", "'  =1+1"),
        ("\ttext", "'\ttext"),
        ("\rtext", "'\rtext"),
        ("\ntext", "'\ntext"),
        ("\t=1+1", "'\t=1+1"),
        ("CH₃CH₂OH", "CH₃CH₂OH"),
        ("E=mc²", "E=mc²"),
        ("Na⁺ + Cl⁻", "Na⁺ + Cl⁻"),
        ("Define ethanol.", "Define ethanol."),
        ("ઇથેનોલ", "ઇથેનોલ"),
        ("", ""),
        ("123", "123"),
        ("'=1+1", "'=1+1"),
        ("   ", "   "),
    ],
)
def test_csv_formula_cell_protection(
    value,
    expected,
):

    assert reference_data._protect_csv_cell(
        value
    ) == expected


@pytest.mark.parametrize(
    "language",
    ["eng", "guj"],
)
def test_csv_formula_protection_end_to_end(
    tmp_path,
    language,
):

    record = make_reference(language)

    record["reference_question"] = "=1+1"

    record["reference_answer"] = "-123"

    record["source_excerpt"] = "  +123"

    record["reviewer_notes"] = "@SUM(A1:A2)"

    records = [record]

    original = deepcopy(records)

    path = tmp_path / "protected.csv"

    export_reference_csv(
        path,
        records,
    )

    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as file:

        rows = list(csv.DictReader(file))

    assert len(rows) == 1

    row = rows[0]

    for field in [
        "reference_question",
        "reference_answer",
        "source_excerpt",
        "reviewer_notes",
    ]:

        assert row[field] == "'" + record[field]

    assert records == original


def test_csv_multiline_and_quoted_content_preserved(
    tmp_path,
):

    record = make_reference("guj")

    record["reference_question"] = (
        'સંયોજન "A", ઓળખો.\nકારણ આપો.'
    )

    record["reference_answer"] = (
        'ઇથેનોલ, "CH₃CH₂OH"\n'
        'એક આલ્કોહોલ છે.'
    )

    record["source_excerpt"] = (
        record["reference_question"]
    )

    records = [record]

    original = deepcopy(records)

    path = tmp_path / "multiline.csv"

    export_reference_csv(
        path,
        records,
    )

    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as file:

        rows = list(csv.DictReader(file))

    assert len(rows) == 1

    for field in [
        "reference_question",
        "reference_answer",
        "source_excerpt",
    ]:

        assert rows[0][field] == record[field]

    assert records == original


def test_csv_empty_construction_dataset(tmp_path):

    path = tmp_path / "empty.csv"

    export_reference_csv(path, [])

    assert path.read_bytes().startswith(
        b"\xef\xbb\xbf"
    )

    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as file:

        rows = list(csv.reader(file))

    assert rows == [
        list(REFERENCE_FIELDS)
    ]

    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "invalid_case,expected_reason",
    [
        (
            "wrong_split",
            "Expected dataset split",
        ),
        (
            "pending_benchmark",
            "must be accepted",
        ),
        (
            "empty_benchmark",
            "must not be empty",
        ),
        (
            "incomplete_benchmark",
            "complete relationship validation",
        ),
        (
            "wrong_extension",
            "must use the .csv extension",
        ),
    ],
)
def test_csv_invalid_export_rejected(
    tmp_path,
    invalid_case,
    expected_reason,
):

    path = tmp_path / "references.csv"

    records = make_bilingual_pair()

    options = {}

    if invalid_case == "wrong_split":

        options["expected_split"] = "unseen_test"

    elif invalid_case == "pending_benchmark":

        options["benchmark_ready"] = True

    elif invalid_case == "empty_benchmark":

        records = []

        options["benchmark_ready"] = True

    elif invalid_case == "incomplete_benchmark":

        options["benchmark_ready"] = True

        options["require_complete"] = False

    else:

        path = tmp_path / "references.txt"

    original = deepcopy(records)

    with pytest.raises(
        ReferenceDataError,
        match=expected_reason,
    ):

        export_reference_csv(
            path,
            records,
            **options,
        )

    assert not path.exists()

    assert records == original

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "option",
    [
        "require_complete",
        "benchmark_ready",
        "overwrite",
    ],
)
def test_csv_invalid_boolean_option_rejected(
    tmp_path,
    option,
):

    path = tmp_path / "references.csv"

    with pytest.raises(
        ReferenceDataError,
        match="actual Boolean",
    ):

        export_reference_csv(
            path,
            [],
            **{option: 1},
        )

    assert not path.exists()


@pytest.mark.parametrize(
    "corruption,expected_reason",
    [
        (
            "header",
            "header does not match",
        ),
        (
            "row_count",
            "row count does not match",
        ),
        (
            "field_count",
            "Invalid CSV field count",
        ),
        (
            "field_value",
            "Persisted CSV values differ",
        ),
    ],
)
def test_csv_persisted_corruption_detected(
    tmp_path,
    corruption,
    expected_reason,
):

    records = make_bilingual_pair()

    expected_rows = [
        reference_data._build_reference_csv_row(
            record
        )
        for record in records
    ]

    header = list(REFERENCE_FIELDS)

    actual_rows = deepcopy(expected_rows)

    if corruption == "header":

        header[0] = "incorrect_header"

    elif corruption == "row_count":

        actual_rows.pop()

    elif corruption == "field_count":

        actual_rows[0].pop()

    else:

        actual_rows[0][0] = "incorrect_value"

    path = tmp_path / "corrupted.csv"

    with path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as file:

        writer = csv.writer(file)

        writer.writerow(header)

        writer.writerows(actual_rows)

    original = path.read_bytes()

    with pytest.raises(
        ReferenceDataError,
        match=expected_reason,
    ):

        reference_data._verify_reference_csv(
            path,
            expected_rows,
        )

    assert path.read_bytes() == original



# ------------------------------------------------------------
# 15. Focused transactional writing safeguards
# ------------------------------------------------------------


TRANSACTIONAL_REFERENCE_WRITERS = [
    (write_reference_jsonl, ".jsonl"),
    (export_reference_csv, ".csv"),
]


@pytest.mark.parametrize(
    "writer,suffix",
    TRANSACTIONAL_REFERENCE_WRITERS,
)
def test_reference_writer_protects_existing_destination(
    tmp_path,
    writer,
    suffix,
):

    path = tmp_path / ("references" + suffix)

    records = make_bilingual_pair()

    original = deepcopy(records)

    writer(path, records)

    original_bytes = path.read_bytes()

    with pytest.raises(
        ReferenceDataError,
        match="Explicit overwrite permission",
    ):

        writer(path, records)

    assert path.read_bytes() == original_bytes

    assert records == original

    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "writer,suffix",
    TRANSACTIONAL_REFERENCE_WRITERS,
)
def test_reference_writer_authorized_replacement(
    tmp_path,
    writer,
    suffix,
):

    path = tmp_path / ("references" + suffix)

    records = make_bilingual_pair()

    writer(path, records)

    original_bytes = path.read_bytes()

    replacement = make_bilingual_pair(
        accepted=True,
    )

    original_replacement = deepcopy(replacement)

    writer(
        path,
        replacement,
        overwrite=True,
    )

    assert path.read_bytes() != original_bytes

    if suffix == ".jsonl":

        assert read_reference_jsonl(
            path,
            benchmark_ready=True,
        ) == replacement

    else:

        with path.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:

            rows = list(csv.DictReader(file))

        assert len(rows) == 2

        assert all(
            row["review_status"] == "accepted"
            for row in rows
        )

        assert all(
            row["source_verified"] == "true"
            for row in rows
        )

    assert replacement == original_replacement

    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "writer,suffix",
    TRANSACTIONAL_REFERENCE_WRITERS,
)
@pytest.mark.parametrize(
    "invalid_case",
    ["invalid_record", "empty_benchmark"],
)
def test_reference_writer_invalid_replacement_preserved(
    tmp_path,
    writer,
    suffix,
    invalid_case,
):

    path = tmp_path / ("references" + suffix)

    writer(
        path,
        make_bilingual_pair(),
    )

    original_bytes = path.read_bytes()

    options = {"overwrite": True}

    if invalid_case == "invalid_record":

        replacement = make_bilingual_pair()

        replacement[0]["reference_id"] = "invalid"

    else:

        replacement = []

        options["benchmark_ready"] = True

    original = deepcopy(replacement)

    with pytest.raises(ReferenceDataError):

        writer(
            path,
            replacement,
            **options,
        )

    assert path.read_bytes() == original_bytes

    assert replacement == original

    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "writer,suffix",
    TRANSACTIONAL_REFERENCE_WRITERS,
)
@pytest.mark.parametrize(
    "invalid_destination",
    ["missing_parent", "directory"],
)
def test_reference_writer_invalid_destination_rejected(
    tmp_path,
    writer,
    suffix,
    invalid_destination,
):

    if invalid_destination == "missing_parent":

        path = (
            tmp_path
            / "missing"
            / ("references" + suffix)
        )

        expected_reason = (
            "Destination directory does not exist"
        )

    else:

        path = tmp_path / ("references" + suffix)

        path.mkdir()

        expected_reason = (
            "Destination is not a regular file"
        )

    with pytest.raises(
        ReferenceDataError,
        match=expected_reason,
    ):

        writer(
            path,
            make_bilingual_pair(),
            overwrite=True,
        )

    if invalid_destination == "missing_parent":

        assert not path.parent.exists()

        assert list(tmp_path.iterdir()) == []

    else:

        assert path.is_dir()

        assert list(path.iterdir()) == []

        assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "writer,suffix",
    TRANSACTIONAL_REFERENCE_WRITERS,
)
@pytest.mark.parametrize(
    "existing_destination",
    [False, True],
)
@pytest.mark.parametrize(
    "failure_stage",
    [
        "synchronization",
        "verification",
        "publication",
    ],
)
def test_reference_writer_transactional_failure(
    tmp_path,
    monkeypatch,
    writer,
    suffix,
    existing_destination,
    failure_stage,
):

    path = tmp_path / ("references" + suffix)

    original_bytes = None

    if existing_destination:

        writer(
            path,
            make_bilingual_pair(),
        )

        original_bytes = path.read_bytes()

    records = make_bilingual_pair(
        accepted=True,
    )

    original = deepcopy(records)

    def simulated_failure(*args, **kwargs):

        raise OSError(
            "Simulated transactional failure."
        )

    if failure_stage == "synchronization":

        monkeypatch.setattr(
            reference_data.os,
            "fsync",
            simulated_failure,
        )

    elif failure_stage == "verification":

        verification_function = (
            "read_reference_jsonl"
            if suffix == ".jsonl"
            else "_verify_reference_csv"
        )

        monkeypatch.setattr(
            reference_data,
            verification_function,
            simulated_failure,
        )

    else:

        publication_function = (
            "replace"
            if existing_destination
            else "link"
        )

        monkeypatch.setattr(
            reference_data.os,
            publication_function,
            simulated_failure,
        )

    with pytest.raises(
        ReferenceDataError,
        match="Simulated transactional failure",
    ):

        writer(
            path,
            records,
            overwrite=existing_destination,
        )

    if existing_destination:

        assert path.read_bytes() == original_bytes

        assert list(tmp_path.iterdir()) == [path]

    else:

        assert not path.exists()

        assert list(tmp_path.iterdir()) == []

    assert records == original


@pytest.mark.parametrize(
    "writer,suffix",
    TRANSACTIONAL_REFERENCE_WRITERS,
)
def test_reference_writer_concurrent_destination_protected(
    tmp_path,
    monkeypatch,
    writer,
    suffix,
):

    path = tmp_path / ("references" + suffix)

    concurrent_content = (
        b"Content created by another process."
    )

    original_link = reference_data.os.link

    def simulate_concurrent_creation(
        source,
        destination,
        *args,
        **kwargs,
    ):

        Path(destination).write_bytes(
            concurrent_content
        )

        return original_link(
            source,
            destination,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        reference_data.os,
        "link",
        simulate_concurrent_creation,
    )

    records = make_bilingual_pair()

    original = deepcopy(records)

    with pytest.raises(ReferenceDataError):

        writer(
            path,
            records,
        )

    assert path.read_bytes() == concurrent_content

    assert records == original

    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "corruption",
    ["record_count", "record_content"],
)
def test_jsonl_readback_mismatch_prevents_publication(
    tmp_path,
    monkeypatch,
    corruption,
):

    path = tmp_path / "references.jsonl"

    write_reference_jsonl(
        path,
        make_bilingual_pair(),
    )

    original_bytes = path.read_bytes()

    records = make_bilingual_pair(
        accepted=True,
    )

    original = deepcopy(records)

    original_reader = (
        reference_data.read_reference_jsonl
    )

    def corrupted_readback(*args, **kwargs):

        restored = original_reader(
            *args,
            **kwargs,
        )

        if corruption == "record_count":

            restored.pop()

        else:

            restored[0]["reference_answer"] = (
                "Unexpected persisted answer."
            )

        return restored

    monkeypatch.setattr(
        reference_data,
        "read_reference_jsonl",
        corrupted_readback,
    )

    expected_reason = (
        "Persisted record count does not match"
        if corruption == "record_count"
        else "Persisted records differ"
    )

    with pytest.raises(
        ReferenceDataError,
        match=expected_reason,
    ):

        write_reference_jsonl(
            path,
            records,
            overwrite=True,
        )

    assert path.read_bytes() == original_bytes

    assert records == original

    assert list(tmp_path.iterdir()) == [path]
