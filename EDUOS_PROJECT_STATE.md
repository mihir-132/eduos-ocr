\# EduOS Project State



Last updated: 2026-12-23

Project: EduOS OCR and Bulk Question Generation

Developer: Mihir Chauhan



\## 1. Repository



\- Repository: https://github.com/mihir-132/eduos-ocr

\- Local root: D:\\Ahello\\eduos-ocr

\- Stable branch: main

\- Development branch: feature/bulk-question-generation

\- Baseline commit: 13883ca

\- Baseline ID: EDUOS-BASELINE-001



\## 2. Verified Regression Baseline



\- Python: 3.12.10

\- Tests passed: 10401

\- Tests failed: 0

\- Tests skipped: 1

\- Latest test duration: 52.26 seconds

\- Skip reason: Symbolic link creation is unavailable.

\- Tracked working tree: Clean at baseline

\- OCR languages verified: eng, hin, guj

\- Dependency conflicts: None reported



\## 3. Existing Capabilities



\- Native PDF text extraction

\- Scanned PDF and image OCR

\- Multilingual language detection

\- English, Hindi and Gujarati OCR

\- Text normalization

\- Rule-based question generation

\- Question quality validation

\- Scientific OCR correction

\- Auditable correction application

\- Source filename, SHA-256 and page tracking

\- Bilingual reference dataset infrastructure

\- Reference dataset validation

\- Review dashboard

\- Regression and reproducibility testing



Existing capabilities must be preserved unless a

verified improvement justifies modification.



\## 4. Current Assignment



EduOS Bulk Question Generation



\### Task 1: Data Cleaning and Structuring



\- Clean existing OCR output.

\- Preserve original meaning and source references.

\- Classify board, standard, medium and subject.

\- Identify chapters and topics.

\- Preserve formulas, tables and scientific notation.

\- Record unresolved OCR issues.

\- Produce structured UTF-8 JSON content.



\### Task 2: AI-Based Question Generation



\- Implement an LLM-based batch generation pipeline.

\- Generate source-grounded questions and answers.

\- Generate explanations and worked solutions.

\- Support multiple educational question types.

\- Record model and prompt configuration.

\- Support resumable batch execution.



\### Task 3: Validation and Classification



\- Validate question structure and answer correctness.

\- Verify source grounding and syllabus relevance.

\- Validate multilingual quality.

\- Detect exact and semantic duplicates.

\- Classify difficulty, marks and question type.

\- Preserve review and approval safeguards.



\### Task 4: Master Question Bank



\- Store validated questions in UTF-8 JSON.

\- Preserve question identity and source provenance.

\- Support filtering and retrieval.

\- Support practice sets, chapter tests and papers.

\- Report approved, rejected and pending questions.



\## 5. Assignment Scope



\- Standards: 9, 10, 11 and 12

\- Languages: English, Gujarati and Hindi

\- Boards: According to verified source materials

\- Subjects: According to available materials

\- Required pilot: 500-1000 validated questions

\- Evaluation inputs and targets must be shared

&#x20; between both interns.



\## 6. Educational Dataset



Shared Google Drive folder:

https://drive.google.com/drive/folders/1Z4PY93HF9kQh7LU0vbKefNLTFZFdiSNv



Metadata inventory:

\- Total files: 2513

\- PDF files: 2075

\- Other files: 438

\- Approximate size: 22.12 GB

\- Board-medium collections: 12



Inventory completed at metadata level.

Content quality and curriculum alignment require

separate verification.



Do not download the entire dataset unnecessarily.

Do not modify or delete original Drive resources.



\## 7. Hardware Baseline



\- CPU: AMD Ryzen 7 7435HS

\- Physical cores: 8

\- Logical processors: 16

\- GPU: NVIDIA RTX 3050 Laptop GPU

\- Dedicated VRAM: 4 GiB

\- NVIDIA driver: 566.36

\- CUDA driver compatibility: 12.7

\- Installed RAM: 15.82 GiB

\- Available RAM at inspection: 7.93 GiB

\- C drive free space: 18.86 GiB

\- D drive free space: 125.98 GiB



Ollama was not found on PATH.

No LLM runtime or model has been installed

as part of this assignment.



\## 8. Approved Development Approach



\- Extend the existing repository.

\- Preserve the existing virtual environment.

\- Maintain backward compatibility.

\- Prefer free and locally executable technologies.

\- Initial paid API budget: Zero.

\- Use a model-independent generation interface.

\- Evaluate local quantized LLMs.

\- Store model files on the D drive.

\- Use selective educational document retrieval.

\- Preserve independent benchmark datasets.

\- Prevent benchmark contamination.

\- Never automatically promote generated drafts

&#x20; into verified reference data.



\## 9. Proposed Pilot Configuration



Development pilot:

\- Target: 48 generated question drafts

\- Standard: 12

\- Subjects: Chemistry, Physics, Biology, Mathematics

\- Languages: English, Gujarati and Hindi

\- Language coverage depends on verified sources.



Proposed chapters:

\- Chemistry: Alcohols, Phenols and Ethers

\- Physics: Current Electricity

\- Biology: Molecular Basis of Inheritance

\- Mathematics: Matrices



Full assignment pilot:

\- Target: 750 validated questions

\- MCQ: 150

\- Fill-in-the-blanks: 75

\- True or false: 75

\- Short-answer: 150

\- Long-answer: 75

\- Numerical: 100

\- Application-based: 125



These targets are approved internal proposals.

Exact source files, curriculum alignment and

agreement with the other intern remain pending.



\## 10. Model Evaluation Plan



Candidate models:

\- Qwen3 1.7B

\- Qwen3 4B

\- Gemma 3 4B

\- Qwen2.5 7B, subject to feasibility



Proposed runtime: Ollama

Proposed model directory:

D:\\Ahello\\ai\_models\\ollama



Initial configuration:

\- Quantization: 4-bit

\- Concurrent models: 1

\- Concurrent requests: 1

\- Initial context window: 4096 tokens



Final model selection requires measured results.



\## 11. Required Deliverables



\- generated\_questions.json

\- validated\_question\_bank.json

\- Validation report

\- Input dataset inventory

\- Model configuration

\- Prompt configuration

\- Language-wise statistics

\- Subject-wise statistics

\- Question-type statistics

\- Approval status counts

\- Duplicate counts

\- Accuracy evaluation

\- Unresolved OCR issues

\- Manual review examples

\- Generation time and cost evaluation

\- README and execution instructions

\- Pinned dependencies

\- Test results

\- Repository link and final commit ID



Preserve original OCR deliverables.



\## 12. Main Assignment Workline



\- \[x] Understand new assignment

\- \[ ] Finalize required materials

\- \[x] Inspect existing EduOS project

\- \[ ] Finalize implementation architecture

\- \[ ] Structure OCR content

\- \[ ] Select and evaluate LLM

\- \[ ] Implement automated generation

\- \[ ] Implement validation

\- \[ ] Implement master question bank

\- \[ ] Run development pilot

\- \[ ] Run full assignment pilot

\- \[ ] Final evaluation and submission



\## 13. Current Implementation Checkpoint



Phase 5A: Development Safety



\- \[x] Verify repository baseline

\- \[x] Verify regression baseline

\- \[x] Verify hardware and dependencies

\- \[x] Create development branch

\- \[x] Verify branch and commit

\- \[x] Create and verify project state file

\- \[x] Extend targeted Git ignore rules

\- \[ ] Commit development safety checkpoint



\## 14. Pending Clarifications



\- Exact common evaluation OCR files

\- Agreement with Rehaan on pilot selection

\- Verified chapter and syllabus alignment

\- Available Hindi source coverage

\- Supervisor model restrictions

\- Final submission deadline

\- Final educational approval criteria



No new bulk generation functionality has been

implemented yet.



\## 15. Development Rules



\- Do not replace working modules unnecessarily.

\- Add targeted tests for new functionality.

\- Run regression tests after implementation.

\- Preserve existing source and answer provenance.

\- Keep credentials outside version control.

\- Do not commit temporary model or cache files.

\- Do not delete existing untracked project files.

\- Commit verified milestones independently.

\- Obtain approval before implementing additional

&#x20; recommendations.

\- Update this file after major milestones.

