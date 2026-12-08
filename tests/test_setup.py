"""Environment / setup checks (requirements pinning, tesserocr + language packs)."""
import re

import pytest

from eduos_ocr.config import LANGUAGES
from eduos_ocr.ocr import check_setup
from helpers import ROOT, TESSDATA, lang_pack_present, require, settings

REQUIRED = ["pypdf", "pypdfium2", "pillow", "tesserocr", "pytest"]


def test_requirements_txt_pins_all_five_libraries_exactly():
    lines = [l.strip() for l in (ROOT / "requirements.txt").read_text().splitlines()
             if l.strip() and not l.startswith("#")]
    pins = {re.split(r"[=<>~!]", l)[0].lower(): l for l in lines}
    unpinned = [lib for lib in REQUIRED if lib not in pins or "==" not in pins[lib]]
    assert not unpinned, (f"not pinned with '==': {unpinned}. Run "
                          "`python scripts/freeze_requirements.py` after installing the libraries")


@pytest.mark.parametrize("lang", list(LANGUAGES))
def test_language_pack_file_in_local_tessdata(lang):
    require(lang_pack_present(lang),
            f"{lang}.traineddata not in {TESSDATA} (run scripts/download_tessdata.py)")
    assert (TESSDATA / f"{lang}.traineddata").stat().st_size > 100_000


def test_tesserocr_loads_eng_hin_guj():
    try:
        import tesserocr  # noqa: F401
        have = True
    except ImportError:
        have = False
    require(have, "tesserocr is not installed in this environment")
    report = check_setup(settings())
    bad = [r for r in report if not r["tesserocr_loads"]]
    assert not bad, f"tesserocr could not load: {[(r['language'], r['detail']) for r in bad]}"
