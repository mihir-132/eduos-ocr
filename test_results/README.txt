How these results were produced
================================
Environment: Linux, Python 3.12.3, pypdf 6.17.0, pypdfium2 5.14.0, Pillow 13.0.0.post1,
Tesseract 5.3.4 (command-line program), language pack present: eng only (Debian package, 4.1 MB).
NOT installed / NOT available (no network access in the build environment):
  pytest, tesserocr, hin.traineddata, guj.traineddata.

standin_runner_results.txt  - produced by scripts/run_tests_without_pytest.py, a minimal stand-in
                              runner. It is NOT real pytest. The tests themselves are ordinary pytest tests.
Real pytest results         - NOT produced here. Run on your machine:
                                python -m pytest -v -rA --junitxml=test_results/pytest_junit.xml
                              (and with EDUOS_REQUIRE_OCR=1 on the machine that must prove Hindi/Gujarati OCR).

Final stand-in run: 47 passed, 1 failed, 5 skipped.
  FAILED  test_requirements_txt_pins_all_five_libraries_exactly
          tesserocr and pytest are not pinned to tested versions (could not be installed here).
          Fix: install them, run `python scripts/freeze_requirements.py`.
  SKIPPED (5) Hindi OCR, Gujarati OCR, hin/guj pack files present, tesserocr loads eng+hin+guj
          - prerequisites missing in this environment. They were NOT executed.

Failures found and fixed while building (kept for the record):
  1. English OCR returned empty text: the tesseract CLI call used the config name `tsv`, which does not
     exist in a local tessdata folder without `configs/`. Fixed with `-c tessedit_create_tsv=1` and the parser
     now raises if no TSV comes back.
  2. Page headings were glued onto the next sentence, producing definitions that missed or put the heading
     inside the term. Fixed by treating short unpunctuated lines as separate blocks and banning ':' in terms.
  3. A text layer of only U+FFFD characters was classified "blank" instead of "garbled". Fixed by checking the
     bad-character ratio first.
  4. Two test bugs (duplicate keyword argument in a helper; an over-strict draft-ID assertion) were corrected.
