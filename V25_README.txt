EduOS V2.5 - generalized input metadata (incremental update)

Install from existing repository root, on a separate branch:
  python "D:\Ahello\eduos_input_v25\install_v25.py" . --check-only
  python "D:\Ahello\eduos_input_v25\install_v25.py" .
  python -m pytest -q tests/test_input_metadata_v25.py tests/test_bulk_pipeline.py tests/test_bulk_quality_v2.py

This replaces four source/CLI files only if they match the uploaded baseline
(normalized LF/CRLF). Adds input_metadata.py and a regression test file.
No existing outputs or PDFs are changed. Use a fresh output directory.

Auto recognition: previous Standard 12 rules; NCERT class-11 Physics
keph101-107 and keph201-207; Gujarati Std-9..12 subject filenames.
Class-11 chapter titles/numbering are filename-inferred, not verified
for every edition. Supplementary keph files are explicitly excluded.
Other names require a metadata manifest, never a guessed board or grade.

Optional manifest: put eduos_metadata.json inside the input directory.
Keys are exact relative PDF paths (case-sensitive; forward slashes).
Example (adjust metadata to the actual document, not the example):
{
  "custom.pdf": {
    "board": "CBSE", "standard": 11, "medium": "English",
    "language": "eng", "subject": "Physics", "chapter_number": 1,
    "chapter_name": "Units and Measurement"
  },
  "answer-key.pdf": {"role": "supplement"}
}
Whole-book metadata: chapter_number null, chapter_name
"Unresolved chapter (whole textbook)". Optional part 1 or 2.
Explicit metadata is pending verification; it is not human approval.
Hindi extraction remains available via the original OCR CLI; bulk
generation is still English/Gujarati only. Do not use Hindi in bulk.

V1 permits extracted pages without passages for the Gujarati V2 OCR
baseline. A completely empty input/selection fails, and generation with
zero requests fails before model use. V2 preparation fails on zero
usable passages. Empty diagnostics remain on disk; use new directories.

Run V1 prepare with original supported flags, then V2 prepare, generate,
validate. Existing V2.4 automated review/recovery/retrieval remains
snapshot-specific. No changes to scientific notation, table/exercise
extraction, or model quality in this release.

Fresh V2.5 smoke test:
  python -X utf8 run_bulk_pipeline.py prepare --input input_pdfs/new_demo_smoke --output output/new_demo/v25_smoke_v1 --per-book 8 --languages eng --ocr-mode never
  python -X utf8 run_bulk_quality_v2.py prepare --baseline output/new_demo/v25_smoke_v1 --input input_pdfs/new_demo_smoke --output output/new_demo/v25_smoke_v2 --ocr-pages-per-book 0 --per-book 12
  python -X utf8 run_bulk_quality_v2.py generate --prepared output/new_demo/v25_smoke_v2 --output output/new_demo/v25_smoke_generation --plan-only
  python -X utf8 run_bulk_quality_v2.py generate --prepared output/new_demo/v25_smoke_v2 --output output/new_demo/v25_smoke_generation --limit 10
  python -X utf8 run_bulk_quality_v2.py validate --prepared output/new_demo/v25_smoke_v2 --results output/new_demo/v25_smoke_generation/results.json --output output/new_demo/v25_smoke_validation
