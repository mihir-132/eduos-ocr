import unittest
import run_answer_recovery_v28 as ar
import run_answer_fallback_v28 as fb

def page(text,n=1):
    return dict(source_filename="eng/keph1an.pdf",sha256="a"*64,page_number=n,language="eng",text=text)
def record(n="1.1",kind="exercise",answer=None,lang="eng",question="Find the value of the stated physical quantity."):
    return dict(record_id=kind+n,source_filename="keph101.pdf",source_sha256="b"*64,number=n,kind=kind,question=question,answer=answer,answer_origin="extracted_worked_solution" if answer else "unresolved",metadata=dict(board="CBSE",standard=11,subject="Physics",language=lang,medium="English",chapter_number=1,part=1),flags=["answer_unresolved"] if not answer else [],question_spans=[],answer_spans=[],bank_eligible=False,scientific_correctness_verified=False)

class TestRecovery(unittest.TestCase):
    def test_match(self):
        r=record()
        out,s,_=ar.recover([r],[page("Chapter 1\n1.1 5 m\nReprint 2026-27\n")])
        self.assertEqual(out[0]["answer"],"5 m")
        self.assertIsNone(r["answer"])
        self.assertEqual(s["key_matches"],1)
        self.assertFalse(out[0]["bank_eligible"])
        self.assertEqual(out[0]["original_record_sha256"],ar.digest(r))
    def test_cross_page_and_decimal(self):
        ps=[page("Chapter 1\n1.1 The value is\nReprint 2026-27\n"),page("ANSWERS 2\n0.5 m.\n1.2 6 m\n",2)]
        keys,_=ar.index_answers(ps)
        self.assertEqual(keys["1.1"][0]["text"],"The value is\n0.5 m.")
        for s in keys["1.1"][0]["spans"]:
            self.assertEqual(ps[s["page_number"]-1]["text"][s["start"]:s["end"]],s["text"])
    def test_example_and_language(self):
        for r in [record(kind="worked_example"),record(lang="guj")]:
            out,_,_=ar.recover([r],[page("Chapter 1\n1.1 5 m\n")])
            self.assertIsNone(out[0]["answer"])
    def test_existing(self):
        r=record(answer="Existing answer")
        out,_,_=ar.recover([r],[page("Chapter 1\n1.1 5 m\n")])
        self.assertEqual(out[0]["answer"],r["answer"])
    def test_anomaly(self):
        keys,a=ar.index_answers([page("Chapter 1\n19.7 bad\n1.1 and 1.2 shared\n1.3 yes\n")])
        self.assertEqual(set(keys),{"1.3"})
        self.assertEqual(len(a),2)
    def test_no_subsection(self):
        r=record(n="1.1.1")
        out,_,_=ar.recover([r],[page("Chapter 1\n1.1 5 m\n")])
        self.assertIsNone(out[0]["answer"])
    def test_duplicate_record_id(self):
        r=record()
        with self.assertRaises(ValueError): ar.recover([r,r],[])
    def test_duplicate_number(self):
        r=record();b=dict(r,record_id="second")
        out,s,_=ar.recover([r,b],[page("Chapter 1\n1.1 5 m\n")])
        self.assertEqual(s["key_matches"],0)
    def test_no_cross_chapter_match(self):
        keys,a=ar.index_answers([page("Chapter 1\n2.1 wrong\nChapter 2\n2.1 right\n")])
        self.assertEqual(keys["2.1"][0]["text"],"right")
    def test_fallback_parser(self):
        self.assertIsNone(fb.parse_response('{"status":"unresolved","answer":"","explanation":""}',"eng"))
        self.assertEqual(fb.parse_response('{"status":"answered","answer":"5 m","explanation":"Calculation"}',"eng")["answer"],"5 m")
        with self.assertRaises(ValueError): fb.parse_response('{"status":"answered","answer":"","explanation":""}',"eng")
    def test_fallback_guard(self):
        r=record();r["unresolved_reason"]="answer_not_in_key"
        self.assertTrue(fb.eligible(r))
        r["flags"].append("visual_context_review")
        self.assertFalse(fb.eligible(r))
if __name__=="__main__": unittest.main()
