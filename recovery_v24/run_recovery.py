"""Additive recovery export. Does not edit existing candidates or approvals."""
import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from difflib import SequenceMatcher

BASE = Path("output/bulk_generation")
PLAN = Path(__file__).with_name("recovery_plan.json")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(obj):
    return hashlib.sha256(json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()


def norm(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()


def compact(s):
    return re.sub(r"\s+", "", norm(s.replace("\u00ad", "")))


def duplicate(a, b):
    a, b = norm(a).casefold(), norm(b).casefold()
    if a == b:
        return True
    if min(len(a),len(b)) < 35:
        return False
    x, y = set(re.findall(r"\w+",a)), set(re.findall(r"\w+",b))
    return (len(x & y)/max(1,len(x | y)) >= .85 and
            SequenceMatcher(None,a,b).ratio() >= .92)


def check_plan(records, plan):
    index = {r["candidate_id"]: r for r in records}
    require(len(index)==len(records)==737, "Unexpected baseline")
    for cid, r in index.items():
        require(r["candidate"]["candidate_id"]==cid, "Candidate identity mismatch")
        require(digest(r["candidate"])==r["candidate_digest"], "Candidate digest mismatch")
    prior = [r for r in records if r["status"] in ("ai_validated","rule_validated","human_approved")]
    require(len(prior)==65, "Unexpected retained baseline")
    used = {r["candidate"]["source"]["source_id"] for r in prior}
    stems = [(r["candidate"]["language"], r["candidate"]["question"]["question"]) for r in prior]
    require(plan["schema"]=="eduos.recovery_plan.1", "Unsupported plan schema")
    require(plan["count"]==len(plan["entries"])==48, "Unexpected plan length")
    for entry in plan["entries"]:
        r = index[entry["parent_candidate_id"]]
        c = r["candidate"]
        s = c["source"]
        require(r["status"] in ("review_required","correction_required"), "Parent not pending correction or review")
        require(entry["parent_candidate_digest"]==r["candidate_digest"], "Parent digest mismatch")
        require(entry["source_id"]==s["source_id"] and entry["source_span"]==s["span"] and entry["source_text"]==s["text"], "Source mismatch")
        require(r["checks"]["pdf_sha256_matched"] and r["checks"]["original_text_matched"], "Missing baseline source check")
        require(s["source_id"] not in used, "Repeated source passage")
        used.add(s["source_id"])
        require(c["language"]=="eng", "Unexpected language")
        q = entry["question"]
        require(set(q)=={"question","answer","explanation","options"}, "Question schema mismatch")
        require(all(isinstance(q[k],str) and q[k].strip() for k in ("question","answer","explanation")) and q["options"]==[], "Malformed question")
        require(entry["question_type"] in ("short_answer","true_false","numerical","fill_blank"), "Unsupported type")
        if entry["question_type"]=="true_false":
            require(q["answer"] in ("true","false"), "Invalid truth label")
        if entry["question_type"]=="fill_blank":
            require(len(re.findall(r"_{4,}",q["question"]))==1, "Invalid blank count")
        require(type(entry["marks"]) is int and entry["marks"]>0,"Invalid marks")
        require(entry["human_approved"] is False and entry["bank_eligible"] is False, "Invalid approval state")
        require(not any(lang==c["language"] and duplicate(stem,q["question"]) for lang,stem in stems),"Near-identical stem")
        stems.append((c["language"],q["question"]))
    return index,prior


@lru_cache(maxsize=None)
def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


@lru_cache(maxsize=4)
def reader(path):
    from pypdf import PdfReader
    return PdfReader(path)


@lru_cache(maxsize=128)
def page_text(path,page):
    pdf = reader(path)
    require(1<=page<=len(pdf.pages),"Page out of bounds")
    return pdf.pages[page-1].extract_text() or ""


def recheck(entry,files):
    span = entry["source_span"]
    for path in files.get(span["source_filename"],[]):
        if file_hash(path)!=span["source_sha256"]:
            continue
        text=compact(entry["source_text"])
        if text and text in compact(page_text(path,span["page_number"])):
            return True,"Original PDF hash and extracted text matched"
        return False,"Original page text mismatch"
    return False,"Original PDF unavailable or hash changed"


def write_json(path,obj):
    with path.open("x",encoding="utf-8") as f:
        json.dump(obj,f,ensure_ascii=False,indent=2)


def run(args):
    records=read(args.results)
    plan=read(args.plan)
    index,prior=check_plan(records,plan)
    print(f"Integrity checks passed: {len(records)} baseline records, {len(plan['entries'])} recovery proposals.")
    if args.check_only:
        print("Check-only: original PDF recheck not performed.")
        return
    require(not args.output.exists(),"Output directory exists; choose a new one.")
    files=defaultdict(list)
    for root in args.pdf_root or [Path("input_pdfs/bulk_expansion"),Path("input_pdfs/bulk_pilot")]:
        for path in root.rglob("*.pdf"):
            files[path.name].append(path)
    accepted=[]; deferred=[]
    for entry in plan["entries"]:
        try:
            ok,note=recheck(entry,files)
        except Exception as exc:
            ok,note=False,str(exc)[:200]
        row=dict(entry)
        row.update(recovery_id=digest(entry),status="ai_text_reviewed_recovery" if ok else "review_required",original_pdf_text_rechecked=ok,recheck_evidence=note)
        (accepted if ok else deferred).append(row)
    # No original record is modified or given a new status.
    combined=[{"record_kind":"original_retained","record":r} for r in prior]
    combined.extend({"record_kind":"recovered_text_reviewed_draft","record":r} for r in accepted)
    summary={"baseline_human_approved":sum(r["status"]=="human_approved" for r in prior),
             "baseline_machine_validated":sum(r["status"]!="human_approved" for r in prior),
             "recovery_proposals":len(plan["entries"]),
             "recovered_text_reviewed_drafts":len(accepted),
             "deferred":len(deferred),
             "combined_research_collection":len(combined),
             "new_human_approvals":0,
             "recovery_by_subject":dict(Counter(r["proposed_metadata"]["subject"] for r in accepted)),
             "limitations":["Recovery content is AI reviewed against extracted passages; new visual comparison and independent expert review are not claimed.","Metadata is proposed, not verified.","The combined research collection is not an approved question bank."]}
    args.output.mkdir(parents=True,exist_ok=False)
    write_json(args.output/"recovered_text_reviewed_drafts.json",accepted)
    write_json(args.output/"deferred_recovery_proposals.json",deferred)
    write_json(args.output/"combined_research_collection.json",combined)
    write_json(args.output/"recovery_summary.json",summary)
    with (args.output/"recovered_study.txt").open("x",encoding="utf-8") as f:
        f.write("AI TEXT-REVIEWED RECOVERY DRAFTS - NOT HUMAN APPROVED\n\n")
        for i,r in enumerate(accepted,1):
            q=r["question"]; m=r["proposed_metadata"]; s=r["source_span"]
            f.write(f"{i}. {m['subject']} | {r['question_type']} | {r['marks']} marks\nChapter (proposed): {m['chapter_name']}\nTopic (proposed): {m['topic']}\nQuestion: {q['question']}\nAnswer: {q['answer']}\nExplanation: {q['explanation']}\nSource: {s['source_filename']}, physical page {s['page_number']}\n\n")
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results",type=Path,default=BASE/"machine_validation_v24/machine_validation_results.json")
    p.add_argument("--plan",type=Path,default=PLAN)
    p.add_argument("--output",type=Path,default=BASE/"recovery_v24")
    p.add_argument("--pdf-root",type=Path,action="append")
    p.add_argument("--check-only",action="store_true")
    run(p.parse_args())
