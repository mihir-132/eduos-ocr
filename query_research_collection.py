"""Read-only verification and retrieval for the EduOS research collection."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

BASE = Path("output/bulk_generation")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False,
        sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(base):
    baseline = read(base / "machine_validation_v24/machine_validation_results.json")
    recovery = read(base / "recovery_v24/recovered_text_reviewed_drafts.json")
    combined = read(base / "recovery_v24/combined_research_collection.json")
    index = {r["candidate_id"]: r for r in baseline}
    require(len(index) == len(baseline) == 737, "Unexpected baseline count")
    for cid, r in index.items():
        require(r["candidate"]["candidate_id"] == cid and
                digest(r["candidate"]) == r["candidate_digest"],
                "Baseline identity or digest mismatch")
    prior = [r for r in baseline if r["status"] in
             {"human_approved", "ai_validated", "rule_validated"}]
    require(len(prior) == 65 and len(recovery) == 48, "Unexpected retained counts")
    expected = [{"record_kind": "original_retained", "record": r} for r in prior]
    expected += [{"record_kind": "recovered_text_reviewed_draft", "record": r}
                 for r in recovery]
    require(combined == expected, "Combined collection does not match inputs")
    used = {r["candidate"]["source"]["source_id"] for r in prior}
    ids = {r["candidate_id"] for r in prior}
    rows = []
    for r in prior:
        c = r["candidate"]
        m = dict(r["proposed_metadata"])
        if r["status"] == "human_approved":
            d = r["human_decision"]
            require(d["decision"] == "approved" and d["candidate_digest"] == r["candidate_digest"],
                    "Human decision mismatch")
            m.update({k: d[k] for k in ("chapter_number", "chapter_name", "topic")})
        else:
            require(r["machine_bank_eligible"] is True and
                    r["formal_human_approval"] is False, "Invalid machine review state")
        rows.append(dict(id=r["candidate_id"], status=r["status"], metadata=m,
                         language=c["language"], question_type=c["question_type"],
                         difficulty=c["difficulty"], marks=c["marks"],
                         question=c["question"], source_span=c["source"]["span"]))
    for r in recovery:
        parent = index[r["parent_candidate_id"]]
        source = parent["candidate"]["source"]
        require(r["parent_candidate_digest"] == parent["candidate_digest"] and
                r["source_id"] == source["source_id"] and
                r["source_span"] == source["span"] and r["source_text"] == source["text"],
                "Recovery source link mismatch")
        entry = {k: v for k, v in r.items() if k not in
                 {"recovery_id", "status", "original_pdf_text_rechecked", "recheck_evidence"}}
        require(digest(entry) == r["recovery_id"], "Recovery digest mismatch")
        require(r["status"] == "ai_text_reviewed_recovery" and
                r["original_pdf_text_rechecked"] is True and
                r["human_approved"] is False and r["bank_eligible"] is False,
                "Recovery state mismatch")
        require(r["source_id"] not in used and r["recovery_id"] not in ids,
                "Repeated recovery source or ID")
        used.add(r["source_id"])
        ids.add(r["recovery_id"])
        rows.append(dict(id=r["recovery_id"], status=r["status"],
                         metadata=r["proposed_metadata"], language=parent["candidate"]["language"],
                         question_type=r["question_type"], difficulty=r["difficulty"],
                         marks=r["marks"], question=r["question"], source_span=r["source_span"]))
    require(len(rows) == len(ids) == 113, "Unexpected combined count")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path, default=BASE)
    p.add_argument("--verify", action="store_true")
    for field in ("board", "subject", "language", "chapter", "topic", "type", "difficulty", "status"):
        p.add_argument("--" + field)
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--hide-answers", action="store_true")
    a = p.parse_args()
    rows = load(a.base)
    print("RESEARCH COLLECTION - NOT A FULLY APPROVED BANK")
    print("Integrity verified:", len(rows), "records")
    print("Statuses:", dict(Counter(r["status"] for r in rows)))
    print("Subjects:", dict(Counter(r["metadata"]["subject"] for r in rows)))
    if a.verify:
        return
    require(a.limit >= 0, "Limit must be non-negative")
    matches = []
    for r in rows:
        m = r["metadata"]
        fields = {"board": m.get("board"), "subject": m.get("subject"),
                  "language": r["language"], "chapter": m.get("chapter_name"),
                  "topic": m.get("topic"), "type": r["question_type"],
                  "difficulty": r["difficulty"], "status": r["status"]}
        if all(getattr(a,k) is None or getattr(a,k).casefold() in str(v).casefold()
               for k,v in fields.items()):
            matches.append(r)
    print("Matching:", len(matches))
    for i,r in enumerate(matches[:a.limit],1):
        q=r["question"]; m=r["metadata"]; s=r["source_span"]
        print(f"\n{i}. {m['subject']} | {r['status']} | {r['marks']} marks")
        print(f"Chapter: {m.get('chapter_name')} | Topic: {m.get('topic')}")
        print(q["question"])
        for j,o in enumerate(q["options"]):
            print(f"{chr(65+j)}. {o}")
        if not a.hide_answers:
            print("Answer:",q["answer"])
            print("Explanation:",q["explanation"])
        print(f"Source: {s['source_filename']}, physical page {s['page_number']}")

if __name__ == "__main__":
    main()
