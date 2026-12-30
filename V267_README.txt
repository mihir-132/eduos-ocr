EDUOS V2.6/2.7 PILOT - LARGE-SCALE TEXTBOOK EXTRACTION
=====================================================
Additive checkpoint for the V2.5 branch. No new dependencies, no Ollama
calls, no changes to the original bank or previous validation records.

Install (Windows CMD, activated venv, repo root):
  python D:\Ahello\eduos_large_scale_v267\install_v267.py . --check-only
  python D:\Ahello\eduos_large_scale_v267\install_v267.py .
  python -m pytest -q tests/test_large_scale_extraction.py

Smoke test:
  python -X utf8 run_large_scale_extraction.py extract --input input_pdfs/new_demo_smoke --output output/new_demo/v267_extraction --ocr-mode never
  start "" "output\new_demo\v267_extraction\questions.html"
  python -X utf8 run_large_scale_extraction.py guard-theory --prepared output/new_demo/v25_smoke_v2 --extraction output/new_demo/v267_extraction --output output/new_demo/v267_guarded
  python -X utf8 run_bulk_quality_v2.py generate --prepared output/new_demo/v267_guarded --output output/new_demo/v267_generation --limit 10
  python -X utf8 run_bulk_quality_v2.py validate --prepared output/new_demo/v267_guarded --results output/new_demo/v267_generation/results.json --output output/new_demo/v267_validation

Large-scale textbook extraction (all selected PDFs; no LLM):
  python -X utf8 run_large_scale_extraction.py extract --input input_pdfs/new_demo --output output/new_demo/v267_batch --ocr-mode auto --no-evidence --limit-books 14
Resume with the same input, output and settings (limit-books can change):
  python -X utf8 run_large_scale_extraction.py extract --input input_pdfs/new_demo --output output/new_demo/v267_batch --ocr-mode auto --no-evidence
  start "" "output\new_demo\v267_batch\questions.html"

A fixed plan fingerprints input paths, hashes, metadata, settings and code.
Completed books are cached and verified; an interrupted run can be resumed
using the same settings. Use a fresh output path if settings/inputs change.
One failed book is audited separately; the CLI exits nonzero when failures
remain. Do not run concurrent writers to the same output directory.
Outputs: extracted_questions.json, questions.csv, study.txt, questions.html,
book_audit.json, summary.json, per-book raw pages and optional PNG evidence.
The summary contains actual wall time, newly processed pages/records per second
and cached/processed/pending/failed counts.

Limitations:
- Numbered textbook exercises and worked examples only; other layouts and
  languages may be missed. Not an exam-paper or answer-key extraction engine.
- Subquestions remain in their parent record. Exercise answers are unresolved.
  Worked answers are source text, not independently solved or approved.
- Table captions and ambiguous scientific notation are flagged; with evidence
  enabled, the original rendered pages are saved. No mathematical/table
  reconstruction or completeness guarantee is claimed.
- --no-evidence skips image files but retains warning flags and source hashes.
- The guard conservatively excludes entire pages containing recognised examples
  or exercises, and sources with dependent wording or notation risk. It can
  discard useful theory and cannot guarantee that all contextual fragments are
  detected. It also refuses mismatched raw text/audits.
- Existing V2.5 source selection and LLM/validation limitations still apply.
- All new records are drafts; no scientific approval, master-bank merge or
  new human approvals occur. Original V2.4 remains snapshot-specific.
- Offline test: 12 isolated tests passed; real keph101.pdf and uploaded raw text
  each yielded 17 exercise and 5 worked-example records. Raw spans matched.
  Page 3 table flagged; 11 flagged pages rendered. Full Windows integration
  and multilingual/large-scale accuracy remain unverified.
