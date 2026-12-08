"""Run the same inputs twice into separate folders; draft IDs and counts must match."""
import json

from eduos_ocr import io_utils as io
from eduos_ocr.cli import compare_runs
from helpers import FIX, settings
from eduos_ocr import pipeline


def test_two_runs_in_separate_folders_give_identical_drafts(tmp_path):
    a, b = tmp_path / "run_a", tmp_path / "run_b"
    s = settings()
    sa = pipeline.run(FIX, a, s, input_label="SAMPLE fixtures", command="test")
    sb = pipeline.run(FIX, b, s, input_label="SAMPLE fixtures", command="test")
    assert a != b and a.is_dir() and b.is_dir()
    da, db = io.read_drafts_csv(a / "draft_questions.csv"), io.read_drafts_csv(b / "draft_questions.csv")
    assert len(da) == len(db) > 0
    assert [d["draft_id"] for d in da] == [d["draft_id"] for d in db]
    assert sa["drafts_by_language"] == sb["drafts_by_language"]
    assert (a / "pages.json").read_bytes() == (b / "pages.json").read_bytes()
    assert (a / "issues.csv").read_bytes() == (b / "issues.csv").read_bytes()
    ok, msgs = compare_runs(a, b)
    assert ok, msgs


def test_compare_detects_a_difference(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    s = settings()
    pipeline.run(FIX, a, s, command="t")
    pipeline.run(FIX / "en" / "en_selectable.pdf", b, s, command="t")
    ok, msgs = compare_runs(a, b)
    assert not ok and any(m.startswith("DIFFERENT") for m in msgs)
