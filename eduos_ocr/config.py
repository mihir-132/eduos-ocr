"""Run settings. Precedence: CLI flag > environment variable > TOML file > default."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

LANGUAGES = ("eng", "hin", "guj")
LANGUAGE_NAMES = {"eng": "English", "hin": "Hindi", "guj": "Gujarati"}
# Accepted spellings in folder names / file names / --language.
LANGUAGE_ALIASES = {
    "en": "eng", "eng": "eng", "english": "eng",
    "hi": "hin", "hin": "hin", "hindi": "hin",
    "gu": "guj", "guj": "guj", "gujarati": "guj",
}


@dataclass
class Settings:
    tessdata_dir: str = "tessdata"      # local folder holding eng/hin/guj .traineddata
    ocr_backend: str = "auto"           # auto | tesserocr | cli
    tesseract_cmd: str = "tesseract"    # only used by the cli fallback backend
    ocr_mode: str = "auto"              # auto (OCR when blank/garbled) | always | never
    dpi: int = 300                      # render resolution for scanned pages
    psm: int = 3                        # tesseract page segmentation mode (3 = auto)
    min_text_chars: int = 20            # fewer letters/digits than this = "blank"
    garbled_char_ratio: float = 0.10    # share of bad characters that marks text "garbled"
    min_script_ratio: float = 0.50      # share of letters in the expected script
    low_confidence: float = 60.0        # mean OCR confidence below this is flagged
    unreadable_confidence: float = 30.0 # below this the page is "unreadable"
    max_answer_chars: int = 600         # longer answers are flagged for review
    csv_encoding: str = "utf-8-sig"     # utf-8-sig so Excel on Windows shows Indic text

    @classmethod
    def load(cls, config_path: str | None = None, **overrides) -> "Settings":
        values: dict = {}
        path = Path(config_path) if config_path else Path("eduos.toml")
        if path.is_file():
            with path.open("rb") as fh:
                values.update(tomllib.load(fh))
        if os.environ.get("EDUOS_TESSDATA"):
            values["tessdata_dir"] = os.environ["EDUOS_TESSDATA"]
        values.update({k: v for k, v in overrides.items() if v is not None})
        known = {f.name for f in fields(cls)}
        unknown = set(values) - known
        if unknown:
            raise ValueError(f"Unknown setting(s) in config: {sorted(unknown)}")
        return cls(**values)

    def as_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}
