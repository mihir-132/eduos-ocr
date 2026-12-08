# Run summary

**Input set:** SAMPLE FIXTURES (authored for testing; NOT the instructor evaluation set)

## Exact run command

```
python -m eduos_ocr run --input tests/fixtures/sample_inputs --output output/sample_run_a --input-label 'SAMPLE FIXTURES (authored for testing; NOT the instructor evaluation set)'
```

## Input files

| File | Pages | Languages | Extraction methods | SHA-256 |
|---|---|---|---|---|
| en/en_garbled_layer.pdf | 1 | eng | ocr_tesseract_cli: 1 | `f3d8113edb022045…` |
| en/en_mixed.pdf | 2 | eng | ocr_tesseract_cli: 1, pypdf: 1 | `24b7808ce1fc4de8…` |
| en/en_scan_image.png | 1 | eng | ocr_tesseract_cli: 1 | `b37942e6ff052262…` |
| en/en_scanned.pdf | 1 | eng | ocr_tesseract_cli: 1 | `26de47306cf85559…` |
| en/en_selectable.pdf | 3 | eng | pypdf: 3 | `36428c3008c62f54…` |
| gu/gu_scanned.pdf | 1 | guj | none: 1 | `84f31f9c393e3ad9…` |
| gu/gu_selectable.pdf | 1 | guj | pypdf: 1 | `82320c6a5f997d9b…` |
| hi/hi_scanned.pdf | 1 | hin | none: 1 | `8e4356844561133b…` |
| hi/hi_selectable.pdf | 1 | hin | pypdf: 1 | `2d7fb818c29916de…` |

## Page counts by language

- eng: 8
- guj: 2
- hin: 2

## Draft counts by language

- eng: 24
- guj: 3
- hin: 4
- total: 31 (21 carry at least one flag)

## Unresolved issues by file and page

| File | Page | Type | Severity | Details |
|---|---|---|---|---|
| en/en_selectable.pdf | 3 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| gu/gu_scanned.pdf | 1 | language_pack_missing | error | Missing traineddata for guj in 'tessdata'. Run: python scripts/download_tessdata.py |
| gu/gu_scanned.pdf | 1 | unreadable_page | error | no text could be extracted from this page |
| hi/hi_scanned.pdf | 1 | language_pack_missing | error | Missing traineddata for hin in 'tessdata'. Run: python scripts/download_tessdata.py |
| hi/hi_scanned.pdf | 1 | unreadable_page | error | no text could be extracted from this page |
