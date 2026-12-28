EduOS bulk quality pilot V2.0 (additive, not a validated bank)

Run installer from the active repo virtual environment:
  python PATH_TO_PACKAGE/install_quality_v2.py .
The installer verifies the package, refuses overwrites, checks V1 source
fingerprints (newline-normalized), and runs the V2 and existing V1 tests in a
temporary copy. No live model or Gujarati OCR is required for preflight.

Suggested workflow (from repo root, existing V1 outputs retained):
  python -X utf8 run_bulk_quality_v2.py audit --csv output/bulk_generation/bulk_validation_v1/draft_exports/questions.csv --output output/bulk_generation/v2_baseline_audit
  python -X utf8 run_bulk_quality_v2.py prepare --baseline output/bulk_generation/bulk_prepared_v1 --input input_pdfs/bulk_expansion --output output/bulk_generation/bulk_prepared_v2 --ocr-pages-per-book 6 --per-book 12
  python -X utf8 run_bulk_quality_v2.py generate --prepared output/bulk_generation/bulk_prepared_v2 --output output/bulk_generation/bulk_run_v2 --plan-only
  python -X utf8 run_bulk_quality_v2.py generate --prepared output/bulk_generation/bulk_prepared_v2 --output output/bulk_generation/bulk_run_v2 --limit 60
  python -X utf8 run_bulk_quality_v2.py validate --prepared output/bulk_generation/bulk_prepared_v2 --results output/bulk_generation/bulk_run_v2/results.json --output output/bulk_generation/bulk_validation_v2
  python -X utf8 run_bulk_quality_v2.py audit --csv output/bulk_generation/bulk_validation_v2/draft_exports/questions.csv --output output/bulk_generation/v2_pilot_audit

Prepare uses original V1 English pages and selected spans, then broadens to up
to 12 passages per book. Gujarati-only native extraction is replaced on sampled
pages by mixed guj+eng Tesserocr recognition at 300 DPI. Samples are distributed
from roughly 12% to 85% of each original PDF, retaining SHA and original physical
page number. Raw OCR and confidence are cached per page; confidence >=75 and
at least 100 Gujarati-block characters permit screening, not approval. Gujarati
sentences with digits or mixed notation are deferred. The existing sentence
selector and new heuristic checks may reject legitimate text or miss errors.
The OCR sample is not a representative accuracy benchmark. No page confidence
is a correctness guarantee. No automatic formula repair is attempted.

V2 requests one rotating non-numerical/non-cloze kind per source, plus narrow
supported deterministic rules. This reduces cross-type repetition. Existing
numerical rules plus a Coulomb inverse-square ratio rule; no general symbolic
solver. Definition cloze only; Gujarati cloze requires explicit 'called' wording.
True/false targets are approximately balanced by source hash, not guaranteed
balanced final outcomes. V2 model remains the exact existing qwen3:1.7b digest.
Prompt and heuristic checks gate candidates; blocked candidates remain in
results.json histories, counted as failed/quality_rejected. Exact duplicate
stems among V2 accepted drafts are blocked. Semantic duplicates still require
review. Resume with identical arguments; add --resume-paused only after fixing
transport issues. Do not reuse V1 output paths. Preparation cache is resumable.

Metadata hints: filename-derived English chapter title candidates and source
opening words for topic lookup, stored separately in metadata_hints.json. They
are NOT verified syllabus metadata. Gujarati chapter numbers remain unresolved.
V1 validation remains unchanged, and the approved bank remains empty absent
explicit reviewer decisions with source comparison and all required checks.
Review triage does not verify facts. The audit CSV checks are heuristic only;
review_first means priority for human review, not scientifically correct.

For combined validation, add --baseline-results pointing at V1 results.json,
plus --prior-pages, --prior-structured, and --prior-validation pointing at the
original chemistry pilot files, to a NEW validate output directory. V1 records
and source blocks are retained. See run_bulk_quality_v2.py validate --help.
The existing V1 query workflow works on the resulting approved bank. No existing
source, code, or output is overwritten by installation.

Testing limitations: isolated mock OCR and mock model tests, actual V1 CSV audit,
actual previously extracted English textbook page data, no live Ollama or actual
Gujarati textbook processing in the authoring environment. Full local regression
suite and PDF comparisons still required. V2 is an experimental quality pilot.
