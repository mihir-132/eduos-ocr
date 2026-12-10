# Run summary

**Input set:** unlabelled input set

## Exact run command

```
python -m eduos_ocr run --input 'accuracy_benchmark\generated' --output 'accuracy_benchmark\ocr_clean'
```

## Input files

| File | Pages | Languages | Extraction methods | SHA-256 |
|---|---|---|---|---|
| english_clean.pdf | 1 | eng | ocr_tesserocr: 1 | `0fb359c112660a45…` |
| english_clean.png | 1 | eng | ocr_tesserocr: 1 | `cf44b3bc1ba0ad4a…` |
| gujarati_clean.pdf | 1 | guj | ocr_tesserocr: 1 | `5a0b7f2d7a57f6a8…` |
| gujarati_clean.png | 1 | guj | ocr_tesserocr: 1 | `316a7421b3b55a4c…` |
| hindi_clean.pdf | 1 | hin | ocr_tesserocr: 1 | `729effc3e84b9a4b…` |
| hindi_clean.png | 1 | hin | ocr_tesserocr: 1 | `0533b29e98c4a1e3…` |

## Page counts by language

- eng: 2
- guj: 2
- hin: 2

## Draft counts by language

- eng: 6
- guj: 8
- hin: 1
- total: 15 (9 carry at least one flag)

## Unresolved issues by file and page

| File | Page | Type | Severity | Details |
|---|---|---|---|---|
| (input set) | file/run | language_format_gap | warning | no selectable English (eng) pages in the input set |
| (input set) | file/run | language_format_gap | warning | no selectable Gujarati (guj) pages in the input set |
| (input set) | file/run | language_format_gap | warning | no selectable Hindi (hin) pages in the input set |
| hindi_clean.pdf | 1 | unsupported_layout | warning | answer marker without a recognisable question |
| hindi_clean.pdf | 1 | unsupported_layout | warning | answer marker without a recognisable question |
| hindi_clean.pdf | 1 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| hindi_clean.png | 1 | unsupported_layout | warning | answer marker without a recognisable question |
