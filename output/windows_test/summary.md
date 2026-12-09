# Run summary

**Input set:** unlabelled input set

## Exact run command

```
python -m eduos_ocr run --input 'tests\fixtures\sample_inputs' --output 'output\windows_test'
```

## Input files

| File | Pages | Languages | Extraction methods | SHA-256 |
|---|---|---|---|---|
| en/en_selectable.pdf | 3 | eng | pypdf: 3 | `36428c3008c62f54…` |
| gu/gu_selectable.pdf | 1 | guj | pypdf: 1 | `82320c6a5f997d9b…` |
| hi/hi_selectable.pdf | 1 | hin | pypdf: 1 | `2d7fb818c29916de…` |
| en/en_garbled_layer.pdf | 0 | - | file_unreadable | `f3d8113edb022045…` |
| en/en_mixed.pdf | 0 | - | file_unreadable | `24b7808ce1fc4de8…` |
| en/en_scan_image.png | 0 | - | file_unreadable | `b37942e6ff052262…` |
| en/en_scanned.pdf | 0 | - | file_unreadable | `26de47306cf85559…` |
| gu/gu_scanned.pdf | 0 | - | file_unreadable | `84f31f9c393e3ad9…` |
| hi/hi_scanned.pdf | 0 | - | file_unreadable | `8e4356844561133b…` |

## Page counts by language

- eng: 3
- guj: 1
- hin: 1

## Draft counts by language

- eng: 8
- guj: 3
- hin: 4
- total: 15 (5 carry at least one flag)

## Unresolved issues by file and page

| File | Page | Type | Severity | Details |
|---|---|---|---|---|
| (input set) | file/run | language_format_gap | warning | no scanned English (eng) pages in the input set |
| (input set) | file/run | language_format_gap | warning | no scanned Gujarati (guj) pages in the input set |
| (input set) | file/run | language_format_gap | warning | no scanned Hindi (hin) pages in the input set |
| en/en_garbled_layer.pdf | file/run | file_unreadable | error | TypeError: __init__() takes exactly 0 positional arguments (1 given) |
| en/en_mixed.pdf | file/run | file_unreadable | error | TypeError: __init__() takes exactly 0 positional arguments (1 given) |
| en/en_scan_image.png | file/run | file_unreadable | error | TypeError: __init__() takes exactly 0 positional arguments (1 given) |
| en/en_scanned.pdf | file/run | file_unreadable | error | TypeError: __init__() takes exactly 0 positional arguments (1 given) |
| en/en_selectable.pdf | 3 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| gu/gu_scanned.pdf | file/run | file_unreadable | error | TypeError: __init__() takes exactly 0 positional arguments (1 given) |
| hi/hi_scanned.pdf | file/run | file_unreadable | error | TypeError: __init__() takes exactly 0 positional arguments (1 given) |
