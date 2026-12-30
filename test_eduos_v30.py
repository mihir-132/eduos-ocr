import argparse, tempfile, unittest, copy, json
from pathlib import Path
from unittest.mock import patch
import run_eduos as v

def pages(*texts,sha="a"*64):
    return [dict(page_number=i+1,text=t,sha256=sha,language=v.lang(t),issues=[]) for i,t in enumerate(texts)]
def doc(name,ps,**kw):
    return dict(file=name,sha256=ps[0]["sha256"],metadata=v.metadata(name,ps,kw))
def parse(*texts,**kw):
    ps=pages(*texts);d=doc("arbitrary.pdf",ps,**kw)
    return d,ps,v.parse_document(d,ps)

class UniversalTests(unittest.TestCase):
    def test_plain_exercises_and_inline(self):
        d,p,(r,k,e,n)=parse("Chapter 1: History\nExercises\n1. Why did trade grow in the region?\nAnswer: Routes expanded.\n2. Describe the local government.\nAnswer: A council governed it.")
        self.assertEqual([x["number"] for x in r],["1","2"])
        self.assertEqual(r[0]["answer"],"Routes expanded.")
        self.assertFalse(r[0]["bank_eligible"])
    def test_plain_same_book_key(self):
        d,p,(r,k,e,n)=parse("Chapter 1: History\nExercises\n1. Why did trade grow in the region?\n2. Describe the local government.\nAnswers\n1. Routes expanded.\n2. A council governed it.")
        v.match_keys(r,k,[d]);self.assertEqual([x["answer"] for x in r],["Routes expanded.","A council governed it."])
        self.assertEqual(r[0]["answer_source"]["source_sha256"],d["sha256"])
    def test_separate_key_explicit_link(self):
        d,p,(r,_,_,_)=parse("Exercises\n1. Explain the growth of trade.")
        pp=pages("Answers\n1. Improved transport.",sha="b"*64)
        kdoc=doc("key.pdf",pp,role="answer_key");_,k,_,_=v.parse_document(kdoc,pp)
        v.match_keys(r,k,[d,kdoc]);self.assertIsNone(r[0]["answer"])
        kdoc["metadata"]["answer_for"]=[d["file"]];v.match_keys(r,k,[d,kdoc]);self.assertEqual(r[0]["answer"],"Improved transport.")
    def test_cross_chapter_no_match(self):
        d,p,(r,k,e,n)=parse("Chapter 1: History\nExercises\n1. Explain the growth of trade.\nChapter 2: Economics\nAnswers\n1. Increased industrial output.")
        v.match_keys(r,k,[d]);self.assertIsNone(r[0]["answer"])
    def test_dotted_number_and_decimal(self):
        d,p,(r,k,e,n)=parse("Exercises\n1.1 Calculate the area of the sheet.\n2.01 cm is the width.\n1.2 Explain the next concept.")
        self.assertEqual([x["number"] for x in r],["1.1","1.2"])
        self.assertIn("2.01 cm",r[0]["question"])
    def test_cross_page_example_spans(self):
        d,p,(r,k,e,n)=parse("Example 2.1 What is the result of this calculation?\nSolution: First calculate the total.","Then divide by the count. ⊳")
        self.assertEqual(len(r),1);self.assertEqual(r[0]["source_pages"],[1,2])
        self.assertEqual(v.source_text({x["page_number"]:x for x in p},r[0]["answer_spans"]),r[0]["answer"])
    def test_toc_not_exercise(self):
        d,p,(r,k,e,n)=parse("Contents\nSummary\nExercises","Some ordinary text\n1.1 INTRODUCTION\nGeneral text.","Exercises\n1.1 Explain the first concept.")
        self.assertEqual(len(r),1);self.assertEqual(r[0]["source_pages"],[3])
    def test_key_anomaly(self):
        d,p,(r,k,e,n)=parse("Chapter 9\nAnswers\n9.6 10.5 m\n19.7 Wrong number\n9.8 5 Pa",role="answer_key")
        self.assertEqual([x["number"] for x in k],["9.6","9.8"]);self.assertEqual(n[0]["number"],"19.7")
    def test_theory_only_passage(self):
        d,p,(r,k,e,n)=parse("A database is defined as an organized collection of related information that can be stored, searched and updated by authorized users.")
        self.assertFalse(r)
        pp=v.passages(d,p,e);self.assertTrue(pp)
        dd=v.definition_record(pp[0]);self.assertTrue(dd);self.assertEqual(dd["answer_origin"],"deterministic_definition")
    def test_explicit_supplement(self):
        d,p,(r,k,e,n)=parse("Exercises\n1. Explain this topic.",role="supplement")
        self.assertEqual(r,[]);self.assertEqual(k,[]);self.assertEqual(e,{1});self.assertFalse(v.passages(d,p,e))
    def test_language_gujarati(self):
        d,p,(r,k,e,n)=parse("સ્વાધ્યાય\n૧. ગુજરાતના ઇતિહાસ વિશે સમજાવો.\nજવાબ: ગુજરાતનો સમૃદ્ધ ઇતિહાસ છે.")
        self.assertEqual(r[0]["metadata"]["language"],"guj")
    def test_evidence(self):
        p=dict(text="An organized collection of related information is called a database.",metadata={"language":"eng"})
        x=dict(question="What is a database?",answer="An organized collection of related information.",explanation="Definition.",evidence=p["text"])
        self.assertEqual(v.validate_generated(json.dumps(x),p),x)
        x["evidence"]="Invented evidence that is not present."
        with self.assertRaises(ValueError):v.validate_generated(json.dumps(x),p)
    def test_duplicate(self):
        d,p,(r,k,e,n)=parse("Exercises\n1. Explain the growth of trade.\n2. Explain the growth of trade.")
        v.dedup(r);self.assertEqual(r[1]["duplicate_of"],r[0]["record_id"])
    def test_run_resume_mock(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);inp=base/"in";inp.mkdir();(inp/"not_a_school_filename.PDF").write_bytes(b"fake pdf")
            args=argparse.Namespace(input=str(inp),output=str(base/"out"),metadata=None,ocr_mode="never",language="auto",model="qwen3:1.7b",limit=1,answer_limit=1,no_llm=False)
            def ext(d,*a):return pages("A database is an organized collection of related information that supports storage and retrieval of useful records. A compiler translates programming source code into another form that the target computer can execute efficiently.",sha=d["sha256"]),False
            def api(path,**kwargs):return {"models":[{"name":"qwen3:1.7b","digest":"test"}]}
            def gen(model,p):return dict(question="What is a database?",answer="An organized collection.",explanation="Based on the text.",evidence=p["text"])
            with patch.object(v,"extract",side_effect=ext),patch.object(v,"ollama",side_effect=api),patch.object(v,"model_generate",side_effect=gen):
                a=v.run(args);b=v.run(args)
                self.assertEqual(a["llm_attempted_this_run"],1);self.assertGreaterEqual(b["records"],a["records"])
                self.assertTrue((base/"out"/"index.html").exists());self.assertEqual(v.read(base/"out"/"approved_question_bank.json"),[])
    def test_cache_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);p=d/"a.pdf";p.write_bytes(b"x")
            doc=dict(path=p,sha256=v.hashfile(p));cache=d/"cache";cache.mkdir()
            ps=pages("some text",sha=doc["sha256"])
            v.atomic(cache/"pages_cache.json",dict(plan=dict(sha256=doc["sha256"],mode="never",language="auto",implementation=v.VERSION),pages=ps,digest=v.digest(ps)))
            self.assertTrue(v.extract(doc,cache,"never","auto")[1])
            with self.assertRaises(ValueError):v.extract(doc,cache,"auto","auto")
    def test_no_cross_book_retrieval(self):
        d,p,(r,k,e,n)=parse("Exercises\n1. Explain organized data storage.")
        pp=pages("Organized data storage makes information available for authorized users and helps them search for records.",sha="b"*64)
        ps=v.passages(doc("other.pdf",pp),pp,set())
        self.assertIsNone(v.retrieve(r[0],ps))

if __name__=="__main__":unittest.main()
