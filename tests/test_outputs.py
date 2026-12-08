"""Output format correctness: pages.json, draft_questions.csv, issues.csv."""
import csv
import json

from eduos_ocr import pipeline
from eduos_ocr import io_utils as io
from helpers import FIX, settings


def run_pipeline(out, **kw):
    kw.setdefault("ocr_backend", "cli")
    s = settings(**kw)
    return pipeline.run(FIX, out, s, input_label="SAMPLE fixtures (tests)", command="pytest")


def test_all_three_output_files_are_written_in_the_required_formats(tmp_path):
    run_pipeline(tmp_path)
    data = json.loads((tmp_path / "pages.json").read_text(encoding="utf-8"))
    assert isinstance(data, list) and data
    for rec in data:
        assert list(rec) == ["source_filename", "sha256", "page_number", "language",
                             "extraction_method", "text", "issues"]
        assert isinstance(rec["page_number"], int) and rec["page_number"] >= 1
        assert len(rec["sha256"]) == 64 and isinstance(rec["issues"], list)
        assert rec["language"] in ("eng", "hin", "guj")
    drafts = io.read_drafts_csv(tmp_path / "draft_questions.csv")
    assert list(drafts[0]) == io.DRAFT_COLUMNS
    issues = io.read_issues_csv(tmp_path / "issues.csv")
    assert issues is not None
    with (tmp_path / "issues.csv").open(encoding="utf-8-sig", newline="") as fh:
        assert next(csv.reader(fh)) == io.ISSUE_COLUMNS


def test_every_draft_row_has_source_file_page_language_and_initial_status(tmp_path):
    run_pipeline(tmp_path)
    drafts = io.read_drafts_csv(tmp_path / "draft_questions.csv")
    assert len(drafts) > 10
    for d in drafts:
        assert d["source_filename"] and int(d["page_number"]) >= 1
        assert d["question_language"] in ("eng", "hin", "guj") and d["question"]
        assert d["status"] == "Draft" and d["reuse_status"] == "Unknown"
        assert len(d["source_sha256"]) == 64 and d["draft_id"].startswith("DQ-")


def test_draft_csv_keeps_indic_text_intact(tmp_path):
    run_pipeline(tmp_path)
    rows = io.read_drafts_csv(tmp_path / "draft_questions.csv")
    assert any("भारत की राजधानी" in r["question"] for r in rows)
    assert any("ભારતની રાજધાની" in r["question"] for r in rows)


def test_issues_csv_identifies_file_page_type_and_details(tmp_path):
    run_pipeline(tmp_path, ocr_backend="auto")
    for i in io.read_issues_csv(tmp_path / "issues.csv"):
        assert i.stage in ("extraction", "generation", "run")
        assert i.source_filename and i.issue_type and i.details
        assert i.severity in ("info", "warning", "error") and i.page_number >= 0
        assert i.status in ("Open", "Info")


def test_unreadable_pages_and_language_gaps_land_in_issues_csv(tmp_path):
    summary = run_pipeline(tmp_path, tessdata_dir=str(tmp_path / "no_tessdata_here"))
    issues = io.read_issues_csv(tmp_path / "issues.csv")
    kinds = {i.issue_type for i in issues}
    assert "language_pack_missing" in kinds and "unreadable_page" in kinds
    scanned = [i for i in issues if i.issue_type == "unreadable_page" and "en_scanned" in i.source_filename]
    assert scanned and scanned[0].page_number == 1
    assert summary["unresolved_issues"]


def test_summary_contains_counts_and_command(tmp_path):
    summary = run_pipeline(tmp_path)
    assert summary["pages_by_language"]["eng"] == 8
    assert sum(summary["drafts_by_language"].values()) == summary["drafts_total"]
    assert (tmp_path / "run_command.txt").read_text().strip() == "pytest"
    assert "Unresolved issues by file and page" in (tmp_path / "summary.md").read_text(encoding="utf-8")
