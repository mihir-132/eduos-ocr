"""Direct safeguards for the correction framework."""

from copy import deepcopy

import pytest

from eduos_ocr.correction import CorrectionSession

from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)


# --------------------------------------------------
# 1. Test helpers
# --------------------------------------------------


def make_draft(**overrides):
    draft = {
        "draft_id": "DQ-FRAMEWORK-SAFEGUARD-001",
        "question_language": "guj",
        "question_type": "reason",
        "question": (
            "0-11 બંધની ધ્રુવીયતા ઘટે છે, "
            "જે એસિડ પ્રબળતા ઘટાડે છે — કારણ આપો."
        ),
        "answer": (
            "ઇલેક્ટ્રોન મુક્ત કરનાર સમૂહ "
            "(—CH,, —C,H,) ઓક્સિજન પરમાણુ પર "
            "ઇલેક્ટ્રોન ઘનતા વધારે છે તેથી "
            "0-11 બંધની ધ્રુવીયતા ઘટે છે, "
            "જે એસિડ પ્રબળતા ઘટાડે છે."
        ),
        "source_filename": "chemistry.pdf",
        "source_sha256": "a" * 64,
        "page_number": "63",
        "source_excerpt": "Original source excerpt.",
        "extraction_method": "ocr",
        "rule_id": "reason_generation",
        "flags": (
            "suspected_scientific_notation_corruption"
        ),
        "duplicate_of": "",
        "status": "Draft",
        "reuse_status": "Unknown",
        "reviewer_check": "Pending",
        "reviewer_notes": "Original draft notes.",
    }

    draft.update(overrides)

    return draft


def make_nested_metadata():
    return {
        "tags": ["chemistry", "scientific_notation"],
        "details": {
            "chapter": "Alcohols",
            "references": [
                {
                    "page": 63,
                    "verified": False,
                }
            ],
        },
    }


def make_session(**overrides):
    return CorrectionSession(
        make_draft(**overrides)
    )


def make_corrected_session(**overrides):
    return apply_scientific_corrections(
        make_session(**overrides)
    )


# --------------------------------------------------
# 2. Direct framework export collision protection
# --------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "original_question",
        "original_answer",
        "corrected_question",
        "corrected_answer",
        "correction_count",
        "has_corrections",
        "source_verified",
        "validation_status",
        "review_status",
        "corrections",
    ],
)
def test_direct_export_rejects_reserved_fields(field):
    session = make_session(
        **{field: "Injected metadata"}
    )

    with pytest.raises(
        ValueError,
        match="(?i)reserved|collision",
    ):
        session.to_dict()


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_verified", True),
        ("review_status", "Approved"),
        ("validation_status", "Passed"),
        ("correction_count", 100),
        ("has_corrections", True),
        ("corrections", []),
    ],
)
def test_direct_export_rejects_fabricated_status(
    field,
    value,
):
    session = make_session(
        **{field: value}
    )

    with pytest.raises(
        ValueError,
        match="(?i)reserved|collision",
    ):
        session.to_dict()


def test_multiple_reserved_collisions_are_reported():
    session = make_session(
        source_verified=True,
        review_status="Approved",
        correction_count=100,
    )

    with pytest.raises(ValueError) as error:
        session.to_dict()

    message = str(error.value)

    assert "source_verified" in message
    assert "review_status" in message
    assert "correction_count" in message


def test_reserved_collision_does_not_modify_input():
    draft = make_draft(
        source_verified=True,
        review_status="Approved",
    )

    before = deepcopy(draft)

    session = CorrectionSession(draft)

    with pytest.raises(ValueError):
        session.to_dict()

    assert draft == before


def test_reserved_collision_does_not_modify_snapshot():
    session = make_session(
        source_verified=True,
    )

    before = session.original_draft

    with pytest.raises(ValueError):
        session.to_dict()

    assert session.original_draft == before


def test_corrected_session_rejects_reserved_collision():
    session = make_corrected_session(
        source_verified=True,
    )

    assert session.has_corrections

    with pytest.raises(
        ValueError,
        match="(?i)reserved|collision",
    ):
        session.to_dict()


# --------------------------------------------------
# 3. Original draft snapshot isolation
# --------------------------------------------------


def test_original_draft_matches_initial_input():
    draft = make_draft()

    session = CorrectionSession(draft)

    assert session.original_draft == draft


def test_original_draft_is_not_input_dictionary():
    draft = make_draft()

    session = CorrectionSession(draft)

    assert session.original_draft is not draft


def test_original_draft_returns_independent_copies():
    session = make_session()

    first = session.original_draft
    second = session.original_draft

    assert first == second
    assert first is not second


@pytest.mark.parametrize(
    "field,value",
    [
        ("draft_id", "CHANGED-ID"),
        ("question", "Changed question."),
        ("answer", "Changed answer."),
        ("source_filename", "different.pdf"),
        ("source_sha256", "b" * 64),
        ("page_number", "99"),
        ("source_excerpt", "Changed source."),
        ("reviewer_notes", "Changed notes."),
    ],
)
def test_snapshot_mutation_cannot_modify_session(
    field,
    value,
):
    session = make_session()

    before = session.original_draft

    snapshot = session.original_draft

    snapshot[field] = value

    assert session.original_draft == before


def test_snapshot_field_deletion_cannot_modify_session():
    session = make_session()

    before = session.original_draft

    snapshot = session.original_draft

    del snapshot["question"]

    assert session.original_draft == before


def test_snapshot_field_addition_cannot_modify_session():
    session = make_session()

    before = session.original_draft

    snapshot = session.original_draft

    snapshot["new_field"] = "Injected value"

    assert session.original_draft == before


def test_snapshot_cannot_inject_reserved_metadata():
    session = make_session()

    snapshot = session.original_draft

    snapshot["source_verified"] = True
    snapshot["review_status"] = "Approved"

    result = session.to_dict()

    assert result["source_verified"] is False
    assert result["review_status"] == "Pending"

    assert "source_verified" not in (
        session.original_draft
    )


def test_original_draft_property_is_read_only():
    session = make_session()

    with pytest.raises(AttributeError):
        session.original_draft = make_draft()


# --------------------------------------------------
# 4. Nested metadata isolation
# --------------------------------------------------


def test_constructor_copies_nested_metadata():
    metadata = make_nested_metadata()

    draft = make_draft(
        custom_metadata=metadata,
    )

    before = deepcopy(draft)

    session = CorrectionSession(draft)

    metadata["tags"].append("Injected")

    metadata["details"]["chapter"] = "Changed"

    metadata["details"]["references"][0][
        "verified"
    ] = True

    assert session.original_draft == before


def test_snapshot_nested_list_is_independent():
    session = make_session(
        custom_metadata=make_nested_metadata(),
    )

    before = session.original_draft

    snapshot = session.original_draft

    snapshot["custom_metadata"]["tags"].append(
        "Injected"
    )

    assert session.original_draft == before


def test_snapshot_nested_dictionary_is_independent():
    session = make_session(
        custom_metadata=make_nested_metadata(),
    )

    before = session.original_draft

    snapshot = session.original_draft

    snapshot["custom_metadata"]["details"][
        "chapter"
    ] = "Changed"

    assert session.original_draft == before


def test_deeply_nested_snapshot_is_independent():
    session = make_session(
        custom_metadata=make_nested_metadata(),
    )

    before = session.original_draft

    snapshot = session.original_draft

    snapshot["custom_metadata"]["details"][
        "references"
    ][0]["verified"] = True

    assert session.original_draft == before


def test_nested_export_metadata_is_independent():
    session = make_session(
        custom_metadata=make_nested_metadata(),
    )

    before = session.to_dict()

    exported = session.to_dict()

    exported["custom_metadata"]["tags"].append(
        "Injected"
    )

    exported["custom_metadata"]["details"][
        "references"
    ][0]["page"] = 99

    assert session.to_dict() == before


def test_nested_metadata_is_preserved_after_correction():
    metadata = make_nested_metadata()

    session = make_corrected_session(
        custom_metadata=metadata,
    )

    assert session.has_corrections

    result = session.to_dict()

    assert result["custom_metadata"] == metadata

    assert session.original_draft[
        "custom_metadata"
    ] == metadata


# --------------------------------------------------
# 5. Original input preservation
# --------------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("draft_id", "CHANGED-ID"),
        ("question", "Changed question."),
        ("answer", "Changed answer."),
        ("source_filename", "different.pdf"),
        ("source_sha256", "b" * 64),
        ("page_number", "99"),
        ("source_excerpt", "Changed source."),
    ],
)
def test_input_mutation_after_session_creation(
    field,
    value,
):
    draft = make_draft()

    before = deepcopy(draft)

    session = CorrectionSession(draft)

    draft[field] = value

    assert session.original_draft == before


def test_input_field_deletion_does_not_modify_session():
    draft = make_draft()

    before = deepcopy(draft)

    session = CorrectionSession(draft)

    del draft["question"]

    assert session.original_draft == before


def test_input_field_addition_does_not_modify_session():
    draft = make_draft()

    before = deepcopy(draft)

    session = CorrectionSession(draft)

    draft["new_field"] = "Injected value"

    assert session.original_draft == before


def test_scientific_correction_preserves_input_dictionary():
    draft = make_draft(
        custom_metadata=make_nested_metadata(),
    )

    before = deepcopy(draft)

    session = CorrectionSession(draft)

    apply_scientific_corrections(session)

    assert session.has_corrections

    assert draft == before


def test_scientific_correction_preserves_original_snapshot():
    session = make_session()

    before = session.original_draft

    apply_scientific_corrections(session)

    assert session.has_corrections

    assert session.original_draft == before


# --------------------------------------------------
# 6. Export and audit isolation
# --------------------------------------------------


def test_direct_export_preserves_original_content():
    session = make_corrected_session()

    result = session.to_dict()

    assert result["question"] == (
        session.original_question
    )

    assert result["answer"] == (
        session.original_answer
    )

    assert result["corrected_question"] == (
        session.corrected_question
    )

    assert result["corrected_answer"] == (
        session.corrected_answer
    )

    assert result["correction_count"] == len(
        session.records
    )


def test_export_mutation_cannot_modify_original_content():
    session = make_corrected_session()

    before = session.to_dict()

    result = session.to_dict()

    result["question"] = "Changed question."
    result["answer"] = "Changed answer."

    result["original_question"] = "Injected original."
    result["corrected_answer"] = "Injected correction."

    assert session.to_dict() == before


def test_export_mutation_cannot_establish_verification():
    session = make_corrected_session()

    result = session.to_dict()

    result["source_verified"] = True
    result["review_status"] = "Approved"
    result["validation_status"] = "Passed"

    fresh = session.to_dict()

    assert fresh["source_verified"] is False
    assert fresh["review_status"] == "Pending"
    assert fresh["validation_status"] == "Not validated"


def test_exported_audit_record_is_independent():
    session = make_corrected_session()

    before = session.to_dict()

    result = session.to_dict()

    result["corrections"][0]["replacement"] = (
        "Injected replacement"
    )

    result["corrections"][0]["source_verified"] = True

    assert session.to_dict() == before


def test_exported_audit_list_is_independent():
    session = make_corrected_session()

    before = session.to_dict()

    result = session.to_dict()

    result["corrections"].clear()

    assert session.to_dict() == before


def test_session_record_list_is_independent():
    session = make_corrected_session()

    before = session.to_dict()

    records = session.records

    records.clear()

    assert session.to_dict() == before

    assert session.has_corrections


def test_repeated_framework_exports_are_deterministic():
    session = make_corrected_session(
        custom_metadata=make_nested_metadata(),
    )

    first = session.to_dict()
    second = session.to_dict()

    assert first == second

    assert first is not second

    assert first["corrections"] is not (
        second["corrections"]
    )


def test_export_does_not_modify_original_snapshot():
    session = make_corrected_session()

    before = session.original_draft

    session.to_dict()
    session.to_dict()

    assert session.original_draft == before


def test_export_preserves_original_source_metadata():
    session = make_corrected_session()

    original = session.original_draft

    result = session.to_dict()

    fields = (
        "draft_id",
        "question_language",
        "question_type",
        "source_filename",
        "source_sha256",
        "page_number",
        "source_excerpt",
        "extraction_method",
        "rule_id",
        "flags",
        "duplicate_of",
        "status",
        "reuse_status",
        "reviewer_check",
        "reviewer_notes",
    )

    for field in fields:
        assert result[field] == original[field]


def test_framework_export_never_implies_approval():
    session = make_corrected_session()

    result = session.to_dict()

    assert result["source_verified"] is False
    assert result["review_status"] == "Pending"

    assert all(
        record["source_verified"] is False
        for record in result["corrections"]
    )