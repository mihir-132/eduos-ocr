"""EduOS V2.8: source-preserving answer recovery for NCERT XI Physics.
No dependencies beyond Python. All results remain draft/review-only.
"""
import argparse
import collections
import copy
import hashlib
import html
import json
import re
import time
from decimal import Decimal, localcontext
from pathlib import Path

VERSION = "2.8-answer-recovery"
PARTS = {"keph1an.pdf": (1, 7), "keph2an.pdf": (8, 14)}
HEADER = re.compile(r"^(?:\d+\s*PHYSICS|PHYSICS\s*\d+|ANSWERS(?:\s*\d+)?|\d+\s*ANSWERS|Reprint\s+\d{4}[-–]\d{2})$", re.I)
CHAPTER = re.compile(r"^Chapter\s+(\d+)\s*$", re.I)
MARKER = re.compile(r"^([1-9]\d?\.[1-9]\d?)(?:[ \t]+|$)")
JOINT = re.compile(r"^(\d{1,2}\.\d{1,2})\s+and\s+(\d{1,2}\.\d{1,2})\s+", re.I)
STOP = re.compile(r"^(?:NOTES|BIBLIOGRAPHY|INDEX)\s*$", re.I)
def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def basename(s):
    return s.replace("\\","/").rsplit("/",1)[-1].lower()
def atomic(path, obj):
    path=Path(path)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    tmp.replace(path)
def index_answers(pages):
    """Exact extracted-text offsets, not PDF coordinates. Never fix a number silently."""
    groups=collections.defaultdict(list)
    for p in pages:
        name=basename(p["source_filename"])
        if name in PARTS:
            if p.get("language")!="eng" or not re.fullmatch(r"[0-9a-f]{64}",p["sha256"]):
                raise ValueError("Invalid answer source metadata")
            groups[name].append(p)
    entries=collections.defaultdict(list); anomalies=[]
    for name, ps in sorted(groups.items()):
        if len({p["sha256"] for p in ps})!=1 or len({p["page_number"] for p in ps})!=len(ps):
            raise ValueError("Ambiguous answer supplement: "+name)
        lo,hi=PARTS[name]; chapter=None; current=None; previous=0
        def flush():
            nonlocal current
            if current:
                current["text"]="\n".join(s["text"] for s in current["spans"])
                if current["text"].strip():
                    if current["status"]=="candidate":
                        entries[current["number"]].append(current)
                    else:
                        anomalies.append(current)
                current=None
        for p in sorted(ps,key=lambda p:p["page_number"]):
            t=p["text"]; off=0
            for line in t.splitlines(keepends=True):
                raw=line.rstrip("\r\n"); s=raw.strip()
                start=off+len(raw)-len(raw.lstrip()); off+=len(line)
                if not s or HEADER.fullmatch(s): continue
                if STOP.fullmatch(s):
                    flush(); chapter=None; break
                h=CHAPTER.fullmatch(s)
                if h:
                    flush(); chapter=int(h[1]); previous=0
                    if not lo<=chapter<=hi: raise ValueError("Unexpected chapter in "+name)
                    continue
                if chapter is None: continue
                j=JOINT.match(s); m=MARKER.match(s)
                if j or m:
                    flush()
                    number=(j or m)[1]; cn,idx=map(int,number.split("."))
                    status="candidate"
                    if j: status="shared_answer_requires_review"
                    elif cn!=chapter: status="chapter_number_mismatch"
                    elif idx<=previous: status="nonmonotonic_number"
                    if cn==chapter: previous=max(previous,idx)
                    current=dict(number=number,chapter=chapter,status=status,source_filename=p["source_filename"],source_sha256=p["sha256"],spans=[],joint_number=j[2] if j else None)
                    delta=(j or m).end()
                    start+=delta; s=s[delta:].strip()
                if current and s:
                    end=start+len(s)
                    # Strip leading spaces introduced by a marker, while retaining exact offsets.
                    if t[start:end]!=s:
                        start=t.find(s,start,off); end=start+len(s)
                    if start<0 or t[start:end]!=s: raise ValueError("Answer span mismatch")
                    current["spans"].append(dict(page_number=p["page_number"],start=start,end=end,text=s,page_text_sha256=hashlib.sha256(t.encode()).hexdigest()))
        flush()
    return dict(entries), anomalies
def question_scope(r):
    m=r["metadata"]; n=r["number"]; ch=m.get("chapter_number")
    if r["kind"]!="exercise": return "worked_example_not_exercise"
    if (m.get("board"),m.get("standard"),m.get("subject"),m.get("language"),m.get("medium"))!=("CBSE",11,"Physics","eng","English"):
        return "no_matching_language_or_curriculum_key"
    if not re.fullmatch(r"\d{1,2}\.\d{1,2}",n): return "invalid_exercise_number"
    if type(ch)!=int or not 1<=ch<=14 or int(n.split(".")[0])!=ch: return "chapter_mismatch"
    part=1 if ch<=7 else 2
    if m.get("part")!=part or basename(r["source_filename"])!=f"keph{part}{ch if part==1 else ch-7:02d}.pdf":
        return "source_identity_mismatch"
    if len(r["question"])>2000: return "long_question_boundary_review"
    if not r["question"].strip(): return "empty_question"
    return None
def deterministic(r):
    """Narrow, self-contained patterns; abstain on all unsupported questions.
    No generic numerical guessing or equation execution.
    """
    if r["metadata"].get("language")!="eng": return None
    t=" ".join(r["question"].split())
    if "calorie is a unit of heat" in t and "unit of mass equals α" in t and "unit of length equals β" in t and "unit of time is γ" in t and "4.2 J" in t and "Show that a calorie" in t:
        return ("4.2 α⁻¹ β⁻² γ² in the new energy unit.",
                "Energy has dimensions M L² T⁻². One new energy unit equals αβ²γ⁻² J. Dividing 4.2 J by this unit gives the requested magnitude.","energy_unit_scaling")
    return None
def recover(records,pages):
    if not records or len({r["record_id"] for r in records})!=len(records): raise ValueError("Empty input or duplicate record IDs")
    if any(r.get("bank_eligible") is not False or r.get("scientific_correctness_verified") is not False for r in records):
        raise ValueError("Expected unapproved extraction records")
    keys,anomalies=index_answers(pages)
    counts=collections.Counter((r["source_filename"],r["kind"],r["number"]) for r in records)
    result=[]; reasons=collections.Counter()
    for r in records:
        x=copy.deepcopy(r); x["original_record_sha256"]=digest(r)
        x["answer_recovery_version"]=VERSION
        x["answer_status"]="existing_answer_review" if r.get("answer") else "unresolved"
        x["answer_source_reference"]=None
        x["answer_explanation"]=None
        x["recovery_flags"]=[]
        reason=question_scope(r)
        if counts[(r["source_filename"],r["kind"],r["number"])]>1:
            x["recovery_flags"].append("duplicate_number_review")
            reason="ambiguous_question_number"
        if not r.get("answer"):
            if reason is None:
                options=keys.get(r["number"],[])
                if len(options)==1:
                    k=options[0]
                    x["answer"]=k["text"]
                    x["answer_origin"]="textbook_answer_key"
                    x["answer_status"]="key_matched_review"
                    x["answer_source_reference"]=copy.deepcopy(k)
                    x["recovery_flags"].append("answer_key_edition_and_content_review")
                    # All key entries may contain compressed, damaged, or partial answers.
                    if re.search(r"\bhint\b",x["answer"],re.I): x["recovery_flags"].append("hint_not_full_solution")
                    qs=set(re.findall(r"\(([a-z])\)",r["question"],re.I))
                    ans=set(re.findall(r"\(([a-z])\)",x["answer"],re.I))
                    if len(qs)>1 and not qs<=ans: x["recovery_flags"].append("subpart_coverage_review")
                    if re.search(r"\d|[=×πρ√]",x["answer"]): x["recovery_flags"].append("answer_notation_review")
                elif len(options)>1: reason="ambiguous_answer_key"
                else:
                    solved=deterministic(r)
                    if solved:
                        x["answer"],x["answer_explanation"],rule=solved
                        x["answer_origin"]="deterministic_solver"
                        x["answer_status"]="calculated_review"
                        x["solver_rule"]=rule
                    else: reason="answer_not_in_key"
            if not x.get("answer"):
                x["unresolved_reason"]=reason or "unresolved"
                reasons[x["unresolved_reason"]]+=1
        x["bank_eligible"]=False; x["scientific_correctness_verified"]=False
        x["original_flags"]=list(r["flags"])
        if x.get("answer"):
            x["flags"]=[f for f in x["flags"] if f!="answer_unresolved"]
        # Original source spans and original flags remain available for audit.
        result.append(x)
    summary=dict(total=len(result),original_answers=sum(bool(r.get("answer")) for r in records),key_matches=sum(r["answer_status"]=="key_matched_review" for r in result),
        calculated=sum(r["answer_status"]=="calculated_review" for r in result),answers_available=sum(bool(r.get("answer")) for r in result),
        unresolved=sum(not r.get("answer") for r in result),bank_eligible=0,key_entries=sum(map(len,keys.values())),key_anomalies=len(anomalies),
        unresolved_reasons=dict(reasons),by_language={l:dict(total=sum(r["metadata"]["language"]==l for r in result),answers=sum(r["metadata"]["language"]==l and bool(r.get("answer")) for r in result)) for l in sorted({r["metadata"]["language"] for r in result})})
    return result,summary,anomalies
def export(out,records,summary,anomalies,manifest):
    out.mkdir(parents=True,exist_ok=True)
    atomic(out/"questions_with_answers.json",records)
    atomic(out/"unresolved_questions.json",[r for r in records if not r.get("answer")])
    atomic(out/"answer_key_anomalies.json",anomalies)
    atomic(out/"summary.json",summary)
    atomic(out/"manifest.json",manifest)
    def e(v): return html.escape(str(v))
    cards=[]
    for r in records:
        ref=r.get("answer_source_reference")
        source=(f'{ref["source_filename"]}, PDF pages '+", ".join(map(str,sorted({s["page_number"] for s in ref["spans"]})))) if ref else r["answer_origin"]
        answer=e(r.get("answer") or "Unresolved")
        cards.append(f'<article data-lang="{e(r["metadata"]["language"])}" data-state="{e(r["answer_status"])}"><small>{e(r["source_filename"])} · {e(r["kind"])} {e(r["number"])} · {e(r["answer_status"])}</small><p>{e(r["question"])}</p><details><summary>Answer / evidence</summary><p>{answer}</p><p>{e(r.get("answer_explanation") or "")}</p><small>{e(source)}<br>Flags: {e(", ".join(r["flags"]+r["recovery_flags"]))}</small></details></article>')
    page="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>EduOS answer recovery</title><style>body{font:16px system-ui;max-width:920px;margin:auto;padding:24px;color:#172033;background:#f4f6f8}article{background:white;padding:20px;border:1px solid #dce2e8;border-radius:10px;margin:12px 0}p{white-space:pre-wrap;overflow-wrap:anywhere}small{color:#536373}input,select{font:inherit;padding:9px;margin:4px}header{position:sticky;top:0;background:#f4f6f8;padding:10px 0}summary{cursor:pointer;color:#0b635e}article[hidden]{display:none}</style><header><h1>EduOS — Answer recovery</h1><p>Draft collection, not scientifically validated.</p><input id=s placeholder="Search questions"><select id=l><option value="">All languages</option><option value=eng>English</option><option value=guj>Gujarati</option></select><select id=f><option value="">All statuses</option><option value=key_matched_review>Textbook key</option><option value=existing_answer_review>Existing solution</option><option value=calculated_review>Calculated</option><option value=unresolved>Unresolved</option><option value=llm_review>AI draft</option></select><b id=n></b></header>"""+ "\n".join(cards)+"""<script>const s=document.getElementById('s'),l=document.getElementById('l'),f=document.getElementById('f'),n=document.getElementById('n');function filter(){let count=0;document.querySelectorAll('article').forEach(a=>{a.hidden=!(a.textContent.toLowerCase().includes(s.value.toLowerCase())&&(!l.value||a.dataset.lang===l.value)&&(!f.value||a.dataset.state===f.value));if(!a.hidden)count++});n.textContent=count+' records'}[s,l,f].forEach(x=>x.addEventListener('input',filter));filter()</script>"""
    (out/"questions.html").write_text(page,encoding="utf-8")
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--questions",required=True); ap.add_argument("--answer-pages",required=True); ap.add_argument("--output",required=True)
    args=ap.parse_args()
    records=read(args.questions); pages=read(args.answer_pages); out=Path(args.output)
    if out.exists() and any(out.iterdir()): raise SystemExit("Output already exists; use a new directory.")
    started=time.perf_counter()
    result,summary,anomalies=recover(records,pages)
    summary["elapsed_seconds"]=round(time.perf_counter()-started,3)
    export(out,result,summary,anomalies,dict(version=VERSION,questions_digest=digest(records),answer_pages_digest=digest(pages),output_digest=digest(result)))
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
