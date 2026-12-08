"""Shared test helpers. Nothing here depends on the instructor's evaluation data."""
from __future__ import annotations

import difflib
import os
import re
from pathlib import Path

import pytest

from eduos_ocr.config import Settings
from eduos_ocr.extract import process_file
from eduos_ocr.ocr import BaseEngine, MissingLanguageError, OcrResult, get_engine

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "sample_inputs"
TESSDATA = ROOT / "tessdata"


def settings(**kw) -> Settings:
    kw.setdefault("tessdata_dir", str(TESSDATA))
    return Settings(**kw)


def require(condition: bool, reason: str) -> None:
    """Skip when an OCR prerequisite is missing - unless EDUOS_REQUIRE_OCR=1, in which case
    the missing prerequisite is a real FAILURE (use this on the machine that must pass)."""
    if condition:
        return
    if os.environ.get("EDUOS_REQUIRE_OCR") == "1":
        pytest.fail("required OCR prerequisite missing: " + reason)
    pytest.skip(reason)


def lang_pack_present(lang: str) -> bool:
    return (TESSDATA / f"{lang}.traineddata").is_file()


def real_engine():
    return get_engine(settings())


def process(path, engine=None, language=None, rel=None, **kw):
    path = Path(path)
    return process_file(path, rel or path.name, settings(**kw), engine, language)


def similarity(a: str, b: str) -> float:
    norm = lambda t: re.sub(r"\s+", " ", t).strip()  # noqa: E731
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def page(text, lang="eng", issues=None, name="t.pdf", number=1, method="pypdf") -> dict:
    return {"source_filename": name, "sha256": "0" * 64, "page_number": number, "language": lang,
            "extraction_method": method, "text": text, "issues": issues or []}


class FakeEngine(BaseEngine):
    """Stands in for tesseract so fallback LOGIC can be tested anywhere.
    It says nothing about real OCR accuracy."""
    name, method = "fake", "ocr_fake"

    def __init__(self, text="Force refers to a push or a pull acting on an object.", conf=90.0):
        super().__init__(settings())
        self.text, self.conf, self.calls = text, conf, []

    def check_languages(self, lang_spec):
        pass

    def ocr(self, image, lang_spec):
        self.calls.append(lang_spec)
        return OcrResult(self.text, self.conf, self.method)


class NoPackEngine(FakeEngine):
    def ocr(self, image, lang_spec):
        raise MissingLanguageError(f"Missing traineddata for {lang_spec}")
