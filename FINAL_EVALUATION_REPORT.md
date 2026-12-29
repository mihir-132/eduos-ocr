# EduOS — Final evaluation and limitations report

**Developer:** Mihir Chauhan  
**Evaluation checkpoint:** 29 December 2026  
**Scope:** Standard 12 bulk textbook question generation research prototype  
**Status:** Engineering pipeline demonstrated; validation-volume target not achieved

## Executive summary

The project implements source-linked multilingual OCR, cleaning and structuring, local hybrid generation, resumable processing, validation, human review, an automated screening layer, and filtered retrieval. The final local run contains 737 original candidate records and a research collection of 113 retained/recovered records. The latter is not an expert-approved question bank.

One candidate has an explicit human approval, 64 are AI-validated using previously recorded AI scientific and original-page review evidence, and 48 are recovered AI text-reviewed drafts with automated original-PDF and embedded-text rechecks. The stated assignment target of 500–1,000 validated questions was not met. Automated checks and passing software tests must not be interpreted as a measured scientific accuracy rate.

## 1. Input coverage and extraction

| Metric | Observed result |
|---|---:|
| PDF files inventoried | 73 |
| Textbooks identified | 57 |
| Supplementary files excluded | 16 |
| Textbooks selected for bulk preparation (excluding earlier pilot) | 56 |
| Bulk pages prepared | 2,599 |
| V1 selected English source passages | 386 |
| V2 selected draft passages | 598 |
| V2 English passages | 558 |
| V2 Gujarati passages | 40 |

Seven Gujarati full textbooks had unusable native Gujarati text extraction. Mixed Gujarati–English OCR at 300 DPI was attempted on 42 sampled pages; 41 passed the screenability threshold. Forty Gujarati source passages were selected. This was selective OCR recovery, not whole-book OCR coverage or a ground-truth accuracy benchmark. OCR confidence is not character accuracy. Mathematical symbols, formulas, tables and diagram-dependent material remain difficult.

## 2. Generation experiments

| Stage | Planned requests | Processed requests | Candidates | Other outcomes |
|---|---:|---:|---:|---|
| V1 bulk | 2,320 | 750 | 626 | 124 unsupported; 1,570 pending |
| V2 pilot | 610 | 60 | 48 | 12 failed (10 quality-rejected within failures); 550 pending |
| V2.1 curated/rule-based | — | — | 34 | New draft candidates |

V1 generated candidates for 83.47% of processed requests; V2 generated candidates for 80%. These are technical candidate yields, not accuracy rates. V2 included 24 English and 24 Gujarati candidates. Its source/prompt improvements did not eliminate wrong scientific answers or contradictory true/false labels. Remaining generation requests were stopped to focus on quality.

The 626 V1 bulk candidates plus 30 earlier textbook candidates gave 656; adding 48 V2 candidates gave 704. Removing one repeated identity and adding 34 V2.1 candidates gave 737 unique original candidate identities. The original candidate records cover 176 distinct source IDs; multiple variants do not establish distinct educational concepts.

All seven requested types were demonstrated: MCQ, short answer, long answer, fill-in-the-blank, true/false, application and numerical.

## 3. Scientific review and automated validation

The V2.1 combined validation classified 734 records as review-required and 3 as rejected. The prioritized 197 were individually content-reviewed with AI assistance. Initial recommendations were 68 retain, 82 correct, 26 redundant and 21 exclude/defer. Original-page review of the 68 retention recommendations identified three additional revisions, producing 65 retained recommendations and 85 requiring correction. These were AI-assisted findings, not expert certification.

Original source identities were verified locally. V2.4 rechecked all 737 candidate digests and original PDF hashes and obtained 705 embedded-text matches (95.66%). The remaining 32 did not match under the implemented compact-text comparison; this does not itself prove OCR error or fabricated content. The six Gujarati AI-validated questions rely on prior visual review evidence rather than an embedded-text match. The implementation does not re-perform visual comparisons or independent model inference in V2.4.

| V2.4 classification | Records |
|---|---:|
| Explicit human-approved | 1 |
| AI-validated | 64 |
| Correction required | 85 |
| Further review required | 537 |
| Duplicate deferred | 26 |
| Excluded | 21 |
| Rejected | 3 |
| **Total** | **737** |

V2.4 generated 87 repair records, of which 9 contained concrete correction proposals. Its narrow deterministic rules did not admit additional candidates beyond the earlier retention shortlist. The machine bank contains exactly the 64 machine-eligible records; it does not include the human-approved record or unreviewed rewrites.

An independent integrity check of the uploaded V2.4 results recomputed all 737 canonical candidate SHA-256 digests and matched the 64 machine-bank records to the eligible validation rows. This establishes record integrity, not factual correctness.

## 4. Recovery and final research collection

A separate curated recovery plan contained 48 rewritten questions based on previously unrepresented source IDs. Each was linked to its parent candidate, digest and source span. The local execution rechecked original PDF identity and embedded text for all 48; none was deferred. The rewritten content was AI reviewed against extracted passages. No new visual comparisons, human approvals or general-purpose automated scientific correction are claimed.

| Subject | Human-approved + AI-validated | Recovered drafts | Research total |
|---|---:|---:|---:|
| Biology | 21 | 8 | 29 |
| Chemistry | 27 | 10 | 37 |
| Mathematics | 8 | 13 | 21 |
| Physics | 9 | 17 | 26 |
| **Total** | **65** | **48** | **113** |

Language distribution: 107 English and 6 Gujarati. The 64 AI-validated baseline questions include all seven question types. All 48 recovery entries are English. The fixed research collection covers 109 distinct source IDs (61 retained baseline source IDs plus 48 distinct recovery sources); that is not a claim of 109 distinct syllabus concepts.

The retrieval utility locally confirmed 113 identities and status-preserving linkage. Tested subject filters returned 26 Physics and 37 Chemistry records; hidden-answer practice mode worked; Gujarati filtering returned 6 records. Chapter/topic metadata in machine/recovery records remains proposed.

### Validation levels

- **Human-approved (1):** explicit recorded decision for the allergy fill-in-the-blank question. Not claimed to have been reviewed by an independent qualified expert.
- **AI-validated (64):** prior AI scientific and source reviews plus V2.4 integrity checks. Not human approved.
- **AI text-reviewed recovery (48):** rewritten questions with parent/source identity and embedded-text rechecks. Not bank-eligible under the original human-approval contract.

The 113 research records must not be reported as 113 scientifically validated questions. Even the 65 retained human/AI records have different evidence standards. The strict bank is expected to contain one eligible approved record after finalization; final export execution was still pending when this report was prepared.

## 5. Examples of demonstrated behavior

| Example | Finding |
|---|---|
| Allergy definition (Biology) | Saved explicit human approval, original PDF hash and chapter/topic evidence |
| Molarity at fixed composition (Chemistry) | AI-reviewed MCQ; only the volume-based option depends on temperature |
| Coulomb force ratio (Physics) | Changing one charge and distance by a factor of two yields 12 × 2 / 4 = 6 N |
| Bijective functions (Mathematics) | AI-reviewed MCQ: both injective and surjective |
| Gujarati gene flow | AI-reviewed source comparison supports changes in both populations |
| Incorrect false label for hormone-induced parthenocarpy | Identified and proposed repair, not automatically approved |
| Monohybrid genotypic ratio error | Incorrect 3:1 identified; correct heterozygote-cross genotype ratio is 1:2:1 |

## 6. Software and reproducibility evaluation

| Check | Result |
|---|---|
| Latest full pytest run | 10,635 passed, 1 skipped, 0 failed |
| Duration | 90.75 seconds |
| Dependency check | No broken requirements |
| V2.2 compatibility run | 35 passed |
| V2.4 standalone self-tests | Passed |
| Recovery plan / identity check | 737 baseline records, 48 proposals; passed |
| Local recovery PDF recheck | 48/48 accepted as recovery drafts |
| Local research collection integrity | 113 records verified |
| Live browser source preview / saved decision | Demonstrated |
| Final staged implementation whitespace check | Passed |
| Last confirmed commit | `bc4971e` |
| Final staged implementation | 11 files, 3,846 insertions before documentation |

The full pytest suite does not include exhaustive scientific assessment of the question bank. The V2.4 self-tests and recovery/retrieval checks were separate local executions. The review browser is single-user and local-only. The optional V2.3 assisted launcher required a CSP compatibility correction and is not a production interface.

## 7. Assignment assessment

| Requirement | Status |
|---|---|
| OCR cleaning and structured educational content | Implemented; formula/diagram and Gujarati coverage remain partial |
| Automated generation of multiple question types | Implemented and demonstrated across seven types |
| Validation of structure, provenance, language, scientific content and duplicates | Partial; integrity and review workflow demonstrated, scientific checks incomplete |
| Master validated bank of 500–1,000 questions | Not achieved |
| Question retrieval by metadata and practice mode | Demonstrated on research snapshot; not a certified exam generator |
| Reproducibility, testing and documentation | Code/tests/guides prepared; original datasets and review artifacts must accompany authorized reproduction |

## 8. Limitations and future work

1. The local 1.7B model sometimes invents answers, contradicts explanations or produces ambiguous options. No independent fresh-model scientific verification was run in V2.4.
2. Near-duplicate and source-ID checks do not establish semantic uniqueness. Source reuse inflated raw candidate counts. The AI-validated true/false subset is also skewed: 25 true and 1 false among 26.
3. Proposed chapter, topic, syllabus and difficulty/marks metadata are not fully independently verified. A correct source hash or literal text match does not prove answer correctness.
4. Gujarati OCR, complex mathematical notation, formulas and diagram/table-dependent content need further ground-truth evaluation. Hindi bulk coverage and other standards/boards were not demonstrated in this final collection.
5. No statistically representative expert evaluation or measured end-to-end scientific accuracy is available. Some remaining errors may also exist in the retained research records.
6. The recovery, machine validation and retrieval utilities are snapshot-specific; supporting arbitrary input corpora requires generalizing the rules, metadata sources and review schema. Fresh-machine reproduction and production-scale deployment have not been verified.

Recommended follow-up: expand distinct, source-verified passages, develop subject-specific calculation and answer-checking rules, obtain independent expert-reviewed evaluation sets, improve Gujarati OCR/notation handling, and validate the generalization of the pipeline before using the bank in real assessments.

## 9. Submission evidence

The detailed local evidence is retained in the V1/V2/V2.1 validation directories, the assisted review reports, `v21_decisions.json`, V2.4 machine validation results/summary, recovery plan/results/summary, combined collection and final terminal logs. See `FINAL_SUBMISSION_README.md` for paths and commands. Preserve the final export and actual Git commit/push logs after local completion. Only distribute source excerpts and original textbooks to authorized recipients.

**Conclusion:** a working and tested research prototype was delivered through the recorded checkpoint. Scientific validation remains incomplete and the validated-bank volume requirement is unmet. Final delivery should disclose these limitations rather than convert research drafts into artificial approvals.
