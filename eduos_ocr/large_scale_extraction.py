"""V2.6/2.7: resumable textbook question extraction; all output is draft."""
import argparse
import csv
import hashlib
import html
import json
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter
from pathlib import Path

VERSION = "2.6-2.7-pilot"
EXERCISES = re.compile(r"^\s*(?:additional\s+exercises|exercises?|intext\s+questions|questions\s+for\s+practice|સ્વાધ્યાય|અભ્યાસ|अभ्यास|प्रश्नावली)\s*[:.]?\s*$", re.I)
STOP = re.compile(r"^\s*(?:answers?\s+to\s+exercises|answers?\s+to\s+questions|answer\s+key|solutions?\s+to\s+exercises|appendix\b.*|glossary|references|bibliography|summary|points\s+to\s+ponder|ઉત્તરસૂચિ|સારાંશ|उत्तरमाला|सारांश)\s*[:.]?\s*$", re.I)
NUMBER = r"\d+(?:\.\d+)+"
EXAMPLE = re.compile(r"^\s*[⊳►▶\u25b7]*\s*(?:worked\s+example|example|ઉદાહરણ|उदाहरण)\s+("+NUMBER+r")\s*[:.)-]?\s*", re.I)
QUESTION = re.compile(r"^\s*("+NUMBER+r")\s*[.)]?\s+(?=\S)")
ANSWER = re.compile(r"^\s*(?:answer|solution|જવાબ|ઉકેલ|उत्तर|हल)\s*[:.-]?\s+", re.I)
SECTION = re.compile(r"^\s*\d+(?:\.\d+)+\s+[A-Z][A-Z\s,()\-]{5,}\s*$")
FOOTER = re.compile(r"^\s*Reprint\s+\d{4}\s*[-–]\s*\d{2,4}\s*$", re.I)
TABLE = re.compile(r"(?im)^\s*(?:table|કોષ્ટક|तालिका|सारणी)\s+\d+(?:\.\d+)*\b")
FORMULA = re.compile(r"[\ue000-\uf8ff\ufffd√∫∑]|(?:[×·]\s*10\s*[-−–]?\s*\d+)|(?:\b(?:cm|mm|km|m|s|kg|g)\s*[-−–]?[23]\b)|(?:\[[MLT][^\]\n]{0,30}\d[^\]\n]*\])|[=±]")
DEPENDENT = re.compile(r"\b(?:this\s+(?:system|quantity|number|equation|example|case|value|figure|expression)|the\s+(?:right|left)\s+side|following|above|below|suppose|as\s+shown|as\s+mentioned|for\s+example|answer|solution|passage|table|figure)\b|\([a-z]\)|[=±]",re.I)

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")).hexdigest()

def file_hash(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def atomic(path,value):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(path)

def ascii_number(value):
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in value)

def raw_lines(pages,metadata):
    titles=[str(metadata.get(k,"")).strip() for k in ("subject","chapter_name")]
    names="|".join(re.escape(t) for t in titles if t)
    heading=re.compile(r"^(?:\\d+\\s*(?:"+names+r")|(?:"+names+r")\\s*\\d+|\\d+)$",re.I) if names else re.compile(r"^\\d+$")
    for page in pages:
        pos=0
        lines=page["text"].splitlines(keepends=True)
        nonempty=[i for i,line in enumerate(lines) if line.strip()]
        edges=set(nonempty[:1]+nonempty[-1:])
        for i,line in enumerate(lines):
            stop=pos+len(line)
            stripped=line.strip()
            if stripped and not FOOTER.fullmatch(stripped) and not (i in edges and heading.fullmatch(stripped)) and stripped not in ("⊳","►","▶","▷"):
                a=pos+len(line)-len(line.lstrip())
                z=pos+len(line.rstrip())
                yield page["page_number"],a,z,page["text"][a:z]
            pos=stop

def span_text(spans,pages):
    return "\n".join(pages[s["page_number"]]["text"][s["start"]:s["end"]] for s in spans)

def parse_pages(pages,metadata,source_file):
    """Conservative numbered textbook parser, not a general exam-paper parser."""
    if not pages or [p["page_number"] for p in pages]!=list(range(1,len(pages)+1)):
        raise ValueError("Missing or unordered physical pages")
    sha=pages[0]["sha256"]
    if any(p["sha256"]!=sha or p["language"]!=metadata["language"] for p in pages):
        raise ValueError("Page identity or language mismatch")
    mapping={p["page_number"]:p for p in pages}
    records=[]; audit=[]; quarantine=set(); current=None; exercise_mode=False; exercise_start_page=None; last_number=None
    def start(kind,number):
        return dict(kind=kind,number=ascii_number(number),question_spans=[],answer_spans=[],ended=False)
    def add(rec,side,n,a,z):
        if a<z:
            rec[side+"_spans"].append(dict(page_number=n,start=a,end=z))
            quarantine.add(n)
    def finish(reason):
        nonlocal current
        if current is None: return
        r=current; current=None
        q=span_text(r["question_spans"],mapping)
        ans=span_text(r["answer_spans"],mapping)
        flags=[]
        if not q.strip(): flags.append("empty_question")
        if r["kind"]=="worked_example" and not ans.strip(): flags.append("missing_worked_answer")
        if r["kind"]=="worked_example" and not r["ended"]: flags.append("solution_boundary_unverified")
        if FORMULA.search(q+"\n"+ans): flags.append("scientific_notation_review")
        if re.search(r"\b(?:figure|fig\.|diagram|table|shown)\b|આકૃતિ|चित्र",q,re.I): flags.append("visual_context_review")
        if r["kind"]=="exercise" and not ans: flags.append("answer_unresolved")
        spans=r["question_spans"]+r["answer_spans"]
        if not spans: return
        body=dict(schema=VERSION,source_filename=source_file,source_sha256=sha,
                  metadata=metadata,kind=r["kind"],number=r["number"],
                  question=q,answer=ans or None,
                  answer_origin="extracted_worked_solution" if ans else "unresolved",
                  question_spans=r["question_spans"],answer_spans=r["answer_spans"],
                  source_pages=sorted({s["page_number"] for s in spans}),
                  flags=flags,boundary=reason,review_status="draft",
                  scientific_correctness_verified=False,bank_eligible=False)
        records.append(dict(record_id=digest(body),**body))
    for n,a,z,t in raw_lines(pages,metadata):
        if EXERCISES.fullmatch(t):
            finish("exercise_heading"); exercise_mode=True; exercise_start_page=n; last_number=None; continue
        if STOP.fullmatch(t):
            finish("section_boundary"); exercise_mode=False; last_number=None; continue
        e=EXAMPLE.match(t)
        if e:
            finish("next_example"); exercise_mode=False; current=start("worked_example",e[1])
            add(current,"question",n,a+e.end(),z); continue
        if exercise_mode:
            # Contents-list headings are not real exercise sections. A new
            # section or a delayed first exercise ends the tentative state.
            if SECTION.fullmatch(t) or (last_number is None and n>exercise_start_page+1):
                if last_number is None: audit.append(dict(issue="unconfirmed_exercise_heading",page_number=exercise_start_page))
                finish("numbered_section"); exercise_mode=False; last_number=None
                continue
            m=QUESTION.match(t)
            number=ascii_number(m[1]) if m else None
            parts=number.split(".") if number else []
            chapter=metadata.get("chapter_number")
            # Reject decimal measurements masquerading as exercise labels.
            # Known chapter: 1.11 followed by 2.01 cm is not exercise 2.01.
            if parts and (parts[-1]!=str(int(parts[-1])) or
                          (chapter is not None and parts[0]!=str(chapter))):
                parts=[]
            if parts:
                if last_number is None:
                    valid=int(parts[-1])==1
                else:
                    prev=last_number.split(".")
                    valid=parts[:-1]==prev[:-1] and int(parts[-1])>int(prev[-1])
                    if valid and int(parts[-1])!=int(prev[-1])+1:
                        audit.append(dict(issue="exercise_numbering_gap",page_number=n,previous=last_number,next=number))
                if valid:
                    finish("next_exercise"); current=start("exercise",number)
                    last_number=number
                    add(current,"question",n,a+m.end(),z)
                    continue
            if current is not None:
                add(current,"question",n,a,z)
            continue
        if current is not None:
            if SECTION.fullmatch(t):
                finish("numbered_section"); continue
            m=ANSWER.match(t)
            if m and not current["answer_spans"]:
                current["answer_started"]=True
                a+=m.end(); t=t[m.end():]
            side="answer" if current.get("answer_started") else "question"
            # Embedded end-of-example glyph, not a leading page marker.
            if side=="answer" and re.search(r"\s*[⊳►▶▷]\s*$",t):
                end=re.search(r"\s*[⊳►▶▷]\s*$",t).start()
                add(current,side,n,a,a+end); current["ended"]=True; finish("printed_end_marker")
            else:
                add(current,side,n,a,z)
    if exercise_mode and last_number is None:
        audit.append(dict(issue="unconfirmed_exercise_heading",page_number=exercise_start_page))
        quarantine.add(exercise_start_page)
    finish("end_of_file")
    seen=set()
    for r in records:
        k=(r["kind"],r["number"])
        if k in seen: audit.append(dict(issue="repeated_number",kind=k[0],number=k[1]))
        seen.add(k)
    # Flag whole pages for review, not assertions that a table/formula is complete.
    page_audit=[]
    for p in pages:
        n=p["page_number"]; t=p["text"]; flags=[]
        if TABLE.search(t): flags.append("table_region_review")
        if FORMULA.search(t): flags.append("scientific_notation_review")
        if not t.strip(): flags.append("no_extractable_text")
        if n in quarantine: flags.append("non_theory_page")
        if p.get("issues"): flags.append("original_extraction_issues")
        page_audit.append(dict(page_number=n,flags=flags,raw_text_sha256=hashlib.sha256(t.encode("utf-8")).hexdigest()))
    return dict(records=records,page_audit=page_audit,quarantine_pages=sorted(quarantine),issues=audit)

def check_records(data,pages):
    mapping={p["page_number"]:p for p in pages}
    ids=set()
    for r in data["records"]:
        if r["record_id"]!=digest({k:v for k,v in r.items() if k!="record_id"}) or r["record_id"] in ids:
            raise ValueError("Record digest mismatch or duplicate")
        ids.add(r["record_id"])
        if r["bank_eligible"] is not False or r["scientific_correctness_verified"] is not False:
            raise ValueError("Invalid approval claim")
        for side in ("question","answer"):
            spans=r[side+"_spans"]
            for s in spans:
                if not 0<=s["start"]<s["end"]<=len(mapping[s["page_number"]]["text"]):
                    raise ValueError("Invalid source span")
            if span_text(spans,mapping)!=(r[side] or ""):
                raise ValueError("Record text does not match raw source")
    return True

def render_evidence(pdf_path,out,data,dpi):
    import pypdfium2 as pdfium
    doc=pdfium.PdfDocument(str(pdf_path))
    try:
        for p in data["page_audit"]:
            if not p["flags"]: continue
            n=p["page_number"]
            path=out/("page_%04d.png"%n)
            page=doc[n-1]
            try:
                bm=page.render(scale=dpi/72)
                try:
                    image=bm.to_pil()
                    tmp=path.with_suffix(".png.tmp")
                    try: image.save(tmp,format="PNG")
                    finally: image.close()
                    tmp.replace(path)
                finally: bm.close()
            finally: page.close()
            p["evidence_file"]=path.name
            p["evidence_sha256"]=file_hash(path)
    finally: doc.close()

def exports(out,records):
    atomic(out/"extracted_questions.json",records)
    with (out/"questions.csv").open("w",encoding="utf-8-sig",newline="") as f:
        fields=["record_id","kind","number","source_filename","source_pages","question","answer","answer_origin","flags","review_status"]
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
        for r in records:
            row={k:r[k] for k in fields}; row["source_pages"]=",".join(map(str,row["source_pages"])); row["flags"]=";".join(row["flags"]); w.writerow(row)
    chunks=["EXTRACTED TEXTBOOK DRAFTS - NOT AN APPROVED BANK",f"Records: {len(records)}"]
    h=["<!doctype html><html><meta charset='utf-8'><title>EduOS extracted drafts</title><style>body{font:16px system-ui;max-width:1000px;margin:30px auto;padding:0 16px}article{border:1px solid #aaa;padding:16px;margin:12px 0}pre{white-space:pre-wrap;font:inherit}small{color:#555}#hide:checked~main .answer{display:none}</style><h1>EduOS extracted textbook drafts</h1><p>NOT VALIDATED. Missing answers are not invented.</p><input type='checkbox' id='hide'><label for='hide'>Hide extracted answers</label><main>"]
    esc=lambda v:html.escape(str(v))
    for i,r in enumerate(records,1):
        title=f'{i}. {r["kind"]} {r["number"]} | {r["source_filename"]} | pages {r["source_pages"]}'
        chunks += ["",title,r["question"],"Answer: "+(r["answer"] or "[unresolved]"),"Flags: "+", ".join(r["flags"])]
        h.append(f'<article><small>{esc(title)}</small><pre>{esc(r["question"])}</pre><div class="answer"><b>Answer / source solution:</b><pre>{esc(r["answer"] or "[unresolved]")}</pre></div><small>{esc(", ".join(r["flags"]))}</small>')
        for n in r["source_pages"]:
            rel=f'books/{r["source_sha256"]}/page_{n:04d}.png'
            if (out/rel).is_file(): h.append(f' <a href="{rel}">Original page {n}</a>')
        h.append("</article>")
    h.append("</main></html>")
    (out/"study.txt").write_text("\n".join(chunks),encoding="utf-8")
    (out/"questions.html").write_text("\n".join(h),encoding="utf-8")

def run_batch(root,out,ocr_mode="auto",limit_books=None,evidence=True,dpi=180):
    from . import bulk_pipeline as b
    root=Path(root).resolve(); out=Path(out).resolve()
    if out.is_relative_to(root): raise ValueError("Output must be outside input directory")
    if limit_books is not None and limit_books<1: raise ValueError("Positive book limit required")
    if not 100<=dpi<=300: raise ValueError("Evidence DPI must be 100-300")
    rows=b.inventory(root); selected=[r for r in rows if r["status"]=="selected"]
    if not selected: raise ValueError("No selected PDFs; supply V2.5 metadata")
    out.mkdir(parents=True,exist_ok=True)
    plan=dict(version=VERSION,implementation=file_hash(__file__),root=str(root),inventory=rows,ocr_mode=ocr_mode,evidence=evidence,dpi=dpi)
    if (out/"plan.json").exists() and load(out/"plan.json")!=plan:
        raise ValueError("Inputs or settings changed; use new output directory")
    atomic(out/"plan.json",plan)
    all_records=[]; audits=[]; processed=0; begin=time.perf_counter()
    for r in selected:
        pdf=root/r["file"]; sha=r["sha256"]; folder=out/"books"/sha
        folder.mkdir(parents=True,exist_ok=True); cache=folder/"bundle.json"
        audit=dict(file=r["file"],sha256=sha,metadata=r["metadata"])
        if not cache.exists() and limit_books is not None and processed>=limit_books:
            audits.append(dict(audit,status="pending")); continue
        started=time.perf_counter()
        try:
            if file_hash(pdf)!=sha: raise ValueError("Original PDF hash changed")
            if cache.exists():
                envelope=load(cache); body=envelope["data"]
                if envelope["digest"]!=digest(body) or body["file"]!=r["file"] or body["metadata"]!=r["metadata"]:
                    raise ValueError("Cached bundle integrity mismatch")
                check_records(body["extraction"],body["pages"])
                audit["cached"]=True
            else:
                processed+=1
                raw_dir=folder/"raw"
                cmd=[sys.executable,"-X","utf8","-m","eduos_ocr","extract","--input",str(pdf),"--output",str(raw_dir),"--language",r["metadata"]["language"],"--ocr-mode",ocr_mode]
                proc=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace")
                (folder/"extract.log").write_text(proc.stdout+"\n"+proc.stderr,encoding="utf-8")
                if proc.returncode: raise ValueError("Extraction failed; inspect extract.log")
                pages=load(raw_dir/"pages.json")
                if not pages or any(p["sha256"]!=sha for p in pages): raise ValueError("Unexpected raw page identity")
                data=parse_pages(pages,r["metadata"],r["file"]); check_records(data,pages)
                body=dict(file=r["file"],metadata=r["metadata"],pages=pages,extraction=data)
                if evidence: render_evidence(pdf,folder,data,dpi)
                if file_hash(pdf)!=sha: raise ValueError("Original PDF changed during extraction")
                atomic(cache,dict(data=body,digest=digest(body)))
                audit["cached"]=False
            data=body["extraction"]
            if evidence:
                for p in data["page_audit"]:
                    if p["flags"]:
                        image=folder/("page_%04d.png"%p["page_number"])
                        if p.get("evidence_file")!=image.name or not image.is_file() or file_hash(image)!=p.get("evidence_sha256"):
                            raise ValueError("Missing or changed page evidence")
            all_records.extend(data["records"])
            audit.update(status="processed",pages=len(body["pages"]),records=len(data["records"]),by_kind=dict(Counter(x["kind"] for x in data["records"])),quarantine_pages=data["quarantine_pages"],page_audit=data["page_audit"],issues=data["issues"],elapsed_seconds=round(time.perf_counter()-started,3))
        except (OSError,ValueError,TypeError,KeyError,RuntimeError) as exc:
            audit.update(status="failed",error=str(exc))
        audits.append(audit); atomic(out/"book_audit.json",audits)
        print(audit["status"],r["file"],audit.get("records",0),audit.get("error",""),flush=True)
    atomic(out/"book_audit.json",audits); exports(out,all_records)
    elapsed=time.perf_counter()-begin
    new_audits=[a for a in audits if a["status"]=="processed" and a.get("cached") is False]
    new_pages=sum(a["pages"] for a in new_audits)
    new_records=sum(a["records"] for a in new_audits)
    summary=dict(version=VERSION,discovered=len(rows),inventory_status=dict(Counter(r["status"] for r in rows)),book_status=dict(Counter(a["status"] for a in audits)),new_books_attempted=processed,new_pages_processed=new_pages,new_records_extracted=new_records,new_pages_per_second=round(new_pages/max(elapsed,.001),3),new_records_per_second=round(new_records/max(elapsed,.001),3),pages=sum(a.get("pages",0) for a in audits),records=len(all_records),by_kind=dict(Counter(r["kind"] for r in all_records)),by_language=dict(Counter(r["metadata"]["language"] for r in all_records)),answer_unresolved=sum(r["answer"] is None for r in all_records),bank_eligible=0,elapsed_seconds=round(elapsed,3),limitations=["Numbered textbook exercise/example heuristics; not a full paper parser.","Table and formula regions are flagged with page evidence, not automatically reconstructed.","All records are drafts, including extracted worked solutions."])
    atomic(out/"summary.json",summary)
    return summary

def theory_filter(data,audits):
    """Keep original candidate-source spans; conservatively exclude non-theory pages."""
    by_sha={a["sha256"]:a for a in audits if a["status"]=="processed"}
    page_map={(p["source_sha256"],p["page_number"]):p for p in data["pages"]}
    kept=[]; dropped=[]
    for s in data["sources"]:
        p=s["span"]; a=by_sha.get(p["source_sha256"]); reason=None
        pg=page_map.get((p["source_sha256"],p["page_number"]))
        audit_page=next((x for x in a["page_audit"] if x["page_number"]==p["page_number"]),None) if a else None
        if a is None: reason="no_verified_extraction_audit"
        elif audit_page is None: reason="missing_page_audit"
        elif not pg or not isinstance(pg.get("raw_text"),str) or hashlib.sha256(pg["raw_text"].encode("utf-8")).hexdigest()!=audit_page["raw_text_sha256"]: reason="raw_extraction_mismatch"
        elif p["page_number"] in a["quarantine_pages"]: reason="worked_example_or_exercise_page"
        elif DEPENDENT.search(s["text"]): reason="dependent_context"
        elif FORMULA.search(s["text"]): reason="scientific_notation_review"
        else: kept.append(s)
        if reason: dropped.append(dict(source_id=s["source_id"],reason=reason))
    return {**data,"sources":kept},dropped

def guard(prepared,extraction,out):
    from . import bulk_pipeline as b
    from .model_benchmark import digest as contract_digest
    from .model_benchmark import atomic_json
    out=Path(out)
    if out.exists(): raise ValueError("Use a fresh guard output directory")
    data=b.prepared(prepared); extraction=Path(extraction)
    audits=load(extraction/"book_audit.json")
    # Recheck cached audit identities and raw spans before using the quarantine decision.
    for a in audits:
        if a["status"]!="processed": continue
        env=load(extraction/"books"/a["sha256"]/"bundle.json"); body=env["data"]
        if env["digest"]!=digest(body) or body["file"]!=a["file"] or body["metadata"]!=a["metadata"]:
            raise ValueError("Extraction cache mismatch")
        if any(p["sha256"]!=a["sha256"] for p in body["pages"]): raise ValueError("Audit SHA mismatch")
        check_records(body["extraction"],body["pages"])
        if a["page_audit"]!=body["extraction"]["page_audit"] or a["quarantine_pages"]!=body["extraction"]["quarantine_pages"]:
            raise ValueError("Quarantine audit mismatch")
    result,dropped=theory_filter(data,audits)
    out.mkdir(parents=True)
    summary=dict(input_sources=len(data["sources"]),retained=len(result["sources"]),dropped=len(dropped),reasons=dict(Counter(x["reason"] for x in dropped)),bank_eligible=0)
    atomic(out/"guard_summary.json",summary); atomic(out/"excluded_sources.json",dropped)
    if not result["sources"]: raise ValueError("No independent theory sources remain; inspect guard_summary.json")
    atomic_json(out/"prepared.json",dict(data=result,digest=contract_digest(result)))
    return summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("extract"); a.add_argument("--input",required=True); a.add_argument("--output",required=True); a.add_argument("--ocr-mode",choices=["auto","always","never"],default="auto"); a.add_argument("--limit-books",type=int); a.add_argument("--no-evidence",action="store_true"); a.add_argument("--dpi",type=int,default=180)
    a=sub.add_parser("guard-theory"); a.add_argument("--prepared",required=True); a.add_argument("--extraction",required=True); a.add_argument("--output",required=True)
    args=p.parse_args()
    try:
        if args.command=="extract":
            summary=run_batch(args.input,args.output,args.ocr_mode,args.limit_books,not args.no_evidence,args.dpi)
            print(json.dumps(summary,ensure_ascii=False,indent=2))
            return 2 if summary["book_status"].get("failed") else 0
        print(json.dumps(guard(args.prepared,args.extraction,args.output),ensure_ascii=False,indent=2))
        return 0
    except (ValueError,OSError,KeyError,TypeError) as exc:
        p.error(str(exc))

if __name__=="__main__":
    raise SystemExit(main())
