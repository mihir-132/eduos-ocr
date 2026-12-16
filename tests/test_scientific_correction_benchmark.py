
"""Regression tests for the scientific correction benchmark."""

import csv
import hashlib
import json

import pytest

from scientific_correction_benchmark import (
    build_correction_report,
    replay_correction_history,
    check_correction_idempotence,
)
from eduos_ocr.correction import CorrectionSession
from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)


FIELDS = [
    "draft_id",
    "question_language",
    "question_type",
    "question",
    "answer",
    "source_filename",
    "source_sha256",
    "page_number",
    "source_excerpt",
    "flags",
    "status",
    "reviewer_check",
    "reviewer_notes",
]


OUTPUT_FILES = {
    "correction_sessions.jsonl",
    "correction_proposals.csv",
    "correction_quality.csv",
    "correction_summary.json",
}


def make_draft(
    draft_id="DQ-001",
    language="guj",
    question=None,
    answer=None,
):
    if question is None:
        question = (
            "0-11 બંધની ધ્રુવીયતા ઘટે છે, "
            "જે એસિડ પ્રબળતા ઘટાડે છે — કારણ આપો."
        )

    if answer is None:
        answer = (
            "ઇલેક્ટ્રોન મુક્ત કરનાર સમૂહ "
            "(—CH,, —C,H,) ઓક્સિજન પરમાણુ પર "
            "ઇલેક્ટ્રોન ઘનતા વધારે છે તેથી "
            "0-11 બંધની ધ્રુવીયતા ઘટે છે, "
            "જે એસિડ પ્રબળતા ઘટાડે છે."
        )

    return {
        "draft_id": draft_id,
        "question_language": language,
        "question_type": "reason",
        "question": question,
        "answer": answer,
        "source_filename": "chemistry.pdf",
        "source_sha256": "a" * 64,
        "page_number": "63",
        "source_excerpt": answer,
        "flags": "suspected_scientific_notation_corruption",
        "status": "Draft",
        "reviewer_check": "Pending",
        "reviewer_notes": "",
    }


def write_input(path, rows, fields=None):
    with path.open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=FIELDS if fields is None else fields,
        )
        writer.writeheader()
        writer.writerows(rows)

    return path


def read_csv(path):
    with path.open(
        encoding="utf-8-sig", newline=""
    ) as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path):
    return [
        json.loads(line)
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]


def file_sha256(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


@pytest.fixture
def benchmark(tmp_path):
    drafts = [
        make_draft(),
        make_draft(
            draft_id="DQ-002",
            language="eng",
            question="What is water?",
            answer="Water has the formula H2O.",
        ),
        make_draft(
            draft_id="DQ-003",
            language="hin",
            question="जल क्या है?",
            answer="जल का रासायनिक सूत्र H2O है।",
        ),
        make_draft(
            draft_id="DQ-004",
            question="પાણીનું રાસાયણિક સૂત્ર શું છે?",
            answer="પાણીનું રાસાયણિક સૂત્ર H₂O છે.",
        ),
    ]

    input_path = write_input(
        tmp_path / "draft_questions.csv",
        drafts,
    )

    output_dir = tmp_path / "report"

    summary = build_correction_report(
        input_path,
        output_dir,
    )

    return drafts, input_path, output_dir, summary


def test_all_report_files_created(benchmark):
    _, _, output_dir, _ = benchmark

    assert OUTPUT_FILES == {
        path.name for path in output_dir.iterdir()
    }


def test_all_drafts_exported(benchmark):
    drafts, _, output_dir, _ = benchmark

    sessions = read_jsonl(
        output_dir / "correction_sessions.jsonl"
    )

    assert len(sessions) == len(drafts)

    assert [s["draft_id"] for s in sessions] == [
        d["draft_id"] for d in drafts
    ]


def test_original_fields_preserved(benchmark):
    drafts, _, output_dir, _ = benchmark

    sessions = read_jsonl(
        output_dir / "correction_sessions.jsonl"
    )

    for draft, session in zip(drafts, sessions):
        for field in FIELDS:
            assert session[field] == draft[field]


def test_original_content_preserved(benchmark):
    drafts, _, output_dir, _ = benchmark

    sessions = read_jsonl(
        output_dir / "correction_sessions.jsonl"
    )

    for draft, session in zip(drafts, sessions):
        assert session["original_question"] == draft["question"]
        assert session["original_answer"] == draft["answer"]


def test_corrected_content_exported(benchmark):
    _, _, output_dir, _ = benchmark

    session = read_jsonl(
        output_dir / "correction_sessions.jsonl"
    )[0]

    assert "O-H" in session["corrected_question"]
    assert "O-H" in session["corrected_answer"]
    assert "CH₃" in session["corrected_answer"]
    assert "C₂H₅" in session["corrected_answer"]
    assert session["correction_count"] == 4


def test_unchanged_drafts_preserved(benchmark):
    _, _, output_dir, _ = benchmark

    sessions = read_jsonl(
        output_dir / "correction_sessions.jsonl"
    )

    for session in sessions[1:]:
        assert session["correction_count"] == 0
        assert session["has_corrections"] is False

        assert (
            session["original_question"]
            == session["corrected_question"]
        )

        assert (
            session["original_answer"]
            == session["corrected_answer"]
        )


def test_proposal_count(benchmark):
    _, _, output_dir, _ = benchmark

    proposals = read_csv(
        output_dir / "correction_proposals.csv"
    )

    assert len(proposals) == 4


def test_proposal_metadata(benchmark):
    drafts, _, output_dir, _ = benchmark

    proposals = read_csv(
        output_dir / "correction_proposals.csv"
    )

    for proposal in proposals:
        for field in (
            "draft_id",
            "question_language",
            "question_type",
            "source_filename",
            "source_sha256",
            "page_number",
            "source_excerpt",
        ):
            assert proposal[field] == drafts[0][field]


def test_proposal_audit_fields(benchmark):
    _, _, output_dir, _ = benchmark

    proposals = read_csv(
        output_dir / "correction_proposals.csv"
    )

    required = {
        "field",
        "original",
        "replacement",
        "correction_type",
        "method",
        "reason",
        "sequence",
        "start_offset",
        "end_offset",
        "rule_id",
        "source_verified",
        "review_status",
    }

    for proposal in proposals:
        assert required.issubset(proposal)
        assert proposal["original"]
        assert proposal["replacement"]
        assert proposal["reason"]
        assert proposal["rule_id"]


def test_proposal_sequence(benchmark):
    _, _, output_dir, _ = benchmark

    proposals = read_csv(
        output_dir / "correction_proposals.csv"
    )

    assert [
        int(p["sequence"]) for p in proposals
    ] == [1, 2, 3, 4]


def test_proposal_field_distribution(benchmark):
    _, _, output_dir, _ = benchmark

    proposals = read_csv(
        output_dir / "correction_proposals.csv"
    )

    assert sum(
        p["field"] == "question" for p in proposals
    ) == 1

    assert sum(
        p["field"] == "answer" for p in proposals
    ) == 3


def test_no_automatic_source_verification(benchmark):
    _, _, output_dir, _ = benchmark

    sessions = read_jsonl(
        output_dir / "correction_sessions.jsonl"
    )

    for session in sessions:
        assert session["source_verified"] is False

        for record in session["corrections"]:
            assert record["source_verified"] is False


def test_no_automatic_review_approval(benchmark):
    _, _, output_dir, _ = benchmark

    sessions = read_jsonl(
        output_dir / "correction_sessions.jsonl"
    )

    for session in sessions:
        assert session["review_status"] == "Pending"
        assert session["reviewer_check"] == "Pending"
        assert session["validation_status"] == "Not validated"


def test_proposal_review_status(benchmark):
    _, _, output_dir, _ = benchmark

    proposals = read_csv(
        output_dir / "correction_proposals.csv"
    )

    for proposal in proposals:
        assert proposal["review_status"] == "Pending"
        assert proposal["source_verified"].lower() == "false"


def test_quality_comparison_export(benchmark):
    _, _, output_dir, _ = benchmark

    quality = read_csv(
        output_dir / "correction_quality.csv"
    )

    assert len(quality) == 1
    assert quality[0]["draft_id"] == "DQ-001"

    assert quality[0]["before_decision"] == "review"
    assert quality[0]["after_decision"] == "accept"


def test_quality_flags_and_reasons_export(benchmark):
    _, _, output_dir, _ = benchmark

    row = read_csv(
        output_dir / "correction_quality.csv"
    )[0]

    assert json.loads(row["before_flags"])
    assert json.loads(row["before_reasons"])

    assert json.loads(row["after_flags"]) == []
    assert json.loads(row["after_reasons"]) == []


def test_summary_counts(benchmark):
    _, _, _, summary = benchmark

    assert summary["total_drafts"] == 4
    assert summary["affected_drafts"] == 1
    assert summary["unchanged_drafts"] == 3
    assert summary["total_proposals"] == 4
    assert summary["source_verified_proposals"] == 0


def test_summary_language_counts(benchmark):
    _, _, _, summary = benchmark

    assert summary["drafts_by_language"] == {
        "guj": 2,
        "eng": 1,
        "hin": 1,
    }

    assert summary["proposals_by_language"] == {
        "guj": 4,
    }


def test_summary_field_counts(benchmark):
    _, _, _, summary = benchmark

    assert summary["proposals_by_field"] == {
        "question": 1,
        "answer": 3,
    }


def test_summary_rule_counts(benchmark):
    _, _, _, summary = benchmark

    counts = summary["proposals_by_rule"]

    assert counts["science_guj_oh_bond"] == 2
    assert counts["science_v2_guj_methyl_group"] == 1
    assert counts["science_v2_guj_ethyl_group"] == 1

    assert sum(counts.values()) == 4


def test_summary_quality_metrics(benchmark):
    _, _, _, summary = benchmark

    quality = summary["quality"]

    assert quality["evaluated_drafts"] == 1
    assert quality["total_flags_before"] == 1
    assert quality["total_flags_after"] == 0
    assert quality["fewer_flags"] == 1
    assert quality["more_flags"] == 0
    assert quality["flag_reduction_percent"] == 100.0


def test_summary_json_matches_return_value(benchmark):
    _, _, output_dir, summary = benchmark

    saved = json.loads(
        (output_dir / "correction_summary.json").read_text(
            encoding="utf-8"
        )
    )

    assert saved == summary


def test_input_file_integrity(benchmark):
    _, input_path, _, summary = benchmark

    integrity = summary["integrity"]

    assert integrity["input_sha256_before"] == file_sha256(
        input_path
    )

    assert integrity["input_sha256_after"] == file_sha256(
        input_path
    )

    assert integrity["input_unchanged"] is True


def test_original_and_metadata_integrity(benchmark):
    _, _, _, summary = benchmark

    integrity = summary["integrity"]

    assert integrity["original_content_mismatches"] == 0
    assert integrity["source_metadata_mismatches"] == 0


def test_audit_replay_success():
    session = apply_scientific_corrections(
        CorrectionSession(make_draft())
    )

    assert replay_correction_history(session) is True


def test_audit_replay_without_corrections():
    session = CorrectionSession(make_draft())

    assert replay_correction_history(session) is True


def test_audit_replay_detects_modified_content():
    session = apply_scientific_corrections(
        CorrectionSession(make_draft())
    )

    session._corrected_answer += " unexpected text"

    assert replay_correction_history(session) is False


def test_audit_replay_detects_missing_record():
    session = apply_scientific_corrections(
        CorrectionSession(make_draft())
    )

    session._records.pop()

    assert replay_correction_history(session) is False


def test_audit_replay_detects_reordered_records():
    session = apply_scientific_corrections(
        CorrectionSession(make_draft())
    )

    session._records.reverse()

    assert replay_correction_history(session) is False


def test_audit_replay_repeated_occurrences():
    draft = make_draft(
        question="રાસાયણિક પ્રક્રિયા સમજાવો.",
        answer=(
            "આલ્ડિહાઇડ સંયોજનોમાં "
            "%-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે. "
            "કિટોન સંયોજનોમાં "
            "%-હાઇડ્રોજન પરમાણુઓ એસિડિક હોય છે."
        ),
    )

    session = apply_scientific_corrections(
        CorrectionSession(draft)
    )

    assert len(session.records) == 2
    assert replay_correction_history(session) is True


def test_idempotence_success():
    session = apply_scientific_corrections(
        CorrectionSession(make_draft())
    )

    assert check_correction_idempotence(session) is True


def test_idempotence_does_not_modify_session():
    session = apply_scientific_corrections(
        CorrectionSession(make_draft())
    )

    original = session.to_dict()

    check_correction_idempotence(session)

    assert session.to_dict() == original


def test_idempotence_unchanged_draft():
    session = CorrectionSession(
        make_draft(
            question="પાણી શું છે?",
            answer="પાણીનું સૂત્ર H₂O છે.",
        )
    )

    assert check_correction_idempotence(session) is True


def test_idempotence_detects_additional_corrections():
    session = CorrectionSession(make_draft())

    assert check_correction_idempotence(session) is False


def test_summary_audit_and_idempotence(benchmark):
    _, _, _, summary = benchmark

    integrity = summary["integrity"]

    assert integrity["audit_replay_checked"] == 4
    assert integrity["audit_replay_failures"] == 0
    assert integrity["idempotence_checked"] == 4
    assert integrity["idempotence_failures"] == 0


def test_empty_input(tmp_path):
    input_path = write_input(
        tmp_path / "empty.csv",
        [],
    )

    output_dir = tmp_path / "report"

    summary = build_correction_report(
        input_path,
        output_dir,
    )

    assert summary["total_drafts"] == 0
    assert summary["affected_drafts"] == 0
    assert summary["total_proposals"] == 0

    assert summary["quality"]["evaluated_drafts"] == 0

    assert (
        summary["quality"]["flag_reduction_percent"]
        == 0.0
    )

    assert read_jsonl(
        output_dir / "correction_sessions.jsonl"
    ) == []

    assert read_csv(
        output_dir / "correction_proposals.csv"
    ) == []


def test_missing_required_column(tmp_path):
    fields = [
        field for field in FIELDS
        if field != "source_sha256"
    ]

    draft = make_draft()
    del draft["source_sha256"]

    input_path = write_input(
        tmp_path / "invalid.csv",
        [draft],
        fields,
    )

    with pytest.raises(ValueError):
        build_correction_report(
            input_path,
            tmp_path / "report",
        )


def test_unsupported_language(tmp_path):
    input_path = write_input(
        tmp_path / "invalid.csv",
        [make_draft(language="unknown")],
    )

    with pytest.raises(ValueError):
        build_correction_report(
            input_path,
            tmp_path / "report",
        )


def test_missing_input_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_correction_report(
            tmp_path / "missing.csv",
            tmp_path / "report",
        )


@pytest.mark.parametrize(
    "filename",
    sorted(OUTPUT_FILES),
)
def test_input_output_collision(tmp_path, filename):
    input_path = write_input(
        tmp_path / filename,
        [make_draft()],
    )

    original_bytes = input_path.read_bytes()

    with pytest.raises(ValueError):
        build_correction_report(
            input_path,
            tmp_path,
        )

    assert input_path.read_bytes() == original_bytes


def test_duplicate_draft_ids_rejected(tmp_path):
    input_path = write_input(
        tmp_path / "duplicates.csv",
        [make_draft(), make_draft()],
    )

    with pytest.raises(ValueError):
        build_correction_report(
            input_path,
            tmp_path / "report",
        )


def test_input_bytes_preserved(tmp_path):
    input_path = write_input(
        tmp_path / "draft_questions.csv",
        [make_draft()],
    )

    original_bytes = input_path.read_bytes()

    build_correction_report(
        input_path,
        tmp_path / "report",
    )

    assert input_path.read_bytes() == original_bytes


def test_deterministic_report_output(tmp_path):
    input_path = write_input(
        tmp_path / "draft_questions.csv",
        [make_draft()],
    )

    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"

    build_correction_report(
        input_path,
        first_dir,
    )

    build_correction_report(
        input_path,
        second_dir,
    )

    for filename in OUTPUT_FILES:
        assert (
            (first_dir / filename).read_bytes()
            == (second_dir / filename).read_bytes()
        )
