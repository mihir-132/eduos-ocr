# Submission Notes — EduOS OCR and Question Generation

## Project Overview
EduOS OCR is a Python 3.12 tool for extracting text from PDFs, performing multilingual OCR, and generating draft questions with source provenance for human review.

## Environment
- OS: Windows
- Python: 3.12.10
- pytest: 9.2.0
- OCR engine: tesserocr
- Tesseract language packs: English (eng), Hindi (hin), Gujarati (guj)

## Repository
- Local repository: Git
- Branch: main
- GitHub remote: https://github.com/mihir-132/eduos-ocr.git

## Dependencies
The project dependencies are pinned in requirements.txt:
- pypdf
- pypdfium2
- pillow
- tesserocr
- pytest

## Test Results
Command executed:

    python -m pytest -v -rA --junitxml=test_results/pytest_junit.xml

Result:
- 55 tests passed
- 0 failures
- Test execution completed successfully on Windows

JUnit report:
    test_results/pytest_junit.xml

Tests cover selectable PDF extraction, OCR behavior, English/Hindi/Gujarati language support, provenance, duplicate detection, output formatting, requirement pinning, and reproducibility.

## OCR Verification
- tesserocr successfully loaded English, Hindi, and Gujarati language packs.
- Selectable PDF text extraction was tested.
- OCR tests were executed for English, Hindi, and Gujarati.
- OCR fallback and extraction issue reporting were tested.

## Actual Evaluation Run

Command executed:

    python -m eduos_ocr run --input input_pdfs --output output

Input PDFs:
- lemh1a2.pdf — 12 pages, English selectable text
- std-12-gujarati-june-2024.pdf — 178 pages, Gujarati OCR

Input files were used locally for evaluation and are excluded from Git through .gitignore.

## Evaluation Output Summary
- Total pages processed: 190
- English pages: 12
- Gujarati pages: 178
- Hindi pages: 0
- Total question drafts generated: 86
- English drafts: 2
- Gujarati drafts: 84
- Drafts with one or more flags: 47
- Unresolved issues: 91

Generated output files include:
- output/pages.json
- output/draft_questions.csv
- output/issues.csv
- output/run_command.txt
- output/run_meta.json
- output/summary.json
- output/summary.md

Additional Windows test evidence is stored in output/windows_test/.

## Known Limitations and Review Requirements
- Generated questions are machine-produced drafts and are not approved final questions.
- Draft answers and source provenance must be checked by a human reviewer.
- Unsupported question layouts and patterns may not be recognized automatically.
- Gujarati exercise questions may require manual answer preparation.
- Some OCR pages may contain low-confidence or imperfect extracted text.
- The evaluation output still requires content-quality review.
- Native-language proofreading is recommended for Hindi and Gujarati content before final use.

## Requirement Coverage
- PDF selectable text extraction: implemented and tested
- Scanned PDF rendering: implemented using pypdfium2 and Pillow
- OCR fallback: implemented using tesserocr
- English, Hindi, Gujarati language support: verified
- pages.json with source filename, SHA-256, page number, language, extraction method, text, and issues: implemented
- Question draft generation: implemented
- Answer/source provenance checks: implemented
- CSV output for drafts and issues: implemented
- Draft status and reuse status: implemented
- Unsupported layout and missing answer issue reporting: implemented
- Automated tests: 55 passed
- Reproducibility: tested
- Human review of evaluation drafts: pending

## Reproduction

Activate the project's virtual environment, install the pinned dependencies, and run:

    python -m eduos_ocr check-ocr

Then execute tests:

    python -m pytest -v -rA --junitxml=test_results/pytest_junit.xml

Run the evaluation input folder:

    python -m eduos_ocr run --input input_pdfs --output output

The evaluation PDFs are local files and are not included in the Git repository.

## Final Status
Core implementation and automated testing are complete. Actual evaluation output has been generated. Submission documentation and GitHub publication are being finalized.

Human review of the generated questions and unresolved issues remains necessary before treating the output as approved educational content.
