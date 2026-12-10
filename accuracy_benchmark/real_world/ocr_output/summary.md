# Run summary

**Input set:** unlabelled input set

## Exact run command

```
python -m eduos_ocr run --input 'accuracy_benchmark\real_world\inputs' --output 'accuracy_benchmark\real_world\ocr_output'
```

## Input files

| File | Pages | Languages | Extraction methods | SHA-256 |
|---|---|---|---|---|
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 168 | eng, guj, unknown | ocr_tesserocr: 168 | `142de83c06b3660a…` |
| lech202.pdf | 34 | eng | pypdf: 34 | `e7aedb4059f435db…` |
| lech205.pdf | 22 | eng | pypdf: 22 | `a6e215335dff95df…` |

## Page counts by language

- eng: 69
- guj: 151
- unknown: 4

## Draft counts by language

- eng: 44
- guj: 25
- total: 69 (30 carry at least one flag)

## Unresolved issues by file and page

| File | Page | Type | Severity | Details |
|---|---|---|---|---|
| (input set) | file/run | language_coverage_gap | warning | no pages in Hindi (hin) were found in the input set |
| (input set) | file/run | language_format_gap | warning | no selectable Gujarati (guj) pages in the input set |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 1 | low_confidence_ocr | warning | mean OCR confidence 54.0 below 60 |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 8 | language_undetermined | warning | language was not given, not in the path, and could not be detected |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 8 | unreadable_page | error | OCR confidence -1.0 (threshold 30); page text could not be read reliably |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 11 | missing_answer | warning | question draft excluded: answer missing (qa_marker); question: Contractor, Professor, Department of Chemistry, Indian Institute of |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 17 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 18 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 19 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 23 | low_confidence_ocr | warning | mean OCR confidence 37.0 below 60 |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 28 | missing_answer | warning | question draft excluded: answer missing (qa_marker); question: N=O R-NO, તાઈટ્રોઆલ્કેન |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 30 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 37 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 40 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 41 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 43 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 43 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 44 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 47 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 48 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 49 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 52 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 56 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 58 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 59 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 59 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 64 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 69 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 71 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 73 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 76 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 79 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 80 | missing_answer | warning | question draft excluded: answer missing (qa_marker); question: 3(1)માંના આલ્કોહોલ સમઘટકોને પ્રાથમિક, (elas અને તૃતીયક આલ્કોહોલ સંયોજનોમાં વર્ગીકૃત કરો. |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 81 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 83 | unsupported_layout | warning | answer marker without a recognisable question |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 83 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 87 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 89 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: 1.2 કા્બોનિલ સમૂહનું બંધારણ કાર્બોનિલ કાર્બન પરમાણુ sp? |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 89 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 92 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 94 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 99 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 112 | missing_answer | warning | question draft excluded: answer missing (qa_marker); question: 8 અડીંયા દર્શાવેલી દરેક જોડીમાં તમે ક્યાં એસિડની વધુ પ્રબળ એસિડ તરીકે અપેક્ષા રાખો છો ? (i) CH,CO,H અથવા CH,FCO,H (ii) CH,FCO,H અથવા CH,CICO,H |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 114 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 114 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 115 | unsupported_layout | warning | answer marker without a recognisable question |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 122 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 123 | missing_answer | warning | question draft excluded: answer missing (qa_marker); question: 3 તમે કેવી રીતે પરિવર્તિત કરશો ? (i) બેન્ઝિનને WAH (ii) બેન્ઝિનને ૫.]૫-ડાયમિથાઇલ એનિલિનમાં |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 128 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 128 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 130 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 135 | missing_answer | warning | question draft excluded: answer missing (qa_marker); question: 9 પરિવર્તિત કરો : |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 138 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 139 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 141 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 142 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 148 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 156 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 159 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 160 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 164 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 165 | language_undetermined | warning | language was not given, not in the path, and could not be detected |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 166 | language_undetermined | warning | language was not given, not in the path, and could not be detected |
| Std-12_Chemistry Part-2_Gujarati Medium.pdf | 168 | language_undetermined | warning | language was not given, not in the path, and could not be detected |
| lech202.pdf | 9 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| lech202.pdf | 12 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| lech202.pdf | 20 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| lech202.pdf | 21 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| lech202.pdf | 30 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| lech202.pdf | 31 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| lech202.pdf | 32 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| lech205.pdf | 10 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| lech205.pdf | 18 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
