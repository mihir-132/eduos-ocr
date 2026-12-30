import copy
import hashlib
import json
import sys
from types import SimpleNamespace
from pathlib import Path

import pytest
from eduos_ocr import large_scale_extraction as x

META=dict(board="CBSE",standard=11,medium="English",language="eng",
          subject="Physics",chapter_number=1,chapter_name="Test chapter")

def make_pages(texts,sha="a"*64):
    return [dict(source_filename="book.pdf",sha256=sha,page_number=i,
                 language="eng",extraction_method="pypdf",text=t,issues=[])
            for i,t in enumerate(texts,1)]

def fixture_pages():
    return make_pages([
        "Chapter 1\nTheory text.\nSummary\nExercises\nReprint 2026-27\n",
        "1.2 THEORY SECTION\nExample 1.1  Find the area.\nAnswer  It is 4 cm2.\n",
        "PHYSICS3\nThe calculation continues. ⊳\nExample 1.2 Solve this.\nAnswer  A result. ⊳\nEXERCISES\nNote: answer the questions.\n1.1 Find the length.\n",
        "1.2 A sheet is 1.20 m long and\n2.01 cm thick. Find the volume.\n(a) First part\n(b) Second part\n1.3 Explain the result.\nReprint 2026-27\n"
    ])

def test_cross_page_examples_and_exercises():
    p=fixture_pages(); d=x.parse_pages(p,META,"book.pdf")
    assert [r["number"] for r in d["records"] if r["kind"]=="exercise"]==["1.1","1.2","1.3"]
    w=[r for r in d["records"] if r["kind"]=="worked_example"]
    assert len(w)==2 and w[0]["source_pages"]==[2,3]
    assert "calculation continues" in w[0]["answer"]
    q=[r for r in d["records"] if r["kind"]=="exercise"][1]
    assert "2.01 cm thick" in q["question"] and "(b) Second part" in q["question"]
    assert q["answer"] is None and q["bank_eligible"] is False
    assert x.check_records(d,p)

def test_toc_not_exercise():
    p=make_pages(["Text\nSummary\nExercises\nReprint 2026-27\n",
                  "1.2 THEORY SECTION\nA definition of matter.\n"])
    d=x.parse_pages(p,META,"book.pdf")
    assert not d["records"] and not d["quarantine_pages"]

def test_formula_and_table_evidence_flags():
    d=x.parse_pages(make_pages(["Table 1.2 Units\nA prose sentence.\n",
                                "x = 2 × 1023\n"]),META,"book.pdf")
    assert "table_region_review" in d["page_audit"][0]["flags"]
    assert "scientific_notation_review" in d["page_audit"][1]["flags"]

def test_missing_answer_and_boundary():
    d=x.parse_pages(make_pages(["Example 1.1 Find the result.\n"]),META,"book.pdf")
    r=d["records"][0]
    assert "missing_worked_answer" in r["flags"]
    assert "solution_boundary_unverified" in r["flags"]

def test_tamper_record():
    p=fixture_pages(); d=x.parse_pages(p,META,"book.pdf")
    d["records"][0]["answer"]="invented"
    with pytest.raises(ValueError): x.check_records(d,p)

def test_tamper_source():
    p=fixture_pages(); d=x.parse_pages(p,META,"book.pdf")
    p[1]["text"]=p[1]["text"].replace("Find","Fake")
    with pytest.raises(ValueError): x.check_records(d,p)

def test_wrong_page_order():
    with pytest.raises(ValueError):
        x.parse_pages(fixture_pages()[1:],META,"book.pdf")

def test_wrong_language():
    p=fixture_pages(); p[1]["language"]="guj"
    with pytest.raises(ValueError): x.parse_pages(p,META,"book.pdf")

def test_guard_excludes_context_and_missing_audit():
    p=fixture_pages(); d=x.parse_pages(p,META,"book.pdf")
    def src(n,text,sha="a"*64):
        return dict(source_id=f"{n}:{text}",span=dict(page_number=n,source_sha256=sha),text=text)
    sources=[src(1,"Independent fact."),src(2,"Some other fact."),
             src(1,"This system has a unit."),src(1,"Force = 2 N."),
             src(1,"A separate source.","b"*64)]
    pages=[dict(source_sha256=t["sha256"],page_number=t["page_number"],raw_text=t["text"]) for t in p]
    result,dropped=x.theory_filter(dict(sources=sources,pages=pages),
        [dict(sha256="a"*64,status="processed",**d)])
    assert result["sources"]==sources[:1]
    assert {r["reason"] for r in dropped}=={"worked_example_or_exercise_page","dependent_context","no_verified_extraction_audit"}

def test_guard_raw_text_mismatch():
    p=make_pages(["Independent fact."]); d=x.parse_pages(p,META,"book.pdf")
    s=dict(source_id="one",span=dict(page_number=1,source_sha256="a"*64),text="Fact.")
    result,dropped=x.theory_filter(dict(sources=[s],pages=[dict(source_sha256="a"*64,page_number=1,raw_text="changed")]),[dict(sha256="a"*64,status="processed",**d)])
    assert not result["sources"] and dropped[0]["reason"]=="raw_extraction_mismatch"

def test_cache_resume_and_tamper(tmp_path,monkeypatch):
    import eduos_ocr
    root=tmp_path/"input"; root.mkdir(); pdf=root/"book.pdf"; pdf.write_bytes(b"fixture")
    sha=x.file_hash(pdf); calls=[]
    row=dict(file="book.pdf",sha256=sha,metadata=META,status="selected")
    fake=SimpleNamespace(inventory=lambda root:[row])
    monkeypatch.setitem(sys.modules,"eduos_ocr.bulk_pipeline",fake)
    monkeypatch.setattr(eduos_ocr,"bulk_pipeline",fake,raising=False)
    def runner(cmd,**kw):
        calls.append(cmd)
        out=Path(cmd[cmd.index("--output")+1]); out.mkdir(parents=True,exist_ok=True)
        x.atomic(out/"pages.json",make_pages(["EXERCISES\n1.1 Find x.\n"],sha))
        return SimpleNamespace(returncode=0,stdout="",stderr="")
    monkeypatch.setattr(x.subprocess,"run",runner)
    out=tmp_path/"out"
    assert x.run_batch(root,out,evidence=False)["records"]==1
    assert x.run_batch(root,out,evidence=False)["new_books_attempted"]==0
    assert len(calls)==1
    assert x.load(out/"extracted_questions.json")[0]["answer"] is None
    with pytest.raises(ValueError): x.run_batch(root,out,evidence=True)
    cache=out/"books"/sha/"bundle.json"
    env=x.load(cache); env["data"]["file"]="changed"; x.atomic(cache,env)
    assert x.run_batch(root,out,evidence=False)["book_status"]=={"failed":1}

def test_html_escape(tmp_path):
    p=make_pages(["EXERCISES\n1.1 Explain <script>alert(1)</script>.\n"])
    d=x.parse_pages(p,META,"book.pdf")
    x.exports(tmp_path,d["records"])
    text=(tmp_path/"questions.html").read_text(encoding="utf-8")
    assert "&lt;script&gt;" in text and "<script>" not in text
