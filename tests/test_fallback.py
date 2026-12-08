"""Extraction fallback behaviour. Uses a fake OCR engine, so these test the LOGIC only."""
from eduos_ocr.extract import assess_text
from eduos_ocr.generate import generate_drafts
from helpers import FIX, FakeEngine, NoPackEngine, process, settings, page


def types(issues):
    return [i.issue_type for i in issues]


def test_blank_page_triggers_ocr_fallback_and_records_method():
    engine = FakeEngine()
    pages, issues = process(FIX / "en" / "en_scanned.pdf", engine=engine)
    assert pages[0].extraction_method == "ocr_fake" and pages[0].text.startswith("Force refers")
    assert "ocr_fallback" in types(issues) and len(engine.calls) == 1
    assert engine.calls == ["eng"], "OCR must use the page's configured language"


def test_garbled_text_layer_triggers_ocr_fallback():
    engine = FakeEngine()
    pages, issues = process(FIX / "en" / "en_garbled_layer.pdf", engine=engine)
    fallback = [i for i in issues if i.issue_type == "ocr_fallback"]
    assert fallback and "garbled" in fallback[0].details
    assert pages[0].extraction_method == "ocr_fake"


def test_ocr_language_follows_folder_or_override():
    engine = FakeEngine()
    process(FIX / "hi" / "hi_scanned.pdf", engine=engine, rel="hi/hi_scanned.pdf")
    process(FIX / "en" / "en_scanned.pdf", engine=engine, language="guj")
    assert engine.calls == ["hin", "guj"]


def test_no_ocr_engine_flags_page_instead_of_crashing():
    pages, issues = process(FIX / "en" / "en_scanned.pdf", engine=None)
    assert pages[0].extraction_method == "none" and pages[0].text == ""
    assert {"ocr_unavailable", "unreadable_page"} <= set(types(issues))


def test_missing_language_pack_is_reported_per_page():
    pages, issues = process(FIX / "hi" / "hi_scanned.pdf", engine=NoPackEngine())
    assert "language_pack_missing" in types(issues) and "unreadable_page" in types(issues)
    assert pages[0].page_number == 1 and pages[0].extraction_method == "none"


def test_low_confidence_ocr_is_flagged_and_propagates_to_drafts():
    engine = FakeEngine(conf=45.0)
    pages, issues = process(FIX / "en" / "en_scanned.pdf", engine=engine)
    assert "low_confidence_ocr" in types(issues) and "unreadable_page" not in types(issues)
    drafts, _ = generate_drafts([p.to_dict() for p in pages], settings())
    assert drafts and all("low_confidence_ocr" in d.flags for d in drafts)


def test_very_low_confidence_marks_page_unreadable_and_blocks_drafts():
    engine = FakeEngine(conf=10.0)
    pages, issues = process(FIX / "en" / "en_scanned.pdf", engine=engine)
    assert "unreadable_page" in types(issues)
    drafts, gen_issues = generate_drafts([p.to_dict() for p in pages], settings())
    assert drafts == [] and "page_skipped" in types(gen_issues)


def test_ocr_mode_never_keeps_garbled_text_but_flags_it():
    engine = FakeEngine()
    pages, issues = process(FIX / "en" / "en_garbled_layer.pdf", engine=engine, ocr_mode="never")
    assert engine.calls == [] and "garbled_text" in types(issues)


def test_ocr_mode_always_runs_ocr_even_on_good_text():
    engine = FakeEngine()
    pages, _ = process(FIX / "en" / "en_selectable.pdf", engine=engine, ocr_mode="always")
    assert len(engine.calls) == 3 and all(p.extraction_method == "ocr_fake" for p in pages)


def test_corrupt_and_empty_files_do_not_crash(tmp_path):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"this is not a pdf")
    pages, issues = process(bad, engine=FakeEngine())
    assert pages == [] and types(issues) == ["file_unreadable"] and issues[0].page_number == 0


def test_image_input_goes_through_ocr_as_page_one():
    engine = FakeEngine()
    pages, _ = process(FIX / "en" / "en_scan_image.png", engine=engine)
    assert len(pages) == 1 and pages[0].page_number == 1 and pages[0].extraction_method == "ocr_fake"


def test_script_mismatch_counts_as_garbled():
    s = settings()
    latin_gibberish = "wdgkj hsdfk sdkjfh sdkjfh sdkfjh sdkjf hsdkfj"
    assert assess_text(latin_gibberish, "hin", s)[0] == "garbled"
    assert assess_text("Force is a push or a pull acting on an object.", "eng", s)[0] == "ok"
    assert assess_text("  \n ", "eng", s)[0] == "blank"
    assert assess_text("\ufffd" * 60, "eng", s)[0] == "garbled"
