"""Script-based language helpers (English = Latin, Hindi = Devanagari, Gujarati = Gujarati)."""
from __future__ import annotations

from pathlib import PurePosixPath

from .config import LANGUAGE_ALIASES, LANGUAGES


def _script_of(ch: str) -> str | None:
    cp = ord(ch)
    if 0x0900 <= cp <= 0x097F:
        # 0964/0965 are the danda marks and 0966-096F digits: not letters.
        return None if cp in (0x0964, 0x0965) or 0x0966 <= cp <= 0x096F else "hin"
    if 0x0A80 <= cp <= 0x0AFF:
        return None if 0x0AE6 <= cp <= 0x0AEF else "guj"
    if ch.isalpha():
        return "eng" if cp < 0x0250 else "other"
    return None


def script_counts(text: str) -> dict[str, int]:
    counts = {"eng": 0, "hin": 0, "guj": 0, "other": 0}
    for ch in text:
        s = _script_of(ch)
        if s:
            counts[s] += 1
    return counts


def script_ratio(text: str, lang: str) -> float:
    counts = script_counts(text)
    total = sum(counts.values())
    return counts.get(lang, 0) / total if total else 0.0


def detect_language(text: str, min_letters: int = 10) -> str | None:
    counts = script_counts(text)
    total = sum(counts.values())
    if total < min_letters:
        return None
    lang = max(LANGUAGES, key=lambda k: counts[k])
    return lang if counts[lang] / total >= 0.5 else None


def language_from_path(rel_path: str) -> str | None:
    """Look for en/hi/gu style tokens in folder names, then in the file name."""
    parts = PurePosixPath(rel_path.replace("\\", "/")).parts
    folders, name = parts[:-1], parts[-1]
    for folder in reversed(folders):
        key = folder.lower()
        if key in LANGUAGE_ALIASES:
            return LANGUAGE_ALIASES[key]
    stem = name.rsplit(".", 1)[0].lower()
    for token in stem.replace("-", "_").replace(".", "_").split("_"):
        if token in LANGUAGE_ALIASES:
            return LANGUAGE_ALIASES[token]
    return None
