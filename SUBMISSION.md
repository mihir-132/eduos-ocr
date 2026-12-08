# Submission notes - EduOS OCR and Question Generation

**Read this first.** The build environment had **no network access**, no `pytest`, no `tesserocr`, and only the
English Tesseract pack. So parts of the brief were built but **could not be executed here**. They are listed
under "Not executed". Nothing below claims otherwise. The sample inputs are **synthetic test fixtures I
generated**; they are not the instructor's evaluation set and say nothing about real-world accuracy.

## Repository / commit
Local Git repository, branch `main`. Get the commit to submit with `git rev-parse HEAD`
(`git log --oneline` shows the history). Add your own remote link when you push.

## Exact run command (sample output in `output/`)
```
python -m eduos_ocr run --input tests/fixtures/sample_inputs --output output/sample_run_a --input-label 'SAMPLE FIXTURES (authored for testing; NOT the instructor evaluation set)'
python -m eduos_ocr run --input tests/fixtures/sample_inputs --output output/sample_run_b --input-label 'SAMPLE FIXTURES (authored for testing; NOT the instructor evaluation set)'
python -m eduos_ocr compare output/sample_run_a output/sample_run_b      # -> all MATCH
```
Run for the real evaluation set: replace `--input` with the instructor's folder and the `--output` folders
with e.g. `output/run_a`, `output/run_b`, and set `--input-label "instructor evaluation set"`.

## What was executed (build environment: Linux, Python 3.12.3)
| Item | Result |
|---|---|
| Stand-in test runner over the pytest-style suite | **47 passed, 1 failed, 5 skipped** (`test_results/standin_runner_results.txt`) |
| Selectable PDF extraction (en, hi, gu) | executed, passed |
| Scanned / image OCR, **English** | executed through the **`tesseract` CLI fallback** (tesserocr unavailable), passed (similarity >= 0.90 vs known text) |
| Garbled text-layer fallback, mixed text/scan PDF | executed with real English OCR, passed |
| Fallback logic (blank, garbled, low confidence, no engine, missing pack, corrupt file) | executed with a fake engine, passed |
| Answer provenance, duplicates, flags, IDs, output formats, page numbering | executed, passed |
| Two runs into separate folders: IDs, counts, `pages.json`, `issues.csv` | executed, **identical** (`output/reproducibility_report.txt`) |

## Not executed here (needs your machine)
- **Real `pytest`** (stand-in runner was used) - run `python -m pytest -v -rA --junitxml=test_results/pytest_junit.xml`.
- **tesserocr** - not installed; all OCR here went through the CLI fallback and is labelled `ocr_tesseract_cli`.
  The `TesserocrEngine` code path has **never been run**.
- **Hindi and Gujarati OCR** - `hin.traineddata` / `guj.traineddata` could not be downloaded. The two OCR tests and
  the pack/tesserocr-loading tests are SKIPPED; the sample Hindi/Gujarati scans appear as `language_pack_missing` +
  `unreadable_page` in `output/sample_run_*/issues.csv`. The OCR similarity thresholds for Hindi/Gujarati
  (0.75) are untested guesses and may need adjusting after a real run.
- `scripts/download_tessdata.py` network download and `scripts/setup_windows.ps1` were not executed (the downloader's
  `--from-dir` copy mode was).
- **Pinned `requirements.txt`**: pypdf/pypdfium2/Pillow are pinned to the versions used; tesserocr and pytest are only
  lower-bounded. The test `test_requirements_txt_pins_all_five_libraries_exactly` **fails on purpose until you run
  `python scripts/freeze_requirements.py`** on the machine where everything is installed.

## Sample-run counts (SAMPLE FIXTURES, `output/sample_run_a`)
- Input files (9): `en/en_selectable.pdf` (3 pages), `en/en_scanned.pdf`, `en/en_scan_image.png`,
  `en/en_garbled_layer.pdf`, `en/en_mixed.pdf` (2 pages), `hi/hi_selectable.pdf`, `hi/hi_scanned.pdf`,
  `gu/gu_selectable.pdf`, `gu/gu_scanned.pdf`. SHA-256 for each is in `summary.md`.
- Pages by language: eng 8, hin 2, guj 2 (12 total).
- Drafts by language: eng 24 (17 flagged as duplicates of one another - the English fixtures deliberately repeat
  the same text), hin 4, guj 3 - total 31 (17 Q&A, 14 definitions; 21 carry at least one flag).
- Unresolved issues (status Open): `en/en_selectable.pdf` p3 table-like layout; `hi/hi_scanned.pdf` p1 and
  `gu/gu_scanned.pdf` p1 - missing language pack + unreadable page.

## Requirement-by-requirement
| Brief requirement | Where | Status |
|---|---|---|
| Own Git repo, Python 3.12 venv, pip install the five libs | `README.md` Setup; `scripts/setup_windows.ps1`; Git repo initialised | venv/pip steps documented; tesserocr + pytest install **not** executed here |
| Pinned `requirements.txt` | `requirements.txt`, `scripts/freeze_requirements.py` | **Partial** - 3 of 5 pinned (see above) |
| eng/hin/guj packs in local `tessdata`, tesserocr loads all three | `scripts/download_tessdata.py`, `python -m eduos_ocr check-ocr`, `tests/test_setup.py` | eng present; hin/guj + tesserocr check **not executed** |
| Setup and run commands in README | `README.md` | Done |
| Read local PDFs and scans | `extract.py` (`.pdf`, `.png/.jpg/.tif/...`) | Done |
| `pages.json`: filename, SHA-256, 1-based page, language, method, text, issues; UTF-8 array | `io_utils.py`, `test_outputs.py` | Done, tested |
| pypdf for selectable text; pypdfium2 + Pillow render; tesserocr OCR when blank/garbled | `extract.py`, `ocr.py` | Done; tesserocr path unexecuted, CLI fallback executed |
| Record extraction method; flag unreadable pages / low confidence in `issues.csv` | `extract.py`, `issues.csv` | Done, tested |
| Draft generation with `re`; preserve answer wording, language, page | `rules.py`, `generate.py` | Done, tested (provenance guard) |
| Write drafts with `csv` | `io_utils.py` | Done |
| Status = Draft, Reuse Status = Unknown | `Draft` dataclass; CSV columns `status`, `reuse_status` | Done, tested |
| Flag unsupported layouts, missing answers, diagram / worked-explanation text | `flags` column + `unsupported_layout` issues | Done, tested |
| Reviewer checks answer vs source | `reviewer_check` = Pending, `reviewer_notes`, `source_excerpt` | Process is manual; columns provided |
| pytest: selectable, scanned (3 languages), provenance, duplicates | `tests/` | Written; Hindi/Gujarati OCR skipped here |
| Same inputs twice in separate folders, compare IDs and counts | `test_reproducibility.py`, `scripts/reproducibility_check.py`, `output/sample_run_a|b` | Done, passed |
| Log failures and missing language coverage | `issues.csv` (`language_coverage_gap`, `language_format_gap`), `test_results/` | Done |
| Submit: repo, README, pinned requirements, pytest results (successes + failures) | this repo | Partial (see above) |
| Output folder with the three files, input list, counts, unresolved issues, exact command | `output/sample_run_a/` (`summary.md`, `run_command.txt`) | Done for SAMPLE data only |
| Two output folders kept separate | `output/sample_run_a`, `output/sample_run_b` | Done |

## Deviations (decide whether to disclose to your instructor)
1. OCR fell back to the `tesseract` command-line program because `tesserocr` could not be installed here. This is
   automatic, labelled per page, and does not happen once tesserocr is importable.
2. Added `requirements-dev.txt` (reportlab) used only by `scripts/make_fixtures.py` - not required for the tool.
3. CSV files are written as UTF-8 **with BOM** by default (Excel-friendly). Set `csv_encoding = "utf-8"` in
   `eduos.toml` if the team lead's scripts dislike a BOM.
4. `pages.json` page `issues` are objects `{type, severity, detail}`, not plain strings. The brief says only
   "issues"; agree the shape with the other intern if outputs will be compared mechanically.

## Guide for reviewing this later (with another assistant)
1. `git log --oneline`, then read `README.md` and this file.
2. On your Windows machine: follow `scripts/setup_windows.ps1`, then `python -m eduos_ocr check-ocr` (must print OK x3).
3. `python scripts/freeze_requirements.py`, then `$env:EDUOS_REQUIRE_OCR="1"; python -m pytest -v -rA`. All tests should
   pass; any Hindi/Gujarati OCR failure is information about the real setup - report it, don't hide it.
4. Re-run the sample command and `compare`; open `output/sample_run_a/draft_questions.csv` in Excel.
5. Spot-check 10 drafts per language against `source_excerpt` and the page in the PDF: answer wording, page number,
   flags. Have a native Hindi and a native Gujarati reader proof-read the fixture sentences and the rule templates.
6. Then run on the instructor's evaluation set into two separate folders and keep both.
7. Tell your instructor which parts were AI-assisted, as your course rules require.
