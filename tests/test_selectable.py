"""Selectable PDFs: pypdf extraction, record fields, page numbering."""
import hashlib
import json

from eduos_ocr import io_utils as io
from eduos_ocr.extract import discover_inputs
from helpers import FIX, FakeEngine, process
from fixture_texts import GU_PAGES, HI_PAGES

FIELDS = {"source_filename", "sha256", "page_number", "language",
          "extraction_method", "text", "issues"}


def _flat(s):
    return " ".join(s.split())


def test_selectable_english_pdf_uses_pypdf_with_all_seven_fields():
    engine = FakeEngine()
    pages, issues = process(FIX / "en" / "en_selectable.pdf", engine=engine)
    assert len(pages) == 3
    for p in pages:
        rec = p.to_dict()
        assert set(rec) == FIELDS
        assert rec["extraction_method"] == "pypdf"
        assert rec["language"] == "eng"
        assert rec["sha256"] == hashlib.sha256((FIX / "en" / "en_selectable.pdf").read_bytes()).hexdigest()
    assert "Photosynthesis is defined as" in _flat(pages[0].text)
    assert engine.calls == [], "OCR must not run when selectable text is good"
    assert not [i for i in issues if i.severity != "info"]


def test_page_numbers_are_one_based_physical_pages():
    pages, _ = process(FIX / "en" / "en_selectable.pdf")
    assert [p.page_number for p in pages] == [1, 2, 3]
    assert "Revision" in pages[2].text and "Exercise 3.1" in pages[1].text


def test_physical_page_number_kept_when_only_page_two_needs_ocr():
    engine = FakeEngine()
    pages, issues = process(FIX / "en" / "en_mixed.pdf", engine=engine)
    assert [(p.page_number, p.extraction_method) for p in pages] == [(1, "pypdf"), (2, "ocr_fake")]
    assert [i.page_number for i in issues if i.issue_type == "ocr_fallback"] == [2]


def test_selectable_hindi_and_gujarati_text_is_extracted_as_unicode():
    for fname, expected in (("hi/hi_selectable.pdf", HI_PAGES[0]), ("gu/gu_selectable.pdf", GU_PAGES[0])):
        pages, _ = process(FIX / fname)
        assert pages[0].extraction_method == "pypdf"
        got = _flat(pages[0].text)
        for line in expected:
            if line:
                assert _flat(line).split()[-1] in got, f"{fname}: lost text from {line!r}"
    assert process(FIX / "hi" / "hi_selectable.pdf")[0][0].language == "hin"
    assert process(FIX / "gu" / "gu_selectable.pdf")[0][0].language == "guj"


def test_discover_inputs_is_sorted_and_recursive():
    names = [rel for _, rel in discover_inputs(FIX)]
    assert names == sorted(names) and "hi/hi_scanned.pdf" in names and "en/en_scan_image.png" in names


def test_pages_json_round_trip_preserves_unicode(tmp_path):
    pages, _ = process(FIX / "hi" / "hi_selectable.pdf")
    out = tmp_path / "pages.json"
    io.write_pages_json(out, pages)
    raw = out.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "pages.json must be UTF-8 without BOM"
    assert "भारत" in raw.decode("utf-8"), "Devanagari must be stored as real UTF-8, not \\u escapes"
    assert json.loads(raw)[0]["page_number"] == 1
