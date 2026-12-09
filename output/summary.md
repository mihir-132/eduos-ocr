# Run summary

**Input set:** unlabelled input set

## Exact run command

```
python -m eduos_ocr run --input input_pdfs --output output
```

## Input files

| File | Pages | Languages | Extraction methods | SHA-256 |
|---|---|---|---|---|
| lemh1a2.pdf | 12 | eng | pypdf: 12 | `af5ae35358b05ab9…` |
| std-12-gujarati-june-2024.pdf | 178 | guj | ocr_tesserocr: 178 | `831acf71e4e4898f…` |

## Page counts by language

- eng: 12
- guj: 178

## Draft counts by language

- eng: 2
- guj: 84
- total: 86 (47 carry at least one flag)

## Unresolved issues by file and page

| File | Page | Type | Severity | Details |
|---|---|---|---|---|
| (input set) | file/run | language_coverage_gap | warning | no pages in Hindi (hin) were found in the input set |
| (input set) | file/run | language_format_gap | warning | no scanned English (eng) pages in the input set |
| (input set) | file/run | language_format_gap | warning | no selectable Gujarati (guj) pages in the input set |
| lemh1a2.pdf | 2 | unsupported_layout | warning | multiple-choice option layout detected; options are not parsed |
| lemh1a2.pdf | 6 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| lemh1a2.pdf | 10 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 4 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 5 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 6 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: “અખિલ બ્રહ્માંડમાં' કાવ્યમાં વેદ અને સ્મૃતિશાસ્ત્રો શું કહે છે? |
| std-12-gujarati-june-2024.pdf | 6 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 8 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 9 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 10 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 11 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 13 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 15 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 19 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 20 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: વિન્નોબાએ એક વર્ષની રજા લીધી એ દરમિયાન કેવો ખોરાક લેવાનું રાખ્યું ? |
| std-12-gujarati-june-2024.pdf | 20 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 24 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: વેદવાણીમાંથી શી હકીકત પ્રાપ્ત થાય છે? |
| std-12-gujarati-june-2024.pdf | 24 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 25 | missing_answer | warning | question draft excluded: answer missing (qa_marker); question: બુચનો જન્મ ગોંડલ (સૌરાષ્ટ્ર)માં થયો હતો. બી.એ., એમ.એ.ની ઉપાધિ ફર્ગ્યુસન કૉલેજ, પૂણેથી પ્રાપ્ત કરી. ત્યાર બાદ પ્રારંભે દક્ષિણામૂર્તિ, ઘરશાળા અને ગ્રામદક્ષિણામૂર્તિ આંબલામાં અંગ્રેજી શિક્ષક, ઉપત્તિયામક તેમજ લોકસેવા મહાવિદ્યાલય, લોકભારતી સણોસરામાં પ્રાધ્યાપક અને ઉપનિયામક રહ્યા. |
| std-12-gujarati-june-2024.pdf | 26 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 27 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 28 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 30 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 32 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 33 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 34 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: અમરનાથ યાત્રામાં કયાં કયાં સુંદર સ્થળોનું દર્શન થાય છે? |
| std-12-gujarati-june-2024.pdf | 34 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 39 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 40 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 42 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 43 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 46 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 47 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 48 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 53 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 55 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 57 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 58 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 63 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: ગુરુજી, અંદર આવું કે ? |
| std-12-gujarati-june-2024.pdf | 64 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 65 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: પરમેશ્વર આંખે જોઈ શકાય છે, પણ એને અનુભવમાં દેખાતો નથી. (5) સાંકળ ખખડાવી મધરાતે ભોજાએ ડેલીની પોસ્ટ-માસ્તરની. (6) મૂળશંકર રોકડ લઈને ભાવનગર સાઇકલ ભેગી થાય એટલે ઊપડે. (7) દેવરાજ કૅમ્પના સ્ટેશને ઊતરેલો ત્યારે એને સૌ પહેલાં એની બાની યાદ આવી. (પદસંવાદ કરી લખો.) (8) દુકાળ કાંઈ ધરતી પર જ નથી પડતી બાપુ...પણ માણસ પર પડે છે. (પદસંવાદ કરી લખો.) (9) અલી! તે પર આવડો શું લટકો? |
| std-12-gujarati-june-2024.pdf | 65 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 68 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 70 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 71 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 78 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 80 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 81 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 84 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 85 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 91 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 92 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 93 | missing_answer | warning | question draft excluded: answer missing (qa_marker); question: કાવ્યમાંથી પસાર થતાં આપણને વિચારતા કરી મૂકે છે. |
| std-12-gujarati-june-2024.pdf | 94 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 95 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 96 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 97 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 98 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 100 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 102 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 105 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 108 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 119 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 120 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 121 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 128 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: નીચેના પ્રશ્નોના બે-ત્રણ વાક્યમાં ઉત્તર લખો : (1) ગોળમેજી પરિષદના ભાષણ પછી આંબેડકર વિશે કેવો ખ્યાલ ઊભો થયો? |
| std-12-gujarati-june-2024.pdf | 129 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 131 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 134 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 135 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 136 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 137 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 138 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 139 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 140 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 144 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 145 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: કયા પ્રકારના મનુષ્યો અતિ દુર્લભ છે? |
| std-12-gujarati-june-2024.pdf | 145 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 154 | missing_answer | warning | question draft excluded: answer missing (qa_marker); question: બુચ દ્વારા લખાયેલા “ઉછીનું માગનારાઓ? હાસ્ય નિબંધમાંથી નીચેના પેરેગ્રાફનો સંક્ષેપ કરો. |
| std-12-gujarati-june-2024.pdf | 160 | missing_answer | warning | numbered Gujarati exercise question needs manual answer: આ કાવ્યનું 250 શબ્દોમાં રસદર્શન કરાવી યોગ્ય શીર્ષક આપો : ઘર તમે કોને કહો છો? |
| std-12-gujarati-june-2024.pdf | 162 | unsupported_layout | warning | table-like layout detected; rows are not turned into questions |
| std-12-gujarati-june-2024.pdf | 166 | low_confidence_ocr | warning | mean OCR confidence 59.0 below 60 |
| std-12-gujarati-june-2024.pdf | 166 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 169 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 174 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 175 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 176 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
| std-12-gujarati-june-2024.pdf | 177 | unsupported_layout | warning | question-like text found but no explicit Q&A pair or definition was recognised |
