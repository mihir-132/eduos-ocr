# EduOS OCR and Question Generation

A local Python tool that reads selectable PDFs, scanned PDFs and page images, extracts the text
(pypdf, or OCR when a page is blank/garbled), and turns **definitions** and **explicit
question-and-answer text** into **draft questions**. Covers English, Hindi and Gujarati
(Standards 9-12). Every draft keeps its source filename, physical page number and the answer wording
exactly as it appears in the source.

> **Status of this build:** see `SUBMISSION.md` for what was actually executed, what was not
> (Hindi/Gujarati OCR, tesserocr, real pytest - the build environment had no network access) and
> the requirement-by-requirement mapping. Sample files in `tests/fixtures/` are synthetic test data,
> **not** the instructor's evaluation set.

## Features

- Selectable-text extraction with **pypdf**; blank / garbled detection (undecodable characters,
  `(cid:` codes, wrong-script text from legacy fonts).
- Scanned pages rendered with **pypdfium2**, cleaned with **Pillow**, OCRed with **tesserocr**
  using local `eng` / `hin` / `guj` language packs. Per-page fallback: a good text page is never OCRed.
- Records the extraction method per page (`pypdf`, `ocr_tesserocr`, `ocr_tesseract_cli`, `none`),
  preserves physical page numbers, flags unreadable pages and low OCR confidence.
- `pages.json` (UTF-8 JSON array), `draft_questions.csv`, `issues.csv`, plus `summary.md/json`,
  `run_command.txt`, `run_meta.json`.
- Python `re` rules for definitions and explicit Q&A in all three languages; flags for missing
  answers, diagrams, worked explanations, unsupported layouts, weak patterns, duplicates.
- Deterministic draft IDs; `compare` command to check two runs.

## Architecture

```
input PDFs/images
   |  extract.py  (pypdf -> assess_text -> [pypdfium2 + Pillow -> ocr.py] fallback)
   v
pages.json  +  issues.csv (extraction rows)
   |  generate.py + rules.py  (re rules, flags, provenance guard, duplicates)
   v
draft_questions.csv  +  issues.csv (generation rows)  +  summary.*  (report.py)
```

| Module | Role |
|---|---|
| `eduos_ocr/config.py` | Settings (TOML / env / CLI), language names |
| `eduos_ocr/langdetect.py` | Script-based language checks; language from folder/file name |
| `eduos_ocr/ocr.py` | `TesserocrEngine` (primary), `TesseractCliEngine` (documented fallback), `check_setup` |
| `eduos_ocr/extract.py` | File discovery, SHA-256, pypdf extraction, blank/garbled detection, OCR fallback |
| `eduos_ocr/rules.py` | All regular expressions (definition rules, Q&A markers, review flags) |
| `eduos_ocr/generate.py` | Drafts, provenance check, duplicate marking, layout notes |
| `eduos_ocr/io_utils.py` | Reading/writing JSON and CSV |
| `eduos_ocr/report.py`, `pipeline.py`, `cli.py` | Summary, orchestration, command line |

## Folder structure

```
eduos-ocr/
  README.md  SUBMISSION.md  requirements.txt  requirements-dev.txt  eduos.toml  pytest.ini
  eduos_ocr/            source code
  scripts/              download_tessdata.py, freeze_requirements.py, reproducibility_check.py,
                        make_fixtures.py, run_tests_without_pytest.py, setup_windows.ps1
  tessdata/             eng/hin/guj .traineddata (git-ignored) + MANIFEST.json
  tests/                pytest tests; fixtures/sample_inputs/{en,hi,gu}/ (SAMPLE data)
  test_results/         recorded test runs
  output/               sample_run_a/ and sample_run_b/ (kept separate), reproducibility_report.txt
```

## Setup (Python 3.12)

Linux/macOS:
```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```
Windows (PowerShell) - `scripts\setup_windows.ps1` has the same steps:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install pypdf pypdfium2 pillow pytest
# tesserocr: see "tesserocr on Windows" below
```

**Pin the tested versions.** After `tesserocr` and `pytest` are installed and the tests pass on your
machine, run `python scripts/freeze_requirements.py`. It rewrites `requirements.txt` with the exact
installed versions of all five libraries (pypdf, pypdfium2, Pillow, tesserocr, pytest). Until then
`tesserocr` and `pytest` are only lower-bounded, because they could not be installed in the
environment where this project was built.

### Tesseract and language packs

tesserocr needs the Tesseract/Leptonica libraries. Install them first:
- Debian/Ubuntu: `sudo apt install tesseract-ocr libtesseract-dev libleptonica-dev pkg-config`
  then `pip install tesserocr` (compiles against them).
- macOS: `brew install tesseract leptonica pkg-config`, then `pip install tesserocr`.
- Windows: see below.

Then download the three packs **into the local `tessdata` folder** (not the system one):
```bash
python scripts/download_tessdata.py            # tessdata_best for eng, hin, guj + MANIFEST.json (SHA-256)
python scripts/download_tessdata.py --variant fast   # smaller/faster alternative
python scripts/download_tessdata.py --from-dir "C:\Program Files\Tesseract-OCR\tessdata"   # offline copy
```
Use one variant for all three languages and for every machine you compare on. The `eng.traineddata`
that ships in this zip's build environment came from the Debian package (it is 4.1 MB, i.e. the
*fast* model); re-run with `--force` to replace it with the variant you choose.

Verify that tesserocr really loads all three:
```bash
python -m eduos_ocr check-ocr        # exit code 0 only if eng, hin and guj all load
```

### tesserocr on Windows

PyPI has no Windows wheel for tesserocr. Common routes (not verified by the build assistant):
(a) install a prebuilt Windows wheel that matches Python 3.12 / 64-bit, e.g. from the community
`tesserocr-windows_build` project, with `pip install <wheel>.whl`; (b) use conda-forge
(`conda install -c conda-forge tesserocr`) in a Python 3.12 environment; (c) build from source against
the Tesseract installer from UB Mannheim. If none works, the tool automatically falls back to the
`tesseract` command-line program (it must be on PATH) and records pages as `ocr_tesseract_cli`.
Say so in your submission: the instructor asked for tesserocr, so the fallback is a documented deviation.

## Configuration

`eduos.toml` (all keys optional; CLI flags win, then `EDUOS_TESSDATA`, then the file):

| Key | Default | Meaning |
|---|---|---|
| `tessdata_dir` | `tessdata` | local folder with the `.traineddata` files |
| `ocr_backend` | `auto` | `auto` (tesserocr, else CLI) / `tesserocr` / `cli` |
| `ocr_mode` | `auto` | `auto` OCR only blank/garbled pages, `always`, `never` |
| `dpi` | `300` | render resolution for scanned pages |
| `psm` | `3` | Tesseract page segmentation mode |
| `low_confidence` / `unreadable_confidence` | `60` / `30` | mean OCR confidence thresholds |
| `min_script_ratio` | `0.5` | share of letters that must be in the expected script |
| `csv_encoding` | `utf-8-sig` | BOM so Excel on Windows shows Indic text; use `utf-8` for strict parsers |

**OCR language.** Pass `--language eng|hin|guj`, or leave `auto`: the language is taken from a folder
name (`en/`, `hi/`, `gu/`, `eng`, `hin`, `guj`, `english`, `hindi`, `gujarati`) or a file-name token
(`maths_hi_ch1.pdf`), and otherwise detected from the page script. Unknown scans are OCRed with every
installed pack and the language is detected from the result (logged as an issue).

## Input file preparation

- Put PDFs (and optionally `.png/.jpg/.tif` page scans) in a folder, ideally one subfolder per
  language: `input/en/...`, `input/hi/...`, `input/gu/...`. Sub-folders are scanned recursively.
- `source_filename` in the outputs is the path **relative to the input folder** (POSIX slashes), so
  two files with the same name in different folders stay distinct.
- Don't rename files between runs: draft IDs include the filename.
- Encrypted PDFs are reported, not read. Do not feed in files you may not process.

## Running the tool

```bash
python -m eduos_ocr run --input input --output output/run_a --input-label "instructor evaluation set"
```
Windows (venv active) is identical. Other commands:
```bash
python -m eduos_ocr extract  --input input --output out      # pages.json + issues.csv only
python -m eduos_ocr generate --pages out/pages.json --output out
python -m eduos_ocr check-ocr
python -m eduos_ocr compare output/run_a output/run_b
python scripts/reproducibility_check.py --input input --out-a output/run_a --out-b output/run_b
```
`--ocr-mode always|never`, `--dpi`, `--tessdata`, `--ocr-backend`, `--config` are available on `run`.
Always record the exact command: `run_command.txt` in each output folder does it for you.

**Exact command used for the sample output in this repository** (from the repo root):
```bash
python -m eduos_ocr run --input tests/fixtures/sample_inputs --output output/sample_run_a --input-label 'SAMPLE FIXTURES (authored for testing; NOT the instructor evaluation set)'
python -m eduos_ocr run --input tests/fixtures/sample_inputs --output output/sample_run_b --input-label 'SAMPLE FIXTURES (authored for testing; NOT the instructor evaluation set)'
python -m eduos_ocr compare output/sample_run_a output/sample_run_b
```

## Running the tests

```bash
python -m pytest -v -rA --junitxml=test_results/pytest_junit.xml
```
PowerShell, keeping a text log as well: `python -m pytest -v -rA | Tee-Object test_results\pytest_output.txt`.

Without Hindi/Gujarati packs or tesserocr the related tests are **skipped, with the reason shown**.
On the machine that has to prove the OCR setup, run with `EDUOS_REQUIRE_OCR=1`
(`$env:EDUOS_REQUIRE_OCR = "1"` in PowerShell) and those skips become **failures**.

What is covered: selectable PDFs, scanned PDFs, English / Hindi / Gujarati OCR (real engine),
answer provenance, duplicate detection, output format correctness, page numbering, fallback logic
(with a fake engine, so it runs anywhere), requirements pinning, tesserocr language loading, and a
two-run reproducibility comparison (separate folders; draft IDs, counts, `pages.json`, `issues.csv`).

`scripts/run_tests_without_pytest.py` is a small stand-in runner used **only** where real pytest
cannot be installed; its output is labelled as such and does not replace a real pytest run.

## Output formats

**`pages.json`** - UTF-8 (no BOM) JSON array, one object per physical page, exactly these keys:
`source_filename`, `sha256` (of the source file), `page_number` (1-based physical page), `language`
(`eng`/`hin`/`guj`/`unknown`), `extraction_method`, `text`, `issues` (list of `{type, severity, detail}`).

**`draft_questions.csv`** - Python `csv`, header row:
`draft_id, status, reuse_status, question_language, question_type, question, answer, source_filename,
source_sha256, page_number, extraction_method, rule_id, flags, duplicate_of, source_excerpt,
reviewer_check, reviewer_notes`.
`status` starts as `Draft`, `reuse_status` as `Unknown`, `reviewer_check` as `Pending` (a human must check
each answer against the source page). `flags` is `;`-separated:
`missing_answer`, `needs_diagram`, `needs_worked_explanation`, `unsupported_layout`,
`low_confidence_ocr`, `weak_pattern`, `answer_truncated_at_paragraph`, `long_answer`, `duplicate`,
`same_question_different_answer`. `draft_id` = `DQ-` + 12 hex chars of SHA-256 over
(filename, file SHA-256, page, position, rule, question, answer).

**`issues.csv`** - `stage, source_filename, sha256, page_number, issue_type, severity, details, status`.
`page_number` 0 means whole file / whole input set. `status` is `Open` for warnings/errors and `Info`
for informational rows (e.g. a successful OCR fallback). Types include `ocr_fallback`,
`unreadable_page`, `low_confidence_ocr`, `ocr_unavailable`, `ocr_failed`, `language_pack_missing`,
`garbled_text`, `blank_text`, `file_unreadable`, `encrypted_pdf`, `language_undetermined`,
`language_detected`, `unsupported_layout`, `page_skipped`, `language_coverage_gap`, `language_format_gap`.

**`summary.md` / `summary.json`** - input file list with SHA-256, page counts and draft counts by language,
unresolved issues by file and page. `run_command.txt` - exact command. `run_meta.json` - library versions,
language-pack hashes, OCR engine, elapsed time (the only non-deterministic file).

## How drafts are made (and what is deliberately not done)

- Definitions: "X is defined as ...", "X refers to ...", "Definition: ...", "... is called X",
  Hindi "X वह ... है", "..., उसे X कहते हैं", "X की परिभाषा: ...", "X से तात्पर्य ...",
  Gujarati "X એટલે ...", "..., તેને X કહેવાય છે", "X ની વ્યાખ્યા: ...". A few loose
  "X is a ..." / "X एक ... है" / "X એ ... છે" patterns also run and are flagged `weak_pattern`.
- Explicit Q&A: `Q:`/`Question:`, `Ans:`/`Answer:`/`A:`, `प्रश्न:`/`उत्तर:`, `પ્રશ્ન:`/`જવાબ:`,
  or a question sentence directly followed by an answer marker.
- The **answer is always a verbatim span of the page text** (whitespace collapsed). A guard drops any
  draft whose answer cannot be found on the page. Question *templates* for definitions ("Define X.",
  "{term} की परिभाषा लिखिए।", "{term} એટલે શું?") are the tool's own wording around the source term.
- A question with no answer gets an **empty answer** and `missing_answer`; nothing is invented.
- Text that matches no rule produces no drafts. Table-like text and multiple-choice options are reported
  as `unsupported_layout`.

## Known limitations

- Tesseract accuracy on real textbook scans (skew, noise, columns, mixed scripts, conjuncts in Gujarati/
  Hindi) will be lower than on the clean synthetic samples; every OCR draft needs human review.
- Multi-column pages are read in whatever order the PDF/OCR produces; interleaved columns can break
  or merge sentences. Hyphenated line breaks are not repaired.
- Rules only see explicit wording. Questions hidden in prose, MCQ answer keys, match-the-following,
  fill-in-the-blank, tables and diagram labels are not converted.
- Short unpunctuated lines (< 46 characters) are treated as headings/table rows and break sentences, so a
  definition wrapped across such narrow lines can be missed (a missed draft, never a wrong one).
- An answer is cut at the first blank line / heading line (flag `answer_truncated_at_paragraph`).
- Hindi and Gujarati sentence patterns were written without access to a native-language review set; they
  need checking against real textbooks. Sample Hindi/Gujarati sentences were authored by the assistant.
- Language is per file, not per line; bilingual pages are judged on the dominant script.
- The `tesseract` CLI fallback computes confidence from word-level TSV rows, which can differ slightly from
  tesserocr's `MeanTextConf()`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ImportError: tesserocr` / install fails | Install the Tesseract + Leptonica dev libraries first (see Setup); on Windows use a wheel/conda. Meanwhile the CLI fallback works if `tesseract` is on PATH. |
| `Missing traineddata for hin` | Run `python scripts/download_tessdata.py`; check `tessdata/` contains `eng/hin/guj.traineddata`. |
| `check-ocr` says tesserocr cannot load a language | Pass the tessdata folder explicitly (`--tessdata C:\path\tessdata`), or set `EDUOS_TESSDATA`; on some builds the path must not contain non-ASCII characters. |
| Hindi/Gujarati appear as `Ã Â¤...` in Excel | Open the CSV via Data > From Text/CSV with UTF-8, or keep `csv_encoding = "utf-8-sig"` (default). |
| Pages come out `garbled_text` | The PDF uses a legacy font encoding; run with `--ocr-mode always` for that file. |
| Very slow | Lower `--dpi` (e.g. 200) or use `--variant fast` language packs; OCR runs only on blank/garbled pages by default. |
| Output differs between runs | Check both used the same input folder name, files, `tessdata` hashes (`run_meta.json`) and settings. |
