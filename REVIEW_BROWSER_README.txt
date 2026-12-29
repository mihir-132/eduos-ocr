EduOS V2.2 - Local scientific review workspace
===============================================
This additive package uses the existing V2.1 candidate, review and bank formats.
No question generation, new OCR or model downloads are performed. Requires the
existing Python environment with pypdfium2, Pillow, pypdf and pytest for tests.

Install from the activated repository environment (Windows CMD):
  python "D:\Ahello\eduos_review_v22\install_review_v22.py" .

Launch:
  python -X utf8 run_review_browser.py --validation output/bulk_generation/bulk_validation_v21 --decisions output/bulk_generation/v21_decisions.json --reviewer "Mihir Chauhan" --pdf-root input_pdfs/bulk_expansion --pdf-root input_pdfs/bulk_pilot --export-root output/bulk_generation/final_review_exports

Keep terminal open; browser normally opens automatically. Open
http://127.0.0.1:8765/ manually if necessary. Use --port 8766 if port occupied.
--no-open suppresses automatic browser launch. Add --pdf-root for each distinct
source directory if the original PDF was stored elsewhere. If a specified root
is absent, omit it and add the correct location; approval requires a matching
original, and multiple identical source copies are treated as ambiguous.
Use Ctrl+C in the terminal to stop. Do not run the V2.1 terminal review or edit
review files manually while the browser server is running. A lock prevents two
V2.2 servers using the same decisions file. If a crash leaves a lock, verify no
server is running before removing the .browser.lock file.

Default view: pending new-rule and priority candidates. Filter by review group,
subject, language, question type, decision and search. Previous/Next and Skip
navigate without approval. Alt+Left, Alt+Right, Alt+S navigate. Unsubmitted form
entries are not saved when navigating. Confirm the PDF page and source, check
each of the eight items, confirm board/standard/medium/subject, verify chapter
and topic, and record concrete evidence. A PDF preview is mandatory. Every
approval rechecks the original SHA-256 and uses V2.1's approval function.
Exact duplicate approved stems are refused; near/semantic duplicates need
human judgment. Existing decisions can be changed only after confirmation.

Correction proposals are saved to v21_decisions_corrections.json, separate from
v21_decisions.json. They are drafts and require separate candidate reconstruction,
source validation and individual review before approval. The original cannot be
approved through V2.2 while a correction proposal exists. Structurally rejected
candidates cannot be approved. No approve-all, no automatic positive decisions.

Export approved creates a new timestamped directory under --export-root with
validated_question_bank.json, summary.json, approved_exports/questions.csv,
questions.html, study.txt, exam.txt and answer_key.txt. PDF hashes for approved
records are rechecked. Existing V2.1 decisions remain compatible with its CLI
finalize. Generated files stay local; the HTTP server binds only to 127.0.0.1.
The session requires same-origin JSON requests and a per-session token. This is
not a multi-user service or a security boundary against local file modification.

Testing: unit and HTTP integration tests include synthetic approvals only;
actual textbook pilot used for read-only PDF rendering. Scientific review and
Windows browser smoke test remain the user's responsibility.
