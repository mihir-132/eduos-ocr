# EduOS — Bulk question generation: final submission guide

**Developer:** Mihir Chauhan  
**Date:** 29 December 2026  
**Branch:** `feature/bulk-question-generation`  
**Repository:** https://github.com/mihir-132/eduos-ocr  
**Last confirmed commit before final staging:** `bc4971e`

This guide supplements the existing repository README and version-specific guides. It documents the final research prototype, not a production-certified educational question bank.

## 1. Scope and delivered results

EduOS supports multilingual PDF extraction/OCR, auditable cleaning, structured textbook content, source-linked question generation, resumable local generation, validation, review, and question retrieval. The bulk experiment covers Standard 12 English and Gujarati textbook material in Biology, Chemistry, Mathematics and Physics. Hindi support was demonstrated in the separate controlled benchmark; it is not represented in the final research collection.

The bulk baseline contains 737 candidate records. The final research collection contains 113 records: 1 human-approved, 64 AI-validated using previously recorded scientific/source reviews, and 48 AI text-reviewed recovery drafts. These are separate validation categories. The 500–1,000 validated-question target was not met.

See `FINAL_EVALUATION_REPORT.md` for measured outcomes and limitations.

## 2. Environment and installation

Use the existing repository and its activated Python environment. The demonstrated setup was Windows, Python 3.12.10, Tesseract/Tesserocr with English, Hindi and Gujarati trained data, and local Ollama with Qwen3 1.7B. PDF operations use the project's existing pypdf, pypdfium2 and Pillow dependencies.

For a fresh environment, follow the original repository README and the existing OCR configuration instructions:

```cmd
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
python -m pip check
python -m pytest -q
```

Use the Python version and dependencies compatible with the repository; a fresh-machine installation was not independently tested in this final session. Install/configure the OCR trained data and local Ollama model only if running extraction/generation. The documented V2.4 validation, recovery and retrieval stages need no live LLM inference or paid API. Retain UTF-8 for multilingual JSON and text.

## 3. Input and checkpoint layout

Run commands from the repository root. The local demonstration root was `D:\Ahello\eduos-ocr`.

| Path | Purpose |
|---|---|
| `input_pdfs/bulk_expansion/` | Original bulk textbooks and supplementary input PDFs |
| `input_pdfs/bulk_pilot/` | Earlier pilot textbook (preserve original relative structure) |
| `output/development_pilot/chemistry_eng_cleaned_v11/cleaned_pages.json` | Earlier cleaned pilot pages |
| `output/development_pilot/chemistry_eng_structured_v1/structured_content.json` | Earlier structured pilot content |
| `output/bulk_generation/validation_v2/validation_results.json` | Earlier pilot validation input |
| `output/bulk_generation/bulk_prepared_v1/` | V1 preparation |
| `output/bulk_generation/bulk_run_v1/` | V1 generation checkpoint/results |
| `output/bulk_generation/bulk_validation_v1/` | V1 validation |
| `output/bulk_generation/bulk_prepared_v2/` | V2 preparation, including selective Gujarati OCR |
| `output/bulk_generation/bulk_run_v2/` | V2 generation checkpoint/results |
| `output/bulk_generation/bulk_validation_v2/` | V2 validation |
| `output/bulk_generation/bulk_validation_v21/` | Combined 737-candidate validation and review queue |
| `output/bulk_generation/priority_review_assisted/` | Prior AI recommendations and original-page review evidence |
| `output/bulk_generation/v21_decisions.json` | Explicit human decisions |
| `output/bulk_generation/machine_validation_v24/` | Machine-validation outputs |
| `output/bulk_generation/recovery_v24/` | Recovery outputs and combined collection |

Original source PDF names, file hashes and physical page numbers must be preserved. A PDF page extracted into a new evidence document is not a replacement for the original source. Keep local data/checkpoints backed up separately; generated outputs and textbook PDFs are not assumed to be present in Git.

## 4. Pipeline and reproducibility

Version-specific instructions are in `BULK_PIPELINE_README.txt`, `QUALITY_V2_README.txt`, `QUALITY_V21_README.txt`, `REVIEW_BROWSER_README.txt` and `recovery_v24/README.txt`.

The following is the actual experimental sequence. Use fresh output directories for a fresh experiment; do not overwrite the saved submission checkpoint. Counts from a new generation run can differ. V2.4 and recovery/retrieval scripts are deliberately tied to the recorded 737-candidate snapshot and its review IDs, not generic acceptance engines for arbitrary datasets.

### 4.1 V1 — bulk preparation and generation

```cmd
python -X utf8 run_bulk_pipeline.py prepare --input input_pdfs/bulk_expansion --output output/bulk_generation/bulk_prepared_v1 --per-book 8 --guj-per-book 24 --languages eng,guj --ocr-mode never --skip-existing-pilot
python -X utf8 run_bulk_pipeline.py generate --prepared output/bulk_generation/bulk_prepared_v1 --output output/bulk_generation/bulk_run_v1 --kinds mcq,short_answer,fill_blank,true_false,long_answer,application,numerical --plan-only
python -X utf8 run_bulk_pipeline.py generate --prepared output/bulk_generation/bulk_prepared_v1 --output output/bulk_generation/bulk_run_v1 --limit 100
python -X utf8 run_bulk_pipeline.py generate --prepared output/bulk_generation/bulk_prepared_v1 --output output/bulk_generation/bulk_run_v1 --limit 650
python -X utf8 run_bulk_pipeline.py validate --prepared output/bulk_generation/bulk_prepared_v1 --results output/bulk_generation/bulk_run_v1/results.json --prior-pages output/development_pilot/chemistry_eng_cleaned_v11/cleaned_pages.json --prior-structured output/development_pilot/chemistry_eng_structured_v1/structured_content.json --prior-validation output/bulk_generation/validation_v2/validation_results.json --output output/bulk_generation/bulk_validation_v1
```

### 4.2 V2 — source quality and multilingual pilot

```cmd
python -X utf8 run_bulk_quality_v2.py prepare --baseline output/bulk_generation/bulk_prepared_v1 --input input_pdfs/bulk_expansion --output output/bulk_generation/bulk_prepared_v2 --ocr-pages-per-book 6 --per-book 12
python -X utf8 run_bulk_quality_v2.py generate --prepared output/bulk_generation/bulk_prepared_v2 --output output/bulk_generation/bulk_run_v2 --limit 60
python -X utf8 run_bulk_quality_v2.py validate --prepared output/bulk_generation/bulk_prepared_v2 --results output/bulk_generation/bulk_run_v2/results.json --output output/bulk_generation/bulk_validation_v2
```

The remaining V1/V2 generation requests were intentionally not run after scientific quality issues were identified.

### 4.3 V2.1 — combined candidate validation

```cmd
python -X utf8 run_quality_v21.py build --prepared output/bulk_generation/bulk_prepared_v2 --v1-validation output/bulk_generation/bulk_validation_v1 --v2-validation output/bulk_generation/bulk_validation_v2 --prior-pages output/development_pilot/chemistry_eng_cleaned_v11/cleaned_pages.json --prior-structured output/development_pilot/chemistry_eng_structured_v1/structured_content.json --output output/bulk_generation/bulk_validation_v21
```

The resulting draft records are not automatically approved. The combined snapshot had 734 review-required and 3 rejected candidates.

### 4.4 V2.2 — local scientific review

```cmd
python -X utf8 run_review_browser.py --validation output/bulk_generation/bulk_validation_v21 --decisions output/bulk_generation/v21_decisions.json --reviewer "Mihir Chauhan" --pdf-root input_pdfs/bulk_expansion --pdf-root input_pdfs/bulk_pilot --export-root output/bulk_generation/final_review_exports
```

Open `http://127.0.0.1:8765/` if necessary. Use a real reviewer name and actual evidence for new decisions. Confirm each required check only after verification. Stop the server before editing decisions or using CLI review. V2.3's optional `run_assisted_review.py` prefills proposed metadata but does not approve records. Its temporary HTML patch must be restored before committing. The browser is local-only and is not a production multi-user service.

### 4.5 V2.4 — automated validation of the saved snapshot

Required prior artifacts in `output/bulk_generation/priority_review_assisted/`:
- `eduos_priority_content_review.json` (197 content review recommendations)
- `eduos_source_review_final.json` (68 source review recommendations, 65 retained)
- `eduos_priority_content_review.txt`, the source PDF list and available evidence pages for traceability.

Also retain the exact V2.1 validation results and the saved human decision file. `run_machine_validation.py` reads the proposed chapter/topic dictionaries from `run_assisted_review.py`; keep both scripts.

```cmd
python -X utf8 run_machine_validation.py --self-test
python -X utf8 run_machine_validation.py
```

The second command requires original textbooks and a new output path. It reuses AI review records and performs integrity, original embedded-text and narrow deterministic checks. It does not run a new independent LLM review. For a rerun with preserved inputs, use `--output` with a fresh directory. The fixed review IDs and counts mean different data require adaptation.

### 4.6 Recovery and retrieval

```cmd
python -X utf8 recovery_v24/run_recovery.py --check-only
python -X utf8 recovery_v24/run_recovery.py
python -X utf8 query_research_collection.py --verify
python -X utf8 query_research_collection.py --subject Physics --limit 3
python -X utf8 query_research_collection.py --subject Chemistry --hide-answers --limit 5
python -X utf8 query_research_collection.py --language guj --limit 3
python -X utf8 query_research_collection.py --status human_approved --limit 10
```

Use the recovery script's `--output` option for a fresh recovery directory; the query utility expects the documented default directory layout under its `--base`. Recovery applies a curated, digest-bound set of 48 rewrites. It is not a general-purpose self-correction model. The query utility validates this fixed snapshot before filtering; practice mode hides answers but does not certify question quality or generate a balanced exam.

### 4.7 Export the strictly human-approved bank

Stop the browser first. Use a fresh output path:

```cmd
python -X utf8 run_quality_v21.py finalize --validation output/bulk_generation/bulk_validation_v21 --decisions output/bulk_generation/v21_decisions.json --output output/bulk_generation/final_bank_v21
```

At the recorded checkpoint, one approved decision exists. This final export must still be executed and checked locally; do not confuse the existing empty V2.1 build bank with the post-review export.

## 5. Deliverables and interpretation

| File (under `output/bulk_generation/`) | Meaning |
|---|---|
| `bulk_validation_v21/validation_results.json` | 737 original candidate records and validation findings |
| `bulk_validation_v21/draft_exports/questions.csv` | Draft question export |
| `v21_decisions.json` | Explicit saved human review decisions |
| `machine_validation_v24/machine_validation_summary.json` | V2.4 counts and limitations |
| `machine_validation_v24/machine_validation_results.json` | All 737 machine screening records |
| `machine_validation_v24/machine_validated_question_bank.json` | 64 AI-validated candidates, not human approved |
| `machine_validation_v24/correction_proposals.json` | 87 repair records, 9 concrete proposals |
| `recovery_v24/recovery_summary.json` | Recovery outcome |
| `recovery_v24/recovered_text_reviewed_drafts.json` | 48 AI text-reviewed drafts |
| `recovery_v24/combined_research_collection.json` | 113 research records, mixed statuses |
| `machine_validation_v24/machine_validated_study.txt` | Readable AI-validated questions |
| `recovery_v24/recovered_study.txt` | Readable recovery drafts |
| `final_bank_v21/validated_question_bank.json` | Strictly approved export, after finalization |

Treat the nested candidate fields and outer review statuses as distinct. Do not change a candidate's ID, source span, digest, or approval state to inflate counts. Review evidence, including proposed metadata, is not proof of expert approval.

## 6. Testing and submission

The latest reported full project run passed 10,635 tests, with one skipped and no failures (90.75 seconds); `pip check` found no broken requirements. V2.4 self-tests, local recovery checks and four retrieval smoke tests passed separately. The final docs do not alter code. These results establish software behavior, not scientific accuracy.

Keep the existing root README and add this guide and the evaluation report. Stage named source, test and documentation files only. Preserve a private reproducibility bundle of the necessary outputs, review evidence, original input inventory/hashes and dependency versions for authorized reviewers. Do not publicly redistribute textbook PDFs, extensive copyrighted source text, unrelated datasets, secrets, environments or model files. Check permissions for the recovery plan and any question/source excerpts before pushing to a public repository.

The final Git commit and remote push must be confirmed by actual terminal output. Do not describe them as complete before verification.
