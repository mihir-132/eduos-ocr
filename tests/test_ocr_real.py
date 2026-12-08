"""REAL OCR tests (tesserocr, or the documented tesseract-CLI fallback).

They skip when the engine or language pack is absent (so a laptop without Hindi data still
gets a clean run), but with EDUOS_REQUIRE_OCR=1 a missing prerequisite is a FAILURE.
Synthetic, cleanly rendered pages are an optimistic test: they prove the OCR chain works
per language; they say nothing about accuracy on real textbook scans.
"""
from eduos_ocr.config import LANGUAGE_NAMES
from helpers import FIX, lang_pack_present, process, real_engine, require, similarity
from fixture_texts import EN_SCAN, GU_SCAN, HI_SCAN

MIN_SIMILARITY = {"eng": 0.90, "hin": 0.75, "guj": 0.75}   # difflib ratio vs known text


def _ocr_case(lang, rel, truth_lines):
    require(lang_pack_present(lang), f"{lang}.traineddata (Tesseract {LANGUAGE_NAMES[lang]} pack) not installed")
    engine = real_engine()
    require(engine is not None, "no OCR engine (tesserocr or tesseract executable) available")
    try:
        pages, issues = process(FIX / rel, engine=engine, rel=rel)
    finally:
        engine.close()
    p = pages[0]
    assert p.extraction_method.startswith("ocr_"), p.extraction_method
    score = similarity(p.text, "\n".join(truth_lines))
    assert score >= MIN_SIMILARITY[lang], f"{lang} OCR similarity {score:.2f} < {MIN_SIMILARITY[lang]}"
    assert not [i for i in issues if i.issue_type in ("unreadable_page", "ocr_failed")]


def test_english_ocr_on_scanned_pdf():
    _ocr_case("eng", "en/en_scanned.pdf", EN_SCAN)


def test_english_ocr_on_image_scan():
    _ocr_case("eng", "en/en_scan_image.png", EN_SCAN)


def test_hindi_ocr_on_scanned_pdf():
    _ocr_case("hin", "hi/hi_scanned.pdf", HI_SCAN)


def test_gujarati_ocr_on_scanned_pdf():
    _ocr_case("guj", "gu/gu_scanned.pdf", GU_SCAN)


def test_garbled_text_layer_is_replaced_by_real_ocr_text():
    require(lang_pack_present("eng"), "eng.traineddata not installed")
    engine = real_engine()
    require(engine is not None, "no OCR engine available")
    try:
        pages, issues = process(FIX / "en" / "en_garbled_layer.pdf", engine=engine)
    finally:
        engine.close()
    assert pages[0].extraction_method.startswith("ocr_")
    assert "Photosynthesis" in pages[0].text and "\ufffd" not in pages[0].text
    assert any(i.issue_type == "ocr_fallback" for i in issues)


def test_hybrid_pdf_uses_pypdf_for_text_page_and_ocr_for_image_page():
    require(lang_pack_present("eng"), "eng.traineddata not installed")
    engine = real_engine()
    require(engine is not None, "no OCR engine available")
    try:
        pages, _ = process(FIX / "en" / "en_mixed.pdf", engine=engine)
    finally:
        engine.close()
    assert pages[0].extraction_method == "pypdf" and pages[1].extraction_method.startswith("ocr_")
    assert "Photosynthesis" in pages[1].text
