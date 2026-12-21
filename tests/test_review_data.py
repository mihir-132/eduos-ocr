"""Tests for the read-only review dashboard data layer."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eduos_ocr.review_data import (
    ReviewDataError,
    classify_data_file,
    discover_datasets,
    read_csv_records,
    read_json_data,
    read_jsonl_records,
    resolve_data_path,
)


# ============================================================
# Test helpers
# ============================================================


def write_text(path: Path, content: str) -> Path:
    """Create a temporary UTF-8 test file."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def write_json(path: Path, data) -> Path:
    """Create a temporary JSON test file."""

    return write_text(
        path,
        json.dumps(data, ensure_ascii=False),
    )


# ============================================================
# Dataset discovery
# ============================================================


def test_discover_root_dataset(tmp_path):
    write_text(
        tmp_path / "draft_questions.csv",
        "draft_id,question\nDQ-001,Question\n",
    )

    datasets = discover_datasets(tmp_path)

    assert len(datasets) == 1
    assert datasets[0]["dataset_id"] == "."
    assert "draft_questions.csv" in datasets[0]["files"]


def test_discover_nested_dataset(tmp_path):
    write_text(
        tmp_path / "benchmark_v1" / "draft_questions.csv",
        "draft_id,question\nDQ-001,Question\n",
    )

    datasets = discover_datasets(tmp_path)

    assert len(datasets) == 1
    assert datasets[0]["dataset_id"] == "benchmark_v1"


def test_discover_multiple_datasets(tmp_path):
    for name in ("benchmark_v1", "benchmark_v2"):
        write_text(
            tmp_path / name / "draft_questions.csv",
            "draft_id,question\nDQ-001,Question\n",
        )

    datasets = discover_datasets(tmp_path)

    assert len(datasets) == 2
    assert {
        dataset["dataset_id"]
        for dataset in datasets
    } == {"benchmark_v1", "benchmark_v2"}


def test_discover_ignores_unrelated_files(tmp_path):
    write_text(tmp_path / "notes.txt", "Notes")
    write_text(tmp_path / "unknown.csv", "a,b\n1,2\n")

    assert discover_datasets(tmp_path) == []


def test_discover_ignores_empty_directories(tmp_path):
    (tmp_path / "empty").mkdir()

    assert discover_datasets(tmp_path) == []


def test_discover_missing_root(tmp_path):
    with pytest.raises(ReviewDataError):
        discover_datasets(tmp_path / "missing")


def test_discover_application_dataset(tmp_path):
    write_text(
        tmp_path / "application" / "application_apply.jsonl",
        '{"draft_id":"DQ-001"}\n',
    )

    datasets = discover_datasets(tmp_path)

    assert len(datasets) == 1
    assert datasets[0]["dataset_id"] == "application"
    assert "application_apply.jsonl" in datasets[0]["files"]


def test_discover_deterministic_order(tmp_path):
    for name in ("z_dataset", "a_dataset", "m_dataset"):
        write_text(
            tmp_path / name / "draft_questions.csv",
            "draft_id\nDQ-001\n",
        )

    datasets = discover_datasets(tmp_path)

    assert [
        dataset["dataset_id"]
        for dataset in datasets
    ] == ["a_dataset", "m_dataset", "z_dataset"]


# ============================================================
# File classification
# ============================================================


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("draft_questions.csv", "drafts"),
        ("issues.csv", "issues"),
        ("pages.json", "pages"),
        ("summary.json", "summary"),
        ("run_meta.json", "run_metadata"),
        ("correction_sessions.jsonl", "correction_sessions"),
        ("application_apply.jsonl", "application_apply"),
        ("application_propose.jsonl", "application_propose"),
        (
            "application_verified_without_approval.jsonl",
            "application_verified",
        ),
        ("unknown.csv", None),
    ],
)
def test_classify_data_file(filename, expected):
    assert classify_data_file(filename) == expected


# ============================================================
# Secure file access
# ============================================================


def test_resolve_existing_file(tmp_path):
    path = write_text(
        tmp_path / "draft_questions.csv",
        "draft_id\nDQ-001\n",
    )

    resolved = resolve_data_path(
        tmp_path,
        "draft_questions.csv",
    )

    assert resolved == path.resolve()


def test_resolve_nested_file(tmp_path):
    path = write_text(
        tmp_path / "benchmark" / "draft_questions.csv",
        "draft_id\nDQ-001\n",
    )

    resolved = resolve_data_path(
        tmp_path,
        "benchmark/draft_questions.csv",
    )

    assert resolved == path.resolve()


def test_resolve_rejects_missing_file(tmp_path):
    with pytest.raises(ReviewDataError):
        resolve_data_path(tmp_path, "missing.csv")


def test_resolve_rejects_directory(tmp_path):
    (tmp_path / "directory").mkdir()

    with pytest.raises(ReviewDataError):
        resolve_data_path(tmp_path, "directory")


def test_resolve_rejects_absolute_path(tmp_path):
    path = write_text(
        tmp_path / "draft_questions.csv",
        "draft_id\nDQ-001\n",
    )

    with pytest.raises(ReviewDataError):
        resolve_data_path(tmp_path, str(path.resolve()))


def test_resolve_rejects_parent_traversal(tmp_path):
    root = tmp_path / "datasets"
    root.mkdir()

    write_text(
        tmp_path / "outside.csv",
        "secret\nvalue\n",
    )

    with pytest.raises(ReviewDataError):
        resolve_data_path(root, "../outside.csv")


def test_resolve_rejects_windows_parent_traversal(tmp_path):
    root = tmp_path / "datasets"
    root.mkdir()

    write_text(
        tmp_path / "outside.csv",
        "secret\nvalue\n",
    )

    with pytest.raises(ReviewDataError):
        resolve_data_path(root, "..\\outside.csv")


def test_resolve_rejects_empty_path(tmp_path):
    with pytest.raises(ReviewDataError):
        resolve_data_path(tmp_path, "")


def test_resolve_rejects_external_symlink(tmp_path):
    root = tmp_path / "datasets"
    root.mkdir()

    outside = write_text(
        tmp_path / "outside.csv",
        "secret\nvalue\n",
    )

    link = root / "draft_questions.csv"

    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip(
            "Symbolic link creation is unavailable."
        )

    with pytest.raises(ReviewDataError):
        resolve_data_path(root, "draft_questions.csv")


# ============================================================
# Strict CSV parsing
# ============================================================


def test_read_csv_valid_records(tmp_path):
    path = write_text(
        tmp_path / "drafts.csv",
        "draft_id,question\nDQ-001,Question\n",
    )

    assert read_csv_records(path) == [
        {
            "draft_id": "DQ-001",
            "question": "Question",
        }
    ]


def test_read_csv_preserves_unicode(tmp_path):
    path = write_text(
        tmp_path / "drafts.csv",
        "question,answer\n"
        "પાણી શું છે?,H₂O\n"
        "पानी क्या है?,Water\n",
    )

    rows = read_csv_records(path)

    assert rows[0]["question"] == "પાણી શું છે?"
    assert rows[0]["answer"] == "H₂O"
    assert rows[1]["question"] == "पानी क्या है?"


def test_read_csv_supports_utf8_bom(tmp_path):
    path = tmp_path / "drafts.csv"

    path.write_text(
        "draft_id,question\nDQ-001,Question\n",
        encoding="utf-8-sig",
    )

    rows = read_csv_records(path)

    assert rows[0]["draft_id"] == "DQ-001"


def test_read_csv_header_only(tmp_path):
    path = write_text(
        tmp_path / "drafts.csv",
        "draft_id,question\n",
    )

    assert read_csv_records(path) == []


def test_read_csv_rejects_empty_file(tmp_path):
    path = write_text(tmp_path / "drafts.csv", "")

    with pytest.raises(ReviewDataError):
        read_csv_records(path)


def test_read_csv_rejects_duplicate_headers(tmp_path):
    path = write_text(
        tmp_path / "drafts.csv",
        "draft_id,draft_id\nDQ-001,DQ-002\n",
    )

    with pytest.raises(ReviewDataError):
        read_csv_records(path)


def test_read_csv_rejects_blank_header(tmp_path):
    path = write_text(
        tmp_path / "drafts.csv",
        "draft_id, \nDQ-001,Question\n",
    )

    with pytest.raises(ReviewDataError):
        read_csv_records(path)


def test_read_csv_rejects_missing_values(tmp_path):
    path = write_text(
        tmp_path / "drafts.csv",
        "draft_id,question\nDQ-001\n",
    )

    with pytest.raises(ReviewDataError):
        read_csv_records(path)


def test_read_csv_rejects_extra_values(tmp_path):
    path = write_text(
        tmp_path / "drafts.csv",
        "draft_id,question\nDQ-001,Question,Extra\n",
    )

    with pytest.raises(ReviewDataError):
        read_csv_records(path)


def test_read_csv_rejects_unclosed_quote(tmp_path):
    path = write_text(
        tmp_path / "drafts.csv",
        'draft_id,question\nDQ-001,"Unclosed\n',
    )

    with pytest.raises(ReviewDataError):
        read_csv_records(path)


# ============================================================
# Strict JSON parsing
# ============================================================


def test_read_json_object(tmp_path):
    path = write_json(
        tmp_path / "summary.json",
        {"total_drafts": 225},
    )

    assert read_json_data(path) == {
        "total_drafts": 225
    }


def test_read_json_array(tmp_path):
    data = [
        {"page_number": 1},
        {"page_number": 2},
    ]

    path = write_json(
        tmp_path / "pages.json",
        data,
    )

    assert read_json_data(path) == data


def test_read_json_preserves_unicode(tmp_path):
    data = {
        "gujarati": "ગુજરાતી",
        "hindi": "हिन्दी",
        "scientific": "CH₃, α, β, π",
    }

    path = write_json(
        tmp_path / "data.json",
        data,
    )

    assert read_json_data(path) == data


def test_read_json_supports_utf8_bom(tmp_path):
    path = tmp_path / "data.json"

    path.write_text(
        '{"source_verified": false}',
        encoding="utf-8-sig",
    )

    assert read_json_data(path) == {
        "source_verified": False
    }


def test_read_json_rejects_malformed_data(tmp_path):
    path = write_text(
        tmp_path / "data.json",
        '{"draft_id":',
    )

    with pytest.raises(ReviewDataError):
        read_json_data(path)


def test_read_json_rejects_duplicate_keys(tmp_path):
    path = write_text(
        tmp_path / "data.json",
        '{"source_verified":false,"source_verified":true}',
    )

    with pytest.raises(ReviewDataError):
        read_json_data(path)


def test_read_json_rejects_nested_duplicate_keys(tmp_path):
    path = write_text(
        tmp_path / "data.json",
        '{"approval":{"status":"Pending","status":"Approved"}}',
    )

    with pytest.raises(ReviewDataError):
        read_json_data(path)


def test_read_json_rejects_nonfinite_number(tmp_path):
    path = write_text(
        tmp_path / "data.json",
        '{"confidence":NaN}',
    )

    with pytest.raises(ReviewDataError):
        read_json_data(path)


def test_read_json_rejects_missing_file(tmp_path):
    with pytest.raises(ReviewDataError):
        read_json_data(tmp_path / "missing.json")


# ============================================================
# Strict JSONL parsing
# ============================================================


def test_read_jsonl_valid_records(tmp_path):
    path = write_text(
        tmp_path / "records.jsonl",
        '{"draft_id":"DQ-001"}\n'
        '{"draft_id":"DQ-002"}\n',
    )

    assert read_jsonl_records(path) == [
        {"draft_id": "DQ-001"},
        {"draft_id": "DQ-002"},
    ]


def test_read_jsonl_preserves_unicode(tmp_path):
    path = write_text(
        tmp_path / "records.jsonl",
        '{"question":"ગુજરાતી","answer":"SOCl₂"}\n'
        '{"question":"हिन्दी","answer":"α"}\n',
    )

    rows = read_jsonl_records(path)

    assert rows[0]["question"] == "ગુજરાતી"
    assert rows[0]["answer"] == "SOCl₂"
    assert rows[1]["question"] == "हिन्दी"
    assert rows[1]["answer"] == "α"


def test_read_jsonl_preserves_boolean_types(tmp_path):
    path = write_text(
        tmp_path / "records.jsonl",
        '{"source_verified":false}\n'
        '{"source_verified":true}\n',
    )

    rows = read_jsonl_records(path)

    assert rows[0]["source_verified"] is False
    assert rows[1]["source_verified"] is True


def test_read_jsonl_supports_utf8_bom(tmp_path):
    path = tmp_path / "records.jsonl"

    path.write_text(
        '{"draft_id":"DQ-001"}\n',
        encoding="utf-8-sig",
    )

    assert read_jsonl_records(path) == [
        {"draft_id": "DQ-001"}
    ]


def test_read_jsonl_empty_file(tmp_path):
    path = write_text(
        tmp_path / "records.jsonl",
        "",
    )

    assert read_jsonl_records(path) == []


def test_read_jsonl_rejects_malformed_record(tmp_path):
    path = write_text(
        tmp_path / "records.jsonl",
        '{"draft_id":"DQ-001"}\n'
        '{"draft_id":\n',
    )

    with pytest.raises(ReviewDataError):
        read_jsonl_records(path)


def test_read_jsonl_rejects_non_object_record(tmp_path):
    path = write_text(
        tmp_path / "records.jsonl",
        '["DQ-001","DQ-002"]\n',
    )

    with pytest.raises(ReviewDataError):
        read_jsonl_records(path)


def test_read_jsonl_rejects_duplicate_keys(tmp_path):
    path = write_text(
        tmp_path / "records.jsonl",
        '{"source_verified":false,"source_verified":true}\n',
    )

    with pytest.raises(ReviewDataError):
        read_jsonl_records(path)


def test_read_jsonl_rejects_nonfinite_number(tmp_path):
    path = write_text(
        tmp_path / "records.jsonl",
        '{"confidence":Infinity}\n',
    )

    with pytest.raises(ReviewDataError):
        read_jsonl_records(path)

# ============================================================
# Record normalization tests
# ============================================================


from eduos_ocr.review_data import (
    normalize_boolean,
    normalize_flags,
    normalize_page_number,
)


# ============================================================
# Boolean normalization
# ============================================================


@pytest.mark.parametrize(
    "value,expected",
    [
        (True, True),
        (False, False),
        ("Yes", True),
        ("No", False),
        ("yes", True),
        ("no", False),
        ("TRUE", True),
        ("FALSE", False),
        ("true", True),
        ("false", False),
        ("1", True),
        ("0", False),
        ("  Yes  ", True),
        ("  No  ", False),
        (None, None),
        ("", None),
        ("   ", None),
        ("Unknown", None),
        ("unknown", None),
        ("Pending", None),
        ("pending", None),
    ],
)
def test_normalize_boolean_valid_values(
    value,
    expected,
):
    assert normalize_boolean(value) is expected


@pytest.mark.parametrize(
    "value",
    [
        1,
        0,
        2,
        -1,
        1.0,
        0.0,
        [],
        {},
        ["Yes"],
        "maybe",
        "verified",
        "approved",
        "invalid",
    ],
)
def test_normalize_boolean_rejects_invalid_values(
    value,
):
    with pytest.raises(ReviewDataError):
        normalize_boolean(value)


def test_normalize_boolean_no_is_not_true():
    assert normalize_boolean("No") is False


def test_normalize_boolean_pending_is_not_verified():
    assert normalize_boolean("Pending") is None


def test_normalize_boolean_missing_is_not_false():
    assert normalize_boolean(None) is None


# ============================================================
# Flag normalization
# ============================================================


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, []),
        ("", []),
        ("   ", []),
        ([], []),
        ("weak_pattern", ["weak_pattern"]),
        (
            "weak_pattern;ocr_noise",
            ["weak_pattern", "ocr_noise"],
        ),
        (
            ["weak_pattern", "ocr_noise"],
            ["weak_pattern", "ocr_noise"],
        ),
        (
            " weak_pattern ; ocr_noise ",
            ["weak_pattern", "ocr_noise"],
        ),
        (
            "weak_pattern;;ocr_noise;",
            ["weak_pattern", "ocr_noise"],
        ),
        (
            "weak_pattern;weak_pattern;ocr_noise",
            ["weak_pattern", "ocr_noise"],
        ),
        (
            ["weak_pattern", "weak_pattern", "ocr_noise"],
            ["weak_pattern", "ocr_noise"],
        ),
        (
            [" weak_pattern ", " ", "ocr_noise"],
            ["weak_pattern", "ocr_noise"],
        ),
        (
            "ગુજરાતી;हिन्दी;scientific_π",
            ["ગુજરાતી", "हिन्दी", "scientific_π"],
        ),
        (
            "unknown_future_flag",
            ["unknown_future_flag"],
        ),
        (
            ["z_flag", "a_flag", "z_flag"],
            ["z_flag", "a_flag"],
        ),
    ],
)
def test_normalize_flags_valid_values(
    value,
    expected,
):
    assert normalize_flags(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        True,
        False,
        1,
        0,
        1.5,
        {},
        {"flag": "weak_pattern"},
        [1],
        [None],
        [True],
        [["weak_pattern"]],
        ["weak_pattern", 2],
    ],
)
def test_normalize_flags_rejects_invalid_values(
    value,
):
    with pytest.raises(ReviewDataError):
        normalize_flags(value)


def test_normalize_flags_preserves_original_list():
    original = [
        " weak_pattern ",
        "weak_pattern",
        "ocr_noise",
    ]

    expected_original = original.copy()

    normalized = normalize_flags(original)

    assert normalized == [
        "weak_pattern",
        "ocr_noise",
    ]

    assert original == expected_original


def test_normalize_flags_returns_independent_list():
    original = ["weak_pattern"]

    normalized = normalize_flags(original)

    normalized.append("ocr_noise")

    assert original == ["weak_pattern"]


def test_normalize_flags_preserves_case():
    assert normalize_flags(
        ["FLAG_A", "flag_a"]
    ) == [
        "FLAG_A",
        "flag_a",
    ]


# ============================================================
# Physical page number normalization
# ============================================================


@pytest.mark.parametrize(
    "value,expected",
    [
        (1, 1),
        (63, 63),
        (224, 224),
        ("1", 1),
        ("63", 63),
        ("224", 224),
        (" 63 ", 63),
        ("001", 1),
        ("00063", 63),
    ],
)
def test_normalize_page_number_valid_values(
    value,
    expected,
):
    result = normalize_page_number(value)

    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    "value",
    [
        True,
        False,
        None,
        "",
        " ",
        0,
        "0",
        -1,
        "-1",
        1.0,
        63.0,
        1.5,
        "1.0",
        "63.0",
        "1.5",
        "page 63",
        "NaN",
        "Infinity",
        [],
        {},
        "+1",
        "1_000",
        "1e2",
        "૬૩",
        "६३",
    ],
)
def test_normalize_page_number_rejects_invalid_values(
    value,
):
    with pytest.raises(ReviewDataError):
        normalize_page_number(value)


@pytest.mark.parametrize(
    "value",
    [
        0,
        "0",
        "000",
        " 0 ",
    ],
)
def test_normalize_page_number_allows_zero_explicitly(
    value,
):
    result = normalize_page_number(
        value,
        allow_zero=True,
    )

    assert result == 0
    assert type(result) is int


def test_normalize_page_number_allows_positive_with_zero_option():
    assert normalize_page_number(
        "63",
        allow_zero=True,
    ) == 63


@pytest.mark.parametrize(
    "value",
    [
        -1,
        "-1",
        True,
        False,
        None,
        "",
        0.0,
    ],
)
def test_normalize_page_number_zero_option_remains_strict(
    value,
):
    with pytest.raises(ReviewDataError):
        normalize_page_number(
            value,
            allow_zero=True,
        )

# ============================================================
# Draft record validation and normalization tests
# ============================================================

from copy import deepcopy

from eduos_ocr.review_data import (
    normalize_draft_record,
    validate_draft_records,
)


def _make_review_draft(**overrides):
    """Create an independent, structurally valid draft."""

    draft = {
        "draft_id": "DQ-TEST000001",
        "status": "Draft",
        "reuse_status": "Unknown",
        "question_language": "guj",
        "question_type": "reason",
        "question": "Explain the O-H bond.",
        "answer": "The bond is polar.",
        "source_filename": "chemistry.pdf",
        "source_sha256": "a" * 64,
        "page_number": "63",
        "extraction_method": "ocr_tesserocr",
        "rule_id": "gu_reason_tethi",
        "flags": "weak_pattern;ocr_noise",
        "duplicate_of": "",
        "source_excerpt": "The O-H bond is polar.",
        "reviewer_check": "Pending",
        "reviewer_notes": "",
    }

    draft.update(overrides)

    return draft


# ============================================================
# Valid draft collections
# ============================================================


def test_validate_draft_records_single_record():

    records = [_make_review_draft()]

    validate_draft_records(records)


def test_validate_draft_records_multiple_records():

    records = [
        _make_review_draft(
            draft_id="DQ-TEST000001",
        ),
        _make_review_draft(
            draft_id="DQ-TEST000002",
        ),
        _make_review_draft(
            draft_id="DQ-TEST000003",
        ),
    ]

    validate_draft_records(records)


def test_validate_draft_records_empty_collection():

    validate_draft_records([])


@pytest.mark.parametrize(
    "language",
    [
        "eng",
        "hin",
        "guj",
    ],
)
def test_validate_draft_records_supported_languages(
    language,
):

    records = [
        _make_review_draft(
            question_language=language,
        )
    ]

    validate_draft_records(records)


@pytest.mark.parametrize(
    "question_type",
    [
        "definition",
        "reason",
        "qa",
        "future_question_type",
    ],
)
def test_validate_draft_records_extensible_question_types(
    question_type,
):

    records = [
        _make_review_draft(
            question_type=question_type,
        )
    ]

    validate_draft_records(records)


def test_validate_draft_records_allows_empty_content():

    records = [
        _make_review_draft(
            question="",
            answer="",
            source_excerpt="",
        )
    ]

    validate_draft_records(records)


def test_validate_draft_records_allows_additional_fields():

    records = [
        _make_review_draft(
            future_metadata={
                "version": 2,
                "notes": ["preserve this"],
            }
        )
    ]

    validate_draft_records(records)


def test_validate_draft_records_preserves_original_data():

    records = [
        _make_review_draft(),
        _make_review_draft(
            draft_id="DQ-TEST000002",
            flags=["ocr_noise", "ocr_noise"],
        ),
    ]

    original = deepcopy(records)

    validate_draft_records(records)

    assert records == original


# ============================================================
# Required draft fields
# ============================================================


@pytest.mark.parametrize(
    "missing_field",
    [
        "draft_id",
        "status",
        "reuse_status",
        "question_language",
        "question_type",
        "question",
        "answer",
        "source_filename",
        "source_sha256",
        "page_number",
        "extraction_method",
        "rule_id",
        "flags",
        "duplicate_of",
        "source_excerpt",
        "reviewer_check",
        "reviewer_notes",
    ],
)
def test_validate_draft_records_rejects_missing_fields(
    missing_field,
):

    draft = _make_review_draft()

    del draft[missing_field]

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


# ============================================================
# Invalid collection and record representations
# ============================================================


@pytest.mark.parametrize(
    "records",
    [
        None,
        True,
        False,
        1,
        "draft",
        {},
        (),
    ],
)
def test_validate_draft_records_rejects_invalid_collection(
    records,
):

    with pytest.raises(ReviewDataError):
        validate_draft_records(records)


@pytest.mark.parametrize(
    "record",
    [
        None,
        True,
        1,
        "draft",
        [],
    ],
)
def test_validate_draft_records_rejects_non_object_record(
    record,
):

    with pytest.raises(ReviewDataError):
        validate_draft_records([record])


# ============================================================
# Draft identity validation
# ============================================================


@pytest.mark.parametrize(
    "draft_id",
    [
        "",
        " ",
        None,
        True,
        123,
        [],
        {},
    ],
)
def test_validate_draft_records_rejects_invalid_identity(
    draft_id,
):

    draft = _make_review_draft(
        draft_id=draft_id,
    )

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


def test_validate_draft_records_rejects_duplicate_identity():

    records = [
        _make_review_draft(),
        _make_review_draft(
            question="A different question.",
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_draft_records(records)


def test_validate_draft_records_allows_same_source_page():

    records = [
        _make_review_draft(
            draft_id="DQ-TEST000001",
        ),
        _make_review_draft(
            draft_id="DQ-TEST000002",
        ),
    ]

    validate_draft_records(records)


def test_validate_draft_records_allows_repeated_content():

    records = [
        _make_review_draft(
            draft_id="DQ-TEST000001",
        ),
        _make_review_draft(
            draft_id="DQ-TEST000002",
        ),
    ]

    validate_draft_records(records)


# ============================================================
# Language and question type validation
# ============================================================


@pytest.mark.parametrize(
    "language",
    [
        "",
        " ",
        "unknown",
        "fra",
        "GUJ",
        "guj+eng",
        None,
        True,
        1,
    ],
)
def test_validate_draft_records_rejects_invalid_language(
    language,
):

    draft = _make_review_draft(
        question_language=language,
    )

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


@pytest.mark.parametrize(
    "question_type",
    [
        "",
        " ",
        None,
        True,
        1,
        [],
    ],
)
def test_validate_draft_records_rejects_invalid_question_type(
    question_type,
):

    draft = _make_review_draft(
        question_type=question_type,
    )

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


# ============================================================
# Text field validation
# ============================================================


@pytest.mark.parametrize(
    "field",
    [
        "status",
        "reuse_status",
        "question",
        "answer",
        "source_filename",
        "source_sha256",
        "extraction_method",
        "rule_id",
        "duplicate_of",
        "source_excerpt",
        "reviewer_check",
        "reviewer_notes",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        True,
        123,
        [],
        {},
    ],
)
def test_validate_draft_records_rejects_invalid_text_fields(
    field,
    invalid_value,
):

    draft = _make_review_draft(
        **{field: invalid_value}
    )

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


@pytest.mark.parametrize(
    "field",
    [
        "status",
        "reuse_status",
        "source_filename",
        "extraction_method",
        "rule_id",
        "reviewer_check",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        "",
        " ",
    ],
)
def test_validate_draft_records_rejects_blank_metadata(
    field,
    invalid_value,
):

    draft = _make_review_draft(
        **{field: invalid_value}
    )

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


# ============================================================
# Source fingerprint validation
# ============================================================


@pytest.mark.parametrize(
    "source_hash",
    [
        "",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        " " + "a" * 64,
        "a" * 64 + " ",
        "a" * 32 + "-" + "a" * 31,
    ],
)
def test_validate_draft_records_rejects_invalid_source_hash(
    source_hash,
):

    draft = _make_review_draft(
        source_sha256=source_hash,
    )

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


@pytest.mark.parametrize(
    "source_hash",
    [
        "a" * 64,
        "A" * 64,
        "0123456789abcdef" * 4,
    ],
)
def test_validate_draft_records_accepts_valid_source_hash(
    source_hash,
):

    draft = _make_review_draft(
        source_sha256=source_hash,
    )

    validate_draft_records([draft])


# ============================================================
# Page number validation
# ============================================================


@pytest.mark.parametrize(
    "page_number",
    [
        0,
        "0",
        -1,
        "-1",
        True,
        False,
        None,
        "",
        63.0,
        "63.0",
    ],
)
def test_validate_draft_records_rejects_invalid_page_number(
    page_number,
):

    draft = _make_review_draft(
        page_number=page_number,
    )

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


# ============================================================
# Flag validation
# ============================================================


@pytest.mark.parametrize(
    "flags",
    [
        True,
        123,
        1.5,
        {},
        [None],
        [True],
        ["ocr_noise", 1],
    ],
)
def test_validate_draft_records_rejects_invalid_flags(
    flags,
):

    draft = _make_review_draft(
        flags=flags,
    )

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


# ============================================================
# Draft record normalization
# ============================================================


def test_normalize_draft_record_returns_dictionary():

    normalized = normalize_draft_record(
        _make_review_draft()
    )

    assert isinstance(normalized, dict)


def test_normalize_draft_record_converts_page_number():

    draft = _make_review_draft(
        page_number="0063",
    )

    normalized = normalize_draft_record(draft)

    assert normalized["page_number"] == 63

    assert type(normalized["page_number"]) is int


def test_normalize_draft_record_converts_flags():

    draft = _make_review_draft(
        flags=" weak_pattern;ocr_noise;weak_pattern; ",
    )

    normalized = normalize_draft_record(draft)

    assert normalized["flags"] == [
        "weak_pattern",
        "ocr_noise",
    ]


def test_normalize_draft_record_normalizes_source_hash():

    draft = _make_review_draft(
        source_sha256="A" * 64,
    )

    normalized = normalize_draft_record(draft)

    assert normalized["source_sha256"] == "a" * 64


@pytest.mark.parametrize(
    "source_verified, expected",
    [
        ("Yes", True),
        ("No", False),
        ("Unknown", None),
        ("Pending", None),
        (True, True),
        (False, False),
        (None, None),
    ],
)
def test_normalize_draft_record_optional_verification(
    source_verified,
    expected,
):

    draft = _make_review_draft(
        source_verified=source_verified,
    )

    normalized = normalize_draft_record(draft)

    assert normalized["source_verified"] is expected


def test_normalize_draft_record_rejects_invalid_verification():

    draft = _make_review_draft(
        source_verified="Approved",
    )

    with pytest.raises(ReviewDataError):
        normalize_draft_record(draft)


def test_validate_draft_records_rejects_invalid_verification():

    draft = _make_review_draft(
        source_verified="Approved",
    )

    with pytest.raises(ReviewDataError):
        validate_draft_records([draft])


def test_normalize_draft_record_does_not_invent_verification():

    draft = _make_review_draft(
        reviewer_check="Reviewed",
    )

    normalized = normalize_draft_record(draft)

    assert "source_verified" not in normalized


def test_normalize_draft_record_preserves_original():

    draft = _make_review_draft(
        page_number="0063",
        flags=["ocr_noise", "ocr_noise"],
        source_verified="No",
    )

    original = deepcopy(draft)

    normalize_draft_record(draft)

    assert draft == original


def test_normalize_draft_record_returns_independent_object():

    draft = _make_review_draft(
        flags=["ocr_noise"],
    )

    normalized = normalize_draft_record(draft)

    assert normalized is not draft

    assert normalized["flags"] is not draft["flags"]

    normalized["flags"].append("new_flag")

    assert draft["flags"] == ["ocr_noise"]


def test_normalize_draft_record_preserves_extra_fields():

    draft = _make_review_draft(
        future_metadata={
            "version": 2,
            "notes": ["original note"],
        }
    )

    normalized = normalize_draft_record(draft)

    assert (
        normalized["future_metadata"]
        == draft["future_metadata"]
    )

    normalized["future_metadata"]["notes"].append(
        "new note"
    )

    assert draft["future_metadata"]["notes"] == [
        "original note",
    ]


def test_normalize_draft_record_preserves_all_original_keys():

    draft = _make_review_draft()

    normalized = normalize_draft_record(draft)

    assert set(normalized) == set(draft)


def test_normalize_draft_record_preserves_multilingual_text():

    draft = _make_review_draft(
        question="O-H બંધની ધ્રુવીયતા સમજાવો.",
        answer="ऑक्सीजन पर इलेक्ट्रॉन घनत्व अधिक है।",
        source_excerpt="CH₃, C₂H₅, π, α, β",
        reviewer_notes="મૂળ લખાણ તપાસવું.",
    )

    normalized = normalize_draft_record(draft)

    for field in (
        "question",
        "answer",
        "source_excerpt",
        "reviewer_notes",
    ):
        assert normalized[field] == draft[field]


def test_normalize_draft_record_preserves_text_whitespace():

    draft = _make_review_draft(
        question="  Explain the bond.\n",
        answer="\nThe bond is polar.  ",
    )

    normalized = normalize_draft_record(draft)

    assert normalized["question"] == draft["question"]

    assert normalized["answer"] == draft["answer"]


def test_normalize_draft_record_preserves_review_status():

    draft = _make_review_draft(
        status="Draft",
        reuse_status="Unknown",
        reviewer_check="Reviewed",
        reviewer_notes="Manual inspection required.",
    )

    normalized = normalize_draft_record(draft)

    for field in (
        "status",
        "reuse_status",
        "reviewer_check",
        "reviewer_notes",
    ):
        assert normalized[field] == draft[field]


def test_normalize_draft_record_rejects_invalid_record():

    draft = _make_review_draft(
        page_number=True,
    )

    with pytest.raises(ReviewDataError):
        normalize_draft_record(draft)


def test_normalize_draft_record_is_idempotent():

    draft = _make_review_draft(
        page_number="0063",
        flags="ocr_noise;ocr_noise",
        source_sha256="A" * 64,
        source_verified="No",
    )

    first = normalize_draft_record(draft)

    second = normalize_draft_record(first)

    assert second == first

# ============================================================
# Correction session validation and normalization tests
# ============================================================

from eduos_ocr.correction import CorrectionSession

from eduos_ocr.review_data import (
    validate_correction_record,
    replay_correction_history,
    validate_correction_session,
    normalize_correction_session,
    validate_correction_sessions,
)


# ============================================================
# Correction session test fixtures
# ============================================================


def _make_review_correction_session(
    *,
    with_corrections=True,
    **overrides,
):
    """Create a genuine correction framework export."""

    draft = _make_review_draft(
        question="0-11 bond and CH,",
        answer="The 0-11 bond is polar.",
    )

    session = CorrectionSession(draft)

    if with_corrections:

        session.propose_at(
            field="question",
            start_offset=0,
            end_offset=4,
            original="0-11",
            replacement="O-H",
            correction_type="scientific_notation",
            method="rule",
            reason="Correct O-H bond notation.",
        )

        # The first correction changes the text length.
        # The second offset refers to the evolving text.
        start = session.corrected_question.index("CH,")

        session.propose_at(
            field="question",
            start_offset=start,
            end_offset=start + 3,
            original="CH,",
            replacement="CH₃",
            correction_type="scientific_notation",
            method="rule",
            reason="Correct methyl group notation.",
        )

        start = session.corrected_answer.index("0-11")

        session.propose_at(
            field="answer",
            start_offset=start,
            end_offset=start + 4,
            original="0-11",
            replacement="O-H",
            correction_type="scientific_notation",
            method="rule",
            reason="Correct O-H bond notation.",
        )

    result = session.to_dict()

    result.update(overrides)

    return result


def _make_review_correction_record(**overrides):
    """Create an independent valid correction record."""

    record = deepcopy(
        _make_review_correction_session()["corrections"][0]
    )

    record.update(overrides)

    return record


# ============================================================
# Valid individual correction records
# ============================================================


def test_validate_correction_record_valid():

    record = _make_review_correction_record()

    validate_correction_record(record)


def test_validate_correction_record_preserves_original():

    record = _make_review_correction_record()

    original = deepcopy(record)

    validate_correction_record(record)

    assert record == original


def test_validate_correction_record_allows_extra_metadata():

    record = _make_review_correction_record(
        future_metadata={"version": 2},
    )

    validate_correction_record(record)


@pytest.mark.parametrize(
    "field",
    ["question", "answer"],
)
def test_validate_correction_record_supported_fields(field):

    record = _make_review_correction_record(
        field=field,
    )

    validate_correction_record(record)


# ============================================================
# Required correction record fields
# ============================================================


@pytest.mark.parametrize(
    "missing_field",
    [
        "field",
        "original",
        "replacement",
        "correction_type",
        "method",
        "reason",
        "sequence",
        "start_offset",
        "end_offset",
        "source_verified",
    ],
)
def test_validate_correction_record_missing_fields(
    missing_field,
):

    record = _make_review_correction_record()

    del record[missing_field]

    with pytest.raises(ReviewDataError):
        validate_correction_record(record)


@pytest.mark.parametrize(
    "record",
    [None, True, 1, "correction", [], ()],
)
def test_validate_correction_record_invalid_object(record):

    with pytest.raises(ReviewDataError):
        validate_correction_record(record)


# ============================================================
# Correction text and field validation
# ============================================================


@pytest.mark.parametrize(
    "field",
    [
        "",
        " ",
        "source_excerpt",
        "source_filename",
        "flags",
        None,
        True,
        1,
        [],
    ],
)
def test_validate_correction_record_invalid_field(field):

    record = _make_review_correction_record(
        field=field,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_record(record)


@pytest.mark.parametrize(
    "field",
    [
        "original",
        "replacement",
        "correction_type",
        "method",
        "reason",
    ],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", None, True, 1, [], {}],
)
def test_validate_correction_record_invalid_text(
    field,
    value,
):

    record = _make_review_correction_record(
        **{field: value}
    )

    with pytest.raises(ReviewDataError):
        validate_correction_record(record)


def test_validate_correction_record_identical_replacement():

    record = _make_review_correction_record(
        replacement="0-11",
    )

    with pytest.raises(ReviewDataError):
        validate_correction_record(record)


def test_validate_correction_record_extensible_metadata():

    record = _make_review_correction_record(
        correction_type="future_correction_type",
        method="future_method",
    )

    validate_correction_record(record)


# ============================================================
# Correction sequence and offset validation
# ============================================================


@pytest.mark.parametrize(
    "sequence",
    [0, -1, True, False, "1", 1.0, None, []],
)
def test_validate_correction_record_invalid_sequence(
    sequence,
):

    record = _make_review_correction_record(
        sequence=sequence,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_record(record)


@pytest.mark.parametrize(
    "field",
    ["start_offset", "end_offset"],
)
@pytest.mark.parametrize(
    "value",
    [-1, True, False, "4", 4.0, None, []],
)
def test_validate_correction_record_invalid_offset_type(
    field,
    value,
):

    record = _make_review_correction_record(
        **{field: value}
    )

    with pytest.raises(ReviewDataError):
        validate_correction_record(record)


@pytest.mark.parametrize(
    "start_offset,end_offset",
    [
        (0, 0),
        (4, 0),
        (4, 4),
        (0, 3),
        (0, 5),
    ],
)
def test_validate_correction_record_invalid_span(
    start_offset,
    end_offset,
):

    record = _make_review_correction_record(
        start_offset=start_offset,
        end_offset=end_offset,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_record(record)


# ============================================================
# Correction verification metadata
# ============================================================


@pytest.mark.parametrize(
    "source_verified",
    [True, False],
)
def test_validate_correction_record_native_boolean(
    source_verified,
):

    record = _make_review_correction_record(
        source_verified=source_verified,
    )

    validate_correction_record(record)


@pytest.mark.parametrize(
    "source_verified",
    [
        "Yes",
        "No",
        "True",
        "False",
        "Unknown",
        None,
        0,
        1,
        [],
    ],
)
def test_validate_correction_record_invalid_verification(
    source_verified,
):

    record = _make_review_correction_record(
        source_verified=source_verified,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_record(record)


# ============================================================
# Sequential correction history replay
# ============================================================


def test_replay_correction_history_valid():

    session = _make_review_correction_session()

    question, answer = replay_correction_history(
        session["original_question"],
        session["original_answer"],
        session["corrections"],
    )

    assert question == "O-H bond and CH₃"

    assert answer == "The O-H bond is polar."

    assert question == session["corrected_question"]

    assert answer == session["corrected_answer"]


def test_replay_correction_history_empty():

    question, answer = replay_correction_history(
        "Original question",
        "Original answer",
        [],
    )

    assert question == "Original question"

    assert answer == "Original answer"


def test_replay_correction_history_preserves_input():

    session = _make_review_correction_session()

    original = deepcopy(session)

    replay_correction_history(
        session["original_question"],
        session["original_answer"],
        session["corrections"],
    )

    assert session == original


def test_replay_correction_history_unicode_offsets():

    question = "ગુજરાતી 0-11 અને CH,"

    answer = "हिंदी उत्तर π α β"

    start = question.index("0-11")

    correction = _make_review_correction_record(
        start_offset=start,
        end_offset=start + 4,
    )

    result_question, result_answer = (
        replay_correction_history(
            question,
            answer,
            [correction],
        )
    )

    assert result_question == "ગુજરાતી O-H અને CH,"

    assert result_answer == answer


@pytest.mark.parametrize(
    "sequence",
    [2, 3, 10],
)
def test_replay_correction_history_invalid_first_sequence(
    sequence,
):

    session = _make_review_correction_session()

    session["corrections"][0]["sequence"] = sequence

    with pytest.raises(ReviewDataError):

        replay_correction_history(
            session["original_question"],
            session["original_answer"],
            session["corrections"],
        )


def test_replay_correction_history_duplicate_sequence():

    session = _make_review_correction_session()

    session["corrections"][1]["sequence"] = 1

    with pytest.raises(ReviewDataError):

        replay_correction_history(
            session["original_question"],
            session["original_answer"],
            session["corrections"],
        )


def test_replay_correction_history_reordered_records():

    session = _make_review_correction_session()

    session["corrections"].reverse()

    with pytest.raises(ReviewDataError):

        replay_correction_history(
            session["original_question"],
            session["original_answer"],
            session["corrections"],
        )


def test_replay_correction_history_out_of_range():

    correction = _make_review_correction_record(
        start_offset=100,
        end_offset=104,
    )

    with pytest.raises(ReviewDataError):

        replay_correction_history(
            "0-11 bond",
            "Original answer",
            [correction],
        )


def test_replay_correction_history_expression_mismatch():

    correction = _make_review_correction_record(
        original="ABCD",
    )

    with pytest.raises(ReviewDataError):

        replay_correction_history(
            "0-11 bond",
            "Original answer",
            [correction],
        )


def test_replay_correction_history_stale_offsets():

    session = _make_review_correction_session()

    correction = session["corrections"][1]

    # Incorrectly calculate the second correction offset
    # using the original rather than evolving question.
    start = session["original_question"].index("CH,")

    correction["start_offset"] = start

    correction["end_offset"] = start + 3

    with pytest.raises(ReviewDataError):

        replay_correction_history(
            session["original_question"],
            session["original_answer"],
            session["corrections"],
        )


@pytest.mark.parametrize(
    "corrections",
    [None, True, 1, {}, "corrections", ()],
)
def test_replay_correction_history_invalid_collection(
    corrections,
):

    with pytest.raises(ReviewDataError):

        replay_correction_history(
            "Original question",
            "Original answer",
            corrections,
        )


@pytest.mark.parametrize(
    "question,answer",
    [
        (None, "answer"),
        ("question", None),
        (True, "answer"),
        ("question", 1),
        ([], "answer"),
    ],
)
def test_replay_correction_history_invalid_content(
    question,
    answer,
):

    with pytest.raises(ReviewDataError):

        replay_correction_history(
            question,
            answer,
            [],
        )


# ============================================================
# Valid correction sessions
# ============================================================


def test_validate_correction_session_valid():

    session = _make_review_correction_session()

    validate_correction_session(session)


def test_validate_correction_session_without_corrections():

    session = _make_review_correction_session(
        with_corrections=False,
    )

    validate_correction_session(session)


def test_validate_correction_session_preserves_original():

    session = _make_review_correction_session()

    original = deepcopy(session)

    validate_correction_session(session)

    assert session == original


def test_validate_correction_session_extra_metadata():

    session = _make_review_correction_session(
        future_metadata={"version": 2},
    )

    validate_correction_session(session)


# ============================================================
# Required correction session fields
# ============================================================


@pytest.mark.parametrize(
    "missing_field",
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
def test_validate_correction_session_missing_fields(
    missing_field,
):

    session = _make_review_correction_session()

    del session[missing_field]

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


def test_validate_correction_session_missing_base_field():

    session = _make_review_correction_session()

    del session["source_sha256"]

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


def test_validate_correction_session_invalid_base_page():

    session = _make_review_correction_session(
        page_number=True,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


# ============================================================
# Session content validation
# ============================================================


@pytest.mark.parametrize(
    "field",
    [
        "original_question",
        "original_answer",
        "corrected_question",
        "corrected_answer",
    ],
)
@pytest.mark.parametrize(
    "value",
    [None, True, 1, [], {}],
)
def test_validate_correction_session_invalid_content_type(
    field,
    value,
):

    session = _make_review_correction_session(
        **{field: value}
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


@pytest.mark.parametrize(
    "field",
    ["question", "answer"],
)
def test_validate_correction_session_changed_base_content(
    field,
):

    session = _make_review_correction_session(
        **{field: "Unexpected changed content"}
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


@pytest.mark.parametrize(
    "field",
    ["corrected_question", "corrected_answer"],
)
def test_validate_correction_session_replay_mismatch(field):

    session = _make_review_correction_session(
        **{field: "Unexpected corrected content"}
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


def test_validate_correction_session_unrecorded_change():

    session = _make_review_correction_session(
        with_corrections=False,
        corrected_question="Unrecorded correction",
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


# ============================================================
# Correction count and history consistency
# ============================================================


@pytest.mark.parametrize(
    "count",
    [-1, True, False, "3", 3.0, None, [], 0, 2, 4],
)
def test_validate_correction_session_invalid_count(count):

    session = _make_review_correction_session(
        correction_count=count,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


@pytest.mark.parametrize(
    "value",
    [False, "Yes", "True", 1, 0, None, []],
)
def test_validate_correction_session_invalid_has_corrections(
    value,
):

    session = _make_review_correction_session(
        has_corrections=value,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


def test_validate_correction_session_empty_history_mismatch():

    session = _make_review_correction_session(
        with_corrections=False,
        has_corrections=True,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


@pytest.mark.parametrize(
    "corrections",
    [None, True, 1, {}, "history", ()],
)
def test_validate_correction_session_invalid_history(
    corrections,
):

    session = _make_review_correction_session(
        corrections=corrections,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


def test_validate_correction_session_invalid_nested_record():

    session = _make_review_correction_session()

    session["corrections"][0] = None

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


# ============================================================
# Session verification and review safeguards
# ============================================================


@pytest.mark.parametrize(
    "source_verified",
    [True, "No", "False", "Yes", None, 0, 1],
)
def test_validate_correction_session_invalid_verification(
    source_verified,
):

    session = _make_review_correction_session(
        source_verified=source_verified,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


def test_validate_correction_session_verified_nested_record():

    session = _make_review_correction_session()

    session["corrections"][0]["source_verified"] = True

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


@pytest.mark.parametrize(
    "review_status",
    ["Approved", "Reviewed", "", None, True],
)
def test_validate_correction_session_invalid_review_status(
    review_status,
):

    session = _make_review_correction_session(
        review_status=review_status,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


@pytest.mark.parametrize(
    "validation_status",
    ["Passed", "Review required", "", None, True],
)
def test_validate_correction_session_invalid_validation_status(
    validation_status,
):

    session = _make_review_correction_session(
        validation_status=validation_status,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_session(session)


# ============================================================
# Correction session normalization
# ============================================================


def test_normalize_correction_session_base_metadata():

    session = _make_review_correction_session(
        page_number="0063",
        flags="ocr_noise;ocr_noise",
        source_sha256="A" * 64,
    )

    normalized = normalize_correction_session(session)

    assert normalized["page_number"] == 63

    assert normalized["flags"] == ["ocr_noise"]

    assert normalized["source_sha256"] == "a" * 64


def test_normalize_correction_session_preserves_history():

    session = _make_review_correction_session()

    normalized = normalize_correction_session(session)

    assert normalized["corrections"] == session["corrections"]

    assert normalized["correction_count"] == 3

    assert normalized["has_corrections"] is True

    assert normalized["source_verified"] is False


def test_normalize_correction_session_preserves_content():

    session = _make_review_correction_session()

    normalized = normalize_correction_session(session)

    for field in (
        "question",
        "answer",
        "original_question",
        "original_answer",
        "corrected_question",
        "corrected_answer",
    ):
        assert normalized[field] == session[field]


def test_normalize_correction_session_independent_history():

    session = _make_review_correction_session()

    original = deepcopy(session)

    normalized = normalize_correction_session(session)

    normalized["corrections"][0]["reason"] = "Changed"

    normalized["corrections"].append({})

    assert session == original


def test_normalize_correction_session_extra_metadata():

    session = _make_review_correction_session(
        future_metadata={
            "notes": ["Original note"],
        },
    )

    session["corrections"][0]["future_metadata"] = {
        "notes": ["Correction note"],
    }

    original = deepcopy(session)

    normalized = normalize_correction_session(session)

    assert normalized["future_metadata"] == (
        session["future_metadata"]
    )

    assert normalized["corrections"][0]["future_metadata"] == (
        session["corrections"][0]["future_metadata"]
    )

    normalized["future_metadata"]["notes"].append("New")

    normalized["corrections"][0]["future_metadata"][
        "notes"
    ].append("New")

    assert session == original


def test_normalize_correction_session_preserves_keys():

    session = _make_review_correction_session()

    normalized = normalize_correction_session(session)

    assert set(normalized) == set(session)


def test_normalize_correction_session_idempotent():

    session = _make_review_correction_session(
        page_number="0063",
        flags="ocr_noise;ocr_noise",
        source_sha256="A" * 64,
    )

    first = normalize_correction_session(session)

    second = normalize_correction_session(first)

    assert second == first


def test_normalize_correction_session_rejects_invalid():

    session = _make_review_correction_session(
        correction_count=999,
    )

    with pytest.raises(ReviewDataError):
        normalize_correction_session(session)


def test_normalize_correction_session_empty_history():

    session = _make_review_correction_session(
        with_corrections=False,
    )

    normalized = normalize_correction_session(session)

    assert normalized["corrections"] == []

    assert normalized["correction_count"] == 0

    assert normalized["has_corrections"] is False


# ============================================================
# Correction session collection validation
# ============================================================


def test_validate_correction_sessions_empty():

    validate_correction_sessions([])


def test_validate_correction_sessions_single():

    validate_correction_sessions([
        _make_review_correction_session(),
    ])


def test_validate_correction_sessions_multiple():

    sessions = [
        _make_review_correction_session(
            draft_id="DQ-SESSION001",
        ),
        _make_review_correction_session(
            draft_id="DQ-SESSION002",
            with_corrections=False,
        ),
    ]

    validate_correction_sessions(sessions)


def test_validate_correction_sessions_duplicate_identity():

    sessions = [
        _make_review_correction_session(),
        _make_review_correction_session(),
    ]

    with pytest.raises(ReviewDataError):
        validate_correction_sessions(sessions)


@pytest.mark.parametrize(
    "sessions",
    [None, True, 1, {}, "sessions", ()],
)
def test_validate_correction_sessions_invalid_collection(
    sessions,
):

    with pytest.raises(ReviewDataError):
        validate_correction_sessions(sessions)


def test_validate_correction_sessions_invalid_entry():

    sessions = [
        _make_review_correction_session(),
        None,
    ]

    with pytest.raises(ReviewDataError):
        validate_correction_sessions(sessions)


def test_validate_correction_sessions_preserves_input():

    sessions = [
        _make_review_correction_session(
            draft_id="DQ-SESSION001",
        ),
        _make_review_correction_session(
            draft_id="DQ-SESSION002",
        ),
    ]

    original = deepcopy(sessions)

    validate_correction_sessions(sessions)

    assert sessions == original


# ==================================================
# Correction application record validation
# ==================================================

from eduos_ocr.correction_application import (
    correction_fingerprint,
)

from eduos_ocr.review_data import (
    validate_application_record,
    normalize_application_record,
    validate_application_records,
)


# --------------------------------------------------
# Application test fixtures
# --------------------------------------------------


def _make_review_application_record(
    *,
    mode="apply",
    status=None,
    with_corrections=True,
    **overrides,
):
    session = _make_review_correction_session(
        with_corrections=with_corrections,
    )

    original = {
        key: deepcopy(value)
        for key, value in session.items()
        if key not in CorrectionSession.RESERVED_EXPORT_FIELDS
    }

    reconstructed = CorrectionSession(original)

    for correction in session["corrections"]:
        reconstructed.propose_at(
            field=correction["field"],
            start_offset=correction["start_offset"],
            end_offset=correction["end_offset"],
            original=correction["original"],
            replacement=correction["replacement"],
            correction_type=correction["correction_type"],
            method=correction["method"],
            reason=correction["reason"],
        )

    fingerprint = correction_fingerprint(reconstructed)

    if status is None:
        if not with_corrections:
            status = "Unchanged"
        elif mode == "propose":
            status = "Proposed"
        elif mode == "verified":
            status = "Blocked"
        else:
            status = "Applied"

    applied = status == "Applied"
    verified = applied and mode == "verified"

    approval = None

    if verified:
        approval = {
            "draft_id": session["draft_id"],
            "correction_fingerprint": fingerprint,
            "reviewer_id": "test-reviewer",
            "source_verified": True,
            "review_status": "Approved",
            "reviewer_notes": "Synthetic test approval.",
        }

    session.update({
        "question": (
            session["corrected_question"]
            if applied
            else session["original_question"]
        ),
        "answer": (
            session["corrected_answer"]
            if applied
            else session["original_answer"]
        ),
        "applied_correction_count": (
            session["correction_count"]
            if applied
            else 0
        ),
        "correction_applied": applied,
        "application_mode": mode,
        "application_status": status,
        "application_reason": "Application test fixture.",
        "correction_fingerprint": fingerprint,
        "source_verified": verified,
        "review_status": (
            "Approved" if verified else "Pending"
        ),
        "validation_status": (
            "Passed"
            if with_corrections
            else "Not validated"
        ),
        "quality_decision_before": (
            "review" if with_corrections else ""
        ),
        "quality_decision_after": (
            "accept" if with_corrections else ""
        ),
        "quality_flags_before": (
            ["suspected_scientific_notation_corruption"]
            if with_corrections
            else []
        ),
        "quality_flags_after": [],
        "approval": approval,
    })

    session.update(overrides)

    return session


# --------------------------------------------------
# Valid application records
# --------------------------------------------------


@pytest.mark.parametrize(
    "mode,status,with_corrections",
    [
        ("propose", "Unchanged", False),
        ("propose", "Proposed", True),
        ("apply", "Unchanged", False),
        ("apply", "Blocked", True),
        ("apply", "Applied", True),
        ("verified", "Unchanged", False),
        ("verified", "Blocked", True),
        ("verified", "Applied", True),
    ],
)
def test_validate_application_record_valid_states(
    mode,
    status,
    with_corrections,
):
    record = _make_review_application_record(
        mode=mode,
        status=status,
        with_corrections=with_corrections,
    )

    validate_application_record(record)


def test_validate_application_record_preserves_input():
    record = _make_review_application_record()
    original = deepcopy(record)

    validate_application_record(record)

    assert record == original


# --------------------------------------------------
# Required fields and record structure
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
        "applied_correction_count",
        "correction_applied",
        "application_mode",
        "application_status",
        "application_reason",
        "correction_fingerprint",
        "source_verified",
        "validation_status",
        "review_status",
        "quality_decision_before",
        "quality_decision_after",
        "quality_flags_before",
        "quality_flags_after",
        "corrections",
        "approval",
    ],
)
def test_validate_application_record_missing_fields(field):
    record = _make_review_application_record()
    del record[field]

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "record",
    [None, True, 1, "application", [], ()],
)
def test_validate_application_record_invalid_object(record):
    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_missing_base_field():
    record = _make_review_application_record()
    del record["source_sha256"]

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


# --------------------------------------------------
# Application mode and status
# --------------------------------------------------


@pytest.mark.parametrize(
    "mode",
    ["", " ", "automatic", "APPLY", None, True, 1, []],
)
def test_validate_application_record_invalid_mode(mode):
    record = _make_review_application_record(
        application_mode=mode,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "status",
    ["", "Pending", "Approved", "applied", None, True, 1, []],
)
def test_validate_application_record_invalid_status(status):
    record = _make_review_application_record(
        application_status=status,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "mode,status",
    [
        ("propose", "Applied"),
        ("propose", "Blocked"),
        ("apply", "Proposed"),
        ("verified", "Proposed"),
    ],
)
def test_validate_application_record_incompatible_state(
    mode,
    status,
):
    record = _make_review_application_record(
        mode=mode,
        status=status,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "mode",
    ["propose", "apply", "verified"],
)
def test_validate_application_record_unchanged_with_history(mode):
    record = _make_review_application_record(
        mode=mode,
        status="Unchanged",
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "mode,status",
    [
        ("propose", "Proposed"),
        ("apply", "Applied"),
        ("apply", "Blocked"),
        ("verified", "Applied"),
        ("verified", "Blocked"),
    ],
)
def test_validate_application_record_status_without_history(
    mode,
    status,
):
    record = _make_review_application_record(
        mode=mode,
        status=status,
        with_corrections=False,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "reason",
    ["", " ", None, True, 1, [], {}],
)
def test_validate_application_record_invalid_reason(reason):
    record = _make_review_application_record(
        application_reason=reason,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


# --------------------------------------------------
# Correction counts and application indicators
# --------------------------------------------------


@pytest.mark.parametrize(
    "count",
    [-1, True, False, "3", 3.0, None, [], 0, 1, 2, 4],
)
def test_validate_application_record_invalid_applied_count(count):
    record = _make_review_application_record(
        applied_correction_count=count,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "value",
    [False, "True", "Yes", 1, 0, None, []],
)
def test_validate_application_record_invalid_applied_indicator(value):
    record = _make_review_application_record(
        correction_applied=value,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "mode",
    ["propose", "verified"],
)
def test_validate_application_record_unapplied_nonzero_count(mode):
    record = _make_review_application_record(
        mode=mode,
        applied_correction_count=1,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("correction_count", 999),
        ("correction_count", True),
        ("has_corrections", False),
        ("has_corrections", "Yes"),
        ("corrections", None),
        ("corrections", []),
    ],
)
def test_validate_application_record_invalid_history_metadata(
    field,
    value,
):
    record = _make_review_application_record()
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


# --------------------------------------------------
# Original, proposed and actual content
# --------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "original_question",
        "original_answer",
        "corrected_question",
        "corrected_answer",
        "question",
        "answer",
    ],
)
@pytest.mark.parametrize(
    "value",
    [None, True, 1, [], {}],
)
def test_validate_application_record_invalid_content_type(
    field,
    value,
):
    record = _make_review_application_record()
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "field",
    [
        "original_question",
        "original_answer",
        "corrected_question",
        "corrected_answer",
        "question",
        "answer",
    ],
)
def test_validate_application_record_modified_content(field):
    record = _make_review_application_record()
    record[field] += " Unexpected modification."

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "mode,status",
    [
        ("propose", "Proposed"),
        ("apply", "Blocked"),
        ("verified", "Blocked"),
    ],
)
def test_validate_application_record_unapplied_changed_content(
    mode,
    status,
):
    record = _make_review_application_record(
        mode=mode,
        status=status,
    )

    record["question"] = record["corrected_question"]
    record["answer"] = record["corrected_answer"]

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_applied_original_content():
    record = _make_review_application_record()

    record["question"] = record["original_question"]
    record["answer"] = record["original_answer"]

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_partial_content_application():
    record = _make_review_application_record()
    record["answer"] = record["original_answer"]

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("sequence", 99),
        ("start_offset", 999),
        ("end_offset", 999),
        ("original", "XXXX"),
        ("replacement", "unexpected"),
        ("source_verified", True),
    ],
)
def test_validate_application_record_invalid_nested_history(
    field,
    value,
):
    record = _make_review_application_record()
    record["corrections"][0][field] = value

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


# --------------------------------------------------
# Fingerprint integrity
# --------------------------------------------------


@pytest.mark.parametrize(
    "fingerprint",
    [
        "",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "A" * 64,
        "0" * 64,
        None,
        True,
        1,
        [],
    ],
)
def test_validate_application_record_invalid_fingerprint(
    fingerprint,
):
    record = _make_review_application_record(
        correction_fingerprint=fingerprint,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("draft_id", "different-draft"),
        ("source_filename", "different.pdf"),
        ("source_sha256", "b" * 64),
        ("page_number", 999),
        ("source_excerpt", "Modified source excerpt"),
        ("rule_id", "different-rule"),
        ("reviewer_notes", "Modified notes"),
        ("flags", ["different_flag"]),
    ],
)
def test_validate_application_record_fingerprinted_metadata(
    field,
    value,
):
    record = _make_review_application_record()
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_fingerprinted_history_reason():
    record = _make_review_application_record()
    record["corrections"][0]["reason"] = "Different reason."

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_fingerprinted_history_method():
    record = _make_review_application_record()
    record["corrections"][0]["method"] = "different_method"

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


# --------------------------------------------------
# Quality metadata
# --------------------------------------------------


@pytest.mark.parametrize(
    "field",
    ["quality_decision_before", "quality_decision_after"],
)
@pytest.mark.parametrize(
    "value",
    ["unknown", "Accept", "approved", None, True, 1, []],
)
def test_validate_application_record_invalid_quality_decision(
    field,
    value,
):
    record = _make_review_application_record()
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "field",
    ["quality_flags_before", "quality_flags_after"],
)
@pytest.mark.parametrize(
    "value",
    [None, True, 1, "ocr_noise", [None], [1], [{}], [""]],
)
def test_validate_application_record_invalid_quality_flags(
    field,
    value,
):
    record = _make_review_application_record()
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "status",
    ["", "Unknown", "Approved", "passed", None, True, 1],
)
def test_validate_application_record_invalid_validation_status(
    status,
):
    record = _make_review_application_record(
        validation_status=status,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_valid_review_required():
    record = _make_review_application_record(
        validation_status="Review required",
        quality_decision_after="review",
    )

    validate_application_record(record)


def test_validate_application_record_valid_blocked_failed_quality():
    record = _make_review_application_record(
        status="Blocked",
        validation_status="Failed",
        quality_decision_after="reject",
    )

    validate_application_record(record)


def test_validate_application_record_valid_proposed_failed_quality():
    record = _make_review_application_record(
        mode="propose",
        validation_status="Failed",
        quality_decision_after="reject",
    )

    validate_application_record(record)


def test_validate_application_record_valid_blocked_not_validated():
    record = _make_review_application_record(
        status="Blocked",
        validation_status="Not validated",
        quality_decision_before="",
        quality_decision_after="",
        quality_flags_before=[],
        quality_flags_after=[],
    )

    validate_application_record(record)


@pytest.mark.parametrize(
    "status",
    ["Failed", "Not validated"],
)
def test_validate_application_record_applied_invalid_quality_status(
    status,
):
    record = _make_review_application_record(
        validation_status=status,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_quality_deterioration():
    record = _make_review_application_record(
        quality_decision_before="accept",
        quality_decision_after="review",
        validation_status="Review required",
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_new_quality_flag():
    record = _make_review_application_record(
        quality_flags_after=["unexpected_ocr_noise"],
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_increased_flag_multiplicity():
    record = _make_review_application_record(
        quality_flags_before=["ocr_noise"],
        quality_flags_after=["ocr_noise", "ocr_noise"],
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_passed_decision_mismatch():
    record = _make_review_application_record(
        validation_status="Passed",
        quality_decision_after="review",
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_review_required_mismatch():
    record = _make_review_application_record(
        validation_status="Review required",
        quality_decision_after="accept",
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_unchanged_quality_metadata():
    record = _make_review_application_record(
        with_corrections=False,
        validation_status="Passed",
        quality_decision_before="accept",
        quality_decision_after="accept",
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


# --------------------------------------------------
# Source verification and independent approval
# --------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["Yes", "No", "True", "False", None, 0, 1, []],
)
def test_validate_application_record_invalid_verification_type(value):
    record = _make_review_application_record(
        source_verified=value,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "mode,status",
    [
        ("propose", "Proposed"),
        ("apply", "Applied"),
        ("apply", "Blocked"),
        ("verified", "Blocked"),
    ],
)
def test_validate_application_record_unsupported_verification(
    mode,
    status,
):
    record = _make_review_application_record(
        mode=mode,
        status=status,
        source_verified=True,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_automatic_approval_rejected():
    record = _make_review_application_record(
        review_status="Approved",
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_verified_false_source():
    record = _make_review_application_record(
        mode="verified",
        status="Applied",
        source_verified=False,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_verified_pending_review():
    record = _make_review_application_record(
        mode="verified",
        status="Applied",
        review_status="Pending",
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "approval",
    [None, True, 1, "approved", [], {}],
)
def test_validate_application_record_invalid_approval(approval):
    record = _make_review_application_record(
        mode="verified",
        status="Applied",
        approval=approval,
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "field",
    [
        "draft_id",
        "correction_fingerprint",
        "reviewer_id",
        "source_verified",
        "review_status",
    ],
)
def test_validate_application_record_missing_approval_field(field):
    record = _make_review_application_record(
        mode="verified",
        status="Applied",
    )

    del record["approval"][field]

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("draft_id", "different-draft"),
        ("correction_fingerprint", "0" * 64),
        ("reviewer_id", ""),
        ("reviewer_id", " "),
        ("reviewer_id", None),
        ("reviewer_id", True),
        ("source_verified", False),
        ("source_verified", "Yes"),
        ("source_verified", 1),
        ("review_status", "Pending"),
        ("review_status", "Reviewed"),
        ("reviewer_notes", None),
        ("reviewer_notes", True),
    ],
)
def test_validate_application_record_invalid_approval_field(
    field,
    value,
):
    record = _make_review_application_record(
        mode="verified",
        status="Applied",
    )

    record["approval"][field] = value

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_unexpected_approval_field():
    record = _make_review_application_record(
        mode="verified",
        status="Applied",
    )

    record["approval"]["unexpected_field"] = True

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


def test_validate_application_record_optional_approval_notes():
    record = _make_review_application_record(
        mode="verified",
        status="Applied",
    )

    del record["approval"]["reviewer_notes"]

    validate_application_record(record)


@pytest.mark.parametrize(
    "mode,status",
    [
        ("propose", "Proposed"),
        ("apply", "Applied"),
        ("apply", "Blocked"),
        ("verified", "Blocked"),
    ],
)
def test_validate_application_record_unexpected_approval(
    mode,
    status,
):
    approved = _make_review_application_record(
        mode="verified",
        status="Applied",
    )

    record = _make_review_application_record(
        mode=mode,
        status=status,
        approval=approved["approval"],
    )

    with pytest.raises(ReviewDataError):
        validate_application_record(record)


# --------------------------------------------------
# Application record normalization
# --------------------------------------------------


def test_normalize_application_record_returns_dictionary():
    record = _make_review_application_record()

    normalized = normalize_application_record(record)

    assert isinstance(normalized, dict)
    assert normalized is not record


def test_normalize_application_record_preserves_content():
    record = _make_review_application_record()

    normalized = normalize_application_record(record)

    for field in (
        "question",
        "answer",
        "original_question",
        "original_answer",
        "corrected_question",
        "corrected_answer",
    ):
        assert normalized[field] == record[field]


def test_normalize_application_record_preserves_history():
    record = _make_review_application_record()

    normalized = normalize_application_record(record)

    assert normalized["corrections"] == record["corrections"]
    assert normalized["corrections"] is not record["corrections"]

    for new, old in zip(
        normalized["corrections"],
        record["corrections"],
    ):
        assert new is not old


def test_normalize_application_record_independent_approval():
    record = _make_review_application_record(
        mode="verified",
        status="Applied",
    )

    normalized = normalize_application_record(record)

    assert normalized["approval"] == record["approval"]
    assert normalized["approval"] is not record["approval"]

    normalized["approval"]["reviewer_id"] = "changed"

    assert record["approval"]["reviewer_id"] == "test-reviewer"


def test_normalize_application_record_independent_quality_flags():
    record = _make_review_application_record()

    normalized = normalize_application_record(record)

    normalized["quality_flags_before"].append("new_flag")

    assert "new_flag" not in record["quality_flags_before"]


def test_normalize_application_record_preserves_fingerprint():
    record = _make_review_application_record()

    normalized = normalize_application_record(record)

    assert (
        normalized["correction_fingerprint"]
        == record["correction_fingerprint"]
    )


def test_normalize_application_record_preserves_keys():
    record = _make_review_application_record()

    normalized = normalize_application_record(record)

    assert set(normalized) == set(record)


def test_normalize_application_record_preserves_original():
    record = _make_review_application_record()
    original = deepcopy(record)

    normalize_application_record(record)

    assert record == original


def test_normalize_application_record_canonical_idempotence():
    record = _make_review_application_record()

    normalized = normalize_application_record(record)

    assert normalize_application_record(normalized) == normalized


def test_normalize_application_record_rejects_invalid_fingerprint():
    record = _make_review_application_record(
        correction_fingerprint="0" * 64,
    )

    with pytest.raises(ReviewDataError):
        normalize_application_record(record)


# --------------------------------------------------
# Application collection validation
# --------------------------------------------------


def test_validate_application_records_empty():
    validate_application_records([])


def test_validate_application_records_single():
    validate_application_records([
        _make_review_application_record(),
    ])


def test_validate_application_records_duplicate_identity():
    record = _make_review_application_record()

    with pytest.raises(ReviewDataError):
        validate_application_records([
            record,
            deepcopy(record),
        ])


def test_validate_application_records_same_draft_different_modes():
    records = [
        _make_review_application_record(mode="propose"),
        _make_review_application_record(mode="apply"),
        _make_review_application_record(mode="verified"),
    ]

    validate_application_records(records)


@pytest.mark.parametrize(
    "records",
    [None, True, 1, {}, "applications", ()],
)
def test_validate_application_records_invalid_collection(records):
    with pytest.raises(ReviewDataError):
        validate_application_records(records)


def test_validate_application_records_invalid_entry():
    records = [
        _make_review_application_record(),
        None,
    ]

    with pytest.raises(ReviewDataError):
        validate_application_records(records)


def test_validate_application_records_preserves_input():
    records = [
        _make_review_application_record(mode="propose"),
        _make_review_application_record(mode="apply"),
        _make_review_application_record(mode="verified"),
    ]

    original = deepcopy(records)

    validate_application_records(records)

    assert records == original



# ==================================================
# OCR page record validation
# ==================================================

from eduos_ocr.models import PageRecord

from eduos_ocr.review_data import (
    validate_page_issue,
    validate_page_record,
    normalize_page_record,
    validate_page_records,
)


# --------------------------------------------------
# OCR page test fixtures
# --------------------------------------------------


def _make_review_page_issue(**overrides):
    issue = {
        "type": "ocr_fallback",
        "severity": "info",
        "detail": "OCR fallback completed successfully.",
    }

    issue.update(overrides)

    return issue


def _make_review_page_record(**overrides):
    page = PageRecord(
        source_filename="chemistry.pdf",
        sha256="a" * 64,
        page_number=1,
        language="guj",
        extraction_method="ocr",
        text="રાસાયણિક બંધ: O-H, CH₃, C₂H₅",
        issues=[
            _make_review_page_issue(),
        ],
    ).to_dict()

    page.update(overrides)

    return page


# --------------------------------------------------
# Nested page issue validation
# --------------------------------------------------


@pytest.mark.parametrize(
    "severity",
    ["info", "warning", "error"],
)
def test_validate_page_issue_valid_severity(severity):
    issue = _make_review_page_issue(
        severity=severity,
    )

    validate_page_issue(issue)


@pytest.mark.parametrize(
    "issue",
    [None, True, False, 1, 1.5, "issue", [], ()],
)
def test_validate_page_issue_invalid_object(issue):
    with pytest.raises(ReviewDataError):
        validate_page_issue(issue)


@pytest.mark.parametrize(
    "field",
    ["type", "severity", "detail"],
)
def test_validate_page_issue_missing_field(field):
    issue = _make_review_page_issue()
    del issue[field]

    with pytest.raises(ReviewDataError):
        validate_page_issue(issue)


@pytest.mark.parametrize(
    "value",
    ["", " ", "\t", None, True, 1, [], {}],
)
def test_validate_page_issue_invalid_type(value):
    issue = _make_review_page_issue(type=value)

    with pytest.raises(ReviewDataError):
        validate_page_issue(issue)


@pytest.mark.parametrize(
    "severity",
    [
        "",
        " ",
        "INFO",
        "Warning",
        "ERROR",
        "critical",
        "debug",
        "unknown",
        None,
        True,
        1,
        [],
        {},
    ],
)
def test_validate_page_issue_invalid_severity(severity):
    issue = _make_review_page_issue(
        severity=severity,
    )

    with pytest.raises(ReviewDataError):
        validate_page_issue(issue)


@pytest.mark.parametrize(
    "detail",
    [None, True, False, 1, 1.5, [], {}],
)
def test_validate_page_issue_invalid_detail(detail):
    issue = _make_review_page_issue(
        detail=detail,
    )

    with pytest.raises(ReviewDataError):
        validate_page_issue(issue)


@pytest.mark.parametrize(
    "detail",
    [
        "",
        " ",
        "OCR fallback completed.",
        "ગુજરાતી લખાણ ઓળખવામાં સમસ્યા.",
        "हिंदी पाठ पहचान समस्या।",
        "Scientific notation: CH₃ and H₂O",
        "Line one\nLine two",
    ],
)
def test_validate_page_issue_valid_detail(detail):
    issue = _make_review_page_issue(
        detail=detail,
    )

    validate_page_issue(issue)


def test_validate_page_issue_additional_metadata():
    issue = _make_review_page_issue(
        confidence=42.5,
        metadata={"attempt": 2},
    )

    original = deepcopy(issue)

    validate_page_issue(issue)

    assert issue == original


def test_validate_page_issue_preserves_input():
    issue = _make_review_page_issue()
    original = deepcopy(issue)

    validate_page_issue(issue)

    assert issue == original


# --------------------------------------------------
# Complete OCR page record validation
# --------------------------------------------------


def test_validate_page_record_valid():
    validate_page_record(
        _make_review_page_record()
    )


@pytest.mark.parametrize(
    "record",
    [None, True, False, 1, 1.5, "page", [], ()],
)
def test_validate_page_record_invalid_object(record):
    with pytest.raises(ReviewDataError):
        validate_page_record(record)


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
def test_validate_page_record_missing_field(field):
    record = _make_review_page_record()
    del record[field]

    with pytest.raises(ReviewDataError):
        validate_page_record(record)


def test_validate_page_record_preserves_input():
    record = _make_review_page_record()
    original = deepcopy(record)

    validate_page_record(record)

    assert record == original


# --------------------------------------------------
# Source filename validation
# --------------------------------------------------


@pytest.mark.parametrize(
    "filename",
    [
        "chemistry.pdf",
        "Std-12 Chemistry Part-2.pdf",
        "રસાયણશાસ્ત્ર.pdf",
        "रसायन विज्ञान.pdf",
        "Chemistry (Gujarati Medium).pdf",
    ],
)
def test_validate_page_record_valid_filename(filename):
    record = _make_review_page_record(
        source_filename=filename,
    )

    validate_page_record(record)


@pytest.mark.parametrize(
    "filename",
    ["", " ", "\t", None, True, False, 1, [], {}],
)
def test_validate_page_record_invalid_filename(filename):
    record = _make_review_page_record(
        source_filename=filename,
    )

    with pytest.raises(ReviewDataError):
        validate_page_record(record)


# --------------------------------------------------
# Source SHA-256 validation
# --------------------------------------------------


@pytest.mark.parametrize(
    "digest",
    [
        "a" * 64,
        "A" * 64,
        "0" * 64,
        "0123456789abcdef" * 4,
        "0123456789ABCDEF" * 4,
        "aAbBcCdDeEfF0123" * 4,
    ],
)
def test_validate_page_record_valid_sha256(digest):
    record = _make_review_page_record(
        sha256=digest,
    )

    validate_page_record(record)


@pytest.mark.parametrize(
    "digest",
    [
        "",
        " ",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "z" * 64,
        "a" * 63 + " ",
        " " + "a" * 63,
        "0" * 63 + "\n",
        None,
        True,
        False,
        1,
        [],
        {},
    ],
)
def test_validate_page_record_invalid_sha256(digest):
    record = _make_review_page_record(
        sha256=digest,
    )

    with pytest.raises(ReviewDataError):
        validate_page_record(record)


# --------------------------------------------------
# Physical page number validation
# --------------------------------------------------


@pytest.mark.parametrize(
    "page_number",
    [
        1,
        2,
        63,
        224,
        999,
        "1",
        "63",
        "0063",
        " 63 ",
    ],
)
def test_validate_page_record_valid_page_number(page_number):
    record = _make_review_page_record(
        page_number=page_number,
    )

    validate_page_record(record)


@pytest.mark.parametrize(
    "page_number",
    [
        0,
        -1,
        -999,
        "0",
        "000",
        "-1",
        "+1",
        "",
        " ",
        "1.0",
        "1e2",
        "1,000",
        "૧",
        "१",
        True,
        False,
        1.0,
        1.5,
        None,
        [],
        {},
    ],
)
def test_validate_page_record_invalid_page_number(page_number):
    record = _make_review_page_record(
        page_number=page_number,
    )

    with pytest.raises(ReviewDataError):
        validate_page_record(record)


# --------------------------------------------------
# OCR language validation
# --------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "hin", "guj", "unknown"],
)
def test_validate_page_record_valid_language(language):
    record = _make_review_page_record(
        language=language,
    )

    validate_page_record(record)


@pytest.mark.parametrize(
    "language",
    [
        "",
        " ",
        "ENG",
        "GUJ",
        "Hindi",
        "Gujarati",
        "english",
        "und",
        "fra",
        "eng+guj",
        None,
        True,
        1,
        [],
        {},
    ],
)
def test_validate_page_record_invalid_language(language):
    record = _make_review_page_record(
        language=language,
    )

    with pytest.raises(ReviewDataError):
        validate_page_record(record)


# --------------------------------------------------
# Extraction method validation
# --------------------------------------------------


@pytest.mark.parametrize(
    "method",
    [
        "ocr",
        "native",
        "text",
        "tesseract",
        "embedded_text",
        "ocr_fallback",
        "future_extraction_method",
    ],
)
def test_validate_page_record_valid_extraction_method(method):
    record = _make_review_page_record(
        extraction_method=method,
    )

    validate_page_record(record)


@pytest.mark.parametrize(
    "method",
    ["", " ", "\t", None, True, False, 1, [], {}],
)
def test_validate_page_record_invalid_extraction_method(method):
    record = _make_review_page_record(
        extraction_method=method,
    )

    with pytest.raises(ReviewDataError):
        validate_page_record(record)


# --------------------------------------------------
# OCR text validation and Unicode preservation
# --------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "\n",
        "\t",
        "English OCR text.",
        "ગુજરાતી ભાષાનું લખાણ.",
        "हिंदी भाषा का पाठ।",
        "O-H, CH₃, C₂H₅, H₂O, Na⁺, Cl⁻",
        "α-hydrogen and sp² hybridization",
        "0 1 2 3 4 5 6 7 8 9",
        "૦ ૧ ૨ ૩ ૪ ૫ ૬ ૭ ૮ ૯",
        "० १ २ ३ ४ ५ ६ ७ ८ ९",
        "  Leading and trailing spaces.  ",
        "First line\nSecond line\n",
        "English ગુજરાતી हिंदी CH₃",
        "Question:\r\nAnswer:\r\n",
    ],
)
def test_validate_page_record_valid_text(text):
    record = _make_review_page_record(text=text)

    validate_page_record(record)

    assert record["text"] == text


@pytest.mark.parametrize(
    "text",
    [None, True, False, 1, 1.5, [], {}, b"text"],
)
def test_validate_page_record_invalid_text(text):
    record = _make_review_page_record(text=text)

    with pytest.raises(ReviewDataError):
        validate_page_record(record)


def test_validate_page_record_empty_text_with_error():
    record = _make_review_page_record(
        text="",
        issues=[
            _make_review_page_issue(
                type="ocr_failed",
                severity="error",
                detail="OCR extraction failed.",
            ),
        ],
    )

    validate_page_record(record)


def test_validate_page_record_empty_text_without_issues():
    record = _make_review_page_record(
        text="",
        issues=[],
    )

    validate_page_record(record)


# --------------------------------------------------
# Nested page issue collection validation
# --------------------------------------------------


def test_validate_page_record_empty_issues():
    record = _make_review_page_record(issues=[])

    validate_page_record(record)


def test_validate_page_record_multiple_issues():
    record = _make_review_page_record(
        issues=[
            _make_review_page_issue(
                severity="info",
            ),
            _make_review_page_issue(
                type="low_confidence",
                severity="warning",
            ),
            _make_review_page_issue(
                type="extraction_error",
                severity="error",
            ),
        ],
    )

    validate_page_record(record)


@pytest.mark.parametrize(
    "issues",
    [
        None,
        True,
        False,
        1,
        "issues",
        {},
        (),
    ],
)
def test_validate_page_record_invalid_issues_container(issues):
    record = _make_review_page_record(
        issues=issues,
    )

    with pytest.raises(ReviewDataError):
        validate_page_record(record)


@pytest.mark.parametrize(
    "issue",
    [
        None,
        True,
        1,
        "issue",
        [],
        {},
        {"type": "ocr_error"},
        {
            "type": "ocr_error",
            "severity": "critical",
            "detail": "Invalid severity.",
        },
    ],
)
def test_validate_page_record_invalid_nested_issue(issue):
    record = _make_review_page_record(
        issues=[
            _make_review_page_issue(),
            issue,
        ],
    )

    with pytest.raises(ReviewDataError):
        validate_page_record(record)


def test_validate_page_record_repeated_issues_allowed():
    issue = _make_review_page_issue()

    record = _make_review_page_record(
        issues=[
            issue,
            deepcopy(issue),
        ],
    )

    validate_page_record(record)


# --------------------------------------------------
# Additional metadata preservation
# --------------------------------------------------


def test_validate_page_record_additional_metadata():
    record = _make_review_page_record(
        confidence=87.5,
        processing_time=1.25,
        metadata={
            "engine": "tesseract",
            "attempts": [1, 2],
        },
    )

    original = deepcopy(record)

    validate_page_record(record)

    assert record == original


# --------------------------------------------------
# OCR page record normalization
# --------------------------------------------------


def test_normalize_page_record_returns_dictionary():
    record = _make_review_page_record()

    normalized = normalize_page_record(record)

    assert isinstance(normalized, dict)
    assert normalized is not record


@pytest.mark.parametrize(
    "value,expected",
    [
        (1, 1),
        ("1", 1),
        ("0063", 63),
        (" 224 ", 224),
    ],
)
def test_normalize_page_record_page_number(value, expected):
    record = _make_review_page_record(
        page_number=value,
    )

    normalized = normalize_page_record(record)

    assert type(normalized["page_number"]) is int
    assert normalized["page_number"] == expected


@pytest.mark.parametrize(
    "digest",
    [
        "A" * 64,
        "a" * 64,
        "0123456789ABCDEF" * 4,
        "aAbBcCdDeEfF0123" * 4,
    ],
)
def test_normalize_page_record_sha256(digest):
    record = _make_review_page_record(
        sha256=digest,
    )

    normalized = normalize_page_record(record)

    assert normalized["sha256"] == digest.lower()


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "  OCR text  ",
        "ગુજરાતી લખાણ\n",
        "हिंदी पाठ\n",
        "CH₃, C₂H₅, H₂O",
        "First line\r\nSecond line\r\n",
        "English ગુજરાતી हिंदी",
    ],
)
def test_normalize_page_record_preserves_text(text):
    record = _make_review_page_record(text=text)

    normalized = normalize_page_record(record)

    assert normalized["text"] == text


def test_normalize_page_record_preserves_metadata():
    record = _make_review_page_record(
        confidence=91.2,
        metadata={
            "engine": "tesseract",
            "attempts": [1, 2],
        },
    )

    normalized = normalize_page_record(record)

    assert set(normalized) == set(record)
    assert normalized["confidence"] == record["confidence"]
    assert normalized["metadata"] == record["metadata"]


def test_normalize_page_record_preserves_non_normalized_fields():
    record = _make_review_page_record(
        page_number="0063",
        sha256="A" * 64,
    )

    normalized = normalize_page_record(record)

    for field in record:
        if field not in {"page_number", "sha256"}:
            assert normalized[field] == record[field]


def test_normalize_page_record_independent_issues():
    record = _make_review_page_record()

    normalized = normalize_page_record(record)

    assert normalized["issues"] == record["issues"]
    assert normalized["issues"] is not record["issues"]

    for new, old in zip(
        normalized["issues"],
        record["issues"],
    ):
        assert new is not old

    normalized["issues"][0]["detail"] = "Changed."

    assert record["issues"][0]["detail"] != "Changed."


def test_normalize_page_record_independent_nested_issue_metadata():
    record = _make_review_page_record(
        issues=[
            _make_review_page_issue(
                metadata={
                    "attempts": [1, 2],
                },
            ),
        ],
    )

    normalized = normalize_page_record(record)

    normalized["issues"][0]["metadata"]["attempts"].append(3)

    assert (
        record["issues"][0]["metadata"]["attempts"]
        == [1, 2]
    )


def test_normalize_page_record_independent_extra_metadata():
    record = _make_review_page_record(
        metadata={
            "attempts": [1, 2],
        },
    )

    normalized = normalize_page_record(record)

    normalized["metadata"]["attempts"].append(3)

    assert record["metadata"]["attempts"] == [1, 2]


def test_normalize_page_record_preserves_original():
    record = _make_review_page_record(
        page_number="0063",
        sha256="A" * 64,
    )

    original = deepcopy(record)

    normalize_page_record(record)

    assert record == original


def test_normalize_page_record_idempotence():
    record = _make_review_page_record(
        page_number="0063",
        sha256="A" * 64,
    )

    normalized = normalize_page_record(record)

    assert normalize_page_record(normalized) == normalized


def test_normalize_page_record_rejects_invalid_record():
    record = _make_review_page_record(
        page_number=0,
    )

    with pytest.raises(ReviewDataError):
        normalize_page_record(record)


def test_normalize_page_record_rejects_invalid_nested_issue():
    record = _make_review_page_record(
        issues=[{"severity": "critical"}],
    )

    with pytest.raises(ReviewDataError):
        normalize_page_record(record)


# --------------------------------------------------
# OCR page collection validation
# --------------------------------------------------


def test_validate_page_records_empty():
    validate_page_records([])


def test_validate_page_records_single():
    validate_page_records([
        _make_review_page_record(),
    ])


def test_validate_page_records_multiple_physical_pages():
    records = [
        _make_review_page_record(page_number=1),
        _make_review_page_record(page_number=2),
        _make_review_page_record(page_number=3),
    ]

    validate_page_records(records)


def test_validate_page_records_nonconsecutive_pages():
    records = [
        _make_review_page_record(page_number=2),
        _make_review_page_record(page_number=15),
        _make_review_page_record(page_number=63),
    ]

    validate_page_records(records)


def test_validate_page_records_unsorted_pages():
    records = [
        _make_review_page_record(page_number=63),
        _make_review_page_record(page_number=1),
        _make_review_page_record(page_number=15),
    ]

    validate_page_records(records)


def test_validate_page_records_duplicate_identity():
    record = _make_review_page_record()

    with pytest.raises(ReviewDataError):
        validate_page_records([
            record,
            deepcopy(record),
        ])


def test_validate_page_records_duplicate_normalized_page_number():
    records = [
        _make_review_page_record(page_number=1),
        _make_review_page_record(page_number="0001"),
    ]

    with pytest.raises(ReviewDataError):
        validate_page_records(records)


def test_validate_page_records_duplicate_normalized_sha256():
    records = [
        _make_review_page_record(
            sha256="a" * 64,
        ),
        _make_review_page_record(
            sha256="A" * 64,
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_page_records(records)


def test_validate_page_records_duplicate_with_different_text():
    records = [
        _make_review_page_record(
            text="Original OCR text.",
        ),
        _make_review_page_record(
            text="Different OCR text.",
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_page_records(records)


def test_validate_page_records_duplicate_with_different_language():
    records = [
        _make_review_page_record(language="eng"),
        _make_review_page_record(language="guj"),
    ]

    with pytest.raises(ReviewDataError):
        validate_page_records(records)


def test_validate_page_records_duplicate_with_different_method():
    records = [
        _make_review_page_record(
            extraction_method="native",
        ),
        _make_review_page_record(
            extraction_method="ocr",
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_page_records(records)


def test_validate_page_records_same_page_different_sources():
    records = [
        _make_review_page_record(
            source_filename="chemistry.pdf",
            sha256="a" * 64,
            page_number=1,
        ),
        _make_review_page_record(
            source_filename="physics.pdf",
            sha256="b" * 64,
            page_number=1,
        ),
    ]

    validate_page_records(records)


def test_validate_page_records_same_filename_different_hashes():
    records = [
        _make_review_page_record(
            source_filename="chemistry.pdf",
            sha256="a" * 64,
        ),
        _make_review_page_record(
            source_filename="chemistry.pdf",
            sha256="b" * 64,
        ),
    ]

    validate_page_records(records)


def test_validate_page_records_same_hash_different_filenames():
    records = [
        _make_review_page_record(
            source_filename="chemistry.pdf",
        ),
        _make_review_page_record(
            source_filename="chemistry_copy.pdf",
        ),
    ]

    validate_page_records(records)


@pytest.mark.parametrize(
    "records",
    [None, True, False, 1, {}, "pages", ()],
)
def test_validate_page_records_invalid_collection(records):
    with pytest.raises(ReviewDataError):
        validate_page_records(records)


def test_validate_page_records_invalid_entry():
    records = [
        _make_review_page_record(),
        None,
    ]

    with pytest.raises(ReviewDataError):
        validate_page_records(records)


def test_validate_page_records_preserves_input():
    records = [
        _make_review_page_record(
            page_number="0063",
            sha256="A" * 64,
        ),
        _make_review_page_record(
            page_number=2,
        ),
    ]

    original = deepcopy(records)

    validate_page_records(records)

    assert records == original


# ---------------------------------------------------------------------------
# Standalone issue record validation
# ---------------------------------------------------------------------------

from eduos_ocr.models import Issue
from eduos_ocr.review_data import (
    validate_issue_record,
    normalize_issue_record,
    validate_issue_records,
)


def _make_review_issue_record(**overrides):
    issue = Issue(
        stage="extraction",
        source_filename="chemistry.pdf",
        sha256="a" * 64,
        page_number=63,
        issue_type="low_confidence_ocr",
        severity="warning",
        details="OCR confidence is below the configured threshold.",
    )

    record = {
        "stage": issue.stage,
        "source_filename": issue.source_filename,
        "sha256": issue.sha256,
        "page_number": issue.page_number,
        "issue_type": issue.issue_type,
        "severity": issue.severity,
        "details": issue.details,
        "status": issue.status,
    }

    record.update(overrides)
    return record


def _make_review_run_issue(**overrides):
    record = _make_review_issue_record(
        stage="run",
        source_filename="(input set)",
        sha256="",
        page_number=0,
        issue_type="language_coverage_gap",
        severity="warning",
        details="No Hindi pages were found in the input set.",
        status="Open",
    )

    record.update(overrides)
    return record


# ---------------------------------------------------------------------------
# Valid standalone issue records
# ---------------------------------------------------------------------------


def test_review_issue_accepts_production_record():
    record = _make_review_issue_record()

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "stage,page_number",
    [
        ("extraction", 0),
        ("extraction", 1),
        ("extraction", 63),
        ("generation", 1),
        ("generation", 63),
    ],
)
def test_review_issue_accepts_document_scopes(
    stage,
    page_number,
):
    record = _make_review_issue_record(
        stage=stage,
        page_number=page_number,
    )

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "issue_type",
    [
        "file_unreadable",
        "encrypted_pdf",
    ],
)
def test_review_issue_accepts_file_level_failure(issue_type):
    record = _make_review_issue_record(
        stage="extraction",
        page_number=0,
        issue_type=issue_type,
        severity="error",
        status="Open",
    )

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "issue_type",
    [
        "language_coverage_gap",
        "language_format_gap",
    ],
)
def test_review_issue_accepts_run_level_issue(issue_type):
    record = _make_review_run_issue(
        issue_type=issue_type,
    )

    assert validate_issue_record(record) is None


# ---------------------------------------------------------------------------
# Required fields and record structure
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "stage",
        "source_filename",
        "sha256",
        "page_number",
        "issue_type",
        "severity",
        "details",
        "status",
    ],
)
def test_review_issue_rejects_missing_required_field(field):
    record = _make_review_issue_record()
    del record[field]

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        (),
        "",
        "issue",
        1,
        1.5,
        True,
        False,
    ],
)
def test_review_issue_rejects_non_dictionary_record(value):
    with pytest.raises(ReviewDataError):
        validate_issue_record(value)


def test_review_issue_rejects_empty_dictionary():
    with pytest.raises(ReviewDataError):
        validate_issue_record({})


# ---------------------------------------------------------------------------
# Processing stage validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "stage",
    [
        "",
        " ",
        "Extraction",
        "GENERATION",
        "Run",
        " extraction",
        "generation ",
        "unknown",
        "ocr",
        "review",
        None,
        True,
        False,
        1,
        [],
        {},
    ],
)
def test_review_issue_rejects_invalid_stage(stage):
    record = _make_review_issue_record(stage=stage)

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


# ---------------------------------------------------------------------------
# Source filename validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "filename",
    [
        "chemistry.pdf",
        "Std-12_Chemistry Part-2.pdf",
        "Gujarati Medium/chemistry.pdf",
        "રસાયણશાસ્ત્ર.pdf",
        "रसायन विज्ञान.pdf",
        "scanned_page.png",
    ],
)
def test_review_issue_accepts_source_filename(filename):
    record = _make_review_issue_record(
        source_filename=filename,
    )

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "filename",
    [
        "",
        " ",
        "\t",
        "\n",
        None,
        123,
        True,
        False,
        [],
        {},
    ],
)
def test_review_issue_rejects_invalid_filename(filename):
    record = _make_review_issue_record(
        source_filename=filename,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


@pytest.mark.parametrize(
    "stage",
    [
        "extraction",
        "generation",
    ],
)
def test_review_issue_rejects_run_marker_for_document(stage):
    record = _make_review_issue_record(
        stage=stage,
        source_filename="(input set)",
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


# ---------------------------------------------------------------------------
# Source SHA-256 validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "digest",
    [
        "a" * 64,
        "A" * 64,
        "0" * 64,
        "F" * 64,
        "0123456789abcdef" * 4,
        "0123456789ABCDEF" * 4,
        "aB" * 32,
    ],
)
def test_review_issue_accepts_valid_document_hash(digest):
    record = _make_review_issue_record(
        sha256=digest,
    )

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "digest",
    [
        "",
        " ",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "z" * 64,
        "a" * 63 + " ",
        " " + "a" * 64,
        "a" * 64 + "\n",
        "૦" * 64,
        "０" * 64,
        None,
        123,
        True,
        False,
        [],
        {},
    ],
)
@pytest.mark.parametrize(
    "stage",
    [
        "extraction",
        "generation",
    ],
)
def test_review_issue_rejects_invalid_document_hash(
    digest,
    stage,
):
    record = _make_review_issue_record(
        stage=stage,
        sha256=digest,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


def test_review_issue_rejects_empty_file_level_hash():
    record = _make_review_issue_record(
        stage="extraction",
        page_number=0,
        sha256="",
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


# ---------------------------------------------------------------------------
# Physical page number validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "page_number",
    [
        0,
        1,
        63,
        1000,
        "0",
        "000",
        "1",
        "63",
        "0063",
        " 63 ",
        "\t63\n",
    ],
)
def test_review_issue_accepts_extraction_page_number(
    page_number,
):
    record = _make_review_issue_record(
        stage="extraction",
        page_number=page_number,
    )

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "page_number",
    [
        1,
        63,
        "1",
        "0063",
        " 63 ",
    ],
)
def test_review_issue_accepts_generation_page_number(
    page_number,
):
    record = _make_review_issue_record(
        stage="generation",
        page_number=page_number,
    )

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "page_number",
    [
        0,
        "0",
        "000",
        " 0 ",
    ],
)
def test_review_issue_rejects_generation_page_zero(
    page_number,
):
    record = _make_review_issue_record(
        stage="generation",
        page_number=page_number,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


@pytest.mark.parametrize(
    "page_number",
    [
        -1,
        -63,
        "-1",
        "+1",
        "1.0",
        "1e2",
        "",
        " ",
        "one",
        "૧",
        "१",
        "１",
        "1_000",
        1.0,
        0.0,
        1.5,
        True,
        False,
        None,
        [],
        {},
    ],
)
def test_review_issue_rejects_invalid_page_number(
    page_number,
):
    record = _make_review_issue_record(
        page_number=page_number,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


# ---------------------------------------------------------------------------
# Run-level metadata validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "page_number",
    [
        0,
        "0",
        "000",
        " 0 ",
    ],
)
def test_review_issue_accepts_run_page_zero(page_number):
    record = _make_review_run_issue(
        page_number=page_number,
    )

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "page_number",
    [
        1,
        63,
        "1",
        "0063",
        -1,
        True,
        False,
        0.0,
        None,
    ],
)
def test_review_issue_rejects_invalid_run_page(
    page_number,
):
    record = _make_review_run_issue(
        page_number=page_number,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


@pytest.mark.parametrize(
    "filename",
    [
        "",
        " ",
        "input set",
        "(Input set)",
        "(input set) ",
        "chemistry.pdf",
        None,
        True,
        [],
    ],
)
def test_review_issue_rejects_invalid_run_filename(
    filename,
):
    record = _make_review_run_issue(
        source_filename=filename,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


@pytest.mark.parametrize(
    "digest",
    [
        "a" * 64,
        "A" * 64,
        " ",
        "\t",
        "\n",
        "unknown",
        None,
        True,
        False,
        0,
        [],
        {},
    ],
)
def test_review_issue_rejects_nonempty_run_hash(digest):
    record = _make_review_run_issue(
        sha256=digest,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


# ---------------------------------------------------------------------------
# Issue type validation and extensibility
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "issue_type",
    [
        "ocr_fallback",
        "low_confidence_ocr",
        "missing_answer",
        "unsupported_layout",
        "question_quality_rejected",
        "negated_causal_split",
        "instructional_transition",
        "non_causal_marker",
        "future_diagnostic_category",
        "custom_issue_type",
    ],
)
def test_review_issue_accepts_extensible_issue_type(
    issue_type,
):
    record = _make_review_issue_record(
        issue_type=issue_type,
    )

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "issue_type",
    [
        "",
        " ",
        "\t",
        "\n",
        None,
        1,
        True,
        False,
        [],
        {},
    ],
)
def test_review_issue_rejects_invalid_issue_type(
    issue_type,
):
    record = _make_review_issue_record(
        issue_type=issue_type,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


# ---------------------------------------------------------------------------
# Severity and resolution status validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "severity,status",
    [
        ("info", "Info"),
        ("warning", "Open"),
        ("error", "Open"),
        ("warning", "Resolved"),
        ("error", "Resolved"),
        ("warning", "Acknowledged"),
        ("error", "Investigating"),
        ("warning", "Future review status"),
    ],
)
def test_review_issue_accepts_severity_status(
    severity,
    status,
):
    record = _make_review_issue_record(
        severity=severity,
        status=status,
    )

    assert validate_issue_record(record) is None


@pytest.mark.parametrize(
    "severity",
    [
        "",
        " ",
        "Info",
        "WARNING",
        "Error",
        " warning",
        "error ",
        "critical",
        "debug",
        "unknown",
        None,
        True,
        False,
        1,
        [],
        {},
    ],
)
def test_review_issue_rejects_invalid_severity(severity):
    record = _make_review_issue_record(
        severity=severity,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


@pytest.mark.parametrize(
    "severity,status",
    [
        ("info", "Open"),
        ("info", "Resolved"),
        ("info", "Pending"),
        ("info", "info"),
        ("info", "INFO"),
        ("info", " Info "),
        ("warning", "Info"),
        ("error", "Info"),
    ],
)
def test_review_issue_rejects_inconsistent_status(
    severity,
    status,
):
    record = _make_review_issue_record(
        severity=severity,
        status=status,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


@pytest.mark.parametrize(
    "status",
    [
        "",
        " ",
        "\t",
        "\n",
        None,
        1,
        True,
        False,
        [],
        {},
    ],
)
@pytest.mark.parametrize(
    "severity",
    [
        "info",
        "warning",
        "error",
    ],
)
def test_review_issue_rejects_invalid_status(
    status,
    severity,
):
    record = _make_review_issue_record(
        severity=severity,
        status=status,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


def test_review_issue_accepts_production_info_status():
    issue = Issue(
        stage="extraction",
        source_filename="chemistry.pdf",
        sha256="a" * 64,
        page_number=1,
        issue_type="ocr_fallback",
        severity="info",
        details="OCR fallback completed.",
    )

    assert issue.status == "Info"

    record = _make_review_issue_record(
        issue_type=issue.issue_type,
        severity=issue.severity,
        details=issue.details,
        status=issue.status,
    )

    assert validate_issue_record(record) is None


# ---------------------------------------------------------------------------
# Diagnostic text preservation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "details",
    [
        "",
        " ",
        "\t",
        "\n",
        "OCR failed.",
        "  Original diagnostic text.  ",
        "First line\nSecond line",
        "First line\r\nSecond line",
        "ગુજરાતી પ્રશ્ન અને જવાબ",
        "हिंदी प्रश्न और उत्तर",
        "O-H, CH₃, C₂H₅, H₂O",
        "Question: ધ્રુવીયતા\nAnswer: O-H બંધ",
        "Rule: example; Reason: example; Source: original",
        "Gujarati ગુજરાતી Hindi हिंदी English",
    ],
)
def test_review_issue_preserves_diagnostic_text(details):
    record = _make_review_issue_record(
        details=details,
    )

    assert validate_issue_record(record) is None

    normalized = normalize_issue_record(record)

    assert normalized["details"] == details
    assert record["details"] == details


@pytest.mark.parametrize(
    "details",
    [
        None,
        1,
        1.5,
        True,
        False,
        [],
        {},
        b"diagnostic",
    ],
)
def test_review_issue_rejects_non_string_details(details):
    record = _make_review_issue_record(
        details=details,
    )

    with pytest.raises(ReviewDataError):
        validate_issue_record(record)


# ---------------------------------------------------------------------------
# Non-destructive normalization
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        (0, 0),
        ("0", 0),
        ("000", 0),
        (1, 1),
        ("1", 1),
        ("0063", 63),
        (" 63 ", 63),
        ("\t63\n", 63),
    ],
)
def test_review_issue_normalizes_page_number(
    raw,
    expected,
):
    record = _make_review_issue_record(
        page_number=raw,
    )

    normalized = normalize_issue_record(record)

    assert normalized["page_number"] == expected
    assert type(normalized["page_number"]) is int
    assert record["page_number"] == raw


@pytest.mark.parametrize(
    "digest",
    [
        "A" * 64,
        "aB" * 32,
        "0123456789ABCDEF" * 4,
        "a" * 64,
    ],
)
def test_review_issue_normalizes_document_hash(digest):
    record = _make_review_issue_record(
        sha256=digest,
    )

    normalized = normalize_issue_record(record)

    assert normalized["sha256"] == digest.lower()
    assert record["sha256"] == digest


def test_review_issue_preserves_empty_run_hash():
    record = _make_review_run_issue(
        page_number="000",
    )

    normalized = normalize_issue_record(record)

    assert normalized["sha256"] == ""
    assert normalized["page_number"] == 0
    assert normalized["source_filename"] == "(input set)"
    assert validate_issue_record(normalized) is None


def test_review_issue_normalization_preserves_all_fields():
    record = _make_review_issue_record(
        stage="generation",
        source_filename="રસાયણશાસ્ત્ર.pdf",
        sha256="AB" * 32,
        page_number="0063",
        issue_type="custom_diagnostic",
        severity="warning",
        details="  O-H બંધ અને CH₃\nમૂળ લખાણ  ",
        status="Resolved",
        additional_metadata={
            "labels": ["Gujarati", "scientific"],
            "nested": {
                "original": "C₂H₅",
            },
        },
    )

    original = deepcopy(record)
    expected = deepcopy(record)

    expected["sha256"] = expected["sha256"].lower()
    expected["page_number"] = 63

    normalized = normalize_issue_record(record)

    assert normalized == expected
    assert record == original
    assert set(normalized) == set(original)
    assert normalized is not record
    assert validate_issue_record(normalized) is None


def test_review_issue_normalization_deepcopies_metadata():
    record = _make_review_issue_record(
        additional_metadata={
            "labels": ["original"],
            "nested": {
                "details": ["original diagnostic"],
            },
        },
    )

    original = deepcopy(record)
    normalized = normalize_issue_record(record)

    assert normalized is not record

    assert (
        normalized["additional_metadata"]
        is not record["additional_metadata"]
    )

    assert (
        normalized["additional_metadata"]["labels"]
        is not record["additional_metadata"]["labels"]
    )

    assert (
        normalized["additional_metadata"]["nested"]
        is not record["additional_metadata"]["nested"]
    )

    normalized["additional_metadata"]["labels"].append(
        "new label"
    )

    normalized["additional_metadata"]["nested"][
        "details"
    ].append("new diagnostic")

    assert record == original


@pytest.mark.parametrize(
    "stage,page_number",
    [
        ("extraction", "000"),
        ("extraction", "0063"),
        ("generation", "0063"),
    ],
)
def test_review_issue_normalization_is_idempotent(
    stage,
    page_number,
):
    record = _make_review_issue_record(
        stage=stage,
        page_number=page_number,
        sha256="AB" * 32,
    )

    first = normalize_issue_record(record)
    second = normalize_issue_record(first)

    assert first == second
    assert first is not second


def test_review_issue_run_normalization_is_idempotent():
    record = _make_review_run_issue(
        page_number="000",
    )

    first = normalize_issue_record(record)
    second = normalize_issue_record(first)

    assert first == second
    assert first is not second


@pytest.mark.parametrize(
    "overrides",
    [
        {"stage": "unknown"},
        {"sha256": ""},
        {"page_number": -1},
        {"severity": "critical"},
        {"status": ""},
        {"details": None},
        {"issue_type": ""},
        {"source_filename": ""},
        {"stage": "generation", "page_number": 0},
    ],
)
def test_review_issue_normalization_rejects_invalid_record(
    overrides,
):
    record = _make_review_issue_record(**overrides)
    original = deepcopy(record)

    with pytest.raises(ReviewDataError):
        normalize_issue_record(record)

    assert record == original


def test_review_issue_validation_does_not_modify_input():
    record = _make_review_issue_record(
        sha256="A" * 64,
        page_number="0063",
        details="  original text  ",
        extra={
            "items": ["one", "two"],
        },
    )

    original = deepcopy(record)

    validate_issue_record(record)

    assert record == original


# ---------------------------------------------------------------------------
# Standalone issue collection validation
# ---------------------------------------------------------------------------


def test_review_issue_collection_accepts_empty_list():
    assert validate_issue_records([]) is None


def test_review_issue_collection_accepts_single_record():
    records = [
        _make_review_issue_record(),
    ]

    assert validate_issue_records(records) is None


def test_review_issue_collection_accepts_mixed_stages():
    records = [
        _make_review_issue_record(
            stage="extraction",
            page_number=0,
            issue_type="file_unreadable",
            severity="error",
        ),
        _make_review_issue_record(
            stage="generation",
            page_number=63,
            issue_type="missing_answer",
        ),
        _make_review_run_issue(),
        _make_review_issue_record(
            stage="extraction",
            page_number=1,
            issue_type="ocr_fallback",
            severity="info",
            status="Info",
        ),
    ]

    assert validate_issue_records(records) is None


def test_review_issue_collection_accepts_repeated_records():
    record = _make_review_issue_record()

    records = [
        record,
        deepcopy(record),
        deepcopy(record),
    ]

    original = deepcopy(records)

    assert validate_issue_records(records) is None
    assert records == original
    assert len(records) == 3


def test_review_issue_collection_accepts_same_object_twice():
    record = _make_review_issue_record()

    records = [record, record]

    assert validate_issue_records(records) is None
    assert len(records) == 2


def test_review_issue_collection_accepts_multiple_page_issues():
    records = [
        _make_review_issue_record(
            issue_type="low_confidence_ocr",
        ),
        _make_review_issue_record(
            issue_type="language_undetermined",
        ),
        _make_review_issue_record(
            issue_type="ocr_fallback",
            severity="info",
            status="Info",
        ),
    ]

    assert validate_issue_records(records) is None


def test_review_issue_collection_accepts_unsorted_pages():
    records = [
        _make_review_issue_record(page_number=63),
        _make_review_issue_record(page_number=1),
        _make_review_issue_record(page_number=100),
        _make_review_issue_record(page_number=0),
    ]

    assert validate_issue_records(records) is None


@pytest.mark.parametrize(
    "value",
    [
        None,
        {},
        (),
        "",
        "issues",
        1,
        1.5,
        True,
        False,
    ],
)
def test_review_issue_collection_rejects_non_list(value):
    with pytest.raises(ReviewDataError):
        validate_issue_records(value)


@pytest.mark.parametrize(
    "invalid_record",
    [
        None,
        {},
        [],
        "invalid issue",
        1,
        True,
    ],
)
def test_review_issue_collection_rejects_invalid_member(
    invalid_record,
):
    records = [
        _make_review_issue_record(),
        invalid_record,
    ]

    with pytest.raises(ReviewDataError):
        validate_issue_records(records)


def test_review_issue_collection_rejects_invalid_metadata():
    records = [
        _make_review_issue_record(),
        _make_review_issue_record(
            stage="generation",
            page_number=0,
        ),
    ]

    original = deepcopy(records)

    with pytest.raises(ReviewDataError):
        validate_issue_records(records)

    assert records == original


def test_review_issue_collection_rejects_invalid_run_issue():
    records = [
        _make_review_issue_record(),
        _make_review_run_issue(
            sha256="a" * 64,
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_issue_records(records)


def test_review_issue_collection_preserves_original_records():
    records = [
        _make_review_issue_record(
            sha256="A" * 64,
            page_number="0063",
            additional_metadata={
                "labels": ["original"],
            },
        ),
        _make_review_run_issue(
            page_number="000",
        ),
    ]

    original = deepcopy(records)

    assert validate_issue_records(records) is None
    assert records == original

# ============================================================
# Manual review record validation and normalization tests
# ============================================================

from eduos_ocr.review_data import (
    validate_manual_review_record,
    normalize_manual_review_record,
    validate_manual_review_records,
)


def _make_manual_review_record(**overrides):
    record = {
        "draft_id": "DQ-MANUAL-001",
        "status": "Draft",
        "reuse_status": "Unknown",
        "question_language": "guj",
        "question_type": "reason",
        "question": "O-H બંધની ધ્રુવીયતા સમજાવો.",
        "answer": "CH₃ અને C₂H₅ સમૂહની અસર સમજાવો.",
        "source_filename": "chemistry.pdf",
        "source_sha256": "a" * 64,
        "page_number": "63",
        "extraction_method": "ocr_tesserocr",
        "rule_id": "guj_reason",
        "flags": "scientific_notation;ocr_review",
        "duplicate_of": "",
        "source_excerpt": "મૂળ ગુજરાતી વૈજ્ઞાનિક લખાણ.",
        "reviewer_check": "Pending",
        "reviewer_notes": "",
        "manual_review_status": "Pending",
        "manual_issue_category": "",
        "manual_review_notes": "",
        "suggested_question": "",
        "suggested_answer": "",
        "source_verified": "No",
    }

    record.update(overrides)
    return record


def _make_completed_manual_review_record(
    status="Needs Correction",
    **overrides,
):
    category = "none" if status == "Acceptable" else "ocr"

    record = _make_manual_review_record(
        manual_review_status=status,
        manual_issue_category=category,
        manual_review_notes="Manual review completed.",
    )

    record.update(overrides)
    return record


# ------------------------------------------------------------
# Valid manual review records
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [
        "Pending",
        "Needs Correction",
        "Unsuitable",
        "Acceptable",
    ],
)
def test_manual_review_accepts_supported_statuses(status):
    if status == "Pending":
        record = _make_manual_review_record()
    else:
        record = _make_completed_manual_review_record(status)

    validate_manual_review_record(record)


@pytest.mark.parametrize(
    "language",
    ["eng", "hin", "guj"],
)
def test_manual_review_accepts_supported_languages(language):
    record = _make_manual_review_record(
        question_language=language,
    )

    validate_manual_review_record(record)


@pytest.mark.parametrize(
    "question_type",
    ["reason", "definition", "qa", "future_question_type"],
)
def test_manual_review_accepts_question_types(question_type):
    record = _make_manual_review_record(
        question_type=question_type,
    )

    validate_manual_review_record(record)


def test_manual_review_accepts_additional_metadata():
    record = _make_manual_review_record(
        additional_metadata={
            "review_batch": "batch-001",
            "tags": ["chemistry", "Gujarati"],
        },
    )

    validate_manual_review_record(record)


# ------------------------------------------------------------
# Record structure and required fields
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "record",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        "",
        "manual review",
        [],
        (),
        set(),
    ],
)
def test_manual_review_rejects_non_dictionary_records(record):
    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


@pytest.mark.parametrize(
    "field",
    [
        "draft_id",
        "status",
        "reuse_status",
        "question_language",
        "question_type",
        "question",
        "answer",
        "source_filename",
        "source_sha256",
        "page_number",
        "extraction_method",
        "rule_id",
        "flags",
        "duplicate_of",
        "source_excerpt",
        "reviewer_check",
        "reviewer_notes",
        "manual_review_status",
        "manual_issue_category",
        "manual_review_notes",
        "suggested_question",
        "suggested_answer",
        "source_verified",
    ],
)
def test_manual_review_rejects_missing_required_fields(field):
    record = _make_manual_review_record()
    del record[field]

    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("draft_id", ""),
        ("draft_id", "   "),
        ("draft_id", None),
        ("status", ""),
        ("reuse_status", ""),
        ("question_language", "unknown"),
        ("question_language", "fra"),
        ("question_language", None),
        ("question_type", ""),
        ("question", None),
        ("question", 123),
        ("answer", None),
        ("answer", []),
        ("source_filename", ""),
        ("source_filename", None),
        ("source_sha256", ""),
        ("source_sha256", "a" * 63),
        ("source_sha256", "g" * 64),
        ("source_sha256", None),
        ("page_number", 0),
        ("page_number", -1),
        ("page_number", True),
        ("page_number", 1.5),
        ("page_number", "invalid"),
        ("extraction_method", ""),
        ("rule_id", ""),
        ("flags", 123),
        ("flags", [None]),
        ("duplicate_of", None),
        ("source_excerpt", None),
        ("reviewer_check", ""),
        ("reviewer_notes", None),
    ],
)
def test_manual_review_reuses_base_draft_validation(
    field,
    value,
):
    record = _make_manual_review_record(
        **{field: value},
    )

    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


# ------------------------------------------------------------
# Manual review status validation
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [
        "",
        " ",
        "\t",
        "pending",
        "PENDING",
        "Pending ",
        " Pending",
        "needs correction",
        "Needs correction",
        "Needs Correction ",
        "unsuitable",
        "acceptable",
        "ACCEPTABLE",
        "Approved",
        "Rejected",
        "Completed",
        "Reviewed",
        "Unknown",
        "Verified",
        "In Progress",
        None,
        True,
        False,
        0,
        1,
        1.5,
        [],
        {},
    ],
)
def test_manual_review_rejects_unsupported_statuses(status):
    record = _make_manual_review_record(
        manual_review_status=status,
    )

    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


# ------------------------------------------------------------
# Pending review rules
# ------------------------------------------------------------

def test_pending_manual_review_accepts_empty_review_fields():
    record = _make_manual_review_record()

    validate_manual_review_record(record)


def test_pending_manual_review_accepts_partial_notes():
    record = _make_manual_review_record(
        manual_review_notes="Review is still in progress.",
    )

    validate_manual_review_record(record)


def test_pending_manual_review_accepts_partial_suggestions():
    record = _make_manual_review_record(
        suggested_question="સુધારેલ પ્રશ્ન.",
        suggested_answer="સુધારેલ ઉત્તર.",
    )

    validate_manual_review_record(record)


def test_pending_manual_review_accepts_notes_and_suggestions():
    record = _make_manual_review_record(
        manual_review_notes="Further checking required.",
        suggested_question="Explain the O-H bond.",
        suggested_answer="Proposed answer.",
    )

    validate_manual_review_record(record)


@pytest.mark.parametrize(
    "category",
    [
        "none",
        "None",
        "NONE",
        "ocr",
        "context",
        "subject",
        "notation",
        "future_category",
        "સંદર્ભ",
        " ",
        "\t",
        "\n",
    ],
)
def test_pending_manual_review_rejects_nonempty_category(
    category,
):
    record = _make_manual_review_record(
        manual_issue_category=category,
    )

    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


# ------------------------------------------------------------
# Issue-bearing completed reviews
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "status",
    ["Needs Correction", "Unsuitable"],
)
@pytest.mark.parametrize(
    "category",
    [
        "context",
        "ocr",
        "subject",
        "boundary",
        "grammar",
        "truncation",
        "analogy",
        "diagram",
        "notation",
        "causality",
        "vague",
        "relevance",
        "causal_marker",
        "future_issue_category",
        "scientific_accuracy",
        "સંદર્ભ",
        "वैज्ञानिक_त्रुटि",
    ],
)
def test_manual_review_accepts_extensible_issue_categories(
    status,
    category,
):
    record = _make_completed_manual_review_record(
        status,
        manual_issue_category=category,
    )

    validate_manual_review_record(record)


@pytest.mark.parametrize(
    "status",
    ["Needs Correction", "Unsuitable"],
)
@pytest.mark.parametrize(
    "category",
    [
        "",
        " ",
        "\t",
        "\n",
        "none",
        "None",
        "NONE",
        "nOnE",
        " none",
        "none ",
        "\tNone\n",
    ],
)
def test_issue_bearing_manual_review_rejects_invalid_category(
    status,
    category,
):
    record = _make_completed_manual_review_record(
        status,
        manual_issue_category=category,
    )

    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


@pytest.mark.parametrize(
    "status",
    ["Needs Correction", "Unsuitable"],
)
def test_issue_bearing_review_does_not_require_suggestions(
    status,
):
    record = _make_completed_manual_review_record(
        status,
        suggested_question="",
        suggested_answer="",
    )

    validate_manual_review_record(record)


# ------------------------------------------------------------
# Acceptable review rules
# ------------------------------------------------------------

def test_acceptable_manual_review_accepts_none_category():
    record = _make_completed_manual_review_record(
        "Acceptable",
        manual_issue_category="none",
    )

    validate_manual_review_record(record)


@pytest.mark.parametrize(
    "category",
    [
        "",
        " ",
        "None",
        "NONE",
        " none",
        "none ",
        "ocr",
        "context",
        "notation",
        "future_category",
    ],
)
def test_acceptable_manual_review_rejects_invalid_category(
    category,
):
    record = _make_completed_manual_review_record(
        "Acceptable",
        manual_issue_category=category,
    )

    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


def test_acceptable_manual_review_can_remain_unverified():
    record = _make_completed_manual_review_record(
        "Acceptable",
        source_verified="No",
        reviewer_check="Pending",
    )

    validate_manual_review_record(record)

    normalized = normalize_manual_review_record(record)

    assert normalized["source_verified"] is False
    assert normalized["reviewer_check"] == "Pending"
    assert normalized["status"] == "Draft"


# ------------------------------------------------------------
# Manual review notes
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [
        "Needs Correction",
        "Unsuitable",
        "Acceptable",
    ],
)
@pytest.mark.parametrize(
    "notes",
    ["", " ", "\t", "\n", " \t\n "],
)
def test_completed_manual_review_requires_nonblank_notes(
    status,
    notes,
):
    record = _make_completed_manual_review_record(
        status,
        manual_review_notes=notes,
    )

    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


@pytest.mark.parametrize(
    "notes",
    [
        "Question requires correction.",
        "પ્રશ્નમાં વૈજ્ઞાનિક ભૂલ છે.",
        "प्रश्न में वैज्ञानिक त्रुटि है।",
        "O-H, CH₃, C₂H₅, H₂SO₄",
        "First observation.\nSecond observation.",
        "  Preserve surrounding whitespace.  ",
    ],
)
def test_manual_review_preserves_multilingual_notes(notes):
    record = _make_completed_manual_review_record(
        manual_review_notes=notes,
    )

    normalized = normalize_manual_review_record(record)

    assert normalized["manual_review_notes"] == notes


@pytest.mark.parametrize(
    "notes",
    ["", " ", "\t", "\n"],
)
def test_pending_manual_review_accepts_optional_notes(notes):
    record = _make_manual_review_record(
        manual_review_notes=notes,
    )

    validate_manual_review_record(record)


# ------------------------------------------------------------
# Review field type validation
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "manual_issue_category",
        "manual_review_notes",
        "suggested_question",
        "suggested_answer",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        [],
        {},
        (),
        b"text",
    ],
)
def test_manual_review_rejects_nonstring_review_fields(
    field,
    value,
):
    record = _make_manual_review_record(
        **{field: value},
    )

    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


# ------------------------------------------------------------
# Suggested question and answer validation
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [
        "Pending",
        "Needs Correction",
        "Unsuitable",
        "Acceptable",
    ],
)
@pytest.mark.parametrize(
    "field",
    ["suggested_question", "suggested_answer"],
)
@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "Corrected English content.",
        "સુધારેલ ગુજરાતી લખાણ.",
        "संशोधित हिन्दी सामग्री।",
        "O-H, CH₃, C₂H₅, H₂SO₄",
        "First line.\nSecond line.",
    ],
)
def test_manual_review_accepts_optional_suggested_content(
    status,
    field,
    value,
):
    if status == "Pending":
        record = _make_manual_review_record()
    else:
        record = _make_completed_manual_review_record(status)

    record[field] = value

    validate_manual_review_record(record)

    normalized = normalize_manual_review_record(record)

    assert normalized[field] == value


def test_manual_review_preserves_original_question_and_answer():
    record = _make_completed_manual_review_record(
        suggested_question="Completely different question.",
        suggested_answer="Completely different answer.",
    )

    original_question = record["question"]
    original_answer = record["answer"]

    normalized = normalize_manual_review_record(record)

    assert normalized["question"] == original_question
    assert normalized["answer"] == original_answer

    assert (
        normalized["suggested_question"]
        == "Completely different question."
    )

    assert (
        normalized["suggested_answer"]
        == "Completely different answer."
    )


def test_manual_review_accepts_identical_suggestions():
    record = _make_completed_manual_review_record()

    record["suggested_question"] = record["question"]
    record["suggested_answer"] = record["answer"]

    validate_manual_review_record(record)


# ------------------------------------------------------------
# Three-state source verification
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "value,expected",
    [
        (True, True),
        (False, False),
        (None, None),
        ("Yes", True),
        ("YES", True),
        ("yes", True),
        ("True", True),
        ("TRUE", True),
        ("true", True),
        ("1", True),
        (" Yes ", True),
        ("No", False),
        ("NO", False),
        ("no", False),
        ("False", False),
        ("FALSE", False),
        ("false", False),
        ("0", False),
        (" No ", False),
        ("", None),
        (" ", None),
        ("\t", None),
        ("Unknown", None),
        ("UNKNOWN", None),
        ("unknown", None),
        ("Pending", None),
        ("PENDING", None),
        ("pending", None),
        (" Unknown ", None),
    ],
)
def test_manual_review_normalizes_source_verification(
    value,
    expected,
):
    record = _make_manual_review_record(
        source_verified=value,
    )

    validate_manual_review_record(record)

    normalized = normalize_manual_review_record(record)

    assert normalized["source_verified"] is expected


@pytest.mark.parametrize(
    "value",
    [
        0,
        1,
        -1,
        1.0,
        0.0,
        [],
        {},
        (),
        "Verified",
        "Unverified",
        "Approved",
        "Rejected",
        "Maybe",
        "null",
        "None",
        "2",
        "y",
        "n",
        "હા",
        "ના",
    ],
)
def test_manual_review_rejects_invalid_source_verification(
    value,
):
    record = _make_manual_review_record(
        source_verified=value,
    )

    with pytest.raises(ReviewDataError):
        validate_manual_review_record(record)


@pytest.mark.parametrize(
    "status",
    [
        "Pending",
        "Needs Correction",
        "Unsuitable",
        "Acceptable",
    ],
)
@pytest.mark.parametrize(
    "verified",
    [True, False, None],
)
def test_manual_review_source_verification_is_independent(
    status,
    verified,
):
    if status == "Pending":
        record = _make_manual_review_record()
    else:
        record = _make_completed_manual_review_record(status)

    record["source_verified"] = verified

    validate_manual_review_record(record)

    normalized = normalize_manual_review_record(record)

    assert normalized["source_verified"] is verified
    assert normalized["manual_review_status"] == status


# ------------------------------------------------------------
# Manual review normalization
# ------------------------------------------------------------

def test_manual_review_normalizes_base_draft_fields():
    record = _make_manual_review_record(
        page_number=" 0063 ",
        source_sha256="AB" * 32,
        flags="ocr; notation;ocr;;context",
        source_verified="No",
    )

    normalized = normalize_manual_review_record(record)

    assert normalized["page_number"] == 63
    assert type(normalized["page_number"]) is int

    assert normalized["source_sha256"] == "ab" * 32

    assert normalized["flags"] == [
        "ocr",
        "notation",
        "context",
    ]

    assert normalized["source_verified"] is False


@pytest.mark.parametrize(
    "page_number,expected",
    [
        (1, 1),
        (63, 63),
        ("1", 1),
        ("0063", 63),
        (" 63 ", 63),
    ],
)
def test_manual_review_normalizes_page_numbers(
    page_number,
    expected,
):
    record = _make_manual_review_record(
        page_number=page_number,
    )

    normalized = normalize_manual_review_record(record)

    assert normalized["page_number"] == expected
    assert type(normalized["page_number"]) is int


@pytest.mark.parametrize(
    "flags,expected",
    [
        (None, []),
        ("", []),
        ("ocr", ["ocr"]),
        ("ocr;ocr", ["ocr"]),
        ("ocr; notation", ["ocr", "notation"]),
        (["ocr", "ocr", " notation "], ["ocr", "notation"]),
    ],
)
def test_manual_review_normalizes_flags(flags, expected):
    record = _make_manual_review_record(flags=flags)

    normalized = normalize_manual_review_record(record)

    assert normalized["flags"] == expected


def test_manual_review_normalizes_only_supported_fields():
    record = _make_completed_manual_review_record(
        page_number="0063",
        source_sha256="A" * 64,
        flags="ocr;ocr;notation",
        source_verified="Unknown",
        manual_review_notes="  ગુજરાતી નોંધ.  ",
        suggested_question="સુધારેલ પ્રશ્ન.",
        suggested_answer="CH₃ અને C₂H₅",
        custom_metadata={
            "reviewer": "example",
            "values": [1, 2, 3],
        },
    )

    expected = deepcopy(record)

    expected["page_number"] = 63
    expected["source_sha256"] = "a" * 64
    expected["flags"] = ["ocr", "notation"]
    expected["source_verified"] = None

    normalized = normalize_manual_review_record(record)

    assert normalized == expected
    assert set(normalized) == set(record)


def test_manual_review_normalization_preserves_original_record():
    record = _make_completed_manual_review_record(
        page_number="0063",
        source_sha256="A" * 64,
        source_verified="Yes",
        flags=["ocr", "ocr"],
        custom_metadata={"items": ["original"]},
    )

    original = deepcopy(record)

    normalize_manual_review_record(record)

    assert record == original


def test_manual_review_normalization_returns_independent_copy():
    record = _make_manual_review_record(
        flags=["ocr"],
        custom_metadata={
            "nested": {
                "items": ["original"],
            },
        },
    )

    normalized = normalize_manual_review_record(record)

    assert normalized is not record
    assert normalized["flags"] is not record["flags"]

    assert (
        normalized["custom_metadata"]
        is not record["custom_metadata"]
    )

    assert (
        normalized["custom_metadata"]["nested"]
        is not record["custom_metadata"]["nested"]
    )

    normalized["flags"].append("new_flag")

    normalized["custom_metadata"]["nested"]["items"].append(
        "modified",
    )

    assert record["flags"] == ["ocr"]

    assert (
        record["custom_metadata"]["nested"]["items"]
        == ["original"]
    )


@pytest.mark.parametrize(
    "status",
    [
        "Pending",
        "Needs Correction",
        "Unsuitable",
        "Acceptable",
    ],
)
def test_manual_review_normalization_is_idempotent(status):
    if status == "Pending":
        record = _make_manual_review_record()
    else:
        record = _make_completed_manual_review_record(status)

    first = normalize_manual_review_record(record)
    second = normalize_manual_review_record(first)

    assert first == second
    assert first is not second

    validate_manual_review_record(first)
    validate_manual_review_record(second)


@pytest.mark.parametrize(
    "overrides",
    [
        {"manual_review_status": "Invalid"},
        {"manual_issue_category": "ocr"},
        {"source_verified": "Maybe"},
        {"suggested_question": None},
        {"suggested_answer": 123},
        {"page_number": 0},
        {"source_sha256": "invalid"},
    ],
)
def test_manual_review_normalization_rejects_invalid_records(
    overrides,
):
    record = _make_manual_review_record(**overrides)
    original = deepcopy(record)

    with pytest.raises(ReviewDataError):
        normalize_manual_review_record(record)

    assert record == original


# ------------------------------------------------------------
# Manual review collection validation
# ------------------------------------------------------------

def test_manual_review_collection_accepts_empty_list():
    validate_manual_review_records([])


def test_manual_review_collection_accepts_single_record():
    validate_manual_review_records(
        [_make_manual_review_record()],
    )


def test_manual_review_collection_accepts_mixed_statuses():
    records = [
        _make_manual_review_record(
            draft_id="DQ-MANUAL-004",
        ),
        _make_completed_manual_review_record(
            "Needs Correction",
            draft_id="DQ-MANUAL-002",
        ),
        _make_completed_manual_review_record(
            "Unsuitable",
            draft_id="DQ-MANUAL-003",
        ),
        _make_completed_manual_review_record(
            "Acceptable",
            draft_id="DQ-MANUAL-001",
        ),
    ]

    validate_manual_review_records(records)


def test_manual_review_collection_accepts_same_source_page():
    records = [
        _make_manual_review_record(
            draft_id="DQ-MANUAL-001",
        ),
        _make_manual_review_record(
            draft_id="DQ-MANUAL-002",
        ),
    ]

    validate_manual_review_records(records)


def test_manual_review_collection_rejects_duplicate_draft_ids():
    records = [
        _make_manual_review_record(),
        _make_manual_review_record(),
    ]

    with pytest.raises(ReviewDataError):
        validate_manual_review_records(records)


def test_manual_review_collection_rejects_duplicates_across_statuses():
    records = [
        _make_manual_review_record(),
        _make_completed_manual_review_record(
            "Acceptable",
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_manual_review_records(records)


def test_manual_review_accepts_same_id_in_separate_collections():
    original = [
        _make_manual_review_record(),
    ]

    completed = [
        _make_completed_manual_review_record(
            "Needs Correction",
        ),
    ]

    validate_manual_review_records(original)
    validate_manual_review_records(completed)


@pytest.mark.parametrize(
    "records",
    [
        None,
        True,
        False,
        0,
        1,
        "",
        "records",
        {},
        (),
        set(),
    ],
)
def test_manual_review_collection_requires_list(records):
    with pytest.raises(ReviewDataError):
        validate_manual_review_records(records)


@pytest.mark.parametrize(
    "invalid_record",
    [
        None,
        True,
        1,
        "",
        [],
        {},
    ],
)
def test_manual_review_collection_rejects_invalid_members(
    invalid_record,
):
    records = [
        _make_manual_review_record(),
        invalid_record,
    ]

    with pytest.raises(ReviewDataError, match=r"position 2"):
        validate_manual_review_records(records)


def test_manual_review_collection_reports_invalid_record_position():
    records = [
        _make_manual_review_record(
            draft_id="DQ-MANUAL-001",
        ),
        _make_manual_review_record(
            draft_id="DQ-MANUAL-002",
        ),
        _make_manual_review_record(
            draft_id="DQ-MANUAL-003",
            manual_review_status="Invalid",
        ),
    ]

    with pytest.raises(ReviewDataError, match=r"position 3"):
        validate_manual_review_records(records)


def test_manual_review_collection_preserves_original_records():
    records = [
        _make_manual_review_record(
            draft_id="DQ-MANUAL-001",
            source_verified="No",
        ),
        _make_completed_manual_review_record(
            "Needs Correction",
            draft_id="DQ-MANUAL-002",
            source_verified="Unknown",
        ),
    ]

    original = deepcopy(records)

    validate_manual_review_records(records)

    assert records == original


def test_invalid_manual_review_collection_preserves_input():
    records = [
        _make_manual_review_record(
            draft_id="DQ-MANUAL-001",
        ),
        _make_manual_review_record(
            draft_id="DQ-MANUAL-002",
            source_verified="Invalid",
        ),
    ]

    original = deepcopy(records)

    with pytest.raises(ReviewDataError):
        validate_manual_review_records(records)

    assert records == original


# ------------------------------------------------------------
# Historical manual review lifecycle compatibility
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "status,category",
    [
        ("Needs Correction", "notation"),
        ("Needs Correction", "context"),
        ("Needs Correction", "ocr"),
        ("Needs Correction", "subject"),
        ("Needs Correction", "diagram"),
        ("Needs Correction", "grammar"),
        ("Needs Correction", "boundary"),
        ("Unsuitable", "truncation"),
        ("Unsuitable", "diagram"),
        ("Unsuitable", "causal_marker"),
        ("Unsuitable", "context"),
        ("Unsuitable", "ocr"),
        ("Unsuitable", "boundary"),
        ("Unsuitable", "causality"),
        ("Unsuitable", "relevance"),
        ("Unsuitable", "analogy"),
        ("Unsuitable", "vague"),
        ("Acceptable", "none"),
    ],
)
def test_manual_review_accepts_historical_status_combinations(
    status,
    category,
):
    record = _make_completed_manual_review_record(
        status,
        manual_issue_category=category,
        manual_review_notes="Historical review observation.",
        suggested_question="",
        suggested_answer="",
        source_verified="No",
        reviewer_check="Pending",
    )

    validate_manual_review_record(record)

    normalized = normalize_manual_review_record(record)

    assert normalized["manual_review_status"] == status
    assert normalized["manual_issue_category"] == category
    assert normalized["source_verified"] is False
    assert normalized["reviewer_check"] == "Pending"
    assert normalized["suggested_question"] == ""
    assert normalized["suggested_answer"] == ""
    assert normalized["status"] == "Draft"


def test_manual_review_completion_does_not_modify_base_draft():
    original = _make_manual_review_record()

    completed = deepcopy(original)

    completed["manual_review_status"] = "Needs Correction"
    completed["manual_issue_category"] = "notation"
    completed["manual_review_notes"] = "Notation requires review."
    completed["suggested_question"] = "Explain the O-H bond."
    completed["suggested_answer"] = "Proposed scientific answer."

    validate_manual_review_record(original)
    validate_manual_review_record(completed)

    normalized_original = normalize_manual_review_record(
        original,
    )

    normalized_completed = normalize_manual_review_record(
        completed,
    )

    base_fields = [
        "draft_id",
        "status",
        "reuse_status",
        "question_language",
        "question_type",
        "question",
        "answer",
        "source_filename",
        "source_sha256",
        "page_number",
        "extraction_method",
        "rule_id",
        "flags",
        "duplicate_of",
        "source_excerpt",
        "reviewer_check",
        "reviewer_notes",
    ]

    for field in base_fields:
        assert (
            normalized_original[field]
            == normalized_completed[field]
        )

    assert normalized_completed["source_verified"] is False
    assert normalized_completed["status"] == "Draft"
    assert normalized_completed["reviewer_check"] == "Pending"


# ============================================================
# End of manual review validation tests
# ============================================================

# ============================================================
# Scientific review record validation
# ============================================================

from eduos_ocr.review_data import (
    validate_scientific_review_record,
    normalize_scientific_review_record,
    validate_scientific_review_records,
)


def _make_scientific_review_record(**overrides):
    record = {
        "review_id": "SR-00001",
        "draft_id": "DQ-SCIENCE-001",
        "source_filename": "chemistry.pdf",
        "source_sha256": "a" * 64,
        "page_number": "63",
        "question_language": "guj",
        "question_type": "reason",
        "rule_id": "guj_reason",
        "affected_field": "question",
        "suspicious_expression": "0-11",
        "detection_reason": (
            "Possible corrupted bond or functional group"
        ),
        "detector_version": "V1",
        "question": "0-11 બંધની ધ્રુવીયતા સમજાવો.",
        "answer": "CH₃ અને C₂H₅ જૂથોની અસર સમજાવો.",
        "source_excerpt": "રસાયણશાસ્ત્રનું મૂળ લખાણ.",
        "draft_flags": (
            "suspected_scientific_notation_corruption;"
            "ocr_review"
        ),
        "review_status": "Pending",
        "source_verified": "No",
        "verified_notation": "",
        "reviewer_notes": "",
    }

    record.update(overrides)
    return record


SCIENTIFIC_TEST_REQUIRED_FIELDS = (
    "review_id",
    "draft_id",
    "source_filename",
    "source_sha256",
    "page_number",
    "question_language",
    "question_type",
    "rule_id",
    "affected_field",
    "suspicious_expression",
    "detection_reason",
    "detector_version",
    "question",
    "answer",
    "source_excerpt",
    "draft_flags",
    "review_status",
    "source_verified",
    "verified_notation",
    "reviewer_notes",
)


SCIENTIFIC_TEST_NONEMPTY_FIELDS = (
    "review_id",
    "draft_id",
    "source_filename",
    "source_sha256",
    "question_language",
    "question_type",
    "rule_id",
    "affected_field",
    "suspicious_expression",
    "detection_reason",
    "detector_version",
    "review_status",
)


SCIENTIFIC_TEST_CONTENT_FIELDS = (
    "question",
    "answer",
    "source_excerpt",
    "verified_notation",
    "reviewer_notes",
)


def test_scientific_review_accepts_valid_record():
    record = _make_scientific_review_record()
    validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "record",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        "",
        "scientific review",
        [],
        (),
        {},
    ],
)
def test_scientific_review_rejects_invalid_record_types(record):
    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "field",
    SCIENTIFIC_TEST_REQUIRED_FIELDS,
)
def test_scientific_review_requires_all_fields(field):
    record = _make_scientific_review_record()
    del record[field]

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "field",
    SCIENTIFIC_TEST_NONEMPTY_FIELDS,
)
@pytest.mark.parametrize(
    "value",
    ["", " ", "\t", "\n", " \t\n "],
)
def test_scientific_review_rejects_blank_metadata(field, value):
    record = _make_scientific_review_record(
        **{field: value}
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "field",
    SCIENTIFIC_TEST_NONEMPTY_FIELDS
    + SCIENTIFIC_TEST_CONTENT_FIELDS,
)
@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        [],
        {},
        ["text"],
    ],
)
def test_scientific_review_rejects_nonstring_text_fields(
    field,
    value,
):
    record = _make_scientific_review_record(
        **{field: value}
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "field",
    [
        "source_excerpt",
        "verified_notation",
        "reviewer_notes",
    ],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", "\t", "\n"],
)
def test_scientific_review_accepts_optional_content(
    field,
    value,
):
    record = _make_scientific_review_record(
        **{field: value}
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)
    assert normalized[field] == value


def test_scientific_review_accepts_additional_metadata():
    record = _make_scientific_review_record(
        additional_metadata={
            "tags": ["scientific", "historical"],
            "version": 1,
        }
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert (
        normalized["additional_metadata"]
        == record["additional_metadata"]
    )


# ------------------------------------------------------------
# Review identifiers
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "review_id",
    [
        "SR-00001",
        "SR-00099",
        "SR-99999",
        "SR-FUTURE-001",
        "scientific-review-1",
        "review-2026",
        "વૈજ્ઞાનિક-001",
        "वैज्ञानिक-001",
    ],
)
def test_scientific_review_accepts_extensible_review_ids(
    review_id,
):
    record = _make_scientific_review_record(
        review_id=review_id
    )

    validate_scientific_review_record(record)

    assert (
        normalize_scientific_review_record(record)["review_id"]
        == review_id
    )


@pytest.mark.parametrize(
    "draft_id",
    [
        "DQ-001",
        "DQ-SCIENCE-001",
        "DQ-FUTURE-001",
        "historical-draft",
    ],
)
def test_scientific_review_accepts_extensible_draft_ids(
    draft_id,
):
    record = _make_scientific_review_record(
        draft_id=draft_id
    )

    validate_scientific_review_record(record)


# ------------------------------------------------------------
# Source metadata
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "filename",
    [
        "chemistry.pdf",
        "Std-12 Chemistry Part-2.pdf",
        "Gujarati Medium/chemistry.pdf",
        "રસાયણશાસ્ત્ર.pdf",
        "रसायन विज्ञान.pdf",
        "scanned_page.png",
    ],
)
def test_scientific_review_accepts_source_filenames(filename):
    record = _make_scientific_review_record(
        source_filename=filename
    )

    validate_scientific_review_record(record)

    assert (
        normalize_scientific_review_record(record)[
            "source_filename"
        ]
        == filename
    )


@pytest.mark.parametrize(
    "digest",
    [
        "a" * 64,
        "A" * 64,
        "0" * 64,
        "F" * 64,
        "0123456789abcdef" * 4,
        "0123456789ABCDEF" * 4,
        "aB" * 32,
    ],
)
def test_scientific_review_accepts_valid_hashes(digest):
    record = _make_scientific_review_record(
        source_sha256=digest
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["source_sha256"] == digest.lower()


@pytest.mark.parametrize(
    "digest",
    [
        "",
        " ",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "z" * 64,
        "a" * 63 + " ",
        " " + "a" * 63,
        "a" * 64 + "\n",
        "૦" * 64,
        "０" * 64,
        None,
        True,
        False,
        123,
        [],
        {},
    ],
)
def test_scientific_review_rejects_invalid_hashes(digest):
    record = _make_scientific_review_record(
        source_sha256=digest
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "page_number, expected",
    [
        (1, 1),
        (63, 63),
        (1000, 1000),
        ("1", 1),
        ("63", 63),
        ("0063", 63),
        (" 63 ", 63),
        ("\t63\n", 63),
    ],
)
def test_scientific_review_normalizes_valid_pages(
    page_number,
    expected,
):
    record = _make_scientific_review_record(
        page_number=page_number
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["page_number"] == expected
    assert type(normalized["page_number"]) is int


@pytest.mark.parametrize(
    "page_number",
    [
        0,
        -1,
        -63,
        "0",
        "000",
        "-1",
        "+1",
        "1.0",
        "1e2",
        "",
        " ",
        "one",
        "૧",
        "१",
        "１",
        "1_000",
        1.0,
        1.5,
        True,
        False,
        None,
        [],
        {},
    ],
)
def test_scientific_review_rejects_invalid_pages(page_number):
    record = _make_scientific_review_record(
        page_number=page_number
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


# ------------------------------------------------------------
# Language and question type
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "language",
    ["eng", "hin", "guj"],
)
def test_scientific_review_accepts_supported_languages(
    language,
):
    record = _make_scientific_review_record(
        question_language=language
    )

    validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "language",
    [
        "",
        " ",
        "unknown",
        "fra",
        "english",
        "gujarati",
        "hindi",
        "ENG",
        "GUJ",
        " eng ",
        None,
        True,
        1,
    ],
)
def test_scientific_review_rejects_invalid_languages(
    language,
):
    record = _make_scientific_review_record(
        question_language=language
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "question_type",
    [
        "reason",
        "definition",
        "qa",
        "short_answer",
        "future_question_type",
    ],
)
def test_scientific_review_accepts_question_types(
    question_type,
):
    record = _make_scientific_review_record(
        question_type=question_type
    )

    validate_scientific_review_record(record)


# ------------------------------------------------------------
# Affected field and exact expression matching
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "field",
    ["question", "answer"],
)
def test_scientific_review_accepts_supported_affected_fields(
    field,
):
    record = _make_scientific_review_record(
        affected_field=field,
        question="Explain the 0-11 bond.",
        answer="The 0-11 bond is discussed here.",
    )

    validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "field",
    [
        "",
        " ",
        "Question",
        "Answer",
        "QUESTION",
        "ANSWER",
        " question",
        "answer ",
        "source_excerpt",
        "verified_notation",
        "both",
        "unknown",
        None,
        True,
        1,
        [],
        {},
    ],
)
def test_scientific_review_rejects_invalid_affected_fields(
    field,
):
    record = _make_scientific_review_record(
        affected_field=field
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "expression",
    [
        "0-11",
        "O-H",
        "CH3",
        "CH₃",
        "C₂H₅",
        "H₂SO₄",
        "α",
        "β",
        "sp³",
        "120°",
        "NH₂",
        "ધ્રુવીયતા",
        "रासायनिक",
    ],
)
@pytest.mark.parametrize(
    "field",
    ["question", "answer"],
)
def test_scientific_review_accepts_exact_expressions(
    expression,
    field,
):
    record = _make_scientific_review_record(
        affected_field=field,
        suspicious_expression=expression,
        **{field: f"Original text: {expression}."},
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["suspicious_expression"] == expression


@pytest.mark.parametrize(
    "field",
    ["question", "answer"],
)
def test_scientific_review_accepts_repeated_expressions(field):
    record = _make_scientific_review_record(
        affected_field=field,
        suspicious_expression="0-11",
        **{field: "0-11 and 0-11 appear repeatedly."},
    )

    validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "field",
    ["question", "answer"],
)
def test_scientific_review_rejects_missing_expression(field):
    record = _make_scientific_review_record(
        affected_field=field,
        suspicious_expression="missing-expression",
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


def test_scientific_review_rejects_expression_in_wrong_field():
    record = _make_scientific_review_record(
        affected_field="answer",
        suspicious_expression="0-11",
        question="Explain the 0-11 bond.",
        answer="Original answer without that expression.",
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


def test_scientific_review_rejects_expression_only_in_excerpt():
    record = _make_scientific_review_record(
        affected_field="question",
        suspicious_expression="CH₃",
        question="Explain the chemical reaction.",
        source_excerpt="Original source contains CH₃.",
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "expression, content",
    [
        ("CH₃", "CH3"),
        ("CH3", "CH₃"),
        ("O-H", "o-h"),
        ("α", "a"),
        ("β", "B"),
        ("O-H", "O–H"),
    ],
)
def test_scientific_review_requires_literal_expression_match(
    expression,
    content,
):
    record = _make_scientific_review_record(
        suspicious_expression=expression,
        question=content,
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "field",
    ["question", "answer"],
)
def test_scientific_review_rejects_empty_affected_text(field):
    record = _make_scientific_review_record(
        affected_field=field,
        **{field: ""},
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


def test_scientific_review_accepts_empty_unaffected_answer():
    record = _make_scientific_review_record(
        affected_field="question",
        answer="",
    )

    validate_scientific_review_record(record)


def test_scientific_review_accepts_empty_unaffected_question():
    record = _make_scientific_review_record(
        affected_field="answer",
        suspicious_expression="CH₃",
        question="",
    )

    validate_scientific_review_record(record)


# ------------------------------------------------------------
# Detector versions and detection reasons
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "version",
    [
        "V1",
        "V2",
        "V3",
        "V4",
        "V10",
        "V3.1",
        "future-detector",
        "custom-scientific-detector",
    ],
)
def test_scientific_review_accepts_extensible_detector_versions(
    version,
):
    record = _make_scientific_review_record(
        detector_version=version
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["detector_version"] == version


@pytest.mark.parametrize(
    "reason",
    [
        "Possible corrupted chemical formula",
        "Possible corrupted gas formula",
        "Possible corrupted reagent formula",
        "Possible reaction mechanism corruption",
        "Possible chemical subscript corruption",
        "Possible missing degree symbol",
        "Possible malformed chemical bond",
        "Possible corrupted chemical structure",
        "Possible hybridization notation corruption",
        "Possible chemical directing prefix corruption",
        "Possible missing chemical subscript",
        "Possible corrupted bond or functional group",
        "Possible chemical position prefix corruption",
        "Possible reagent notation corruption",
        "Possible electron symbol corruption",
        "Possible Greek symbol corruption",
        "Possible aldol Greek symbol corruption",
        "Possible corrupted amine notation",
        "Possible corrupted functional group",
        "Possible stereochemical notation corruption",
        "Possible carbon position corruption",
        "Possible amino acid carbon symbol corruption",
        "Scientific notation review",
        "Future scientific detection reason",
        "સંભવિત વૈજ્ઞાનિક ભૂલ",
        "संभावित वैज्ञानिक त्रुटि",
    ],
)
def test_scientific_review_accepts_extensible_detection_reasons(
    reason,
):
    record = _make_scientific_review_record(
        detection_reason=reason
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["detection_reason"] == reason


# ------------------------------------------------------------
# Draft flags and finding independence
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "flags, expected",
    [
        (None, []),
        ("", []),
        (" ", []),
        ("ocr_review", ["ocr_review"]),
        ("ocr_review;ocr_review", ["ocr_review"]),
        (
            "ocr_review; notation",
            ["ocr_review", "notation"],
        ),
        (
            ["ocr_review", "notation", "ocr_review"],
            ["ocr_review", "notation"],
        ),
        (
            "suspected_scientific_notation_corruption",
            ["suspected_scientific_notation_corruption"],
        ),
        (
            "ocr_review;; notation; ",
            ["ocr_review", "notation"],
        ),
    ],
)
def test_scientific_review_normalizes_draft_flags(
    flags,
    expected,
):
    record = _make_scientific_review_record(
        draft_flags=flags
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["draft_flags"] == expected


@pytest.mark.parametrize(
    "flags",
    [
        True,
        False,
        0,
        1,
        1.5,
        {},
        (),
        ["ocr_review", None],
        ["ocr_review", 1],
        ["ocr_review", True],
        [["ocr_review"]],
    ],
)
def test_scientific_review_rejects_invalid_draft_flags(flags):
    record = _make_scientific_review_record(
        draft_flags=flags
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "flags",
    [
        None,
        "",
        [],
        "ocr_review",
        ["context_review"],
        "future_flag",
    ],
)
def test_scientific_review_does_not_require_science_flag(flags):
    record = _make_scientific_review_record(
        draft_flags=flags
    )

    validate_scientific_review_record(record)


# ------------------------------------------------------------
# Review status and source verification
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [
        "Pending",
        "Reviewed",
        "Approved",
        "Rejected",
        "Needs Correction",
        "Completed",
        "In Progress",
        "Future review status",
    ],
)
def test_scientific_review_accepts_extensible_review_statuses(
    status,
):
    record = _make_scientific_review_record(
        review_status=status
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["review_status"] == status


@pytest.mark.parametrize(
    "value, expected",
    [
        (True, True),
        (False, False),
        (None, None),
        ("Yes", True),
        ("YES", True),
        ("yes", True),
        ("True", True),
        ("TRUE", True),
        ("true", True),
        ("1", True),
        (" Yes ", True),
        ("No", False),
        ("NO", False),
        ("no", False),
        ("False", False),
        ("FALSE", False),
        ("false", False),
        ("0", False),
        (" No ", False),
        ("", None),
        (" ", None),
        ("\t", None),
        ("Unknown", None),
        ("UNKNOWN", None),
        ("unknown", None),
        ("Pending", None),
        ("PENDING", None),
        ("pending", None),
        (" Unknown ", None),
    ],
)
def test_scientific_review_normalizes_source_verification(
    value,
    expected,
):
    record = _make_scientific_review_record(
        source_verified=value
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["source_verified"] is expected


@pytest.mark.parametrize(
    "value",
    [
        0,
        1,
        -1,
        0.0,
        1.0,
        [],
        {},
        (),
        "Verified",
        "Unverified",
        "Approved",
        "Rejected",
        "Maybe",
        "null",
        "None",
        "2",
        "y",
        "n",
        "હા",
        "ના",
    ],
)
def test_scientific_review_rejects_invalid_source_verification(
    value,
):
    record = _make_scientific_review_record(
        source_verified=value
    )

    with pytest.raises(ReviewDataError):
        validate_scientific_review_record(record)


@pytest.mark.parametrize(
    "status",
    [
        "Pending",
        "Reviewed",
        "Approved",
        "Rejected",
        "Future status",
    ],
)
@pytest.mark.parametrize(
    "verified",
    [True, False, None],
)
def test_scientific_review_source_verification_is_independent(
    status,
    verified,
):
    record = _make_scientific_review_record(
        review_status=status,
        source_verified=verified,
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["review_status"] == status
    assert normalized["source_verified"] is verified


@pytest.mark.parametrize(
    "notation",
    [
        "",
        " ",
        "O-H",
        "CH₃",
        "C₂H₅",
        "H₂SO₄",
        "α",
        "β",
        "sp³",
        "120°",
    ],
)
@pytest.mark.parametrize(
    "verified",
    [True, False, None],
)
def test_scientific_review_preserves_verified_notation(
    notation,
    verified,
):
    record = _make_scientific_review_record(
        verified_notation=notation,
        source_verified=verified,
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["verified_notation"] == notation
    assert normalized["source_verified"] is verified


def test_scientific_review_notation_does_not_imply_verification():
    record = _make_scientific_review_record(
        verified_notation="O-H",
        source_verified="No",
    )

    normalized = normalize_scientific_review_record(record)

    assert normalized["verified_notation"] == "O-H"
    assert normalized["source_verified"] is False
    assert normalized["review_status"] == "Pending"


# ------------------------------------------------------------
# Multilingual and scientific content preservation
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "notes",
    [
        "",
        "Scientific review completed.",
        "મૂળ લખાણની ચકાસણી જરૂરી છે.",
        "मूल पाठ की जाँच आवश्यक है।",
        "O-H, CH₃, C₂H₅, α, β, sp³",
        "First observation.\nSecond observation.",
        "  Preserve surrounding whitespace.  ",
    ],
)
def test_scientific_review_preserves_reviewer_notes(notes):
    record = _make_scientific_review_record(
        reviewer_notes=notes
    )

    normalized = normalize_scientific_review_record(record)

    assert normalized["reviewer_notes"] == notes


@pytest.mark.parametrize(
    "language, question, answer, expression",
    [
        (
            "eng",
            "Explain the O-H bond.",
            "CH₃ and C₂H₅ groups affect polarity.",
            "O-H",
        ),
        (
            "guj",
            "O-H બંધની ધ્રુવીયતા સમજાવો.",
            "CH₃ અને C₂H₅ જૂથોની અસર.",
            "O-H",
        ),
        (
            "hin",
            "O-H बंध की ध्रुवीयता समझाइए।",
            "CH₃ और C₂H₅ समूहों का प्रभाव।",
            "O-H",
        ),
    ],
)
def test_scientific_review_preserves_multilingual_content(
    language,
    question,
    answer,
    expression,
):
    record = _make_scientific_review_record(
        question_language=language,
        question=question,
        answer=answer,
        suspicious_expression=expression,
    )

    normalized = normalize_scientific_review_record(record)

    assert normalized["question_language"] == language
    assert normalized["question"] == question
    assert normalized["answer"] == answer
    assert normalized["suspicious_expression"] == expression


# ------------------------------------------------------------
# Normalization integrity
# ------------------------------------------------------------

def test_scientific_review_normalizes_only_supported_fields():
    record = _make_scientific_review_record(
        page_number="0063",
        source_sha256="A" * 64,
        draft_flags="ocr_review; notation;ocr_review",
        source_verified=" No ",
        verified_notation="O-H",
        reviewer_notes="  Original reviewer notes.  ",
        additional_metadata={
            "values": [1, 2, 3],
        },
    )

    expected = deepcopy(record)

    expected["page_number"] = 63
    expected["source_sha256"] = "a" * 64
    expected["draft_flags"] = [
        "ocr_review",
        "notation",
    ]
    expected["source_verified"] = False

    normalized = normalize_scientific_review_record(record)

    assert normalized == expected


def test_scientific_review_validation_preserves_original():
    record = _make_scientific_review_record()
    original = deepcopy(record)

    validate_scientific_review_record(record)

    assert record == original


def test_scientific_review_normalization_preserves_original():
    record = _make_scientific_review_record(
        page_number="0063",
        source_sha256="A" * 64,
        source_verified=" No ",
    )

    original = deepcopy(record)

    normalize_scientific_review_record(record)

    assert record == original


def test_scientific_review_normalization_returns_deep_copy():
    record = _make_scientific_review_record(
        draft_flags=["ocr_review"],
        additional_metadata={
            "nested": {
                "tags": ["original"],
            }
        },
    )

    original = deepcopy(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized is not record
    assert normalized["draft_flags"] is not record["draft_flags"]

    assert (
        normalized["additional_metadata"]
        is not record["additional_metadata"]
    )

    normalized["draft_flags"].append("new_flag")

    normalized["additional_metadata"]["nested"]["tags"].append(
        "new_tag"
    )

    assert record == original


@pytest.mark.parametrize(
    "verified",
    [True, False, None, "Yes", "No", "Unknown"],
)
def test_scientific_review_normalization_is_idempotent(
    verified,
):
    record = _make_scientific_review_record(
        page_number="0063",
        source_sha256="A" * 64,
        draft_flags="ocr_review;notation;ocr_review",
        source_verified=verified,
    )

    first = normalize_scientific_review_record(record)
    second = normalize_scientific_review_record(first)

    assert first == second
    assert first is not second

    validate_scientific_review_record(first)
    validate_scientific_review_record(second)


@pytest.mark.parametrize(
    "overrides",
    [
        {"review_id": ""},
        {"draft_id": ""},
        {"source_sha256": "invalid"},
        {"page_number": 0},
        {"question_language": "unknown"},
        {"affected_field": "both"},
        {"suspicious_expression": "missing-expression"},
        {"detector_version": ""},
        {"detection_reason": ""},
        {"draft_flags": 123},
        {"review_status": ""},
        {"source_verified": "Maybe"},
        {"verified_notation": None},
        {"reviewer_notes": []},
    ],
)
def test_scientific_review_normalization_rejects_invalid_records(
    overrides,
):
    record = _make_scientific_review_record(**overrides)

    original = deepcopy(record)

    with pytest.raises(ReviewDataError):
        normalize_scientific_review_record(record)

    assert record == original


# ------------------------------------------------------------
# Scientific review collection validation
# ------------------------------------------------------------

def test_scientific_review_collection_accepts_empty_list():
    validate_scientific_review_records([])


def test_scientific_review_collection_accepts_single_record():
    validate_scientific_review_records(
        [_make_scientific_review_record()]
    )


def test_scientific_review_collection_accepts_multiple_drafts():
    records = [
        _make_scientific_review_record(),
        _make_scientific_review_record(
            review_id="SR-00002",
            draft_id="DQ-SCIENCE-002",
        ),
    ]

    validate_scientific_review_records(records)


def test_scientific_review_collection_accepts_multiple_findings():
    records = [
        _make_scientific_review_record(),
        _make_scientific_review_record(
            review_id="SR-00002",
            affected_field="answer",
            suspicious_expression="CH₃",
        ),
        _make_scientific_review_record(
            review_id="SR-00003",
            affected_field="answer",
            suspicious_expression="C₂H₅",
        ),
    ]

    validate_scientific_review_records(records)


def test_scientific_review_collection_accepts_same_expression():
    records = [
        _make_scientific_review_record(
            answer="The 0-11 bond is discussed here.",
        ),
        _make_scientific_review_record(
            review_id="SR-00002",
            affected_field="answer",
            answer="The 0-11 bond is discussed here.",
        ),
    ]

    validate_scientific_review_records(records)


def test_scientific_review_collection_accepts_different_reasons():
    records = [
        _make_scientific_review_record(),
        _make_scientific_review_record(
            review_id="SR-00002",
            detection_reason="Possible malformed chemical bond",
        ),
    ]

    validate_scientific_review_records(records)


def test_scientific_review_collection_accepts_unsorted_ids():
    records = [
        _make_scientific_review_record(
            review_id="SR-00099",
        ),
        _make_scientific_review_record(
            review_id="SR-00001",
            draft_id="DQ-SCIENCE-002",
        ),
        _make_scientific_review_record(
            review_id="SR-FUTURE-001",
            draft_id="DQ-SCIENCE-003",
        ),
    ]

    validate_scientific_review_records(records)


def test_scientific_review_collection_rejects_duplicate_ids():
    records = [
        _make_scientific_review_record(),
        _make_scientific_review_record(
            draft_id="DQ-SCIENCE-002",
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_scientific_review_records(records)


def test_scientific_review_collection_rejects_duplicate_findings():
    records = [
        _make_scientific_review_record(),
        _make_scientific_review_record(
            review_id="SR-00002",
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_scientific_review_records(records)


def test_scientific_review_duplicate_identity_excludes_version():
    records = [
        _make_scientific_review_record(
            detector_version="V1",
        ),
        _make_scientific_review_record(
            review_id="SR-00002",
            detector_version="V2",
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_scientific_review_records(records)


def test_scientific_review_duplicate_identity_excludes_status():
    records = [
        _make_scientific_review_record(
            review_status="Pending",
        ),
        _make_scientific_review_record(
            review_id="SR-00002",
            review_status="Reviewed",
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_scientific_review_records(records)


def test_scientific_review_collection_rejects_repeated_object():
    record = _make_scientific_review_record()

    with pytest.raises(ReviewDataError):
        validate_scientific_review_records(
            [record, record]
        )


def test_scientific_review_allows_separate_collection_snapshots():
    original = _make_scientific_review_record()

    completed = _make_scientific_review_record(
        review_status="Reviewed",
        verified_notation="O-H",
        reviewer_notes="Scientific finding reviewed.",
    )

    validate_scientific_review_records([original])
    validate_scientific_review_records([completed])


@pytest.mark.parametrize(
    "records",
    [
        None,
        True,
        False,
        0,
        1,
        1.5,
        "",
        "scientific records",
        {},
        (),
    ],
)
def test_scientific_review_collection_requires_list(records):
    with pytest.raises(ReviewDataError):
        validate_scientific_review_records(records)


@pytest.mark.parametrize(
    "invalid_record",
    [
        None,
        True,
        False,
        1,
        "",
        [],
        {},
    ],
)
def test_scientific_review_collection_rejects_invalid_members(
    invalid_record,
):
    records = [
        _make_scientific_review_record(),
        invalid_record,
    ]

    with pytest.raises(ReviewDataError):
        validate_scientific_review_records(records)


def test_scientific_review_collection_reports_invalid_position():
    records = [
        _make_scientific_review_record(),
        _make_scientific_review_record(
            review_id="SR-00002",
            page_number=0,
        ),
    ]

    with pytest.raises(
        ReviewDataError,
        match="position 2",
    ):
        validate_scientific_review_records(records)


def test_scientific_review_collection_preserves_records():
    records = [
        _make_scientific_review_record(),
        _make_scientific_review_record(
            review_id="SR-00002",
            draft_id="DQ-SCIENCE-002",
            source_sha256="A" * 64,
            page_number="0063",
        ),
    ]

    original = deepcopy(records)

    validate_scientific_review_records(records)

    assert records == original


def test_invalid_scientific_review_collection_preserves_input():
    records = [
        _make_scientific_review_record(),
        _make_scientific_review_record(
            review_id="SR-00002",
            source_verified="Maybe",
        ),
    ]

    original = deepcopy(records)

    with pytest.raises(ReviewDataError):
        validate_scientific_review_records(records)

    assert records == original


# ------------------------------------------------------------
# Historical scientific review compatibility
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "version",
    ["V1", "V2"],
)
@pytest.mark.parametrize(
    "field",
    ["question", "answer"],
)
def test_scientific_review_accepts_historical_configurations(
    version,
    field,
):
    record = _make_scientific_review_record(
        detector_version=version,
        affected_field=field,
        question="Explain the 0-11 bond.",
        answer="The 0-11 bond affects polarity.",
        question_language="guj",
        question_type="reason",
        review_status="Pending",
        source_verified="No",
        verified_notation="",
        reviewer_notes="",
    )

    validate_scientific_review_record(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["source_verified"] is False
    assert normalized["review_status"] == "Pending"
    assert normalized["verified_notation"] == ""
    assert normalized["reviewer_notes"] == ""


def test_scientific_review_preserves_original_educational_content():
    record = _make_scientific_review_record(
        review_status="Reviewed",
        verified_notation="O-H",
        reviewer_notes="Suggested scientific notation.",
        source_verified="No",
    )

    original = deepcopy(record)

    normalized = normalize_scientific_review_record(record)

    assert normalized["question"] == original["question"]
    assert normalized["answer"] == original["answer"]

    assert (
        normalized["source_excerpt"]
        == original["source_excerpt"]
    )

    assert (
        normalized["suspicious_expression"]
        == original["suspicious_expression"]
    )

    assert normalized["verified_notation"] == "O-H"
    assert normalized["source_verified"] is False
    assert record == original

# ============================================================
# Historical comparison report validation tests
# ============================================================

from eduos_ocr.review_data import (
    normalize_comparison_text,
    validate_comparison_record,
    normalize_comparison_record,
    validate_comparison_records,
    validate_comparison_report_relationships,
)


def _make_comparison_record(
    status="Retained unchanged",
    **overrides,
):
    record = {
        "comparison_status": status,
        "source_filename": "chemistry.pdf",
        "page_number": "22",
        "old_question": "What is Ethanol?",
        "old_answer": "A colourless liquid.",
        "new_question": "What is Ethanol?",
        "new_answer": "A colourless liquid.",
        "old_rule_id": "en_is_a_weak",
        "new_rule_id": "en_is_a_weak",
        "old_flags": "weak_pattern",
        "new_flags": "weak_pattern",
    }

    if status == "Retained, answer modified":
        record["new_answer"] = (
            "Ethanol is a colourless liquid."
        )

    elif status == "Removed":
        record.update({
            "new_question": "",
            "new_answer": "",
            "new_rule_id": "",
            "new_flags": "",
        })

    elif status == "New":
        record.update({
            "old_question": "",
            "old_answer": "",
            "old_rule_id": "",
            "old_flags": "",
        })

    record.update(overrides)
    return record


_COMPARISON_TEST_STATUSES = (
    "Retained unchanged",
    "Retained, answer modified",
    "Removed",
    "New",
)


_COMPARISON_TEST_FIELDS = (
    "comparison_status",
    "source_filename",
    "page_number",
    "old_question",
    "old_answer",
    "new_question",
    "new_answer",
    "old_rule_id",
    "new_rule_id",
    "old_flags",
    "new_flags",
)


_COMPARISON_TEST_TEXT_FIELDS = (
    "comparison_status",
    "source_filename",
    "old_question",
    "old_answer",
    "new_question",
    "new_answer",
    "old_rule_id",
    "new_rule_id",
)


_COMPARISON_TEST_CATEGORIES = (
    "question_comparison",
    "filtered_questions",
    "retained_questions",
)


# ------------------------------------------------------------
# Historical text matching
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        ("", ""),
        ("   ", ""),
        ("ETHANOL", "ethanol"),
        ("  Ethanol  ", "ethanol"),
        ("What is Ethanol?", "what is ethanol"),
        ("A colourless liquid.", "a colourless liquid"),
        ("A   colourless   liquid", "a colourless liquid"),
        ("A\tcolourless\nliquid", "a colourless liquid"),
        ("O-H", "oh"),
        ("OH", "oh"),
        ("Na+", "na"),
        ("Cl-", "cl"),
        ("H₂O", "h₂o"),
        ("CO₂", "co₂"),
        ("C=C", "cc"),
        ("C-C", "cc"),
        ("A_B", "a_b"),
        ("123", "123"),
        ("!!!", ""),
        ("A - B", "a  b"),
        ("A\r\nB", "a b"),
    ],
)
def test_comparison_text_normalization(value, expected):
    assert normalize_comparison_text(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        False,
        0,
        12,
        1.5,
        [],
        {},
        (),
        b"text",
    ],
)
def test_comparison_text_rejects_non_string(value):
    with pytest.raises(ReviewDataError):
        normalize_comparison_text(value)


@pytest.mark.parametrize(
    "value",
    [
        "ક્રોસ આલ્ડોલ સંઘનન કોને કહેવાય?",
        "इथेनॉल क्या है?",
        "CH₃COOH + NaOH",
        "α-amino acid",
        "β-hydroxy compound",
        "ΔH = −20 kJ/mol",
        "ક્લોરિન Cl₂",
        "रासायनिक अभिक्रिया",
        "H₂SO₄",
        "Fe³⁺",
        "A - B",
        "  A\tB\nC  ",
    ],
)
def test_comparison_text_matches_historical_algorithm(value):
    import re

    expected = value.strip().lower()
    expected = re.sub(r"\s+", " ", expected)
    expected = re.sub(r"[^\w\s]", "", expected)

    assert normalize_comparison_text(value) == expected


# ------------------------------------------------------------
# Required schema
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "status",
    _COMPARISON_TEST_STATUSES,
)
def test_comparison_record_accepts_supported_status(status):
    record = _make_comparison_record(status)

    validate_comparison_record(record)


@pytest.mark.parametrize(
    "status",
    _COMPARISON_TEST_STATUSES,
)
@pytest.mark.parametrize(
    "field",
    _COMPARISON_TEST_FIELDS,
)
def test_comparison_record_requires_every_field(status, field):
    record = _make_comparison_record(status)
    del record[field]

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "record",
    [
        None,
        True,
        False,
        0,
        12,
        1.5,
        "",
        "record",
        [],
        (),
        {},
    ],
)
def test_comparison_record_rejects_invalid_record(record):
    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "field",
    _COMPARISON_TEST_TEXT_FIELDS,
)
@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        False,
        0,
        22,
        1.5,
        [],
        {},
        (),
        b"text",
    ],
)
def test_comparison_record_requires_text_fields(field, value):
    record = _make_comparison_record()
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "status",
    [
        "",
        " ",
        "retained unchanged",
        "Retained Unchanged",
        "Retained unchanged ",
        " Retained unchanged",
        "Modified",
        "Retained",
        "removed",
        "new",
        "Unknown",
        "Pending",
        "Approved",
    ],
)
def test_comparison_record_rejects_unknown_status(status):
    record = _make_comparison_record()
    record["comparison_status"] = status

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "filename",
    [
        "",
        " ",
        "\t",
        "\n",
        " \t\n ",
    ],
)
def test_comparison_record_requires_source_filename(filename):
    record = _make_comparison_record(
        source_filename=filename,
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "filename",
    [
        "chemistry.pdf",
        "Std-12 Chemistry Gujarati Medium.pdf",
        "રસાયણશાસ્ત્ર.pdf",
        "रसायन विज्ञान.pdf",
        "chapter_01.pdf",
        "source-image.png",
    ],
)
def test_comparison_record_preserves_source_filename(filename):
    record = _make_comparison_record(
        source_filename=filename,
    )

    validate_comparison_record(record)

    normalized = normalize_comparison_record(record)

    assert normalized["source_filename"] == filename


# ------------------------------------------------------------
# Physical page validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        (1, 1),
        (22, 22),
        (151, 151),
        ("1", 1),
        ("22", 22),
        ("001", 1),
        (" 22 ", 22),
        ("\t22\n", 22),
        ("151", 151),
    ],
)
def test_comparison_record_accepts_positive_pages(value, expected):
    record = _make_comparison_record(page_number=value)

    validate_comparison_record(record)

    normalized = normalize_comparison_record(record)

    assert normalized["page_number"] == expected
    assert type(normalized["page_number"]) is int


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        False,
        0,
        -1,
        -22,
        1.0,
        22.5,
        "",
        " ",
        "0",
        "000",
        "-1",
        "+1",
        "1.0",
        "1e2",
        "page 22",
        "૨૨",
        "२२",
        "１２",
        [],
        {},
        (),
    ],
)
def test_comparison_record_rejects_invalid_pages(value):
    record = _make_comparison_record(page_number=value)

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


# ------------------------------------------------------------
# Represented-side content
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "status,field",
    [
        ("Retained unchanged", "old_question"),
        ("Retained unchanged", "new_question"),
        ("Retained unchanged", "old_rule_id"),
        ("Retained unchanged", "new_rule_id"),
        ("Retained, answer modified", "old_question"),
        ("Retained, answer modified", "new_question"),
        ("Retained, answer modified", "old_rule_id"),
        ("Retained, answer modified", "new_rule_id"),
        ("Removed", "old_question"),
        ("Removed", "old_rule_id"),
        ("New", "new_question"),
        ("New", "new_rule_id"),
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "\t",
        "\n",
        " \t\n ",
    ],
)
def test_comparison_record_requires_represented_content(
    status,
    field,
    value,
):
    record = _make_comparison_record(status)
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "status,overrides",
    [
        (
            "Retained unchanged",
            {"old_answer": "", "new_answer": ""},
        ),
        (
            "Retained unchanged",
            {"old_answer": " ", "new_answer": ""},
        ),
        (
            "Retained, answer modified",
            {"old_answer": ""},
        ),
        (
            "Retained, answer modified",
            {"new_answer": ""},
        ),
        (
            "Removed",
            {"old_answer": ""},
        ),
        (
            "New",
            {"new_answer": ""},
        ),
    ],
)
def test_comparison_record_allows_missing_answers(
    status,
    overrides,
):
    record = _make_comparison_record(
        status,
        **overrides,
    )

    validate_comparison_record(record)


@pytest.mark.parametrize(
    "rule_id",
    [
        "en_is_called",
        "gu_tene_kahevay",
        "hi_definition",
        "future_rule_v10",
        "custom_rule",
        "નિયમ_૧",
        "नियम_१",
    ],
)
def test_comparison_record_allows_extensible_rules(rule_id):
    record = _make_comparison_record(
        old_rule_id=rule_id,
        new_rule_id=rule_id,
    )

    validate_comparison_record(record)


# ------------------------------------------------------------
# Retained unchanged semantics
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "old_question,new_question",
    [
        ("What is Ethanol?", "What is Ethanol?"),
        ("WHAT IS ETHANOL?", "what is ethanol"),
        ("What   is Ethanol?", "What is Ethanol?"),
        ("What\tis Ethanol?", "What is Ethanol?"),
        ("  What is Ethanol?  ", "What is Ethanol?"),
        ("O-H", "OH"),
        ("C=C", "C-C"),
        ("ક્રોસ આલ્ડોલ સંઘનન?", "ક્રોસ આલ્ડોલ સંઘનન"),
        ("इथेनॉल क्या है?", "इथेनॉल क्या है"),
    ],
)
def test_comparison_unchanged_accepts_normalized_questions(
    old_question,
    new_question,
):
    record = _make_comparison_record(
        old_question=old_question,
        new_question=new_question,
    )

    validate_comparison_record(record)


@pytest.mark.parametrize(
    "old_answer,new_answer",
    [
        ("A colourless liquid.", "a colourless liquid"),
        ("A   liquid", "A liquid"),
        ("A\tliquid", "A liquid"),
        ("O-H", "OH"),
        ("Na+", "Na"),
        ("C=C", "C-C"),
        ("", ""),
        (" ", ""),
        ("CH₃COOH", "CH₃COOH"),
        ("ગુજરાતી જવાબ.", "ગુજરાતી જવાબ"),
        ("हिंदी उत्तर।", "हिंदी उत्तर"),
    ],
)
def test_comparison_unchanged_accepts_normalized_answers(
    old_answer,
    new_answer,
):
    record = _make_comparison_record(
        old_answer=old_answer,
        new_answer=new_answer,
    )

    validate_comparison_record(record)


@pytest.mark.parametrize(
    "new_question",
    [
        "What is Methanol?",
        "Define Ethanol",
        "What is water?",
        "Explain oxidation.",
        "Different question",
    ],
)
def test_comparison_unchanged_rejects_different_questions(
    new_question,
):
    record = _make_comparison_record(
        new_question=new_question,
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "new_answer",
    [
        "A coloured solid.",
        "Ethanol is a liquid.",
        "Water",
        "Different answer",
        "",
        "CH₄",
    ],
)
def test_comparison_unchanged_rejects_different_answers(
    new_answer,
):
    record = _make_comparison_record(
        new_answer=new_answer,
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


def test_comparison_unchanged_allows_metadata_changes():
    record = _make_comparison_record(
        old_rule_id="old_rule",
        new_rule_id="new_rule",
        old_flags="weak_pattern",
        new_flags="ocr_review;science",
    )

    validate_comparison_record(record)


# ------------------------------------------------------------
# Retained, answer modified semantics
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "old_answer,new_answer",
    [
        ("A liquid.", "Ethanol is a liquid."),
        ("Old answer", "New answer"),
        ("", "Recovered answer"),
        ("Existing answer", ""),
        ("CH₃OH", "C₂H₅OH"),
        ("ગુજરાતી જવાબ", "નવો ગુજરાતી જવાબ"),
        ("पुराना उत्तर", "नया उत्तर"),
    ],
)
def test_comparison_modified_accepts_different_answers(
    old_answer,
    new_answer,
):
    record = _make_comparison_record(
        "Retained, answer modified",
        old_answer=old_answer,
        new_answer=new_answer,
    )

    validate_comparison_record(record)


@pytest.mark.parametrize(
    "old_answer,new_answer",
    [
        ("Same answer", "Same answer"),
        ("Same answer.", "same answer"),
        ("A   liquid", "A liquid"),
        ("O-H", "OH"),
        ("Na+", "Na"),
        ("C=C", "C-C"),
        ("", ""),
        (" ", ""),
        ("ગુજરાતી જવાબ.", "ગુજરાતી જવાબ"),
    ],
)
def test_comparison_modified_rejects_equivalent_answers(
    old_answer,
    new_answer,
):
    record = _make_comparison_record(
        "Retained, answer modified",
        old_answer=old_answer,
        new_answer=new_answer,
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "new_question",
    [
        "What is Methanol?",
        "What is water?",
        "Different question",
        "Explain Ethanol",
    ],
)
def test_comparison_modified_rejects_different_questions(
    new_question,
):
    record = _make_comparison_record(
        "Retained, answer modified",
        new_question=new_question,
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


def test_comparison_modified_accepts_normalized_question_match():
    record = _make_comparison_record(
        "Retained, answer modified",
        old_question="WHAT IS ETHANOL?",
        new_question="what is ethanol",
    )

    validate_comparison_record(record)


def test_comparison_modified_rejects_metadata_only_change():
    record = _make_comparison_record(
        "Retained, answer modified",
        old_answer="Same answer",
        new_answer="Same answer",
        old_rule_id="old_rule",
        new_rule_id="new_rule",
        old_flags="weak_pattern",
        new_flags="science",
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


# ------------------------------------------------------------
# Removed and new record semantics
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "status,prefix",
    [
        ("Removed", "new"),
        ("New", "old"),
    ],
)
@pytest.mark.parametrize(
    "suffix",
    [
        "question",
        "answer",
        "rule_id",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        "unexpected content",
        " ",
        "\t",
        "\n",
        "ગુજરાતી",
        "हिंदी",
    ],
)
def test_comparison_absent_side_requires_empty_text(
    status,
    prefix,
    suffix,
    value,
):
    record = _make_comparison_record(status)
    record[f"{prefix}_{suffix}"] = value

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "status,field",
    [
        ("Removed", "new_flags"),
        ("New", "old_flags"),
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        "weak_pattern",
        "science",
        "weak_pattern;science",
        ["weak_pattern"],
        ["science", "ocr_review"],
    ],
)
def test_comparison_absent_side_rejects_nonempty_flags(
    status,
    field,
    value,
):
    record = _make_comparison_record(status)
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


@pytest.mark.parametrize(
    "status,field",
    [
        ("Removed", "new_flags"),
        ("New", "old_flags"),
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        "",
        None,
        [],
        " ",
        ";",
        " ; ; ",
        ["", " "],
    ],
)
def test_comparison_absent_side_accepts_empty_flags(
    status,
    field,
    value,
):
    record = _make_comparison_record(status)
    record[field] = value

    validate_comparison_record(record)

    normalized = normalize_comparison_record(record)

    assert normalized[field] == []


# ------------------------------------------------------------
# Flag validation and normalization
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        "old_flags",
        "new_flags",
    ],
)
@pytest.mark.parametrize(
    "value,expected",
    [
        ("", []),
        (None, []),
        ([], []),
        ("weak_pattern", ["weak_pattern"]),
        (
            "weak_pattern;science",
            ["weak_pattern", "science"],
        ),
        (
            " weak_pattern ; science ; weak_pattern ",
            ["weak_pattern", "science"],
        ),
        (
            ["weak_pattern", "science", "weak_pattern"],
            ["weak_pattern", "science"],
        ),
        (
            [" ", "", "science", " science "],
            ["science"],
        ),
        (
            "Science;science",
            ["Science", "science"],
        ),
        (
            "future_flag;custom_flag",
            ["future_flag", "custom_flag"],
        ),
        (
            "ગુજરાતી;हिंदी",
            ["ગુજરાતી", "हिंदी"],
        ),
    ],
)
def test_comparison_normalizes_flags(field, value, expected):
    record = _make_comparison_record()
    record[field] = value

    validate_comparison_record(record)

    normalized = normalize_comparison_record(record)

    assert normalized[field] == expected


@pytest.mark.parametrize(
    "field",
    [
        "old_flags",
        "new_flags",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        True,
        False,
        0,
        1,
        1.5,
        {},
        {"flag": "science"},
        ("science",),
        ["science", None],
        ["science", True],
        ["science", 1],
        [["science"]],
        [{"flag": "science"}],
    ],
)
def test_comparison_rejects_invalid_flags(field, value):
    record = _make_comparison_record()
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_comparison_record(record)


# ------------------------------------------------------------
# Normalization preservation and independence
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "status",
    _COMPARISON_TEST_STATUSES,
)
def test_comparison_normalization_changes_only_allowed_fields(
    status,
):
    record = _make_comparison_record(
        status,
        page_number="022",
        additional_metadata={
            "version": "historical",
            "notes": ["preserve", "ગુજરાતી"],
        },
    )

    original = deepcopy(record)
    normalized = normalize_comparison_record(record)

    expected = deepcopy(original)
    expected["page_number"] = 22

    expected["old_flags"] = (
        ["weak_pattern"]
        if original["old_flags"]
        else []
    )

    expected["new_flags"] = (
        ["weak_pattern"]
        if original["new_flags"]
        else []
    )

    assert normalized == expected
    assert record == original
    assert normalized is not record

    validate_comparison_record(normalized)


@pytest.mark.parametrize(
    "status",
    _COMPARISON_TEST_STATUSES,
)
def test_comparison_normalization_is_idempotent(status):
    record = _make_comparison_record(status)

    normalized = normalize_comparison_record(record)
    normalized_again = normalize_comparison_record(
        normalized,
    )

    assert normalized_again == normalized
    assert normalized_again is not normalized


def test_comparison_normalization_deep_copies_metadata():
    record = _make_comparison_record(
        old_flags=["weak_pattern"],
        new_flags=["science"],
        metadata={
            "history": [
                {"notes": ["original"]},
            ],
        },
    )

    original = deepcopy(record)
    normalized = normalize_comparison_record(record)

    normalized["old_flags"].append("new_flag")
    normalized["new_flags"].append("another_flag")
    normalized["metadata"]["history"][0]["notes"].append(
        "changed",
    )

    assert record == original


@pytest.mark.parametrize(
    "question,answer",
    [
        (
            "ક્રોસ આલ્ડોલ સંઘનન કોને કહેવાય?",
            "આલ્ડોલ સંઘનન CH₃CHO અને C₂H₅CHO",
        ),
        (
            "इथेनॉल क्या है?",
            "इथेनॉल का सूत्र C₂H₅OH है।",
        ),
        (
            "Explain the reaction.",
            "  CH₃COOH + NaOH → CH₃COONa + H₂O  ",
        ),
        (
            "Explain ΔH.",
            "ΔH = −20 kJ/mol\nα, β and γ",
        ),
    ],
)
def test_comparison_preserves_multilingual_content(
    question,
    answer,
):
    record = _make_comparison_record(
        old_question=question,
        new_question=question,
        old_answer=answer,
        new_answer=answer,
    )

    normalized = normalize_comparison_record(record)

    assert normalized["old_question"] == question
    assert normalized["new_question"] == question
    assert normalized["old_answer"] == answer
    assert normalized["new_answer"] == answer


@pytest.mark.parametrize(
    "overrides",
    [
        {"page_number": 0},
        {"source_filename": ""},
        {"old_question": ""},
        {"old_rule_id": ""},
        {"new_answer": "Different answer"},
        {"old_flags": [1]},
    ],
)
def test_comparison_normalization_rejects_invalid_records(
    overrides,
):
    record = _make_comparison_record(**overrides)

    with pytest.raises(ReviewDataError):
        normalize_comparison_record(record)


def test_comparison_validation_does_not_modify_record():
    record = _make_comparison_record(
        page_number="022",
        old_flags=" weak_pattern ; science ",
        new_flags=["science", "science"],
        metadata={"notes": ["original"]},
    )

    original = deepcopy(record)

    validate_comparison_record(record)

    assert record == original


# ------------------------------------------------------------
# Report category validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "category,status,allowed",
    [
        ("question_comparison", "Retained unchanged", True),
        (
            "question_comparison",
            "Retained, answer modified",
            True,
        ),
        ("question_comparison", "Removed", True),
        ("question_comparison", "New", True),
        ("filtered_questions", "Retained unchanged", False),
        (
            "filtered_questions",
            "Retained, answer modified",
            True,
        ),
        ("filtered_questions", "Removed", True),
        ("filtered_questions", "New", False),
        ("retained_questions", "Retained unchanged", True),
        (
            "retained_questions",
            "Retained, answer modified",
            True,
        ),
        ("retained_questions", "Removed", False),
        ("retained_questions", "New", False),
    ],
)
def test_comparison_collection_category_membership(
    category,
    status,
    allowed,
):
    records = [_make_comparison_record(status)]

    if allowed:
        validate_comparison_records(
            records,
            category=category,
        )
    else:
        with pytest.raises(ReviewDataError):
            validate_comparison_records(
                records,
                category=category,
            )


@pytest.mark.parametrize(
    "category",
    _COMPARISON_TEST_CATEGORIES,
)
def test_comparison_collection_accepts_empty_list(category):
    validate_comparison_records(
        [],
        category=category,
    )


@pytest.mark.parametrize(
    "category",
    [
        None,
        True,
        False,
        1,
        "",
        " ",
        "drafts",
        "issues",
        "Question_comparison",
        "question_comparison.csv",
        "filtered_questions.csv",
        "retained_questions.csv",
        "question_comparison ",
        [],
        {},
    ],
)
def test_comparison_collection_rejects_invalid_category(
    category,
):
    with pytest.raises(ReviewDataError):
        validate_comparison_records(
            [],
            category=category,
        )


@pytest.mark.parametrize(
    "records",
    [
        None,
        True,
        False,
        1,
        1.5,
        "",
        "records",
        {},
        (),
    ],
)
@pytest.mark.parametrize(
    "category",
    _COMPARISON_TEST_CATEGORIES,
)
def test_comparison_collection_requires_list(
    records,
    category,
):
    with pytest.raises(ReviewDataError):
        validate_comparison_records(
            records,
            category=category,
        )


@pytest.mark.parametrize(
    "category,status",
    [
        ("question_comparison", "Retained unchanged"),
        ("filtered_questions", "Removed"),
        ("retained_questions", "Retained unchanged"),
    ],
)
def test_comparison_collection_allows_identical_records(
    category,
    status,
):
    record = _make_comparison_record(status)

    records = [
        deepcopy(record),
        deepcopy(record),
        deepcopy(record),
    ]

    validate_comparison_records(
        records,
        category=category,
    )


def test_comparison_collection_allows_shared_matching_keys():
    first = _make_comparison_record()

    second = _make_comparison_record(
        old_answer="Another answer",
        new_answer="Another answer",
    )

    validate_comparison_records(
        [first, second],
        category="question_comparison",
    )


def test_comparison_collection_reports_invalid_position():
    first = _make_comparison_record()
    second = _make_comparison_record(page_number=0)

    with pytest.raises(
        ReviewDataError,
        match=r"position 2",
    ):
        validate_comparison_records(
            [first, second],
            category="question_comparison",
        )


def test_comparison_collection_reports_category_error_position():
    first = _make_comparison_record("Removed")
    second = _make_comparison_record("New")

    with pytest.raises(
        ReviewDataError,
        match=r"position 2",
    ):
        validate_comparison_records(
            [first, second],
            category="filtered_questions",
        )


def test_comparison_collection_preserves_original_records():
    records = [
        _make_comparison_record(status)
        for status in _COMPARISON_TEST_STATUSES
    ]

    original = deepcopy(records)

    validate_comparison_records(
        records,
        category="question_comparison",
    )

    assert records == original


# ------------------------------------------------------------
# Cross-report relationship fixtures
# ------------------------------------------------------------


def _make_comparison_report_collections():
    main = [
        _make_comparison_record(
            "Retained unchanged",
            page_number="1",
        ),
        _make_comparison_record(
            "Retained, answer modified",
            page_number="2",
        ),
        _make_comparison_record(
            "Removed",
            page_number="3",
        ),
        _make_comparison_record(
            "New",
            page_number="4",
        ),
        _make_comparison_record(
            "Retained unchanged",
            page_number="5",
        ),
        _make_comparison_record(
            "Retained, answer modified",
            page_number="6",
        ),
    ]

    filtered = [
        deepcopy(record)
        for record in main
        if record["comparison_status"] in (
            "Removed",
            "Retained, answer modified",
        )
    ]

    retained = [
        deepcopy(record)
        for record in main
        if record["comparison_status"] in (
            "Retained unchanged",
            "Retained, answer modified",
        )
    ]

    return main, filtered, retained


# ------------------------------------------------------------
# Cross-report relationship validation
# ------------------------------------------------------------


def test_comparison_relationships_accept_valid_reports():
    main, filtered, retained = (
        _make_comparison_report_collections()
    )

    validate_comparison_report_relationships(
        main,
        filtered,
        retained,
    )


def test_comparison_relationships_accept_empty_reports():
    validate_comparison_report_relationships(
        [],
        [],
        [],
    )


def test_comparison_relationships_accept_new_only_report():
    main = [
        _make_comparison_record("New"),
    ]

    validate_comparison_report_relationships(
        main,
        [],
        [],
    )


def test_comparison_relationships_accept_removed_only_report():
    main = [
        _make_comparison_record("Removed"),
    ]

    validate_comparison_report_relationships(
        main,
        deepcopy(main),
        [],
    )


def test_comparison_relationships_accept_unchanged_only_report():
    main = [
        _make_comparison_record("Retained unchanged"),
    ]

    validate_comparison_report_relationships(
        main,
        [],
        deepcopy(main),
    )


def test_comparison_relationships_accept_modified_only_report():
    main = [
        _make_comparison_record(
            "Retained, answer modified",
        ),
    ]

    validate_comparison_report_relationships(
        main,
        deepcopy(main),
        deepcopy(main),
    )


@pytest.mark.parametrize(
    "report_index",
    [0, 1, 2],
)
@pytest.mark.parametrize(
    "invalid_collection",
    [
        None,
        {},
        (),
        "",
        True,
        1,
    ],
)
def test_comparison_relationships_reject_invalid_collections(
    report_index,
    invalid_collection,
):
    reports = list(
        _make_comparison_report_collections()
    )

    reports[report_index] = invalid_collection

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            *reports,
        )


@pytest.mark.parametrize(
    "report_index",
    [0, 1, 2],
)
def test_comparison_relationships_validate_every_record(
    report_index,
):
    reports = list(
        _make_comparison_report_collections()
    )

    reports[report_index][0]["page_number"] = 0

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            *reports,
        )


@pytest.mark.parametrize(
    "report_index",
    [1, 2],
)
def test_comparison_relationships_reject_missing_records(
    report_index,
):
    reports = list(
        _make_comparison_report_collections()
    )

    reports[report_index].pop()

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            *reports,
        )


@pytest.mark.parametrize(
    "report_index,status",
    [
        (1, "Removed"),
        (2, "Retained unchanged"),
    ],
)
def test_comparison_relationships_reject_unexpected_records(
    report_index,
    status,
):
    reports = list(
        _make_comparison_report_collections()
    )

    reports[report_index].append(
        _make_comparison_record(
            status,
            page_number="999",
        ),
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            *reports,
        )


@pytest.mark.parametrize(
    "report_index",
    [1, 2],
)
def test_comparison_relationships_reject_reordered_records(
    report_index,
):
    reports = list(
        _make_comparison_report_collections()
    )

    reports[report_index].reverse()

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            *reports,
        )


@pytest.mark.parametrize(
    "report_index,status",
    [
        (1, "New"),
        (1, "Retained unchanged"),
        (2, "New"),
        (2, "Removed"),
    ],
)
def test_comparison_relationships_reject_wrong_category(
    report_index,
    status,
):
    reports = list(
        _make_comparison_report_collections()
    )

    reports[report_index].append(
        _make_comparison_record(status),
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            *reports,
        )


@pytest.mark.parametrize(
    "report_index",
    [1, 2],
)
@pytest.mark.parametrize(
    "field,value",
    [
        ("source_filename", "different.pdf"),
        ("page_number", "999"),
        ("old_rule_id", "different_rule"),
        ("new_rule_id", "different_rule"),
        ("old_flags", "different_flag"),
        ("new_flags", "different_flag"),
        ("old_answer", "Different historical answer"),
        ("new_answer", "Different updated answer"),
    ],
)
def test_comparison_relationships_reject_changed_records(
    report_index,
    field,
    value,
):
    reports = list(
        _make_comparison_report_collections()
    )

    record = next(
        record
        for record in reports[report_index]
        if record["comparison_status"]
        == "Retained, answer modified"
    )

    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            *reports,
        )


def test_comparison_relationships_preserve_duplicate_multiplicity():
    record = _make_comparison_record(
        "Retained, answer modified",
    )

    main = [
        deepcopy(record),
        deepcopy(record),
        deepcopy(record),
    ]

    validate_comparison_report_relationships(
        main,
        deepcopy(main),
        deepcopy(main),
    )


@pytest.mark.parametrize(
    "report_index",
    [1, 2],
)
def test_comparison_relationships_reject_missing_duplicate(
    report_index,
):
    record = _make_comparison_record(
        "Retained, answer modified",
    )

    main = [
        deepcopy(record),
        deepcopy(record),
    ]

    reports = [
        main,
        deepcopy(main),
        deepcopy(main),
    ]

    reports[report_index].pop()

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            *reports,
        )


@pytest.mark.parametrize(
    "report_index",
    [1, 2],
)
def test_comparison_relationships_reject_extra_duplicate(
    report_index,
):
    record = _make_comparison_record(
        "Retained, answer modified",
    )

    reports = [
        [deepcopy(record)],
        [deepcopy(record)],
        [deepcopy(record)],
    ]

    reports[report_index].append(
        deepcopy(record),
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            *reports,
        )


@pytest.mark.parametrize(
    "normalize_main,normalize_filtered,normalize_retained",
    [
        (False, False, False),
        (True, False, False),
        (False, True, False),
        (False, False, True),
        (True, True, False),
        (True, False, True),
        (False, True, True),
        (True, True, True),
    ],
)
def test_comparison_relationships_accept_normalized_reports(
    normalize_main,
    normalize_filtered,
    normalize_retained,
):
    reports = list(
        _make_comparison_report_collections()
    )

    normalize_options = (
        normalize_main,
        normalize_filtered,
        normalize_retained,
    )

    for index, should_normalize in enumerate(
        normalize_options,
    ):
        if should_normalize:
            reports[index] = [
                normalize_comparison_record(record)
                for record in reports[index]
            ]

    validate_comparison_report_relationships(
        *reports,
    )


def test_comparison_relationships_compare_normalized_flags():
    main, filtered, retained = (
        _make_comparison_report_collections()
    )

    filtered[0]["page_number"] = "002"
    filtered[0]["old_flags"] = (
        " weak_pattern ; weak_pattern "
    )
    retained[0]["new_flags"] = [
        "weak_pattern",
        "weak_pattern",
    ]

    validate_comparison_report_relationships(
        main,
        filtered,
        retained,
    )


def test_comparison_relationships_preserve_raw_text_identity():
    main, filtered, retained = (
        _make_comparison_report_collections()
    )

    retained[0]["old_question"] = "WHAT IS ETHANOL?"

    validate_comparison_record(retained[0])

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            main,
            filtered,
            retained,
        )


def test_comparison_relationships_support_nested_metadata():
    main, filtered, retained = (
        _make_comparison_report_collections()
    )

    metadata = {
        "history": [
            {
                "version": "historical",
                "notes": ["ગુજરાતી", "हिंदी"],
            },
        ],
    }

    for records in (main, filtered, retained):
        for record in records:
            record["metadata"] = deepcopy(metadata)

    validate_comparison_report_relationships(
        main,
        filtered,
        retained,
    )


def test_comparison_relationships_reject_metadata_difference():
    main, filtered, retained = (
        _make_comparison_report_collections()
    )

    filtered[0]["metadata"] = {
        "unexpected": True,
    }

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            main,
            filtered,
            retained,
        )


def test_comparison_relationships_preserve_original_collections():
    main, filtered, retained = (
        _make_comparison_report_collections()
    )

    original = deepcopy(
        (main, filtered, retained)
    )

    validate_comparison_report_relationships(
        main,
        filtered,
        retained,
    )

    assert (main, filtered, retained) == original


def test_comparison_relationships_preserve_invalid_collections():
    main, filtered, retained = (
        _make_comparison_report_collections()
    )

    filtered.pop()

    original = deepcopy(
        (main, filtered, retained)
    )

    with pytest.raises(ReviewDataError):
        validate_comparison_report_relationships(
            main,
            filtered,
            retained,
        )

    assert (main, filtered, retained) == original


# ------------------------------------------------------------
# Historical benchmark-shaped synthetic regression
# ------------------------------------------------------------


def test_comparison_historical_benchmark_distribution():
    unchanged = [
        _make_comparison_record(
            "Retained unchanged",
            page_number=str(index + 1),
        )
        for index in range(44)
    ]

    modified = [
        _make_comparison_record(
            "Retained, answer modified",
            page_number=str(index + 45),
        )
        for index in range(18)
    ]

    removed = [
        _make_comparison_record(
            "Removed",
            page_number=str(index + 63),
        )
        for index in range(7)
    ]

    main = unchanged + modified + removed

    filtered = deepcopy(modified + removed)
    retained = deepcopy(unchanged + modified)

    assert len(main) == 69
    assert len(filtered) == 25
    assert len(retained) == 62

    assert (
        len(main)
        + len(filtered)
        + len(retained)
        == 156
    )

    validate_comparison_report_relationships(
        main,
        filtered,
        retained,
    )

    for category, records in (
        ("question_comparison", main),
        ("filtered_questions", filtered),
        ("retained_questions", retained),
    ):
        validate_comparison_records(
            records,
            category=category,
        )

        for record in records:
            original = deepcopy(record)

            normalized = normalize_comparison_record(
                record,
            )

            validate_comparison_record(normalized)

            assert record == original

            assert (
                normalize_comparison_record(normalized)
                == normalized
            )


# ============================================================
# End historical comparison report validation tests
# ============================================================

# ============================================================
# Correction and application audit report validation tests
# ============================================================

from eduos_ocr.review_data import (
    validate_correction_proposal_record,
    normalize_correction_proposal_record,
    validate_correction_proposal_records,
    validate_correction_quality_record,
    normalize_correction_quality_record,
    validate_correction_quality_records,
    validate_application_comparison_record,
    normalize_application_comparison_record,
    validate_application_comparison_records,
    validate_application_correction_record,
    normalize_application_correction_record,
    validate_application_correction_records,
    validate_application_quality_record,
    normalize_application_quality_record,
    validate_application_quality_records,
    validate_audit_report_relationships,
)


# ------------------------------------------------------------
# Shared audit report fixtures
# ------------------------------------------------------------


def _make_audit_metadata(**overrides):
    record = {
        "draft_id": "DQ-AUDIT-001",
        "question_language": "guj",
        "question_type": "reason",
        "source_filename": "ગુજરાતી Chemistry.pdf",
        "source_sha256": "a" * 64,
        "page_number": "22",
        "source_excerpt": "આ પ્રક્રિયામાં SO, બને છે.",
    }
    record.update(overrides)
    return record


def _make_audit_correction_fields():
    return {
        "sequence": "1",
        "field": "answer",
        "original": "SO,",
        "replacement": "SO₂",
        "start_offset": "0",
        "end_offset": "3",
        "correction_type": "scientific_notation",
        "method": "rule",
        "reason": "science_guj_so2: Verify original source.",
        "source_verified": "False",
    }


def _make_audit_proposal(**overrides):
    record = _make_audit_metadata()
    record.update(_make_audit_correction_fields())
    record.update({
        "rule_id": "science_guj_so2",
        "review_status": "Pending",
        "validation_status": "Not validated",
    })
    record.update(overrides)
    return record


def _make_audit_correction_quality(**overrides):
    record = _make_audit_metadata()
    record.update({
        "correction_count": "1",
        "before_decision": "review",
        "after_decision": "accept",
        "before_flags": '["scientific_notation"]',
        "after_flags": "[]",
        "before_reasons": '["Possible corrupted SO,"]',
        "after_reasons": "[]",
        "before_flag_count": "1",
        "after_flag_count": "0",
        "flag_count_reduction": "1",
        "source_verified": "False",
        "review_status": "Pending",
    })
    record.update(overrides)
    return record


def _make_audit_application_comparison(
    status="Applied",
    **overrides,
):
    applied = status == "Applied"

    record = _make_audit_metadata()
    record.update({
        "original_question": "કારણ આપો.",
        "proposed_question": "કારણ આપો.",
        "actual_question": "કારણ આપો.",
        "original_answer": "SO, બને છે.",
        "proposed_answer": "SO₂ બને છે.",
        "actual_answer": (
            "SO₂ બને છે." if applied
            else "SO, બને છે."
        ),
        "eligible": str(applied),
        "application_status": status,
        "application_reason": "Application audit reason.",
        "proposed_correction_count": "1",
        "applied_correction_count": (
            "1" if applied else "0"
        ),
        "source_verified": "False",
        "review_status": "Pending",
        "correction_fingerprint": "b" * 64,
    })
    record.update(overrides)
    return record


def _make_audit_application_correction(
    applied=True,
    **overrides,
):
    record = _make_audit_metadata()
    record.update(_make_audit_correction_fields())
    record["actually_applied"] = str(applied)
    record.update(overrides)
    return record


def _make_audit_application_quality(
    status="Applied",
    **overrides,
):
    applied = status == "Applied"

    record = _make_audit_metadata()
    record.update({
        "application_status": status,
        "proposed_correction_count": "1",
        "applied_correction_count": (
            "1" if applied else "0"
        ),
        "before_decision": "review",
        "proposed_decision": (
            "accept" if applied else "reject"
        ),
        "actual_after_decision": (
            "accept" if applied else "review"
        ),
        "before_flags": '["scientific_notation"]',
        "proposed_flags": (
            "[]" if applied
            else '["scientific_notation", "new_flag"]'
        ),
        "actual_after_flags": (
            "[]" if applied
            else '["scientific_notation"]'
        ),
        "before_reasons": '["Possible corrupted SO,"]',
        "actual_after_reasons": (
            "[]" if applied
            else '["Possible corrupted SO,"]'
        ),
        "before_flag_count": "1",
        "proposed_flag_count": (
            "0" if applied else "2"
        ),
        "actual_after_flag_count": (
            "0" if applied else "1"
        ),
        "actual_flag_reduction": (
            "1" if applied else "0"
        ),
        "source_verified": "False",
    })
    record.update(overrides)
    return record


AUDIT_TEST_REPORTS = (
    (
        "correction_proposals",
        _make_audit_proposal,
        validate_correction_proposal_record,
        normalize_correction_proposal_record,
        validate_correction_proposal_records,
    ),
    (
        "correction_quality",
        _make_audit_correction_quality,
        validate_correction_quality_record,
        normalize_correction_quality_record,
        validate_correction_quality_records,
    ),
    (
        "application_comparison",
        _make_audit_application_comparison,
        validate_application_comparison_record,
        normalize_application_comparison_record,
        validate_application_comparison_records,
    ),
    (
        "application_corrections",
        _make_audit_application_correction,
        validate_application_correction_record,
        normalize_application_correction_record,
        validate_application_correction_records,
    ),
    (
        "application_quality",
        _make_audit_application_quality,
        validate_application_quality_record,
        normalize_application_quality_record,
        validate_application_quality_records,
    ),
)


AUDIT_INTEGER_FIELDS = {
    "page_number",
    "sequence",
    "start_offset",
    "end_offset",
    "correction_count",
    "proposed_correction_count",
    "applied_correction_count",
    "before_flag_count",
    "after_flag_count",
    "proposed_flag_count",
    "actual_after_flag_count",
    "flag_count_reduction",
    "actual_flag_reduction",
}


AUDIT_BOOLEAN_FIELDS = {
    "source_verified",
    "eligible",
    "actually_applied",
}


AUDIT_ARRAY_FIELDS = {
    "before_flags",
    "after_flags",
    "proposed_flags",
    "actual_after_flags",
    "before_reasons",
    "after_reasons",
    "actual_after_reasons",
}


# ------------------------------------------------------------
# Shared schema validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
def test_audit_valid_record(
    name, factory, validate, normalize, validate_many,
):
    record = factory()
    validate(record)
    validate_many([record])


@pytest.mark.parametrize(
    "name,factory,validate,field",
    [
        (name, factory, validate, field)
        for name, factory, validate, _, _
        in AUDIT_TEST_REPORTS
        for field in factory()
    ],
)
def test_audit_required_field(
    name, factory, validate, field,
):
    record = factory()
    del record[field]

    with pytest.raises(ReviewDataError):
        validate(record)


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
@pytest.mark.parametrize(
    "value",
    [None, [], "", 123, True, ()],
)
def test_audit_invalid_record_type(
    name, factory, validate, normalize,
    validate_many, value,
):
    with pytest.raises(ReviewDataError):
        validate(value)

    with pytest.raises(ReviewDataError):
        normalize(value)


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
@pytest.mark.parametrize(
    "field,value",
    [
        ("draft_id", ""),
        ("draft_id", "   "),
        ("draft_id", 123),
        ("question_language", ""),
        ("question_language", "unknown"),
        ("question_language", "GUJ"),
        ("question_language", None),
        ("question_type", ""),
        ("question_type", "  "),
        ("question_type", []),
        ("source_filename", ""),
        ("source_filename", "  "),
        ("source_filename", False),
        ("source_sha256", "a" * 63),
        ("source_sha256", "a" * 65),
        ("source_sha256", "g" * 64),
        ("source_sha256", None),
        ("page_number", "0"),
        ("page_number", "-1"),
        ("page_number", "1.5"),
        ("page_number", True),
        ("page_number", None),
        ("source_excerpt", None),
        ("source_excerpt", 123),
        ("source_excerpt", []),
    ],
)
def test_audit_invalid_shared_metadata(
    name, factory, validate, normalize,
    validate_many, field, value,
):
    record = factory(**{field: value})

    with pytest.raises(ReviewDataError):
        validate(record)


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
@pytest.mark.parametrize(
    "value",
    [True, "True", "Yes", "1", None, "", "unknown"],
)
def test_audit_rejects_unverified_claims(
    name, factory, validate, normalize,
    validate_many, value,
):
    record = factory(source_verified=value)

    with pytest.raises(ReviewDataError):
        validate(record)


# ------------------------------------------------------------
# Normalization and preservation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
def test_audit_normalization(
    name, factory, validate, normalize, validate_many,
):
    record = factory(
        source_sha256="A" * 64,
        extra_metadata={"items": ["ગુજરાતી", "SO₂"]},
    )
    original = deepcopy(record)
    expected = deepcopy(record)

    for field in expected:
        if field in AUDIT_INTEGER_FIELDS:
            expected[field] = int(expected[field])
        elif field in AUDIT_BOOLEAN_FIELDS:
            expected[field] = expected[field] == "True"
        elif field in AUDIT_ARRAY_FIELDS:
            expected[field] = json.loads(expected[field])

    expected["source_sha256"] = (
        expected["source_sha256"].lower()
    )

    normalized = normalize(record)

    assert normalized == expected
    assert record == original
    assert normalized is not record

    validate(normalized)
    validate_many([normalized])

    assert normalize(normalized) == normalized

    normalized["extra_metadata"]["items"].append("new")

    assert record == original


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
def test_audit_normalization_preserves_empty_excerpt(
    name, factory, validate, normalize, validate_many,
):
    record = factory(source_excerpt="")

    validate(record)

    assert normalize(record)["source_excerpt"] == ""


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
def test_audit_accepts_normalized_and_raw_fields(
    name, factory, validate, normalize, validate_many,
):
    record = factory(page_number=22, source_verified=False)

    validate(record)

    assert normalize(record)["page_number"] == 22
    assert normalize(record)["source_verified"] is False


# ------------------------------------------------------------
# Correction proposal and application correction validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "factory,validate",
    [
        (
            _make_audit_proposal,
            validate_correction_proposal_record,
        ),
        (
            _make_audit_application_correction,
            validate_application_correction_record,
        ),
    ],
)
@pytest.mark.parametrize(
    "field,value",
    [
        ("sequence", "0"),
        ("sequence", "-1"),
        ("sequence", "1.5"),
        ("sequence", True),
        ("sequence", None),
        ("field", "Question"),
        ("field", "source_excerpt"),
        ("field", ""),
        ("field", None),
        ("original", ""),
        ("original", "   "),
        ("original", None),
        ("replacement", ""),
        ("replacement", "   "),
        ("replacement", "SO,"),
        ("replacement", 123),
        ("start_offset", "-1"),
        ("start_offset", True),
        ("start_offset", "1.5"),
        ("start_offset", "3"),
        ("end_offset", "0"),
        ("end_offset", "2"),
        ("end_offset", "4"),
        ("end_offset", False),
        ("correction_type", ""),
        ("correction_type", None),
        ("method", ""),
        ("method", 123),
        ("reason", ""),
        ("reason", "   "),
        ("reason", None),
    ],
)
def test_audit_invalid_correction_fields(
    factory, validate, field, value,
):
    record = factory(**{field: value})

    with pytest.raises(ReviewDataError):
        validate(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("rule_id", ""),
        ("rule_id", "different_rule"),
        ("rule_id", None),
        ("review_status", "Approved"),
        ("review_status", ""),
        ("validation_status", "Passed"),
        ("validation_status", "Failed"),
        ("validation_status", ""),
    ],
)
def test_audit_invalid_proposal_metadata(field, value):
    record = _make_audit_proposal(**{field: value})

    with pytest.raises(ReviewDataError):
        validate_correction_proposal_record(record)


def test_audit_proposal_rule_fallback():
    record = _make_audit_proposal(
        reason="Correction requires source verification",
        rule_id="unknown",
    )

    validate_correction_proposal_record(record)


@pytest.mark.parametrize(
    "value",
    [None, "", "unknown", "maybe", [], 2],
)
def test_audit_invalid_actually_applied(value):
    record = _make_audit_application_correction(
        actually_applied=value,
    )

    with pytest.raises(ReviewDataError):
        validate_application_correction_record(record)


@pytest.mark.parametrize("applied", [True, False])
def test_audit_application_correction_outcomes(applied):
    record = _make_audit_application_correction(
        applied=applied,
    )

    validate_application_correction_record(record)

    normalized = normalize_application_correction_record(
        record,
    )

    assert normalized["actually_applied"] is applied


# ------------------------------------------------------------
# Quality report validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "name,factory,validate,field",
    [
        (name, factory, validate, field)
        for name, factory, validate, _, _
        in AUDIT_TEST_REPORTS
        for field in factory()
        if field in AUDIT_ARRAY_FIELDS
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "flag1;flag2",
        "not-json",
        "{}",
        '"flag"',
        "null",
        "[1]",
        "[true]",
        "[null]",
        '[["flag"]]',
        [1],
        {"flag": True},
    ],
)
def test_audit_invalid_quality_array(
    name, factory, validate, field, value,
):
    record = factory(**{field: value})

    with pytest.raises(ReviewDataError):
        validate(record)


@pytest.mark.parametrize(
    "factory,validate,field",
    [
        (
            _make_audit_correction_quality,
            validate_correction_quality_record,
            "before_decision",
        ),
        (
            _make_audit_correction_quality,
            validate_correction_quality_record,
            "after_decision",
        ),
        (
            _make_audit_application_quality,
            validate_application_quality_record,
            "before_decision",
        ),
        (
            _make_audit_application_quality,
            validate_application_quality_record,
            "proposed_decision",
        ),
        (
            _make_audit_application_quality,
            validate_application_quality_record,
            "actual_after_decision",
        ),
    ],
)
@pytest.mark.parametrize(
    "value",
    ["", "Accept", "approved", "pending", None, 1],
)
def test_audit_invalid_quality_decision(
    factory, validate, field, value,
):
    record = factory(**{field: value})

    with pytest.raises(ReviewDataError):
        validate(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("correction_count", "0"),
        ("correction_count", "-1"),
        ("correction_count", True),
        ("before_flag_count", "2"),
        ("before_flag_count", "-1"),
        ("after_flag_count", "1"),
        ("flag_count_reduction", "0"),
        ("flag_count_reduction", "-1"),
        ("flag_count_reduction", True),
        ("flag_count_reduction", "1.5"),
        ("review_status", "Approved"),
    ],
)
def test_audit_invalid_correction_quality(field, value):
    record = _make_audit_correction_quality(
        **{field: value},
    )

    with pytest.raises(ReviewDataError):
        validate_correction_quality_record(record)


def test_audit_quality_supports_negative_reduction():
    record = _make_audit_correction_quality(
        after_decision="reject",
        after_flags='["scientific_notation", "new_flag"]',
        after_flag_count="2",
        flag_count_reduction="-1",
    )

    validate_correction_quality_record(record)

    normalized = normalize_correction_quality_record(
        record,
    )

    assert normalized["flag_count_reduction"] == -1


def test_audit_quality_preserves_array_multiplicity():
    record = _make_audit_correction_quality(
        before_flags='["b", "a", "b"]',
        before_flag_count="3",
        flag_count_reduction="3",
        before_reasons='["ગુજરાતી", "SO₂", "ગુજરાતી"]',
    )

    normalized = normalize_correction_quality_record(
        record,
    )

    assert normalized["before_flags"] == ["b", "a", "b"]
    assert normalized["before_reasons"] == [
        "ગુજરાતી", "SO₂", "ગુજરાતી",
    ]


# ------------------------------------------------------------
# Application comparison validation
# ------------------------------------------------------------


@pytest.mark.parametrize("status", ["Applied", "Blocked"])
def test_audit_application_comparison_outcomes(status):
    record = _make_audit_application_comparison(status)

    validate_application_comparison_record(record)

    normalized = normalize_application_comparison_record(
        record,
    )

    assert normalized["eligible"] is (status == "Applied")


@pytest.mark.parametrize(
    "field,value",
    [
        ("eligible", "False"),
        ("eligible", None),
        ("eligible", ""),
        ("application_status", "Proposed"),
        ("application_status", "Unchanged"),
        ("application_status", "applied"),
        ("application_reason", ""),
        ("application_reason", None),
        ("proposed_correction_count", "0"),
        ("proposed_correction_count", "-1"),
        ("proposed_correction_count", "2"),
        ("applied_correction_count", "0"),
        ("applied_correction_count", "2"),
        ("actual_question", "Different question"),
        ("actual_answer", "SO, બને છે."),
        ("original_question", None),
        ("proposed_answer", 123),
        ("review_status", "Approved"),
        ("correction_fingerprint", "a" * 63),
        ("correction_fingerprint", "a" * 65),
        ("correction_fingerprint", "A" * 64),
        ("correction_fingerprint", "z" * 64),
        ("correction_fingerprint", None),
    ],
)
def test_audit_invalid_applied_comparison(field, value):
    record = _make_audit_application_comparison(
        **{field: value},
    )

    with pytest.raises(ReviewDataError):
        validate_application_comparison_record(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("eligible", "True"),
        ("applied_correction_count", "1"),
        ("actual_answer", "SO₂ બને છે."),
        ("actual_question", "Changed question"),
    ],
)
def test_audit_invalid_blocked_comparison(field, value):
    record = _make_audit_application_comparison(
        "Blocked",
        **{field: value},
    )

    with pytest.raises(ReviewDataError):
        validate_application_comparison_record(record)


# ------------------------------------------------------------
# Application quality validation
# ------------------------------------------------------------


@pytest.mark.parametrize("status", ["Applied", "Blocked"])
def test_audit_application_quality_outcomes(status):
    record = _make_audit_application_quality(status)

    validate_application_quality_record(record)

    normalized = normalize_application_quality_record(
        record,
    )

    assert normalized["applied_correction_count"] == (
        1 if status == "Applied" else 0
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("application_status", "Unchanged"),
        ("application_status", "Proposed"),
        ("proposed_correction_count", "0"),
        ("applied_correction_count", "0"),
        ("applied_correction_count", "2"),
        ("before_flag_count", "0"),
        ("proposed_flag_count", "1"),
        ("actual_after_flag_count", "1"),
        ("actual_flag_reduction", "0"),
        ("actual_flag_reduction", "-1"),
        ("actual_after_decision", "review"),
        ("actual_after_flags", '["unexpected"]'),
    ],
)
def test_audit_invalid_applied_quality(field, value):
    record = _make_audit_application_quality(
        **{field: value},
    )

    with pytest.raises(ReviewDataError):
        validate_application_quality_record(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("applied_correction_count", "1"),
        ("actual_after_decision", "reject"),
        ("actual_after_flags", '["different_flag"]'),
        ("actual_after_reasons", '["Different reason"]'),
        ("actual_flag_reduction", "1"),
    ],
)
def test_audit_invalid_blocked_quality(field, value):
    record = _make_audit_application_quality(
        "Blocked",
        **{field: value},
    )

    with pytest.raises(ReviewDataError):
        validate_application_quality_record(record)


def test_audit_rejects_applied_quality_deterioration():
    record = _make_audit_application_quality(
        proposed_decision="reject",
        actual_after_decision="reject",
    )

    with pytest.raises(ReviewDataError):
        validate_application_quality_record(record)


def test_audit_rejects_new_applied_quality_flags():
    record = _make_audit_application_quality(
        proposed_flags='["new_flag"]',
        actual_after_flags='["new_flag"]',
        proposed_flag_count="1",
        actual_after_flag_count="1",
        actual_flag_reduction="0",
    )

    with pytest.raises(ReviewDataError):
        validate_application_quality_record(record)


def test_audit_rejects_increased_flag_multiplicity():
    record = _make_audit_application_quality(
        proposed_flags=(
            '["scientific_notation", "scientific_notation"]'
        ),
        actual_after_flags=(
            '["scientific_notation", "scientific_notation"]'
        ),
        proposed_flag_count="2",
        actual_after_flag_count="2",
        actual_flag_reduction="-1",
    )

    with pytest.raises(ReviewDataError):
        validate_application_quality_record(record)


# ------------------------------------------------------------
# Collection validation
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
def test_audit_empty_collection(
    name, factory, validate, normalize, validate_many,
):
    validate_many([])


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
@pytest.mark.parametrize(
    "value",
    [None, {}, "", 123, True, ()],
)
def test_audit_invalid_collection_type(
    name, factory, validate, normalize,
    validate_many, value,
):
    with pytest.raises(ReviewDataError):
        validate_many(value)


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
def test_audit_duplicate_identity(
    name, factory, validate, normalize, validate_many,
):
    record = factory()

    with pytest.raises(ReviewDataError):
        validate_many([record, deepcopy(record)])


@pytest.mark.parametrize(
    "name,factory,validate,normalize,validate_many",
    AUDIT_TEST_REPORTS,
)
def test_audit_distinct_draft_identities(
    name, factory, validate, normalize, validate_many,
):
    records = [
        factory(draft_id="DQ-001"),
        factory(draft_id="DQ-002"),
    ]
    original = deepcopy(records)

    validate_many(records)

    assert records == original


@pytest.mark.parametrize(
    "factory,validate_many",
    [
        (
            _make_audit_proposal,
            validate_correction_proposal_records,
        ),
        (
            _make_audit_application_correction,
            validate_application_correction_records,
        ),
    ],
)
def test_audit_consecutive_correction_sequences(
    factory, validate_many,
):
    records = [
        factory(sequence="1"),
        factory(sequence="2"),
        factory(sequence="3"),
    ]

    validate_many(records)


@pytest.mark.parametrize(
    "factory,validate_many",
    [
        (
            _make_audit_proposal,
            validate_correction_proposal_records,
        ),
        (
            _make_audit_application_correction,
            validate_application_correction_records,
        ),
    ],
)
@pytest.mark.parametrize(
    "sequences",
    [("1", "3"), ("2", "3"), ("1", "1")],
)
def test_audit_invalid_correction_sequences(
    factory, validate_many, sequences,
):
    records = [
        factory(sequence=sequence)
        for sequence in sequences
    ]

    with pytest.raises(ReviewDataError):
        validate_many(records)


@pytest.mark.parametrize(
    "factory,validate_many",
    [
        (
            _make_audit_proposal,
            validate_correction_proposal_records,
        ),
        (
            _make_audit_application_correction,
            validate_application_correction_records,
        ),
    ],
)
@pytest.mark.parametrize(
    "field,value",
    [
        ("source_filename", "different.pdf"),
        ("source_sha256", "c" * 64),
        ("page_number", "23"),
        ("question_language", "eng"),
        ("question_type", "qa"),
        ("source_excerpt", "Different excerpt"),
    ],
)
def test_audit_inconsistent_correction_metadata(
    factory, validate_many, field, value,
):
    records = [
        factory(sequence="1"),
        factory(sequence="2", **{field: value}),
    ]

    with pytest.raises(ReviewDataError):
        validate_many(records)


def test_audit_mixed_application_outcomes_for_one_draft():
    records = [
        _make_audit_application_correction(
            sequence="1",
            applied=True,
        ),
        _make_audit_application_correction(
            sequence="2",
            applied=False,
        ),
    ]

    with pytest.raises(ReviewDataError):
        validate_application_correction_records(records)


# ------------------------------------------------------------
# Cross-report relationship validation
# ------------------------------------------------------------


def _make_audit_report_collections(status="Applied"):
    proposal = _make_audit_proposal()
    quality = _make_audit_correction_quality()
    comparison = _make_audit_application_comparison(status)
    correction = _make_audit_application_correction(
        applied=status == "Applied",
    )
    application_quality = _make_audit_application_quality(
        status,
    )

    if status == "Blocked":
        quality.update({
            "after_decision": "reject",
            "after_flags": (
                '["scientific_notation", "new_flag"]'
            ),
            "after_flag_count": "2",
            "flag_count_reduction": "-1",
        })

    return (
        [proposal],
        [quality],
        [comparison],
        [correction],
        [application_quality],
    )


@pytest.mark.parametrize("status", ["Applied", "Blocked"])
def test_audit_valid_report_relationships(status):
    reports = _make_audit_report_collections(status)
    original = deepcopy(reports)

    validate_audit_report_relationships(*reports)

    assert reports == original


def test_audit_empty_report_relationships():
    validate_audit_report_relationships(
        [], [], [], [], [],
    )


@pytest.mark.parametrize("report_index", range(5))
def test_audit_missing_related_record(report_index):
    reports = _make_audit_report_collections()
    reports[report_index].clear()

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


@pytest.mark.parametrize("report_index", range(5))
def test_audit_unexpected_related_draft(report_index):
    reports = _make_audit_report_collections()

    unexpected = deepcopy(reports[report_index][0])
    unexpected["draft_id"] = "DQ-UNEXPECTED"

    reports[report_index].append(unexpected)

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


@pytest.mark.parametrize("report_index", range(5))
def test_audit_duplicate_related_record(report_index):
    reports = _make_audit_report_collections()

    reports[report_index].append(
        deepcopy(reports[report_index][0]),
    )

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


@pytest.mark.parametrize("report_index", range(5))
@pytest.mark.parametrize(
    "field,value",
    [
        ("source_filename", "other.pdf"),
        ("source_sha256", "c" * 64),
        ("page_number", "23"),
        ("question_type", "qa"),
        ("source_excerpt", "Changed excerpt"),
    ],
)
def test_audit_cross_report_metadata_mismatch(
    report_index, field, value,
):
    reports = _make_audit_report_collections()
    reports[report_index][0][field] = value

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


def test_audit_cross_report_correction_mismatch():
    reports = _make_audit_report_collections()
    reports[3][0]["replacement"] = "SO₃"

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


def test_audit_cross_report_correction_count_mismatch():
    reports = _make_audit_report_collections()
    reports[1][0]["correction_count"] = "2"

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


def test_audit_cross_report_application_outcome_mismatch():
    reports = _make_audit_report_collections()
    reports[3][0]["actually_applied"] = "False"

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


def test_audit_cross_report_quality_decision_mismatch():
    reports = _make_audit_report_collections()
    reports[1][0]["after_decision"] = "review"

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


def test_audit_cross_report_quality_reason_mismatch():
    reports = _make_audit_report_collections()
    reports[1][0]["before_reasons"] = '["Different reason"]'

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


def test_audit_cross_report_content_replay_mismatch():
    reports = _make_audit_report_collections()

    reports[2][0]["proposed_answer"] = "SO₃ બને છે."
    reports[2][0]["actual_answer"] = "SO₃ બને છે."

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)


@pytest.mark.parametrize("mask", range(32))
def test_audit_mixed_normalized_report_relationships(mask):
    reports = _make_audit_report_collections()

    mixed = tuple(
        [
            normalize(record)
            if mask & (1 << index)
            else deepcopy(record)
            for record in reports[index]
        ]
        for index, (_, _, _, normalize, _)
        in enumerate(AUDIT_TEST_REPORTS)
    )

    original = deepcopy(mixed)

    validate_audit_report_relationships(*mixed)

    assert mixed == original


def test_audit_failed_relationship_preserves_inputs():
    reports = _make_audit_report_collections()
    reports[3][0]["replacement"] = "SO₃"

    original = deepcopy(reports)

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(*reports)

    assert reports == original


# ------------------------------------------------------------
# Benchmark-shaped synthetic regression
# ------------------------------------------------------------


def test_audit_real_benchmark_shaped_distribution():
    reports = ([], [], [], [], [])

    distribution = [1, 2, 2, 2, 2, 2, 4, 4, 7]

    for index, count in enumerate(distribution, 1):
        draft_id = f"DQ-AUDIT-{index:03d}"

        metadata = {
            "draft_id": draft_id,
            "page_number": str(index),
        }

        original_answer = " ".join(["SO,"] * count)
        proposed_answer = " ".join(["SO₂"] * count)

        for sequence in range(1, count + 1):
            start = (sequence - 1) * 4

            correction = {
                **metadata,
                "sequence": str(sequence),
                "start_offset": str(start),
                "end_offset": str(start + 3),
            }

            reports[0].append(
                _make_audit_proposal(**correction),
            )

            reports[3].append(
                _make_audit_application_correction(
                    **correction,
                ),
            )

        reports[1].append(
            _make_audit_correction_quality(
                **metadata,
                correction_count=str(count),
            ),
        )

        reports[2].append(
            _make_audit_application_comparison(
                **metadata,
                original_answer=original_answer,
                proposed_answer=proposed_answer,
                actual_answer=proposed_answer,
                proposed_correction_count=str(count),
                applied_correction_count=str(count),
            ),
        )

        reports[4].append(
            _make_audit_application_quality(
                **metadata,
                proposed_correction_count=str(count),
                applied_correction_count=str(count),
            ),
        )

    assert [len(rows) for rows in reports] == [
        26, 9, 9, 26, 9,
    ]

    assert sum(map(len, reports)) == 79

    original = deepcopy(reports)

    validate_audit_report_relationships(*reports)

    for index, (_, _, validate, normalize, validate_many) in (
        enumerate(AUDIT_TEST_REPORTS)
    ):
        validate_many(reports[index])

        for record in reports[index]:
            normalized = normalize(record)

            validate(normalized)

            assert normalize(normalized) == normalized

    assert reports == original


# ============================================================
# End correction and application audit report validation tests
# ============================================================

# ============================================================
# Audit parent JSONL and multilingual regression tests
# ============================================================


def _make_audit_parent_fixture(
    language="guj",
    status="Applied",
):
    """Build consistent reports and fingerprinted parents."""

    session = _make_review_correction_session(
        question_language=language,
    )

    application = _make_review_application_record(
        status=status,
        question_language=language,
    )

    original = {
        key: deepcopy(value)
        for key, value in session.items()
        if key not in CorrectionSession.RESERVED_EXPORT_FIELDS
    }

    reconstructed = CorrectionSession(original)

    for correction in session["corrections"]:
        reconstructed.propose_at(
            field=correction["field"],
            start_offset=correction["start_offset"],
            end_offset=correction["end_offset"],
            original=correction["original"],
            replacement=correction["replacement"],
            correction_type=correction["correction_type"],
            method=correction["method"],
            reason=correction["reason"],
        )

    application["correction_fingerprint"] = (
        correction_fingerprint(reconstructed)
    )

    applied = status == "Applied"

    if not applied:
        application.update({
            "validation_status": "Failed",
            "quality_decision_after": "reject",
            "quality_flags_after": [
                "suspected_scientific_notation_corruption",
                "new_flag",
            ],
        })

    metadata = {
        field: deepcopy(session[field])
        for field in (
            "draft_id",
            "question_language",
            "question_type",
            "source_filename",
            "source_sha256",
            "page_number",
            "source_excerpt",
        )
    }

    count = session["correction_count"]

    proposals = []
    corrections = []

    for correction in session["corrections"]:
        proposal = {
            **metadata,
            **deepcopy(correction),
            "rule_id": "unknown",
            "review_status": "Pending",
            "validation_status": "Not validated",
        }

        proposals.append(proposal)

        corrections.append({
            **metadata,
            **deepcopy(correction),
            "actually_applied": applied,
        })

    comparison = _make_audit_application_comparison(
        status,
        **metadata,
        original_question=session["original_question"],
        original_answer=session["original_answer"],
        proposed_question=session["corrected_question"],
        proposed_answer=session["corrected_answer"],
        actual_question=application["question"],
        actual_answer=application["answer"],
        proposed_correction_count=count,
        applied_correction_count=(
            count if applied else 0
        ),
        application_reason=application["application_reason"],
        correction_fingerprint=(
            application["correction_fingerprint"]
        ),
    )

    before_flags = deepcopy(
        application["quality_flags_before"]
    )

    proposed_flags = deepcopy(
        application["quality_flags_after"]
    )

    before_decision = application["quality_decision_before"]
    proposed_decision = application["quality_decision_after"]

    before_reasons = ["Synthetic original quality reason."]
    proposed_reasons = ["Synthetic proposed quality reason."]

    actual_flags = deepcopy(
        proposed_flags if applied else before_flags
    )

    actual_reasons = deepcopy(
        proposed_reasons if applied else before_reasons
    )

    quality = []
    application_quality = []

    if language == "guj":
        quality.append(
            _make_audit_correction_quality(
                **metadata,
                correction_count=count,
                before_decision=before_decision,
                after_decision=proposed_decision,
                before_flags=deepcopy(before_flags),
                after_flags=deepcopy(proposed_flags),
                before_reasons=deepcopy(before_reasons),
                after_reasons=deepcopy(proposed_reasons),
                before_flag_count=len(before_flags),
                after_flag_count=len(proposed_flags),
                flag_count_reduction=(
                    len(before_flags)
                    - len(proposed_flags)
                ),
            )
        )

        application_quality.append(
            _make_audit_application_quality(
                status,
                **metadata,
                proposed_correction_count=count,
                applied_correction_count=(
                    count if applied else 0
                ),
                before_decision=before_decision,
                proposed_decision=proposed_decision,
                actual_after_decision=(
                    proposed_decision
                    if applied else before_decision
                ),
                before_flags=deepcopy(before_flags),
                proposed_flags=deepcopy(proposed_flags),
                actual_after_flags=actual_flags,
                before_reasons=deepcopy(before_reasons),
                actual_after_reasons=actual_reasons,
                before_flag_count=len(before_flags),
                proposed_flag_count=len(proposed_flags),
                actual_after_flag_count=len(actual_flags),
                actual_flag_reduction=(
                    len(before_flags) - len(actual_flags)
                ),
            )
        )

    reports = (
        proposals,
        quality,
        [comparison],
        corrections,
        application_quality,
    )

    return reports, [session], [application]


# ------------------------------------------------------------
# Valid parent collections
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "status",
    ["Applied", "Blocked"],
)
@pytest.mark.parametrize(
    "parent_mode",
    ["sessions", "applications", "both"],
)
def test_audit_parent_valid_relationships(
    status,
    parent_mode,
):
    reports, sessions, applications = (
        _make_audit_parent_fixture(status=status)
    )

    original = deepcopy(
        (reports, sessions, applications)
    )

    validate_audit_report_relationships(
        *reports,
        correction_sessions=(
            sessions
            if parent_mode in {"sessions", "both"}
            else None
        ),
        application_records=(
            applications
            if parent_mode in {"applications", "both"}
            else None
        ),
    )

    assert (
        reports, sessions, applications
    ) == original


# ------------------------------------------------------------
# Multilingual parent regression
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "language",
    ["eng", "hin"],
)
@pytest.mark.parametrize(
    "status",
    ["Applied", "Blocked"],
)
def test_audit_parent_non_gujarati_relationships(
    language,
    status,
):
    reports, sessions, applications = (
        _make_audit_parent_fixture(
            language=language,
            status=status,
        )
    )

    assert reports[1] == []
    assert reports[4] == []

    original = deepcopy(
        (reports, sessions, applications)
    )

    validate_audit_report_relationships(
        *reports,
        correction_sessions=sessions,
        application_records=applications,
    )

    assert (
        reports, sessions, applications
    ) == original


@pytest.mark.parametrize(
    "language",
    ["eng", "hin"],
)
def test_audit_parent_non_gujarati_without_parents(
    language,
):
    reports, _, _ = _make_audit_parent_fixture(
        language=language,
    )

    validate_audit_report_relationships(*reports)


@pytest.mark.parametrize(
    "language",
    ["eng", "hin"],
)
def test_audit_parent_non_gujarati_sessions_only(
    language,
):
    reports, sessions, _ = (
        _make_audit_parent_fixture(language=language)
    )

    validate_audit_report_relationships(
        *reports,
        correction_sessions=sessions,
    )


# ------------------------------------------------------------
# Missing and unexpected parent membership
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "parent_type",
    ["sessions", "applications"],
)
def test_audit_parent_missing_affected_record(
    parent_type,
):
    reports, sessions, applications = (
        _make_audit_parent_fixture()
    )

    if parent_type == "sessions":
        sessions.clear()
    else:
        applications.clear()

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=applications,
        )


@pytest.mark.parametrize(
    "parent_type",
    ["sessions", "applications"],
)
def test_audit_parent_unexpected_affected_record(
    parent_type,
):
    _, sessions, applications = (
        _make_audit_parent_fixture()
    )

    empty_reports = ([], [], [], [], [])

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *empty_reports,
            correction_sessions=(
                sessions
                if parent_type == "sessions"
                else None
            ),
            application_records=(
                applications
                if parent_type == "applications"
                else None
            ),
        )


@pytest.mark.parametrize(
    "parent_type",
    ["sessions", "applications"],
)
def test_audit_parent_duplicate_record(parent_type):
    reports, sessions, applications = (
        _make_audit_parent_fixture()
    )

    if parent_type == "sessions":
        sessions.append(deepcopy(sessions[0]))
    else:
        applications.append(deepcopy(applications[0]))

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=applications,
        )


# ------------------------------------------------------------
# Fingerprint integrity
# ------------------------------------------------------------


def test_audit_parent_report_fingerprint_mismatch():
    reports, sessions, applications = (
        _make_audit_parent_fixture()
    )

    fingerprint = applications[0]["correction_fingerprint"]

    replacement = (
        "0" if fingerprint[0] != "0" else "1"
    )

    reports[2][0]["correction_fingerprint"] = (
        replacement + fingerprint[1:]
    )

    # The report fingerprint remains structurally valid.
    validate_application_comparison_record(
        reports[2][0],
    )

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=applications,
        )


def test_audit_parent_invalid_computed_fingerprint():
    reports, sessions, applications = (
        _make_audit_parent_fixture()
    )

    fingerprint = applications[0]["correction_fingerprint"]

    replacement = (
        "0" if fingerprint[0] != "0" else "1"
    )

    invalid = replacement + fingerprint[1:]

    applications[0]["correction_fingerprint"] = invalid
    reports[2][0]["correction_fingerprint"] = invalid

    # Matching stored fingerprints must not bypass
    # independent fingerprint reconstruction.
    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=applications,
        )


# ------------------------------------------------------------
# Correction history integrity
# ------------------------------------------------------------


def test_audit_parent_session_history_mismatch():
    reports, sessions, applications = (
        _make_audit_parent_fixture()
    )

    sessions[0]["corrections"][0]["reason"] = (
        "Different historical correction reason."
    )

    # The parent history remains structurally valid.
    validate_correction_session(sessions[0])

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=applications,
        )


def test_audit_parent_report_history_mismatch():
    reports, sessions, applications = (
        _make_audit_parent_fixture()
    )

    reason = "Different report correction reason."

    reports[0][0]["reason"] = reason
    reports[3][0]["reason"] = reason

    # The five CSV reports still agree with one another.
    validate_audit_report_relationships(*reports)

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=applications,
        )


# ------------------------------------------------------------
# Source metadata integrity
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_filename", "different.pdf"),
        ("source_sha256", "c" * 64),
        ("page_number", "99"),
        ("question_type", "qa"),
        ("source_excerpt", "Different source excerpt."),
    ],
)
def test_audit_parent_source_metadata_mismatch(
    field,
    value,
):
    reports, sessions, applications = (
        _make_audit_parent_fixture()
    )

    for collection in reports:
        for record in collection:
            record[field] = value

    # The reports remain mutually consistent.
    validate_audit_report_relationships(*reports)

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=applications,
        )


# ------------------------------------------------------------
# Application mode and eligibility
# ------------------------------------------------------------


@pytest.mark.parametrize(
    "mode",
    ["propose", "verified"],
)
def test_audit_parent_wrong_application_mode(mode):
    reports, sessions, _ = (
        _make_audit_parent_fixture()
    )

    application = _make_review_application_record(
        mode=mode,
    )

    validate_application_record(application)

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=[application],
        )


def test_audit_parent_eligibility_mismatch():
    reports, sessions, applications = (
        _make_audit_parent_fixture(status="Blocked")
    )

    applications[0].update({
        "validation_status": "Passed",
        "quality_decision_after": "accept",
        "quality_flags_after": [],
    })

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=applications,
        )


# ------------------------------------------------------------
# Unaffected parent records
# ------------------------------------------------------------


def test_audit_parent_unaffected_records_allowed():
    reports, sessions, applications = (
        _make_audit_parent_fixture()
    )

    unaffected_session = (
        _make_review_correction_session(
            with_corrections=False,
            draft_id="DQ-UNAFFECTED-001",
        )
    )

    unaffected_application = (
        _make_review_application_record(
            with_corrections=False,
            draft_id="DQ-UNAFFECTED-001",
        )
    )

    original = {
        key: deepcopy(value)
        for key, value in unaffected_session.items()
        if key not in CorrectionSession.RESERVED_EXPORT_FIELDS
    }

    unaffected_application["correction_fingerprint"] = (
        correction_fingerprint(
            CorrectionSession(original)
        )
    )

    sessions.append(unaffected_session)
    applications.append(unaffected_application)

    validate_audit_report_relationships(
        *reports,
        correction_sessions=sessions,
        application_records=applications,
    )


# ------------------------------------------------------------
# Input preservation on failure
# ------------------------------------------------------------


def test_audit_parent_failure_preserves_all_inputs():
    reports, sessions, applications = (
        _make_audit_parent_fixture()
    )

    reports[2][0]["correction_fingerprint"] = "0" * 64

    original = deepcopy(
        (reports, sessions, applications)
    )

    with pytest.raises(ReviewDataError):
        validate_audit_report_relationships(
            *reports,
            correction_sessions=sessions,
            application_records=applications,
        )

    assert (
        reports, sessions, applications
    ) == original


# ============================================================
# End audit parent JSONL and multilingual regression tests
# ============================================================

# ============================================================
# Synthetic approval test record validation
# ============================================================

from eduos_ocr.review_data import (
    validate_synthetic_approval_test_record,
    normalize_synthetic_approval_test_record,
    validate_synthetic_approval_test_records,
)


_SYNTHETIC_APPROVAL_CASES = (
    "valid_synthetic_approval",
    "incorrect_draft_id",
    "incorrect_fingerprint",
    "source_verification_not_confirmed",
    "review_not_approved",
    "missing_reviewer_identity",
    "missing_approval",
)


_SYNTHETIC_APPROVAL_BOOLEAN_FIELDS = (
    "synthetic_test",
    "genuine_source_verification",
    "expected_application",
    "observed_application",
    "simulated_verified_status",
    "passed",
)


_SYNTHETIC_APPROVAL_TEXT_FIELDS = (
    "draft_id",
    "test_case",
    "simulated_review_status",
    "application_status",
    "application_reason",
)


def _make_synthetic_approval_test(
    test_case="valid_synthetic_approval",
    applied=None,
    **overrides,
):
    if applied is None:
        applied = test_case == "valid_synthetic_approval"

    record = {
        "draft_id": "DQ-SYNTHETIC-001",
        "test_case": test_case,
        "synthetic_test": True,
        "genuine_source_verification": False,
        "expected_application": applied,
        "observed_application": applied,
        "simulated_verified_status": applied,
        "simulated_review_status": (
            "Approved" if applied else "Pending"
        ),
        "application_status": (
            "Applied" if applied else "Blocked"
        ),
        "application_reason": (
            "Synthetic approval test fixture."
        ),
        "passed": True,
    }

    record.update(overrides)
    return record


def _make_synthetic_approval_collection(
    draft_id="DQ-SYNTHETIC-001",
    eligible=True,
):
    return [
        _make_synthetic_approval_test(
            test_case=case,
            applied=(
                eligible
                and case == "valid_synthetic_approval"
            ),
            draft_id=draft_id,
        )
        for case in _SYNTHETIC_APPROVAL_CASES
    ]


@pytest.mark.parametrize(
    "test_case",
    _SYNTHETIC_APPROVAL_CASES,
)
def test_synthetic_approval_valid_scenarios(test_case):
    record = _make_synthetic_approval_test(
        test_case=test_case
    )

    validate_synthetic_approval_test_record(record)

    assert (
        normalize_synthetic_approval_test_record(record)
        == record
    )


def test_synthetic_approval_valid_but_ineligible():
    record = _make_synthetic_approval_test(
        applied=False
    )

    validate_synthetic_approval_test_record(record)

    assert (
        normalize_synthetic_approval_test_record(record)
        == record
    )


@pytest.mark.parametrize(
    "field",
    (
        _SYNTHETIC_APPROVAL_BOOLEAN_FIELDS
        + _SYNTHETIC_APPROVAL_TEXT_FIELDS
    ),
)
def test_synthetic_approval_missing_required_field(field):
    record = _make_synthetic_approval_test()
    del record[field]

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(record)

    with pytest.raises(ReviewDataError):
        normalize_synthetic_approval_test_record(record)


@pytest.mark.parametrize(
    "value",
    [None, [], (), "", "record", 123, True],
)
def test_synthetic_approval_invalid_record_type(value):
    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(value)

    with pytest.raises(ReviewDataError):
        normalize_synthetic_approval_test_record(value)


@pytest.mark.parametrize(
    "field",
    _SYNTHETIC_APPROVAL_BOOLEAN_FIELDS,
)
@pytest.mark.parametrize(
    "value",
    [
        None,
        0,
        1,
        "True",
        "False",
        "true",
        "false",
        "1",
        "0",
        "",
        "Unknown",
        "Pending",
        [],
        {},
        0.0,
        1.0,
    ],
)
def test_synthetic_approval_invalid_boolean_type(
    field,
    value,
):
    record = _make_synthetic_approval_test(
        **{field: value}
    )

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(record)

    with pytest.raises(ReviewDataError):
        normalize_synthetic_approval_test_record(record)


@pytest.mark.parametrize(
    "field",
    _SYNTHETIC_APPROVAL_TEXT_FIELDS,
)
@pytest.mark.parametrize(
    "value",
    [None, "", " ", "\t\n", 123, True, [], {}],
)
def test_synthetic_approval_invalid_text_field(
    field,
    value,
):
    record = _make_synthetic_approval_test()
    record[field] = value

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(record)

    with pytest.raises(ReviewDataError):
        normalize_synthetic_approval_test_record(record)


@pytest.mark.parametrize(
    "test_case",
    [
        "unknown",
        "VALID_SYNTHETIC_APPROVAL",
        "valid_synthetic_approval ",
        " valid_synthetic_approval",
        "genuine_approval",
    ],
)
def test_synthetic_approval_unknown_scenario(test_case):
    record = _make_synthetic_approval_test(
        test_case=test_case
    )

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("synthetic_test", False),
        ("genuine_source_verification", True),
        ("passed", False),
    ],
)
def test_synthetic_approval_safety_invariants(
    field,
    value,
):
    record = _make_synthetic_approval_test(
        **{field: value}
    )

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(record)


@pytest.mark.parametrize(
    "test_case",
    _SYNTHETIC_APPROVAL_CASES[1:],
)
def test_synthetic_approval_invalid_scenario_applied(
    test_case,
):
    record = _make_synthetic_approval_test(
        test_case=test_case,
        applied=True,
    )

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(record)


@pytest.mark.parametrize("applied", [True, False])
@pytest.mark.parametrize(
    "field",
    [
        "expected_application",
        "observed_application",
        "simulated_verified_status",
        "simulated_review_status",
        "application_status",
    ],
)
def test_synthetic_approval_inconsistent_outcome(
    applied,
    field,
):
    record = _make_synthetic_approval_test(
        applied=applied
    )

    if field == "simulated_review_status":
        record[field] = (
            "Pending" if applied else "Approved"
        )
    elif field == "application_status":
        record[field] = (
            "Blocked" if applied else "Applied"
        )
    else:
        record[field] = not record[field]

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(record)


@pytest.mark.parametrize(
    "status",
    [
        "Rejected",
        "Unknown",
        "approved",
        "pending",
        "Approved ",
        " Pending",
    ],
)
def test_synthetic_approval_invalid_review_status(
    status,
):
    record = _make_synthetic_approval_test(
        simulated_review_status=status
    )

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(record)


@pytest.mark.parametrize(
    "status",
    [
        "Proposed",
        "Unchanged",
        "Unknown",
        "applied",
        "blocked",
        "Applied ",
        " Blocked",
    ],
)
def test_synthetic_approval_invalid_application_status(
    status,
):
    record = _make_synthetic_approval_test(
        application_status=status
    )

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_record(record)


def test_synthetic_approval_normalization_preserves_data():
    from copy import deepcopy

    record = _make_synthetic_approval_test(
        application_reason=(
            "ગુજરાતી પરીક્ષણ — हिंदी परीक्षण — English"
        ),
        extra_metadata={
            "labels": ["ગુજરાતી", "हिंदी", "English"],
            "details": {"value": 123},
        },
    )

    snapshot = deepcopy(record)

    normalized = normalize_synthetic_approval_test_record(
        record
    )

    assert normalized == snapshot
    assert normalized is not record
    assert record == snapshot
    assert set(normalized) == set(record)

    assert (
        normalized["extra_metadata"]
        is not record["extra_metadata"]
    )

    assert (
        normalized["extra_metadata"]["labels"]
        is not record["extra_metadata"]["labels"]
    )

    assert (
        normalize_synthetic_approval_test_record(normalized)
        == normalized
    )

    normalized["extra_metadata"]["labels"].append(
        "New label"
    )

    normalized["extra_metadata"]["details"]["value"] = 456

    assert record == snapshot


def test_synthetic_approval_failed_normalization_preserves_input():
    from copy import deepcopy

    record = _make_synthetic_approval_test(
        genuine_source_verification=True,
        extra_metadata={"values": [1, 2, 3]},
    )

    snapshot = deepcopy(record)

    with pytest.raises(ReviewDataError):
        normalize_synthetic_approval_test_record(record)

    assert record == snapshot


@pytest.mark.parametrize("eligible", [True, False])
def test_synthetic_approval_valid_collection(eligible):
    records = _make_synthetic_approval_collection(
        eligible=eligible
    )

    validate_synthetic_approval_test_records(records)


def test_synthetic_approval_empty_collection():
    validate_synthetic_approval_test_records([])


@pytest.mark.parametrize(
    "value",
    [None, {}, (), "", "records", 123, True],
)
def test_synthetic_approval_invalid_collection_type(value):
    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_records(value)


def test_synthetic_approval_invalid_collection_record():
    records = _make_synthetic_approval_collection()
    records.append(None)

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_records(records)


@pytest.mark.parametrize(
    "test_case",
    _SYNTHETIC_APPROVAL_CASES,
)
def test_synthetic_approval_duplicate_identity(test_case):
    from copy import deepcopy

    records = _make_synthetic_approval_collection()

    duplicate = next(
        record
        for record in records
        if record["test_case"] == test_case
    )

    records.append(deepcopy(duplicate))

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_records(records)


@pytest.mark.parametrize(
    "test_case",
    _SYNTHETIC_APPROVAL_CASES,
)
def test_synthetic_approval_missing_scenario(test_case):
    records = [
        record
        for record in _make_synthetic_approval_collection()
        if record["test_case"] != test_case
    ]

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_records(records)


def test_synthetic_approval_multiple_drafts():
    records = (
        _make_synthetic_approval_collection(
            draft_id="DQ-SYNTHETIC-001",
            eligible=True,
        )
        + _make_synthetic_approval_collection(
            draft_id="DQ-SYNTHETIC-002",
            eligible=False,
        )
    )

    validate_synthetic_approval_test_records(records)


def test_synthetic_approval_incomplete_second_draft():
    records = (
        _make_synthetic_approval_collection(
            draft_id="DQ-SYNTHETIC-001"
        )
        + _make_synthetic_approval_collection(
            draft_id="DQ-SYNTHETIC-002"
        )[:-1]
    )

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_records(records)


def test_synthetic_approval_unordered_collection():
    records = _make_synthetic_approval_collection()

    records.reverse()

    validate_synthetic_approval_test_records(records)


def test_synthetic_approval_interleaved_drafts():
    first = _make_synthetic_approval_collection(
        draft_id="DQ-SYNTHETIC-001",
        eligible=True,
    )

    second = _make_synthetic_approval_collection(
        draft_id="DQ-SYNTHETIC-002",
        eligible=False,
    )

    records = [
        record
        for pair in zip(first, second)
        for record in pair
    ]

    validate_synthetic_approval_test_records(records)


def test_synthetic_approval_collection_preserves_inputs():
    from copy import deepcopy

    records = _make_synthetic_approval_collection()
    snapshot = deepcopy(records)

    validate_synthetic_approval_test_records(records)

    assert records == snapshot


def test_synthetic_approval_failed_collection_preserves_inputs():
    from copy import deepcopy

    records = _make_synthetic_approval_collection()
    records[-1]["genuine_source_verification"] = True

    snapshot = deepcopy(records)

    with pytest.raises(ReviewDataError):
        validate_synthetic_approval_test_records(records)

    assert records == snapshot


def test_synthetic_approval_real_benchmark_shaped_distribution():
    from collections import Counter
    from copy import deepcopy

    records = []

    for index in range(1, 10):
        records.extend(
            _make_synthetic_approval_collection(
                draft_id=f"DQ-SYNTHETIC-{index:03d}"
            )
        )

    snapshot = deepcopy(records)

    validate_synthetic_approval_test_records(records)

    normalized = [
        normalize_synthetic_approval_test_record(record)
        for record in records
    ]

    validate_synthetic_approval_test_records(normalized)

    assert len(records) == 63

    assert len({
        record["draft_id"]
        for record in records
    }) == 9

    assert Counter(
        record["application_status"]
        for record in records
    ) == {
        "Applied": 9,
        "Blocked": 54,
    }

    assert all(
        record["passed"] is True
        for record in records
    )

    assert all(
        record["genuine_source_verification"] is False
        for record in records
    )

    assert normalized == records
    assert records == snapshot

    assert all(
        original is not copied
        for original, copied in zip(records, normalized)
    )

# --------------------------------------------------
# Summary and runtime metadata validation tests
# --------------------------------------------------

from copy import deepcopy as _summary_deepcopy

from eduos_ocr.review_data import (
    validate_summary,
    normalize_summary,
    validate_run_metadata,
    normalize_run_metadata,
    validate_correction_summary,
    normalize_correction_summary,
    validate_application_summary,
    normalize_application_summary,
)


def _make_review_summary():
    return {
        "input_label": "Summary test dataset",
        "input_files": [
            {
                "source_filename": "test.pdf",
                "sha256": "a" * 64,
                "pages": 2,
                "languages": ["guj"],
                "methods": {"ocr_tesserocr": 2},
            }
        ],
        "pages_by_language": {"guj": 2},
        "pages_by_method": {"ocr_tesserocr": 2},
        "drafts_by_language": {"guj": 3},
        "drafts_total": 3,
        "drafts_flagged": 2,
        "flag_counts": {"weak_pattern": 2},
        "unresolved_issues": [
            {
                "source_filename": "(input set)",
                "page_number": 0,
                "issue_type": "language_coverage_gap",
                "severity": "warning",
                "details": "Hindi coverage unavailable.",
            }
        ],
        "input_file_count": 1,
    }


def _make_review_run_metadata():
    return {
        "command": "python -m eduos_ocr run",
        "elapsed_seconds": 12.5,
        "ocr_engine": "tesserocr",
        "python": "3.12.10",
        "platform": "Windows",
        "libraries": {
            "pypdf": "6.0",
            "pypdfium2": "5.0",
            "Pillow": "13.0",
            "tesserocr": "2.13",
            "pytest": "9.0",
        },
        "language_pack_sha256": {
            "eng": "a" * 64,
            "hin": "b" * 64,
            "guj": "c" * 64,
        },
        "settings": {
            "tessdata_dir": "tessdata",
            "ocr_backend": "auto",
            "tesseract_cmd": "tesseract",
            "ocr_mode": "auto",
            "dpi": 300,
            "psm": 3,
            "min_text_chars": 20,
            "garbled_char_ratio": 0.1,
            "min_script_ratio": 0.5,
            "low_confidence": 60.0,
            "unreadable_confidence": 30.0,
            "max_answer_chars": 600,
            "csv_encoding": "utf-8-sig",
        },
    }


def _make_review_correction_summary():
    return {
        "total_drafts": 3,
        "affected_drafts": 2,
        "unchanged_drafts": 1,
        "total_proposals": 4,
        "source_verified_proposals": 0,
        "drafts_by_language": {"guj": 3},
        "affected_by_language": {"guj": 2},
        "proposals_by_language": {"guj": 4},
        "proposals_by_field": {
            "question": 1,
            "answer": 3,
        },
        "proposals_by_rule": {"test_rule": 4},
        "quality": {
            "evaluated_drafts": 2,
            "decisions_before": {"review": 2},
            "decisions_after": {
                "accept": 1,
                "review": 1,
            },
            "flags_before": {"test_flag": 4},
            "flags_after": {"test_flag": 1},
            "total_flags_before": 4,
            "total_flags_after": 1,
            "fewer_flags": 2,
            "more_flags": 0,
            "same_flag_count": 0,
            "flag_reduction_percent": 75.0,
        },
        "integrity": {
            "input_sha256_before": "a" * 64,
            "input_sha256_after": "a" * 64,
            "input_unchanged": True,
            "original_content_mismatches": 0,
            "source_metadata_mismatches": 0,
            "original_field_mismatches": 0,
            "audit_replay_checked": 3,
            "audit_replay_failures": 0,
            "audit_replay_failed_drafts": [],
            "idempotence_checked": 3,
            "idempotence_failures": 0,
            "idempotence_failed_drafts": [],
            "all_checks_passed": True,
        },
        "quality_scope": "Affected Gujarati drafts only",
        "source_verification_required": True,
        "limitations": [
            "Source verification is required."
        ],
    }


def _make_review_application_summary():
    return {
        "benchmark_type": (
            "real_world_correction_application"
        ),
        "total_drafts": 3,
        "drafts_by_language": {"guj": 3},
        "affected_drafts": 2,
        "eligible_drafts": 2,
        "actually_corrected_drafts": 2,
        "blocked_affected_drafts": 0,
        "preserved_unaffected_drafts": 1,
        "total_proposals": 4,
        "actually_applied_corrections": 4,
        "unapplied_proposals": 0,
        "correction_application_percent": 100.0,
        "genuine_source_verified_drafts": 0,
        "genuine_source_verified_corrections": 0,
        "application_modes": {
            "apply": {
                "total_drafts": 3,
                "status_counts": {
                    "Applied": 2,
                    "Unchanged": 1,
                },
                "applied_corrections": 4,
            },
            "propose": {
                "total_drafts": 3,
                "status_counts": {
                    "Proposed": 2,
                    "Unchanged": 1,
                },
                "applied_corrections": 0,
            },
            "verified": {
                "total_drafts": 3,
                "status_counts": {
                    "Blocked": 2,
                    "Unchanged": 1,
                },
                "applied_corrections": 0,
            },
        },
        "quality": {
            "evaluated_drafts": 2,
            "decisions_before": {"review": 2},
            "decisions_proposed": {
                "accept": 1,
                "review": 1,
            },
            "decisions_actual_after": {
                "accept": 1,
                "review": 1,
            },
            "flags_before": {"test_flag": 4},
            "flags_proposed": {"test_flag": 1},
            "flags_actual_after": {"test_flag": 1},
            "total_flags_before": 4,
            "total_flags_proposed": 1,
            "total_flags_actual_after": 1,
            "actual_flag_reduction": 3,
            "actual_flag_reduction_percent": 75.0,
            "drafts_with_fewer_flags": 2,
            "drafts_with_more_flags": 0,
            "drafts_with_same_flag_count": 0,
        },
        "previous_benchmark_comparison": {
            "previous_total_drafts": 3,
            "previous_total_proposals": 4,
            "previous_affected_drafts": 2,
            "previous_proposed_flag_reduction_percent": 75.0,
            "current_actual_flag_reduction_percent": 75.0,
        },
        "synthetic_approval_testing": {
            "synthetic_only": True,
            "genuine_source_verification": False,
            "total_tests": 14,
            "passed": 14,
            "failed": 0,
            "simulated_successful_approvals": 2,
        },
        "integrity": {
            "input_sha256_before": "a" * 64,
            "input_sha256_after": "a" * 64,
            "input_unchanged": True,
            "previous_reports_unchanged": True,
            "previous_sessions_matched": 3,
            "audit_replay_checked": 3,
            "audit_replay_failures": 0,
            "idempotence_checked": 3,
            "idempotence_failures": 0,
            "application_checks": 9,
            "application_check_failures": 0,
            "original_content_mismatches": 0,
            "original_metadata_mismatches": 0,
            "session_mutation_failures": 0,
            "all_checks_passed": True,
        },
        "limitations": [
            "Synthetic approvals are not genuine verification."
        ],
    }


_REVIEW_SUMMARY_CASES = (
    (
        _make_review_summary,
        validate_summary,
        normalize_summary,
    ),
    (
        _make_review_run_metadata,
        validate_run_metadata,
        normalize_run_metadata,
    ),
    (
        _make_review_correction_summary,
        validate_correction_summary,
        normalize_correction_summary,
    ),
    (
        _make_review_application_summary,
        validate_application_summary,
        normalize_application_summary,
    ),
)


def _review_summary_required_paths(value, prefix=()):
    paths = []

    for key, item in value.items():
        path = prefix + (key,)
        paths.append(path)

        if isinstance(item, dict):
            if key in {
                "quality",
                "integrity",
                "settings",
                "libraries",
                "language_pack_sha256",
                "application_modes",
                "apply",
                "propose",
                "verified",
                "previous_benchmark_comparison",
                "synthetic_approval_testing",
            }:
                paths.extend(
                    _review_summary_required_paths(
                        item,
                        path,
                    )
                )

    return paths


def _review_summary_set_path(document, path, value):
    parent = document

    for key in path[:-1]:
        parent = parent[key]

    parent[path[-1]] = value


@pytest.mark.parametrize(
    "factory,validator,normalizer",
    _REVIEW_SUMMARY_CASES,
)
def test_summary_documents_valid(
    factory,
    validator,
    normalizer,
):
    document = factory()

    assert validator(document) is None
    assert normalizer(document) == document


@pytest.mark.parametrize(
    "factory,validator,normalizer",
    _REVIEW_SUMMARY_CASES,
)
@pytest.mark.parametrize(
    "invalid",
    [None, [], (), "", 123, True],
)
def test_summary_documents_invalid_root(
    factory,
    validator,
    normalizer,
    invalid,
):
    with pytest.raises(ReviewDataError):
        validator(invalid)

    with pytest.raises(ReviewDataError):
        normalizer(invalid)


@pytest.mark.parametrize(
    "factory,validator,normalizer,path",
    [
        (factory, validator, normalizer, path)
        for factory, validator, normalizer
        in _REVIEW_SUMMARY_CASES
        for path in _review_summary_required_paths(
            factory()
        )
    ],
)
def test_summary_documents_missing_required_field(
    factory,
    validator,
    normalizer,
    path,
):
    document = factory()
    parent = document

    for key in path[:-1]:
        parent = parent[key]

    del parent[path[-1]]

    with pytest.raises(ReviewDataError):
        validator(document)

    with pytest.raises(ReviewDataError):
        normalizer(document)


@pytest.mark.parametrize(
    "factory,validator,normalizer",
    _REVIEW_SUMMARY_CASES,
)
def test_summary_documents_normalization_preserves_data(
    factory,
    validator,
    normalizer,
):
    document = factory()

    document["extra_metadata"] = {
        "gujarati": "ગુજરાતી",
        "hindi": "हिन्दी",
        "english": "English",
        "nested": [1, {"value": "original"}],
    }

    before = _summary_deepcopy(document)
    normalized = normalizer(document)

    assert normalized == before
    assert document == before
    assert normalized is not document
    assert (
        normalized["extra_metadata"]
        is not document["extra_metadata"]
    )

    normalized["extra_metadata"]["nested"][1][
        "value"
    ] = "changed"

    assert document == before
    assert normalizer(normalizer(document)) == before


@pytest.mark.parametrize(
    "factory,validator,path",
    [
        (
            _make_review_summary,
            validate_summary,
            ("drafts_total",),
        ),
        (
            _make_review_summary,
            validate_summary,
            ("drafts_flagged",),
        ),
        (
            _make_review_summary,
            validate_summary,
            ("input_file_count",),
        ),
        (
            _make_review_summary,
            validate_summary,
            ("pages_by_language", "guj"),
        ),
        (
            _make_review_summary,
            validate_summary,
            ("flag_counts", "weak_pattern"),
        ),
        (
            _make_review_correction_summary,
            validate_correction_summary,
            ("total_drafts",),
        ),
        (
            _make_review_correction_summary,
            validate_correction_summary,
            ("total_proposals",),
        ),
        (
            _make_review_correction_summary,
            validate_correction_summary,
            ("quality", "evaluated_drafts"),
        ),
        (
            _make_review_correction_summary,
            validate_correction_summary,
            ("integrity", "audit_replay_checked"),
        ),
        (
            _make_review_application_summary,
            validate_application_summary,
            ("eligible_drafts",),
        ),
        (
            _make_review_application_summary,
            validate_application_summary,
            ("actually_applied_corrections",),
        ),
        (
            _make_review_application_summary,
            validate_application_summary,
            ("synthetic_approval_testing", "total_tests"),
        ),
        (
            _make_review_application_summary,
            validate_application_summary,
            ("integrity", "application_checks"),
        ),
    ],
)
@pytest.mark.parametrize(
    "invalid",
    [
        True,
        False,
        -1,
        1.5,
        "2",
        None,
        [],
        {},
    ],
)
def test_summary_documents_invalid_count(
    factory,
    validator,
    path,
    invalid,
):
    document = factory()

    _review_summary_set_path(
        document,
        path,
        invalid,
    )

    with pytest.raises(ReviewDataError):
        validator(document)


@pytest.mark.parametrize(
    "factory,validator,path",
    [
        (
            _make_review_run_metadata,
            validate_run_metadata,
            ("elapsed_seconds",),
        ),
        (
            _make_review_run_metadata,
            validate_run_metadata,
            ("settings", "garbled_char_ratio"),
        ),
        (
            _make_review_correction_summary,
            validate_correction_summary,
            ("quality", "flag_reduction_percent"),
        ),
        (
            _make_review_application_summary,
            validate_application_summary,
            ("correction_application_percent",),
        ),
        (
            _make_review_application_summary,
            validate_application_summary,
            ("quality", "actual_flag_reduction_percent"),
        ),
    ],
)
@pytest.mark.parametrize(
    "invalid",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "75.0",
        None,
    ],
)
def test_summary_documents_invalid_number(
    factory,
    validator,
    path,
    invalid,
):
    document = factory()

    _review_summary_set_path(
        document,
        path,
        invalid,
    )

    with pytest.raises(ReviewDataError):
        validator(document)


@pytest.mark.parametrize(
    "path,value",
    [
        (("drafts_total",), 4),
        (("drafts_flagged",), 4),
        (("drafts_flagged",), 3),
        (("pages_by_language", "guj"), 3),
        (("pages_by_method", "ocr_tesserocr"), 3),
        (("drafts_by_language", "guj"), 4),
        (("flag_counts", "weak_pattern"), 1),
        (("input_files",), {}),
        (("unresolved_issues",), {}),
    ],
)
def test_summary_documents_extraction_inconsistency(
    path,
    value,
):
    document = _make_review_summary()

    _review_summary_set_path(
        document,
        path,
        value,
    )

    with pytest.raises(ReviewDataError):
        validate_summary(document)


@pytest.mark.parametrize(
    "field,value",
    [
        ("pages", -1),
        ("pages", True),
        ("pages", 3),
        ("source_filename", ""),
        ("sha256", "invalid"),
        ("languages", "guj"),
        ("languages", ["invalid"]),
        ("methods", []),
        ("methods", {"ocr_tesserocr": 3}),
    ],
)
def test_summary_documents_invalid_input_file(
    field,
    value,
):
    document = _make_review_summary()
    document["input_files"][0][field] = value

    with pytest.raises(ReviewDataError):
        validate_summary(document)


@pytest.mark.parametrize(
    "field,value",
    [
        ("page_number", -1),
        ("page_number", True),
        ("page_number", "0"),
        ("source_filename", ""),
        ("issue_type", ""),
        ("severity", "invalid"),
        ("details", None),
    ],
)
def test_summary_documents_invalid_unresolved_issue(
    field,
    value,
):
    document = _make_review_summary()
    document["unresolved_issues"][0][field] = value

    with pytest.raises(ReviewDataError):
        validate_summary(document)


def test_summary_documents_failed_input_file():
    document = _make_review_summary()

    document["input_files"].append({
        "source_filename": "failed.pdf",
        "sha256": "b" * 64,
        "pages": 0,
        "languages": [],
        "methods": {},
        "failed": "extraction_failed",
    })

    document["input_file_count"] = 2

    assert validate_summary(document) is None


def test_summary_documents_unknown_page_language():
    document = _make_review_summary()

    document["pages_by_language"] = {"unknown": 2}
    document["input_files"][0]["languages"] = [
        "unknown"
    ]

    assert validate_summary(document) is None


def test_summary_documents_empty_extraction():
    document = _make_review_summary()

    document.update({
        "input_files": [],
        "pages_by_language": {},
        "pages_by_method": {},
        "drafts_by_language": {},
        "drafts_total": 0,
        "drafts_flagged": 0,
        "flag_counts": {},
        "unresolved_issues": [],
        "input_file_count": 0,
    })

    assert validate_summary(document) is None


def test_summary_documents_input_count_independent():
    document = _make_review_summary()
    document["input_file_count"] = 2

    assert validate_summary(document) is None


@pytest.mark.parametrize(
    "path,value",
    [
        (("elapsed_seconds",), -1),
        (("command",), None),
        (("ocr_engine",), 123),
        (("python",), ""),
        (("platform",), []),
        (("libraries", "pypdf"), None),
        (("language_pack_sha256", "guj"), "invalid"),
        (("language_pack_sha256", "eng"), 123),
        (("settings", "dpi"), True),
        (("settings", "dpi"), "300"),
        (("settings", "psm"), 3.5),
        (("settings", "csv_encoding"), None),
        (("settings", "ocr_mode"), []),
    ],
)
def test_summary_documents_invalid_runtime_metadata(
    path,
    value,
):
    document = _make_review_run_metadata()

    _review_summary_set_path(
        document,
        path,
        value,
    )

    with pytest.raises(ReviewDataError):
        validate_run_metadata(document)


def test_summary_documents_missing_runtime_dependencies():
    document = _make_review_run_metadata()

    document["libraries"]["tesserocr"] = "not installed"
    document["language_pack_sha256"]["hin"] = "missing"
    document["ocr_engine"] = "none"
    document["elapsed_seconds"] = 0

    assert validate_run_metadata(document) is None


def test_summary_documents_custom_runtime_settings():
    document = _make_review_run_metadata()

    document["settings"].update({
        "dpi": 450,
        "psm": 6,
        "ocr_mode": "always",
        "ocr_backend": "cli",
        "max_answer_chars": 1200,
    })

    assert validate_run_metadata(document) is None


@pytest.mark.parametrize(
    "path,value",
    [
        (("total_drafts",), 4),
        (("affected_drafts",), 3),
        (("unchanged_drafts",), 2),
        (("total_proposals",), 5),
        (("source_verified_proposals",), 5),
        (("drafts_by_language", "guj"), 4),
        (("affected_by_language", "guj"), 3),
        (("proposals_by_language", "guj"), 5),
        (("proposals_by_field", "answer"), 4),
        (("proposals_by_rule", "test_rule"), 5),
        (("quality", "evaluated_drafts"), 3),
        (("quality", "decisions_before"), {"review": 3}),
        (("quality", "decisions_after"), {"accept": 3}),
        (("quality", "total_flags_before"), 5),
        (("quality", "total_flags_after"), 2),
        (("quality", "fewer_flags"), 3),
        (("quality", "flag_reduction_percent"), 80.0),
        (("integrity", "input_unchanged"), False),
        (("integrity", "input_sha256_after"), "b" * 64),
        (("integrity", "audit_replay_checked"), 2),
        (("integrity", "idempotence_checked"), 2),
        (("integrity", "audit_replay_failures"), 1),
        (("integrity", "idempotence_failures"), 1),
        (("integrity", "all_checks_passed"), False),
        (("source_verification_required",), False),
        (("source_verification_required",), 1),
        (("limitations",), "Invalid limitations"),
    ],
)
def test_summary_documents_correction_inconsistency(
    path,
    value,
):
    document = _make_review_correction_summary()

    _review_summary_set_path(
        document,
        path,
        value,
    )

    with pytest.raises(ReviewDataError):
        validate_correction_summary(document)


def test_summary_documents_reported_integrity_failure():
    document = _make_review_correction_summary()

    document["integrity"].update({
        "audit_replay_failures": 1,
        "audit_replay_failed_drafts": ["DQ-TEST-001"],
        "all_checks_passed": False,
    })

    assert validate_correction_summary(document) is None


def test_summary_documents_negative_proposed_reduction():
    document = _make_review_correction_summary()

    document["quality"].update({
        "flags_after": {"test_flag": 6},
        "total_flags_after": 6,
        "fewer_flags": 0,
        "more_flags": 2,
        "same_flag_count": 0,
        "flag_reduction_percent": -50.0,
    })

    assert validate_correction_summary(document) is None


def test_summary_documents_empty_correction_summary():
    document = _make_review_correction_summary()

    for key in (
        "total_drafts",
        "affected_drafts",
        "unchanged_drafts",
        "total_proposals",
    ):
        document[key] = 0

    for key in (
        "drafts_by_language",
        "affected_by_language",
        "proposals_by_language",
        "proposals_by_field",
        "proposals_by_rule",
    ):
        document[key] = {}

    quality = document["quality"]

    for key, value in quality.items():
        quality[key] = {} if isinstance(value, dict) else 0

    document["integrity"]["audit_replay_checked"] = 0
    document["integrity"]["idempotence_checked"] = 0

    assert validate_correction_summary(document) is None


@pytest.mark.parametrize(
    "path,value",
    [
        (("total_drafts",), 4),
        (("affected_drafts",), 3),
        (("eligible_drafts",), 1),
        (("actually_corrected_drafts",), 1),
        (("blocked_affected_drafts",), 1),
        (("preserved_unaffected_drafts",), 2),
        (("total_proposals",), 5),
        (("actually_applied_corrections",), 3),
        (("unapplied_proposals",), 1),
        (("correction_application_percent",), 99.0),
        (("genuine_source_verified_drafts",), 1),
        (("genuine_source_verified_corrections",), 1),
        (("application_modes", "apply", "total_drafts"), 4),
        (("application_modes", "apply", "applied_corrections"), 3),
        (("application_modes", "propose", "applied_corrections"), 1),
        (("application_modes", "verified", "applied_corrections"), 1),
        (("application_modes", "apply", "status_counts"), {"Applied": 3}),
        (("application_modes", "propose", "status_counts"), {"Applied": 2, "Unchanged": 1}),
        (("application_modes", "verified", "status_counts"), {"Applied": 2, "Unchanged": 1}),
        (("quality", "evaluated_drafts"), 3),
        (("quality", "total_flags_before"), 5),
        (("quality", "total_flags_proposed"), 2),
        (("quality", "total_flags_actual_after"), 2),
        (("quality", "actual_flag_reduction"), 2),
        (("quality", "actual_flag_reduction_percent"), 50.0),
        (("quality", "drafts_with_fewer_flags"), 1),
        (("previous_benchmark_comparison", "previous_total_drafts"), 4),
        (("previous_benchmark_comparison", "previous_total_proposals"), 5),
        (("previous_benchmark_comparison", "previous_affected_drafts"), 3),
        (("previous_benchmark_comparison", "previous_proposed_flag_reduction_percent"), 50.0),
        (("previous_benchmark_comparison", "current_actual_flag_reduction_percent"), 50.0),
        (("synthetic_approval_testing", "synthetic_only"), False),
        (("synthetic_approval_testing", "genuine_source_verification"), True),
        (("synthetic_approval_testing", "total_tests"), 15),
        (("synthetic_approval_testing", "passed"), 13),
        (("synthetic_approval_testing", "failed"), 1),
        (("synthetic_approval_testing", "simulated_successful_approvals"), 3),
        (("integrity", "input_unchanged"), False),
        (("integrity", "input_sha256_after"), "b" * 64),
        (("integrity", "previous_reports_unchanged"), False),
        (("integrity", "previous_sessions_matched"), 2),
        (("integrity", "audit_replay_checked"), 2),
        (("integrity", "audit_replay_failures"), 1),
        (("integrity", "idempotence_checked"), 2),
        (("integrity", "idempotence_failures"), 1),
        (("integrity", "application_checks"), 8),
        (("integrity", "application_check_failures"), 1),
        (("integrity", "original_content_mismatches"), 1),
        (("integrity", "original_metadata_mismatches"), 1),
        (("integrity", "session_mutation_failures"), 1),
        (("integrity", "all_checks_passed"), False),
    ],
)
def test_summary_documents_application_inconsistency(
    path,
    value,
):
    document = _make_review_application_summary()

    _review_summary_set_path(
        document,
        path,
        value,
    )

    with pytest.raises(ReviewDataError):
        validate_application_summary(document)


def test_summary_documents_blocked_application():
    document = _make_review_application_summary()

    document.update({
        "eligible_drafts": 0,
        "actually_corrected_drafts": 0,
        "blocked_affected_drafts": 2,
        "actually_applied_corrections": 0,
        "unapplied_proposals": 4,
        "correction_application_percent": 0.0,
    })

    document["application_modes"]["apply"] = {
        "total_drafts": 3,
        "status_counts": {
            "Blocked": 2,
            "Unchanged": 1,
        },
        "applied_corrections": 0,
    }

    document["quality"].update({
        "decisions_actual_after": {"review": 2},
        "flags_actual_after": {"test_flag": 4},
        "total_flags_actual_after": 4,
        "actual_flag_reduction": 0,
        "actual_flag_reduction_percent": 0.0,
        "drafts_with_fewer_flags": 0,
        "drafts_with_more_flags": 0,
        "drafts_with_same_flag_count": 2,
    })

    document["previous_benchmark_comparison"][
        "current_actual_flag_reduction_percent"
    ] = 0.0

    document["synthetic_approval_testing"][
        "simulated_successful_approvals"
    ] = 0

    assert validate_application_summary(document) is None


def test_summary_documents_empty_application():
    document = _make_review_application_summary()

    for key in (
        "total_drafts",
        "affected_drafts",
        "eligible_drafts",
        "actually_corrected_drafts",
        "blocked_affected_drafts",
        "preserved_unaffected_drafts",
        "total_proposals",
        "actually_applied_corrections",
        "unapplied_proposals",
    ):
        document[key] = 0

    document["drafts_by_language"] = {}
    document["correction_application_percent"] = 0.0

    for mode in document["application_modes"].values():
        mode.update({
            "total_drafts": 0,
            "status_counts": {},
            "applied_corrections": 0,
        })

    quality = document["quality"]

    for key, value in quality.items():
        quality[key] = {} if isinstance(value, dict) else 0

    comparison = document["previous_benchmark_comparison"]

    for key in comparison:
        comparison[key] = 0

    synthetic = document["synthetic_approval_testing"]

    for key in (
        "total_tests",
        "passed",
        "failed",
        "simulated_successful_approvals",
    ):
        synthetic[key] = 0

    integrity = document["integrity"]

    for key in (
        "previous_sessions_matched",
        "audit_replay_checked",
        "idempotence_checked",
        "application_checks",
    ):
        integrity[key] = 0

    assert validate_application_summary(document) is None


@pytest.mark.parametrize(
    "factory,normalizer,path,value",
    [
        (
            _make_review_summary,
            normalize_summary,
            ("drafts_total",),
            -1,
        ),
        (
            _make_review_run_metadata,
            normalize_run_metadata,
            ("elapsed_seconds",),
            -1,
        ),
        (
            _make_review_correction_summary,
            normalize_correction_summary,
            ("total_proposals",),
            -1,
        ),
        (
            _make_review_application_summary,
            normalize_application_summary,
            ("eligible_drafts",),
            -1,
        ),
    ],
)
def test_summary_documents_failed_normalization_preserves_input(
    factory,
    normalizer,
    path,
    value,
):
    document = factory()

    _review_summary_set_path(
        document,
        path,
        value,
    )

    before = _summary_deepcopy(document)

    with pytest.raises(ReviewDataError):
        normalizer(document)

    assert document == before

# --------------------------------------------------
# Unified dataset loader regression tests
# --------------------------------------------------

from eduos_ocr.review_data import (
    load_data_file,
    load_dataset,
    validate_dataset_relationships,
)


def _loader_write_json(root, relative_path, data):
    import json

    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def _loader_make_page(**overrides):
    record = {
        "source_filename": "science.pdf",
        "sha256": "a" * 64,
        "page_number": 1,
        "language": "guj",
        "extraction_method": "ocr_tesserocr",
        "text": "પ્રકાશસંશ્લેષણ",
        "issues": [],
    }
    record.update(overrides)
    return record


def test_unified_loader_valid_json(tmp_path):
    records = [_loader_make_page()]

    _loader_write_json(
        tmp_path,
        "dataset/pages.json",
        records,
    )

    result = load_data_file(
        tmp_path,
        "dataset/pages.json",
    )

    assert result == records


def test_unified_loader_empty_json_collection(tmp_path):
    _loader_write_json(
        tmp_path,
        "pages.json",
        [],
    )

    assert load_data_file(
        tmp_path,
        "pages.json",
    ) == []


def test_unified_loader_valid_csv(tmp_path):
    path = tmp_path / "issues.csv"

    path.write_text(
        "stage,source_filename,sha256,page_number,"
        "issue_type,severity,details,status\n"
        "generation,science.pdf,"
        + "a" * 64
        + ",1,test_issue,warning,ગુજરાતી,Open\n",
        encoding="utf-8-sig",
    )

    result = load_data_file(
        tmp_path,
        "issues.csv",
    )

    assert len(result) == 1
    assert result[0]["page_number"] == 1
    assert result[0]["details"] == "ગુજરાતી"


def test_unified_loader_empty_jsonl(tmp_path):
    path = tmp_path / "correction_sessions.jsonl"
    path.write_text("", encoding="utf-8")

    assert load_data_file(
        tmp_path,
        path.name,
    ) == []


def test_unified_loader_invalid_jsonl(tmp_path):
    path = tmp_path / "correction_sessions.jsonl"
    path.write_text("{invalid}", encoding="utf-8")

    with pytest.raises(ReviewDataError):
        load_data_file(tmp_path, path.name)


@pytest.mark.parametrize(
    "relative_path",
    [
        "../pages.json",
        "../../pages.json",
        "/pages.json",
        "C:/pages.json",
        "dataset/../../pages.json",
    ],
)
def test_unified_loader_unsafe_path(
    tmp_path,
    relative_path,
):
    with pytest.raises(ReviewDataError):
        load_data_file(
            tmp_path,
            relative_path,
        )


def test_unified_loader_unsupported_file(tmp_path):
    path = tmp_path / "unknown.json"
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(ReviewDataError):
        load_data_file(tmp_path, path.name)


def test_unified_loader_missing_file(tmp_path):
    with pytest.raises(ReviewDataError):
        load_data_file(
            tmp_path,
            "pages.json",
        )


def test_unified_loader_malformed_json(tmp_path):
    path = tmp_path / "pages.json"
    path.write_text("{invalid}", encoding="utf-8")

    with pytest.raises(ReviewDataError):
        load_data_file(tmp_path, path.name)


@pytest.mark.parametrize(
    "document",
    [
        None,
        {},
        "invalid",
        123,
        True,
        [None],
        [{}],
    ],
)
def test_unified_loader_invalid_collection(
    tmp_path,
    document,
):
    _loader_write_json(
        tmp_path,
        "pages.json",
        document,
    )

    with pytest.raises(ReviewDataError):
        load_data_file(
            tmp_path,
            "pages.json",
        )


def test_unified_loader_duplicate_pages(tmp_path):
    page = _loader_make_page()

    _loader_write_json(
        tmp_path,
        "pages.json",
        [page, page],
    )

    with pytest.raises(ReviewDataError):
        load_data_file(
            tmp_path,
            "pages.json",
        )


@pytest.mark.parametrize(
    "language,text",
    [
        ("eng", "Photosynthesis"),
        ("hin", "प्रकाश संश्लेषण"),
        ("guj", "પ્રકાશસંશ્લેષણ"),
        ("unknown", "123"),
    ],
)
def test_unified_loader_multilingual_content(
    tmp_path,
    language,
    text,
):
    page = _loader_make_page(
        language=language,
        text=text,
    )

    _loader_write_json(
        tmp_path,
        "pages.json",
        [page],
    )

    result = load_data_file(
        tmp_path,
        "pages.json",
    )

    assert result[0]["text"] == text
    assert result[0]["language"] == language


def test_unified_loader_file_preservation(tmp_path):
    path = _loader_write_json(
        tmp_path,
        "pages.json",
        [_loader_make_page()],
    )

    original = path.read_bytes()

    result = load_data_file(
        tmp_path,
        "pages.json",
    )

    result[0]["text"] = "Modified in memory"

    assert path.read_bytes() == original

    reloaded = load_data_file(
        tmp_path,
        "pages.json",
    )

    assert reloaded[0]["text"] != result[0]["text"]


def test_unified_loader_dataset_structure(tmp_path):
    path = _loader_write_json(
        tmp_path,
        "dataset/pages.json",
        [_loader_make_page()],
    )

    result = load_dataset(
        tmp_path,
        "dataset",
    )

    assert result["dataset_id"] == "dataset"
    assert result["name"] == "dataset"
    assert result["file_count"] == 1
    assert result["size_bytes"] == path.stat().st_size
    assert set(result["data"]) == {"pages"}
    assert len(result["data"]["pages"]) == 1
    assert result["errors"] == []


def test_unified_loader_root_dataset(tmp_path):
    _loader_write_json(
        tmp_path,
        "pages.json",
        [_loader_make_page()],
    )

    result = load_dataset(tmp_path, ".")

    assert result["dataset_id"] == "."
    assert "pages" in result["data"]
    assert result["errors"] == []


def test_unified_loader_nested_dataset(tmp_path):
    _loader_write_json(
        tmp_path,
        "real_world/ocr_output/pages.json",
        [_loader_make_page()],
    )

    result = load_dataset(
        tmp_path,
        "real_world/ocr_output",
    )

    assert result["dataset_id"] == (
        "real_world/ocr_output"
    )
    assert result["name"] == "ocr_output"
    assert result["file_count"] == 1


def test_unified_loader_dataset_isolation(tmp_path):
    _loader_write_json(
        tmp_path,
        "first/pages.json",
        [_loader_make_page(text="First")],
    )

    _loader_write_json(
        tmp_path,
        "second/pages.json",
        [_loader_make_page(text="Second")],
    )

    first = load_dataset(tmp_path, "first")
    second = load_dataset(tmp_path, "second")

    assert first["data"]["pages"][0]["text"] == "First"
    assert second["data"]["pages"][0]["text"] == "Second"


def test_unified_loader_partial_dataset(tmp_path):
    _loader_write_json(
        tmp_path,
        "dataset/pages.json",
        [_loader_make_page()],
    )

    invalid = tmp_path / "dataset/summary.json"
    invalid.write_text("{invalid}", encoding="utf-8")

    result = load_dataset(
        tmp_path,
        "dataset",
    )

    assert result["file_count"] == 2
    assert "pages" in result["data"]
    assert "summary" not in result["data"]
    assert len(result["errors"]) == 1
    assert "summary.json" in str(result["errors"][0])


def test_unified_loader_all_files_invalid(tmp_path):
    _loader_write_json(
        tmp_path,
        "dataset/pages.json",
        {},
    )

    result = load_dataset(
        tmp_path,
        "dataset",
    )

    assert result["file_count"] == 1
    assert result["data"] == {}
    assert len(result["errors"]) == 1


def test_unified_loader_ignore_unsupported(tmp_path):
    _loader_write_json(
        tmp_path,
        "dataset/pages.json",
        [],
    )

    _loader_write_json(
        tmp_path,
        "dataset/unsupported.json",
        {},
    )

    result = load_dataset(
        tmp_path,
        "dataset",
    )

    assert result["file_count"] == 1
    assert set(result["data"]) == {"pages"}
    assert result["errors"] == []


@pytest.mark.parametrize(
    "dataset_id",
    [
        "",
        "missing",
        "..",
        "../outside",
        "/outside",
        "C:/outside",
        None,
        123,
        True,
    ],
)
def test_unified_loader_invalid_dataset_id(
    tmp_path,
    dataset_id,
):
    with pytest.raises(ReviewDataError):
        load_dataset(
            tmp_path,
            dataset_id,
        )


def test_unified_loader_no_recursive_mixing(tmp_path):
    _loader_write_json(
        tmp_path,
        "parent/pages.json",
        [_loader_make_page(text="Parent")],
    )

    _loader_write_json(
        tmp_path,
        "parent/child/pages.json",
        [_loader_make_page(text="Child")],
    )

    result = load_dataset(
        tmp_path,
        "parent",
    )

    assert result["file_count"] == 1
    assert result["data"]["pages"][0]["text"] == "Parent"


def test_unified_loader_dataset_preservation(tmp_path):
    path = _loader_write_json(
        tmp_path,
        "dataset/pages.json",
        [_loader_make_page()],
    )

    original = path.read_bytes()

    first = load_dataset(tmp_path, "dataset")
    second = load_dataset(tmp_path, "dataset")

    first["data"]["pages"][0]["text"] = "Changed"

    assert second["data"]["pages"][0]["text"] != "Changed"
    assert path.read_bytes() == original


def test_unified_loader_missing_relationship_reports():
    dataset = {
        "dataset_id": "dataset",
        "name": "dataset",
        "file_count": 0,
        "size_bytes": 0,
        "data": {},
        "errors": [],
    }

    validate_dataset_relationships(dataset)

    assert dataset["errors"] == []


def test_unified_loader_valid_empty_comparison_reports():
    dataset = {
        "dataset_id": "dataset",
        "name": "dataset",
        "file_count": 3,
        "size_bytes": 0,
        "data": {
            "question_comparison": [],
            "filtered_questions": [],
            "retained_questions": [],
        },
        "errors": [],
    }

    validate_dataset_relationships(dataset)

    assert dataset["errors"] == []


def test_unified_loader_valid_empty_audit_reports():
    dataset = {
        "dataset_id": "dataset",
        "name": "dataset",
        "file_count": 5,
        "size_bytes": 0,
        "data": {
            "correction_proposals": [],
            "correction_quality": [],
            "application_comparison": [],
            "application_corrections": [],
            "application_quality": [],
        },
        "errors": [],
    }

    validate_dataset_relationships(dataset)

    assert dataset["errors"] == []


@pytest.mark.parametrize(
    "dataset",
    [
        None,
        [],
        "invalid",
        123,
        {},
        {"data": None},
        {"data": []},
    ],
)
def test_unified_loader_invalid_relationship_input(
    dataset,
):
    with pytest.raises(ReviewDataError):
        validate_dataset_relationships(dataset)

# --------------------------------------------------
# Essential dashboard statistics regression tests
# --------------------------------------------------

from eduos_ocr.review_data import build_dataset_statistics


def _stats_dataset(data=None, errors=None):
    return {
        "dataset_id": "statistics_test",
        "name": "statistics_test",
        "file_count": len(data or {}) + len(errors or []),
        "size_bytes": 1000,
        "data": data or {},
        "errors": errors or [],
    }


def _stats_draft(
    language="guj",
    question_type="qa",
    flags=None,
    status="Draft",
    reuse_status="Not reviewed",
):
    return {
        "question_language": language,
        "question_type": question_type,
        "flags": flags or [],
        "status": status,
        "reuse_status": reuse_status,
    }


def test_dataset_statistics_empty_dataset():
    result = build_dataset_statistics(
        _stats_dataset()
    )

    assert result["dataset_id"] == "statistics_test"
    assert result["overview"]["file_count"] == 0
    assert result["overview"]["loaded_files"] == 0
    assert result["overview"]["error_count"] == 0
    assert result["drafts"] is None
    assert result["pages"] is None
    assert result["issues"] is None
    assert result["corrections"] is None
    assert result["applications"] == {}


def test_dataset_statistics_overview():
    dataset = _stats_dataset(
        data={
            "drafts": [],
            "pages": [],
            "summary": {},
        },
        errors=[
            {
                "filename": "issues.csv",
                "error": "Invalid file",
            }
        ],
    )

    result = build_dataset_statistics(dataset)
    overview = result["overview"]

    assert overview["file_count"] == 4
    assert overview["loaded_files"] == 3
    assert overview["size_bytes"] == 1000
    assert overview["error_count"] == 1
    assert overview["available_categories"] == [
        "drafts",
        "pages",
        "summary",
    ]


def test_dataset_statistics_empty_drafts():
    result = build_dataset_statistics(
        _stats_dataset({"drafts": []})
    )

    drafts = result["drafts"]

    assert drafts["total"] == 0
    assert drafts["flagged"] == 0
    assert drafts["unflagged"] == 0
    assert drafts["flagged_percent"] == 0.0
    assert drafts["by_language"] == {}
    assert drafts["by_question_type"] == {}
    assert drafts["flag_counts"] == {}


def test_dataset_statistics_draft_counts():
    dataset = _stats_dataset({
        "drafts": [
            _stats_draft(flags=["ocr_error"]),
            _stats_draft(
                flags=["ocr_error", "scientific"]
            ),
            _stats_draft(),
            _stats_draft(),
        ]
    })

    result = build_dataset_statistics(dataset)
    drafts = result["drafts"]

    assert drafts["total"] == 4
    assert drafts["flagged"] == 2
    assert drafts["unflagged"] == 2
    assert drafts["flagged_percent"] == 50.0
    assert drafts["flag_counts"] == {
        "ocr_error": 2,
        "scientific": 1,
    }


def test_dataset_statistics_percentage_rounding():
    dataset = _stats_dataset({
        "drafts": [
            _stats_draft(flags=["ocr_error"]),
            _stats_draft(),
            _stats_draft(),
        ]
    })

    result = build_dataset_statistics(dataset)

    assert result["drafts"]["flagged_percent"] == 33.33


def test_dataset_statistics_language_distribution():
    dataset = _stats_dataset({
        "drafts": [
            _stats_draft(language="eng"),
            _stats_draft(language="hin"),
            _stats_draft(language="guj"),
            _stats_draft(language="guj"),
        ]
    })

    result = build_dataset_statistics(dataset)

    assert result["drafts"]["by_language"] == {
        "eng": 1,
        "hin": 1,
        "guj": 2,
    }


def test_dataset_statistics_question_types():
    dataset = _stats_dataset({
        "drafts": [
            _stats_draft(question_type="qa"),
            _stats_draft(question_type="qa"),
            _stats_draft(question_type="definition"),
        ]
    })

    result = build_dataset_statistics(dataset)

    assert result["drafts"]["by_question_type"] == {
        "qa": 2,
        "definition": 1,
    }


def test_dataset_statistics_draft_statuses():
    dataset = _stats_dataset({
        "drafts": [
            _stats_draft(),
            _stats_draft(),
            _stats_draft(
                status="Reviewed",
                reuse_status="Reusable",
            ),
        ]
    })

    result = build_dataset_statistics(dataset)
    drafts = result["drafts"]

    assert drafts["by_status"] == {
        "Draft": 2,
        "Reviewed": 1,
    }

    assert drafts["by_reuse_status"] == {
        "Not reviewed": 2,
        "Reusable": 1,
    }


def test_dataset_statistics_historical_isolation():
    dataset = _stats_dataset({
        "drafts": [
            _stats_draft(),
            _stats_draft(),
        ],
        "historical_drafts": [
            _stats_draft(),
            _stats_draft(),
            _stats_draft(),
        ],
    })

    result = build_dataset_statistics(dataset)

    assert result["drafts"]["total"] == 2
    assert result["historical_drafts"]["total"] == 3


def test_dataset_statistics_historical_only():
    dataset = _stats_dataset({
        "historical_drafts": [
            _stats_draft(),
        ]
    })

    result = build_dataset_statistics(dataset)

    assert result["drafts"] is None
    assert result["historical_drafts"]["total"] == 1


def test_dataset_statistics_ignores_stale_summary():
    dataset = _stats_dataset({
        "drafts": [_stats_draft()],
        "summary": {
            "drafts_total": 999,
            "drafts_flagged": 999,
        },
    })

    result = build_dataset_statistics(dataset)

    assert result["drafts"]["total"] == 1
    assert result["drafts"]["flagged"] == 0


def test_dataset_statistics_pages():
    dataset = _stats_dataset({
        "pages": [
            {
                "language": "eng",
                "extraction_method": "pypdf",
            },
            {
                "language": "guj",
                "extraction_method": "ocr_tesserocr",
            },
            {
                "language": "unknown",
                "extraction_method": "ocr_tesserocr",
            },
        ]
    })

    result = build_dataset_statistics(dataset)
    pages = result["pages"]

    assert pages["total"] == 3

    assert pages["by_language"] == {
        "eng": 1,
        "guj": 1,
        "unknown": 1,
    }

    assert pages["by_method"] == {
        "pypdf": 1,
        "ocr_tesserocr": 2,
    }


def test_dataset_statistics_issues():
    dataset = _stats_dataset({
        "issues": [
            {
                "severity": "warning",
                "stage": "generation",
                "status": "Open",
            },
            {
                "severity": "error",
                "stage": "extraction",
                "status": "Open",
            },
            {
                "severity": "info",
                "stage": "generation",
                "status": "Info",
            },
        ]
    })

    result = build_dataset_statistics(dataset)
    issues = result["issues"]

    assert issues["total"] == 3

    assert issues["by_severity"] == {
        "warning": 1,
        "error": 1,
        "info": 1,
    }

    assert issues["by_stage"] == {
        "generation": 2,
        "extraction": 1,
    }

    assert issues["by_status"] == {
        "Open": 2,
        "Info": 1,
    }


def test_dataset_statistics_correction_sessions():
    dataset = _stats_dataset({
        "correction_sessions": [
            {
                "has_corrections": True,
                "correction_count": 3,
            },
            {
                "has_corrections": True,
                "correction_count": 2,
            },
            {
                "has_corrections": False,
                "correction_count": 0,
            },
        ]
    })

    result = build_dataset_statistics(dataset)
    corrections = result["corrections"]

    assert corrections["total_drafts"] == 3
    assert corrections["affected_drafts"] == 2
    assert corrections["unchanged_drafts"] == 1
    assert corrections["total_proposals"] == 5


def _stats_application(
    status,
    proposed=0,
    applied=0,
    verified=False,
):
    return {
        "application_status": status,
        "correction_count": proposed,
        "applied_correction_count": applied,
        "source_verified": verified,
    }


def test_dataset_statistics_application_modes():
    dataset = _stats_dataset({
        "application_apply": [
            _stats_application(
                "Applied",
                proposed=3,
                applied=3,
            ),
            _stats_application("Unchanged"),
        ],
        "application_propose": [
            _stats_application(
                "Proposed",
                proposed=3,
            ),
            _stats_application("Unchanged"),
        ],
        "application_verified": [
            _stats_application(
                "Blocked",
                proposed=3,
            ),
            _stats_application("Unchanged"),
        ],
    })

    result = build_dataset_statistics(dataset)
    applications = result["applications"]

    assert set(applications) == {
        "apply",
        "propose",
        "verified",
    }

    for mode in applications.values():
        assert mode["total_drafts"] == 2
        assert mode["total_proposals"] == 3

    assert applications["apply"]["applied_corrections"] == 3
    assert applications["propose"]["applied_corrections"] == 0
    assert applications["verified"]["applied_corrections"] == 0

    assert applications["apply"]["by_status"] == {
        "Applied": 1,
        "Unchanged": 1,
    }

    assert applications["propose"]["by_status"] == {
        "Proposed": 1,
        "Unchanged": 1,
    }

    assert applications["verified"]["by_status"] == {
        "Blocked": 1,
        "Unchanged": 1,
    }


def test_dataset_statistics_application_verification():
    dataset = _stats_dataset({
        "application_verified": [
            _stats_application(
                "Applied",
                proposed=2,
                applied=2,
                verified=True,
            ),
            _stats_application(
                "Blocked",
                proposed=1,
            ),
        ]
    })

    result = build_dataset_statistics(dataset)
    verified = result["applications"]["verified"]

    assert verified["source_verified_drafts"] == 1
    assert verified["applied_corrections"] == 2


def test_dataset_statistics_empty_application_mode():
    result = build_dataset_statistics(
        _stats_dataset({
            "application_apply": [],
        })
    )

    assert set(result["applications"]) == {"apply"}

    mode = result["applications"]["apply"]

    assert mode["total_drafts"] == 0
    assert mode["total_proposals"] == 0
    assert mode["applied_corrections"] == 0
    assert mode["by_status"] == {}


def test_dataset_statistics_manual_review():
    dataset = _stats_dataset({
        "manual_review": [
            {"manual_review_status": "Pending"},
            {"manual_review_status": "Pending"},
        ],
        "completed_manual_review": [
            {"manual_review_status": "Acceptable"},
            {"manual_review_status": "Needs Correction"},
        ],
    })

    result = build_dataset_statistics(dataset)

    assert result["manual_review"]["total"] == 2

    assert result["manual_review"]["by_status"] == {
        "Pending": 2,
    }

    assert result["completed_manual_review"]["total"] == 2

    assert result["completed_manual_review"]["by_status"] == {
        "Acceptable": 1,
        "Needs Correction": 1,
    }


def test_dataset_statistics_scientific_review():
    dataset = _stats_dataset({
        "scientific_review": [
            {
                "draft_id": "DQ-001",
                "review_status": "Pending",
            },
            {
                "draft_id": "DQ-001",
                "review_status": "Pending",
            },
            {
                "draft_id": "DQ-002",
                "review_status": "Pending",
            },
        ]
    })

    result = build_dataset_statistics(dataset)
    scientific = result["scientific_review"]

    assert scientific["total_findings"] == 3
    assert scientific["affected_drafts"] == 2
    assert scientific["by_status"] == {
        "Pending": 3,
    }


@pytest.mark.parametrize(
    "category,statistics_key",
    [
        ("pages", "pages"),
        ("issues", "issues"),
        ("manual_review", "manual_review"),
        (
            "completed_manual_review",
            "completed_manual_review",
        ),
    ],
)
def test_dataset_statistics_empty_collections(
    category,
    statistics_key,
):
    result = build_dataset_statistics(
        _stats_dataset({category: []})
    )

    assert result[statistics_key]["total"] == 0


def test_dataset_statistics_empty_corrections():
    result = build_dataset_statistics(
        _stats_dataset({
            "correction_sessions": [],
        })
    )

    assert result["corrections"] == {
        "total_drafts": 0,
        "affected_drafts": 0,
        "unchanged_drafts": 0,
        "total_proposals": 0,
    }


def test_dataset_statistics_empty_scientific_review():
    result = build_dataset_statistics(
        _stats_dataset({
            "scientific_review": [],
        })
    )

    assert result["scientific_review"] == {
        "total_findings": 0,
        "affected_drafts": 0,
        "by_status": {},
    }


@pytest.mark.parametrize(
    "dataset",
    [
        None,
        [],
        "invalid",
        123,
        True,
        {},
        {"data": None},
        {"data": []},
    ],
)
def test_dataset_statistics_invalid_input(dataset):
    with pytest.raises(ReviewDataError):
        build_dataset_statistics(dataset)


def test_dataset_statistics_invalid_collection():
    dataset = _stats_dataset({
        "drafts": {},
    })

    with pytest.raises(ReviewDataError):
        build_dataset_statistics(dataset)


def test_dataset_statistics_preserves_input():
    from copy import deepcopy

    dataset = _stats_dataset({
        "drafts": [
            _stats_draft(flags=["ocr_error"]),
        ],
        "summary": {
            "drafts_total": 999,
        },
    })

    original = deepcopy(dataset)

    first = build_dataset_statistics(dataset)
    second = build_dataset_statistics(dataset)

    assert first == second
    assert dataset == original

    first["drafts"]["flag_counts"]["ocr_error"] = 999

    assert dataset == original
    assert second["drafts"]["flag_counts"]["ocr_error"] == 1


def test_dataset_statistics_json_serializable():
    import json

    dataset = _stats_dataset({
        "drafts": [
            _stats_draft(flags=["ocr_error"]),
        ],
    })

    result = build_dataset_statistics(dataset)

    encoded = json.dumps(
        result,
        ensure_ascii=False,
        allow_nan=False,
    )

    assert json.loads(encoded) == result