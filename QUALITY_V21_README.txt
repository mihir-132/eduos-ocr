EduOS quality V2.1 -- additive offline repair and explicit review pilot

Scope: retains V1/V2 as experimental baselines. No forced true/false labels or
live LLM calls in this update. Twenty exact normalized source-text matches
from the actual V2 pilot support 24 manually authored question templates
across seven question types, including Gujarati. A narrow English cloze rule
can also match other existing sources. These are proposals, NOT verified
questions. The templates do not generalize to arbitrary textbooks. The
review recommendations for the 48 V2 pilot IDs are preliminary, not decisions.
No additional OCR or model downloads are required. All original inputs and
checkpoints are read-only. The combined validation rechecks candidate/source
identity, deduplicates candidate IDs, and flags repeated stems. No automatic
approval, and no promise of 500 scientifically verified questions.

Install: python PATH_TO_PACKAGE/install_quality_v21.py .

Build from project root (one line in Windows CMD):
python -X utf8 run_quality_v21.py build --prepared output/bulk_generation/bulk_prepared_v2 --v1-validation output/bulk_generation/bulk_validation_v1 --v2-validation output/bulk_generation/bulk_validation_v2 --prior-pages output/development_pilot/chemistry_eng_cleaned_v11/cleaned_pages.json --prior-structured output/development_pilot/chemistry_eng_structured_v1/structured_content.json --output output/bulk_generation/bulk_validation_v21

Build creates combined draft exports, validation records, priority_review.txt,
priority_review.json, review_queue.json, v21_summary.json. New rule candidates
are first, then priority existing questions, then deferred or rejected. New
rules and all imported candidates remain pending. The precise number of new
candidates depends on exact source matches and existing candidate IDs.

Individual review (use your own name and notes):
python -X utf8 run_quality_v21.py review --validation output/bulk_generation/bulk_validation_v21 --decisions output/bulk_generation/v21_decisions.json --reviewer "Mihir Chauhan" --pdf-root input_pdfs/bulk_expansion --limit 20

Open the displayed original PDF and inspect the physical PDF page (not
printed page number). Only approve after checking every item: accuracy,
answer, explanation, grounding, language, difficulty/marks, question type,
duplicates. Verify metadata, and record actual evidence. Original PDF hash
must match; the program cannot inspect what you reviewed or certify facts.
Skip questionable items; reject with a reason. No blanket approval command.
Each decision is saved atomically. Skip items remain available next session.
Use --include-deferred to see lower-priority items too. Review decisions are
bound to the exact candidate digest. Do not edit source/candidate IDs.

Final export (use a fresh output path if exporting again):
python -X utf8 run_quality_v21.py finalize --validation output/bulk_generation/bulk_validation_v21 --decisions output/bulk_generation/v21_decisions.json --output output/bulk_generation/final_bank_v21

The final bank only includes explicitly reviewed eligible records. It refuses
missing checks, missing metadata, invalid candidate digests and duplicate
approved exact stems. Near duplicates and scientific accuracy still require
human verification. The review workflow is designed for a single local user,
not simultaneous editing. The build is a one-shot offline computation; use a
new directory if it fails. No new generation against V1/V2 checkpoints.

Run full project regression tests: python -m pytest -q
Review git status and stage named source/test/readme files only, not all
outputs, textbook PDFs, environments, model binaries or unrelated files.
