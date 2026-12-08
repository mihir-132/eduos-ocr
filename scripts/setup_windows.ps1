# Windows PowerShell setup. NOT executed by the build assistant (it ran on Linux) - review before use.
# Prerequisite: Python 3.12 from python.org, and Tesseract for Windows (UB Mannheim installer) if
# you need the tesserocr wheel's runtime DLLs.
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install pypdf pypdfium2 pillow pytest
# tesserocr has no PyPI wheel for Windows. Install a prebuilt wheel that matches Python 3.12 / 64-bit
# (see README, "tesserocr on Windows"), e.g.:  pip install <path-or-url-to-tesserocr-wheel>.whl
python scripts\download_tessdata.py
python -m eduos_ocr check-ocr
python scripts\freeze_requirements.py
$env:EDUOS_REQUIRE_OCR = "1"
python -m pytest -v -rA --junitxml=test_results\pytest_junit.xml
