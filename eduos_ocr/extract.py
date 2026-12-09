"""PDF / image intake: selectable text via pypdf, OCR fallback via pypdfium2 + Pillow + tesserocr."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pypdf
import pypdfium2 as pdfium
from PIL import Image, ImageOps

from .config import LANGUAGES, Settings
from .langdetect import detect_language, language_from_path, script_ratio
from .models import ERROR, INFO, WARNING, Issue, PageRecord
from .ocr import BaseEngine, MissingLanguageError, OcrError

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
PDF_SUFFIXES = {".pdf"}
BAD_CHARS = re.compile(r"[\ufffd\ue000-\uf8ff\x00-\x08\x0b\x0c\x0e-\x1f]")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def discover_inputs(root: Path) -> list[tuple[Path, str]]:
    """Return (absolute path, relative posix name) pairs in a deterministic order."""
    root = Path(root)
    if root.is_file():
        return [(root, root.name)]
    found = [p for p in root.rglob("*") if p.is_file()
             and p.suffix.lower() in PDF_SUFFIXES | IMAGE_SUFFIXES]
    pairs = [(p, p.relative_to(root).as_posix()) for p in found]
    return sorted(pairs, key=lambda t: t[1])


def assess_text(text: str, lang: str | None, s: Settings) -> tuple[str, str]:
    """Classify selectable text as 'ok', 'blank' or 'garbled' (with a reason)."""
    stripped = text.strip()
    if not stripped:
        return "blank", "no text extracted"
    bad = len(BAD_CHARS.findall(stripped)) + 5 * stripped.count("(cid:")
    if bad / len(stripped) > s.garbled_char_ratio:   # checked first: a page of U+FFFD is garbled, not blank
        return "garbled", f"{bad} undecodable characters out of {len(stripped)}"
    meaningful = sum(ch.isalnum() for ch in stripped)
    if meaningful < s.min_text_chars:
        return "blank", f"only {meaningful} letters/digits extracted"
    if lang in LANGUAGES:
        ratio = script_ratio(stripped, lang)
        if ratio < s.min_script_ratio:
            return "garbled", (f"only {ratio:.0%} of letters are in the expected {lang} script "
                               "(possible legacy-font encoding or wrong language)")
    return "ok", ""


def preprocess(image: Image.Image) -> Image.Image:
    """Pillow clean-up before OCR: greyscale + contrast stretch."""
    gray = ImageOps.grayscale(image.convert("RGB"))
    return ImageOps.autocontrast(gray, cutoff=1)


class _Context:
    def __init__(self, settings: Settings, engine: BaseEngine | None):
        self.s = settings
        self.engine = engine


def _ocr_langs(lang: str | None, available_check) -> str:
    """Language spec for tesseract. Unknown language -> try every pack present."""
    if lang in LANGUAGES:
        return lang  # type: ignore[return-value]
    present = [l for l in LANGUAGES if available_check(l)]
    return "+".join(present) if present else "eng"


def _run_ocr(ctx: _Context, image: Image.Image, lang: str | None):
    spec = _ocr_langs(lang, lambda l: (Path(ctx.s.tessdata_dir) / f"{l}.traineddata").is_file())
    return ctx.engine.ocr(preprocess(image), spec), spec


def _finalize_page(ctx, name, sha, number, lang, text, method, issues, image_loader):
    """Decide whether OCR is needed for one page; returns a PageRecord (+Issue list)."""
    s = ctx.s
    status, reason = assess_text(text, lang, s)
    need_ocr = s.ocr_mode == "always" or (s.ocr_mode == "auto" and status != "ok")
    out_issues: list[Issue] = list(issues)
    method = "pypdf" if text.strip() else "none"
    if status != "ok" and s.ocr_mode == "never":
        out_issues.append(Issue("extraction", name, sha, number, f"{status}_text", WARNING,
                                f"{reason}; OCR disabled (ocr_mode=never)"))
    if need_ocr:
        if ctx.engine is None:
            spec = _ocr_langs(lang, lambda l: (Path(ctx.s.tessdata_dir) / f"{l}.traineddata").is_file())
            missing = [l for l in spec.split("+") if not (Path(ctx.s.tessdata_dir) / f"{l}.traineddata").is_file()]

            if missing:
                out_issues.append(Issue("extraction", name, sha, number, "language_pack_missing",
                                        ERROR, f"Missing traineddata for {', '.join(missing)} in '{ctx.s.tessdata_dir}'"))

            out_issues.append(Issue("extraction", name, sha, number, "ocr_unavailable", ERROR,
                                    f"{status} selectable text ({reason}) but no OCR engine is available"))
        else:
            try:
                image = image_loader()
                res, spec = _run_ocr(ctx, image, lang)
            except MissingLanguageError as exc:
                out_issues.append(Issue("extraction", name, sha, number, "language_pack_missing",
                                        ERROR, str(exc)))
            except (OcrError, OSError, ValueError, RuntimeError) as exc:
                out_issues.append(Issue("extraction", name, sha, number, "ocr_failed", ERROR,
                                        f"{type(exc).__name__}: {exc}"))
            else:
                if s.ocr_mode == "auto":
                    out_issues.append(Issue("extraction", name, sha, number, "ocr_fallback", INFO,
                                            f"selectable text was {status} ({reason}); used {res.method} [{spec}]"))
                if res.text.strip():
                    text, method = res.text, res.method
                else:
                    method = res.method if not text.strip() else method
                conf = res.confidence
                if not res.text.strip() or conf < s.unreadable_confidence:
                    out_issues.append(Issue("extraction", name, sha, number, "unreadable_page", ERROR,
                                            f"OCR confidence {conf:.1f} (threshold {s.unreadable_confidence:g}); "
                                            "page text could not be read reliably"))
                elif conf < s.low_confidence:
                    out_issues.append(Issue("extraction", name, sha, number, "low_confidence_ocr", WARNING,
                                            f"mean OCR confidence {conf:.1f} below {s.low_confidence:g}"))
    if not text.strip() and not any(i.issue_type == "unreadable_page" for i in out_issues):
        out_issues.append(Issue("extraction", name, sha, number, "unreadable_page", ERROR,
                                "no text could be extracted from this page"))
    return text, method, out_issues


def process_file(path: Path, rel_name: str, settings: Settings, engine: BaseEngine | None,
                 language: str | None = None) -> tuple[list[PageRecord], list[Issue]]:
    """Extract every page of one input file. Never raises for bad input."""
    sha = sha256_file(path)
    ctx = _Context(settings, engine)
    doc_lang = language or language_from_path(rel_name)
    suffix = path.suffix.lower()
    try:
        if suffix in IMAGE_SUFFIXES:
            return _process_image(ctx, path, rel_name, sha, doc_lang)
        return _process_pdf(ctx, path, rel_name, sha, doc_lang)
    except Exception as exc:  # noqa: BLE001 - one bad file must not stop the run
        return [], [Issue("extraction", rel_name, sha, 0, "file_unreadable", ERROR,
                          f"{type(exc).__name__}: {exc}")]


def _finish_record(ctx, name, sha, number, lang, text, method, issues) -> tuple[PageRecord, list[Issue]]:
    page_lang = lang
    if page_lang is None:
        page_lang = detect_language(text)
        if page_lang is None:
            page_lang = "unknown"
            issues.append(Issue("extraction", name, sha, number, "language_undetermined", WARNING,
                                "language was not given, not in the path, and could not be detected"))
        else:
            issues.append(Issue("extraction", name, sha, number, "language_detected", INFO,
                                f"language not given; detected {page_lang} from the page text"))
    rec = PageRecord(name, sha, number, page_lang, method, text,
                     [i.page_issue() for i in issues])
    return rec, issues


def _process_pdf(ctx, path, name, sha, doc_lang):
    s = ctx.s
    reader = None
    try:
        reader = pypdf.PdfReader(str(path), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            return [], [Issue("extraction", name, sha, 0, "encrypted_pdf", ERROR,
                              "PDF is password protected; cannot be read")]
        n_pages = len(reader.pages)
    except Exception as exc:  # noqa: BLE001
        reader, n_pages = None, 0
        pypdf_error = f"{type(exc).__name__}: {exc}"
    pdf = None
    try:
        pdf = pdfium.PdfDocument(str(path))
        if n_pages == 0:
            n_pages = len(pdf)
    except Exception as exc:  # noqa: BLE001
        if reader is None:
            return [], [Issue("extraction", name, sha, 0, "file_unreadable", ERROR,
                              f"neither pypdf nor pypdfium2 could open the file ({pypdf_error}; {exc})")]
    records: list[PageRecord] = []
    all_issues: list[Issue] = []
    try:
        for idx in range(n_pages):
            number = idx + 1
            issues: list[Issue] = []
            text = ""
            if reader is not None:
                try:
                    text = reader.pages[idx].extract_text() or ""
                except Exception as exc:  # noqa: BLE001
                    issues.append(Issue("extraction", name, sha, number, "pypdf_error", WARNING,
                                        f"{type(exc).__name__}: {exc}"))
            else:
                issues.append(Issue("extraction", name, sha, number, "pypdf_error", WARNING, pypdf_error))

            def loader(i=idx):
                if pdf is None:
                    raise OSError("pypdfium2 could not open this PDF to render page images")
                return pdf[i].render(scale=s.dpi / 72).to_pil()

            lang_for_page = doc_lang
            if lang_for_page is None:
                lang_for_page = detect_language(text)
            text, method, issues = _finalize_page(ctx, name, sha, number, lang_for_page, text,
                                                  "pypdf", issues, loader)
            rec, issues = _finish_record(ctx, name, sha, number, lang_for_page, text, method, issues)
            records.append(rec)
            all_issues.extend(issues)
    finally:
        if pdf is not None:
            pdf.close()
    return records, all_issues


def _process_image(ctx, path, name, sha, doc_lang):
    image = Image.open(path)
    image.load()
    text, method, issues = _finalize_page(ctx, name, sha, 1, doc_lang, "", "none", [], lambda: image)
    rec, issues = _finish_record(ctx, name, sha, 1, doc_lang, text, method, issues)
    return [rec], issues
