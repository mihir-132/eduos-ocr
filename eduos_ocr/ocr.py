"""OCR engines.

Primary engine: tesserocr (the library required by the brief).
Documented fallback: the `tesseract` command-line program, used ONLY when
tesserocr cannot be imported. It uses the same traineddata files, but its
confidence figure is computed from TSV word rows, so numbers can differ
slightly from tesserocr's MeanTextConf. Pages OCRed this way are recorded with
extraction_method "ocr_tesseract_cli" so the two are never confused.
"""
from __future__ import annotations

import csv
import io
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .config import Settings


class OcrError(RuntimeError):
    pass


class MissingLanguageError(OcrError):
    pass


@dataclass
class OcrResult:
    text: str
    confidence: float  # mean word confidence 0-100; -1 when nothing was recognised
    method: str        # value stored as extraction_method


def missing_languages(tessdata_dir: str | Path, lang_spec: str) -> list[str]:
    base = Path(tessdata_dir)
    return [l for l in lang_spec.split("+") if not (base / f"{l}.traineddata").is_file()]


class BaseEngine:
    method = "ocr"
    name = "base"

    def __init__(self, settings: Settings):
        self.settings = settings

    def check_languages(self, lang_spec: str) -> None:
        missing = missing_languages(self.settings.tessdata_dir, lang_spec)
        if missing:
            raise MissingLanguageError(
                f"Missing traineddata for {', '.join(missing)} in '{self.settings.tessdata_dir}'. "
                "Run: python scripts/download_tessdata.py")

    def ocr(self, image: Image.Image, lang_spec: str) -> OcrResult:  # pragma: no cover
        raise NotImplementedError

    def close(self) -> None:
        pass


class TesserocrEngine(BaseEngine):
    method = "ocr_tesserocr"
    name = "tesserocr"

    def __init__(self, settings: Settings):
        super().__init__(settings)
        import tesserocr  # noqa: F401  (ImportError handled by get_engine)
        self._tesserocr = tesserocr
        self._apis: dict[str, object] = {}

    def _api(self, lang_spec: str):
        if lang_spec not in self._apis:
            self.check_languages(lang_spec)
            tdir = str(Path(self.settings.tessdata_dir).resolve())
            self._apis[lang_spec] = self._tesserocr.PyTessBaseAPI(
                path=tdir, lang=lang_spec, psm=self._tesserocr.PSM(self.settings.psm))
        return self._apis[lang_spec]

    def ocr(self, image: Image.Image, lang_spec: str) -> OcrResult:
        api = self._api(lang_spec)
        api.SetImage(image)
        text = api.GetUTF8Text()
        conf = float(api.MeanTextConf()) if text.strip() else -1.0
        return OcrResult(_tidy(text), conf, self.method)

    def close(self) -> None:
        for api in self._apis.values():
            api.End()
        self._apis.clear()


class TesseractCliEngine(BaseEngine):
    method = "ocr_tesseract_cli"
    name = "tesseract-cli"

    def __init__(self, settings: Settings):
        super().__init__(settings)
        self.cmd = shutil.which(settings.tesseract_cmd)
        if not self.cmd:
            raise OcrError("tesseract executable not found")

    def ocr(self, image: Image.Image, lang_spec: str) -> OcrResult:
        self.check_languages(lang_spec)
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / "page.png"
            image.save(img_path)
            proc = subprocess.run(
                [self.cmd, str(img_path), "stdout", "--tessdata-dir",
                 str(Path(self.settings.tessdata_dir).resolve()), "-l", lang_spec,
                 "--psm", str(self.settings.psm), "-c", "tessedit_create_tsv=1"],
                capture_output=True, timeout=600)
        if proc.returncode != 0:
            raise OcrError(proc.stderr.decode("utf-8", "replace").strip() or "tesseract failed")
        return _parse_tsv(proc.stdout.decode("utf-8", "replace"), self.method)


def _tidy(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").split("\n")).strip()


def _parse_tsv(tsv: str, method: str) -> OcrResult:
    """Rebuild text (blank line between paragraphs) and mean word confidence."""
    if not tsv.lstrip().startswith("level\t"):
        raise OcrError("tesseract did not return TSV output; first bytes: " + repr(tsv[:80]))
    rows = csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
    lines: dict[tuple, list[str]] = {}
    confs: list[float] = []
    for row in rows:
        word = (row.get("text") or "").strip()
        if row.get("level") != "5" or not word:
            continue
        key = (row["block_num"], row["par_num"], row["line_num"])
        lines.setdefault(key, []).append(word)
        try:
            c = float(row["conf"])
        except (TypeError, ValueError):
            continue
        if c >= 0:
            confs.append(c)
    out: list[str] = []
    prev_par = None
    for (block, par, _line), words in lines.items():
        if prev_par is not None and (block, par) != prev_par:
            out.append("")
        out.append(" ".join(words))
        prev_par = (block, par)
    text = "\n".join(out).strip()
    conf = sum(confs) / len(confs) if confs else -1.0
    return OcrResult(text, conf, method)


def get_engine(settings: Settings) -> BaseEngine | None:
    """Return the best available engine, or None when OCR is impossible here."""
    backend = settings.ocr_backend
    if backend in ("auto", "tesserocr"):
        try:
            return TesserocrEngine(settings)
        except ImportError:
            if backend == "tesserocr":
                return None
    if backend in ("auto", "cli"):
        try:
            return TesseractCliEngine(settings)
        except OcrError:
            return None
    return None


def check_setup(settings: Settings, languages=("eng", "hin", "guj")) -> list[dict]:
    """Report whether each language pack exists and (with tesserocr) really loads."""
    report = []
    try:
        import tesserocr
        have_tesserocr = True
    except ImportError:
        tesserocr = None
        have_tesserocr = False
    for lang in languages:
        entry = {"language": lang,
                 "file_present": not missing_languages(settings.tessdata_dir, lang),
                 "tesserocr_installed": have_tesserocr, "tesserocr_loads": False, "detail": ""}
        if not entry["file_present"]:
            entry["detail"] = f"{lang}.traineddata not found in {settings.tessdata_dir}"
        elif not have_tesserocr:
            entry["detail"] = "tesserocr is not installed in this environment"
        else:
            try:
                api = tesserocr.PyTessBaseAPI(path=str(Path(settings.tessdata_dir).resolve()), lang=lang)
                api.End()
                entry["tesserocr_loads"] = True
            except Exception as exc:  # noqa: BLE001
                entry["detail"] = f"tesserocr failed to load: {exc}"
        report.append(entry)
    return report
