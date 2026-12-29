EduOS V2.4 recovery add-on

This package contains 48 specific AI content-reviewed rewrites: 39 from the
correction/pending repair queue and 9 from other pending candidate groups.
Each uses a distinct source passage not already represented by the 65 retained
baseline candidates. This is not proof of distinct educational concepts.

Extract into D:\Ahello\eduos_v24_recovery. Run from D:\Ahello\eduos-ocr
with the existing virtual environment active:

python -X utf8 "D:\Ahello\eduos_v24_recovery\run_recovery.py" --check-only
python -X utf8 "D:\Ahello\eduos_v24_recovery\run_recovery.py"

The first command checks the actual 737 candidate records, hashes, source
references and the recovery plan. The second also rechecks the original PDF
hash and embedded page text using the existing pypdf installation, and creates
a separate output/bulk_generation/recovery_v24 directory. Existing outputs are
not overwritten. If rerunning, use --output with a fresh path.

No human approvals are created. Existing question objects, source spans,
validation statuses and decision files remain unchanged. Recovered records
have separate recovery IDs and are not native approved candidate records.
The combined research collection is for evaluation only. Metadata remains
proposed. Scientific content was reviewed against extracted source text,
not by a qualified human expert or a fresh visual PDF comparison.
Original PDF recheck on the user's laptop is pending.

Testing completed here: Python syntax, full uploaded baseline and plan
integrity, and negative tests for changed digest, changed source and duplicate
source. Actual local PDF recheck has not been executed here.
