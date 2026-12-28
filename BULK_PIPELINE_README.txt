EduOS consolidated bulk generation v1.0
=====================================
Install from an extracted package using python install_bulk.py REPO_ROOT.
No additional dependencies; no existing files are overwritten.
Run from the repo root with the existing virtual environment.

prepare: inventories PDF files and hashes bytes, classifies known filename
patterns, extracts via the existing CLI, cleans conservatively, samples exact
single-page spans, and caches finished books. Gujarati Biology is explicitly
classified as a textbook. Chapter and board metadata are provisional until
reviewed. Native-text first (never); auto OCR in a separate preparation
output if needed. Source screening is heuristic, not source approval.

 generate: fixes a generation plan in SQLite, checkpoints every request, and
 exports results.json and summary.json. Repeat the same arguments to resume.
 --limit is the number of requests processed during this invocation, not
 total questions. A paused transport failure needs operator inspection and
 explicit --resume-paused. Failed requests are retained, not silently retried.
 Plan, code or input changes require a new generation output directory.
 The existing qwen3:1.7b model and digest are retained. Fill blanks only use
 supported exact English definition endings. Numerical rules remain narrow;
 unsupported requests are recorded. Application questions from LLM are
 conceptual. Long answers and T/F balance still require human review.

 validate: screen drafts, optionally import original pilot textbook records
 from validation_v2 and re-check them against their original pages/blocks.
 Use a new output directory each time. The draft exports include TXT study,
 exam and answer key, UTF-8 CSV, HTML with local filters. Drafts include
 rejected records labelled as such, to facilitate review. Approved exports
 include only explicitly approved textbook candidates. Benchmark records
 are excluded. HTML hide-answer mode is a viewing aid, not exam security;
 use exam.txt for a separate answer-free file.

 Review: use review_queue.json, not preliminary recommendations, for actual
 decisions. Approval requires matching candidate digest, all eight checks,
 reviewer and evidence, PDF comparison, board confirmation and resolved
 chapter/topic metadata. Do not approve without independent educational
 verification. Replacement questions require a fresh candidate and review;
 edits to existing candidate envelopes invalidate the digest. Similarity is
 textual, not a semantic guarantee. No automatic approvals. No claim of
 500 validated questions until actual bank records meet that count.

 query: retrieve approved JSON by subject, language, chapter and type.

 Offline checks use fake model responses; actual laptop extraction/Ollama
 behavior, especially full Gujarati books, must be verified locally.
