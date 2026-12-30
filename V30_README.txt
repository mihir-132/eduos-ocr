EDUOS V3.0 FINAL — universal PDF-to-draft-bank launcher

INSTALL: Extract the four files at ZIP root directly into the existing EduOS
repository (the directory containing eduos_ocr). No files from earlier versions
are replaced, no new packages are required. Keep your active virtual environment.
Run: python -m unittest -v test_eduos_v30
Run: python run_eduos.py --help

ANY PDF DIRECTORY:
python -X utf8 run_eduos.py --input input_pdfs/full_demo_v28 --output output/v30_final --limit 100 --answer-limit 30
start "" "output\v30_final\index.html"

For the current Chemistry demo only, optional metadata is provided in
chemistry_demo_metadata.json. Check that the answer supplements correspond to
the named chapter PDFs and are the same edition before using the manifest.
python -X utf8 run_eduos.py --input input_pdfs/full_demo_v28 --output output/v30_final --metadata chemistry_demo_metadata.json --limit 100 --answer-limit 30

Use the SAME input, output, OCR settings and metadata on reruns. The --limit and
--answer-limit values are NEW requests per invocation, not total desired questions.
Use --limit 0 --answer-limit 0 --no-llm for extraction/recovery only. If you
already have LLM proposals cached they remain in the collection.
When increasing limits, use a new invocation with the same output. Completed
model attempts (including rejected responses) are checkpointed; only new requests
are attempted. A changed PDF set or settings requires a fresh output directory.
Do not run multiple processes into the same output. Ctrl+C: completed per-PDF
extraction and completed model requests persist; the unfinished book may restart.
Re-run the same command to produce updated exports.
If Ollama is offline, extraction still runs and exports existing drafts. Read
summary.json for llm_status; start Ollama and rerun the same command to continue.

Arbitrary PDF filenames are accepted, regardless of curriculum, subject or board.
Unknown metadata is retained as unknown; language identification uses supported
scripts (eng, guj, hin), not a reliable multilingual semantic classifier.
Use --language eng/guj/hin only if all PDFs share that language. For mixed folders,
keep auto or optionally set per-file language in JSON metadata.

GENERAL OPTIONAL METADATA:
{
  "my_book.pdf": {"title":"Book title","subject":"Subject","language":"eng"},
  "key.pdf": {"role":"answer_key","language":"eng","answer_for":["my_book.pdf"]},
  "preface.pdf": {"role":"supplement"}
}
Filenames are relative to --input. Explicit answer_for associations are required
for safe cross-document answer matching; same-book numbered answer sections
can be matched automatically. No subject or filename is required for ingestion.
The included Chemistry manifest is an optional example, not a classifier.

OUTPUT:
index.html (offline searchable combined draft collection)
question_bank.json / questions.csv (all records, including unresolved)
approved_question_bank.json (empty by design, no human review performed)
summary.json / document_audit.json (counts, failures, uncertainty)
books/<SHA>/pages_cache.json (verified original text cache)
llm_checkpoint.json (when model available)

LIMITATIONS: heuristic exercise/answer boundaries, not a full layout or exam
paper parser. Formula, visual, answer-key and duplicate risks are flagged.
No automatic table/diagram reconstruction, full semantic validation or automatic
approval. Existing and new question records are drafts; source quotes are not
proof of scientific correctness. Generation is one short-answer candidate per
eligible passage; older multi-type generators remain unchanged. The legacy
deterministic energy-unit solver is used if V2.8 is installed; literal definition
generation is narrowly supported. Unsupported books/languages or missing context
can yield few or no questions; inspect audit. OCR speed depends on input.
No model downloads or paid APIs. Optional local Ollama at 127.0.0.1:11434.
