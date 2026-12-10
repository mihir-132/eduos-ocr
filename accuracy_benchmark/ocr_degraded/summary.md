# Run summary

**Input set:** unlabelled input set

## Exact run command

```
python -m eduos_ocr run --input 'accuracy_benchmark\degraded' --output 'accuracy_benchmark\ocr_degraded'
```

## Input files

| File | Pages | Languages | Extraction methods | SHA-256 |
|---|---|---|---|---|
| english_blurred.png | 1 | eng | ocr_tesserocr: 1 | `7a2d47cea7f80b81…` |
| english_degraded.png | 1 | eng | ocr_tesserocr: 1 | `99948151ae92fa93…` |
| english_low_contrast.png | 1 | eng | ocr_tesserocr: 1 | `6560de215dc47068…` |
| english_low_resolution.png | 1 | eng | ocr_tesserocr: 1 | `ed584d760a9cb356…` |
| gujarati_blurred.png | 1 | guj | ocr_tesserocr: 1 | `554fe6452b46b784…` |
| gujarati_degraded.png | 1 | guj | ocr_tesserocr: 1 | `34fd4d740802d553…` |
| gujarati_low_contrast.png | 1 | guj | ocr_tesserocr: 1 | `9fb2675bbc36cd69…` |
| gujarati_low_resolution.png | 1 | guj | ocr_tesserocr: 1 | `e11753706f1b1d9a…` |
| hindi_blurred.png | 1 | hin | ocr_tesserocr: 1 | `fd449cb605468355…` |
| hindi_degraded.png | 1 | hin | ocr_tesserocr: 1 | `d0a6208d0bab4d81…` |
| hindi_low_contrast.png | 1 | hin | ocr_tesserocr: 1 | `cb0649c60cf9daab…` |
| hindi_low_resolution.png | 1 | hin | ocr_tesserocr: 1 | `26e6b59e47c04bde…` |

## Page counts by language

- eng: 4
- guj: 4
- hin: 4

## Draft counts by language

- eng: 12
- guj: 16
- hin: 4
- total: 32 (25 carry at least one flag)

## Unresolved issues by file and page

| File | Page | Type | Severity | Details |
|---|---|---|---|---|
| (input set) | file/run | language_format_gap | warning | no selectable English (eng) pages in the input set |
| (input set) | file/run | language_format_gap | warning | no selectable Gujarati (guj) pages in the input set |
| (input set) | file/run | language_format_gap | warning | no selectable Hindi (hin) pages in the input set |
| hindi_blurred.png | 1 | unsupported_layout | warning | answer marker without a recognisable question |
| hindi_degraded.png | 1 | unsupported_layout | warning | answer marker without a recognisable question |
| hindi_low_contrast.png | 1 | unsupported_layout | warning | answer marker without a recognisable question |
| hindi_low_resolution.png | 1 | unsupported_layout | warning | answer marker without a recognisable question |
