"""Draft generation: rules, flags, provenance, duplicates, IDs."""
import re

from eduos_ocr.generate import flat, generate_drafts
from helpers import page, settings
from fixture_texts import EN_PAGES, GU_PAGES, HI_PAGES


def gen(pages):
    return generate_drafts(pages, settings())


def join(lines):
    return "\n".join(lines)


def by_question(drafts, needle):
    return [d for d in drafts if needle in d.question]


def test_english_definition_and_explicit_qa_pairs():
    drafts, _ = gen([page(join(EN_PAGES[0]))])
    d = by_question(drafts, "Photosynthesis")[0]
    assert d.question == "Define Photosynthesis." and d.question_type == "definition"
    assert d.answer.startswith("the process by which green plants prepare food")
    q = by_question(drafts, "SI unit")[0]
    assert q.question == "What is the SI unit of force?"
    assert q.answer == "The SI unit of force is the newton." and q.question_type == "qa"


def test_hindi_definitions_and_qa():
    drafts, _ = gen([page(join(HI_PAGES[0]), lang="hin")])
    assert any(d.question == "प्रकाश संश्लेषण की परिभाषा लिखिए।" for d in drafts)
    kahte = [d for d in drafts if d.question == "गुरुत्वाकर्षण किसे कहते हैं?"]
    assert kahte and kahte[0].answer.endswith("उसे गुरुत्वाकर्षण कहते हैं।")
    qa = [d for d in drafts if d.question == "भारत की राजधानी क्या है?"][0]
    assert qa.answer == "भारत की राजधानी नई दिल्ली है।" and qa.question_language == "hin"


def test_gujarati_definitions_and_qa():
    drafts, _ = gen([page(join(GU_PAGES[0]), lang="guj")])
    assert any(d.question == "પ્રકાશસંશ્લેષણ એટલે શું?" for d in drafts)
    assert any(d.question == "ગુરુત્વાકર્ષણ કોને કહેવાય?" for d in drafts)
    qa = [d for d in drafts if d.question == "ભારતની રાજધાની કઈ છે?"][0]
    assert qa.answer == "ભારતની રાજધાની નવી દિલ્હી છે." and qa.question_language == "guj"


def test_heading_is_never_glued_into_a_term():
    drafts, _ = gen([page(join(EN_PAGES[0])), page(join(GU_PAGES[0]), lang="guj", number=2)])
    assert not any("Chapter" in d.question or "પ્રકરણ" in d.question for d in drafts)


def test_answer_provenance_every_answer_is_verbatim_source_text():
    pages = [page(join(EN_PAGES[i]), number=i + 1) for i in range(3)]
    pages += [page(join(HI_PAGES[0]), lang="hin", number=4), page(join(GU_PAGES[0]), lang="guj", number=5)]
    drafts, _ = gen(pages)
    assert len(drafts) >= 10
    texts = {p["page_number"]: flat(re.sub(r"\n", " ", p["text"])) for p in pages}
    for d in drafts:
        if d.answer:
            assert d.answer in texts[d.page_number], f"answer not verbatim: {d.answer!r}"
        assert d.source_filename and d.page_number >= 1


def test_missing_answer_is_flagged_and_never_invented():
    drafts, issues = gen([page(join(EN_PAGES[1]))])

    assert by_question(drafts, "Which organ") == []
    assert any(issue.issue_type == "missing_answer" for issue in issues)
    


def test_diagram_and_worked_explanation_flags():
    drafts, _ = gen([page(join(EN_PAGES[1]))])
    assert "needs_diagram" in by_question(drafts, "labelled diagram")[0].flags
    assert "needs_worked_explanation" in by_question(drafts, "Derive")[0].flags
    assert by_question(drafts, "Name the gas")[0].flags == []


def test_every_draft_starts_as_draft_with_unknown_reuse_status():
    drafts, _ = gen([page(join(EN_PAGES[0]))])
    assert drafts and all(d.status == "Draft" and d.reuse_status == "Unknown" for d in drafts)


def test_duplicates_are_flagged_and_point_to_first_occurrence():
    pages = [page(join(EN_PAGES[0]), number=1), page(join(EN_PAGES[2]), number=3)]
    drafts, _ = gen(pages)
    sq = [d for d in drafts if d.question == "What is the SI unit of force?"]
    assert len(sq) == 2
    assert sq[0].duplicate_of == "" and sq[1].duplicate_of == sq[0].draft_id
    assert "duplicate" in sq[1].flags and sq[0].draft_id != sq[1].draft_id


def test_same_question_with_different_answer_is_flagged():
    a = page("Question: What is the SI unit of force?\nAnswer: The newton.", number=1)
    b = page("Question: What is the SI unit of force?\nAnswer: The dyne.", number=2)
    drafts, _ = gen([a, b])
    assert all("same_question_different_answer" in d.flags for d in drafts)


def test_text_without_explicit_patterns_produces_no_drafts():
    prose = "The monsoon brings rain to most of India between June and September each year."
    drafts, issues = gen([page(prose)])
    assert drafts == []


def test_table_layout_is_flagged_not_converted():
    drafts, issues = gen([page(join(EN_PAGES[2]))])
    assert any(i.issue_type == "unsupported_layout" and "table" in i.details for i in issues)
    assert not any("Sodium" in d.question or "Sodium" in d.answer for d in drafts)
    assert all("unsupported_layout" in d.flags for d in drafts)


def test_multiple_choice_options_flag_unsupported_layout():
    text = "Q1. Which is a gas? Ans: (a) Oxygen (b) Iron (c) Gold (d) Copper"
    drafts, issues = gen([page(text)])
    assert drafts and "unsupported_layout" in drafts[0].flags


def test_questions_present_but_unparseable_are_reported():
    text = "Why is the sky blue? Discuss at length.\nHow do plants breathe? Discuss at length."
    drafts, issues = gen([page(text)])
    assert drafts == [] and any(i.issue_type == "unsupported_layout" for i in issues)


def test_pages_with_unreliable_text_are_skipped():
    bad = page("Force refers to a push.", issues=[{"type": "unreadable_page", "severity": "error", "detail": "x"}])
    drafts, issues = gen([bad])
    assert drafts == [] and issues[0].issue_type == "page_skipped"


def test_draft_ids_are_deterministic_unique_and_content_sensitive():
    pages = [page(join(EN_PAGES[i]), number=i + 1) for i in range(3)]
    d1, _ = gen(pages)
    d2, _ = gen(pages)
    ids = [d.draft_id for d in d1]
    assert ids == [d.draft_id for d in d2]
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"DQ-[0-9A-F]{12}", i) for i in ids)
    changed = [page(join(EN_PAGES[0]).replace("newton", "Newton"), number=1)]
    d3, _ = gen(changed)
    old = [d for d in d1 if d.page_number == 1 and "SI unit" in d.question][0]
    new = [d for d in d3 if "SI unit" in d.question][0]
    assert old.draft_id != new.draft_id, "changing the answer text must change the draft ID"

def test_weak_english_rule_rejects_sentence_fragments():
    bad_texts = [
        "Further assume that y is a differentiable function.",
        "Roughly speaking mathematical modelling is an activity in which we make models.",
    ]

    for text in bad_texts:
        drafts, _ = gen([page(text)])
        assert drafts == [], f"Unexpected draft generated from: {text}"


def test_gujarati_numbered_exercise_questions_are_detected():
    from eduos_ocr.generate import find_gujarati_numbered_questions
    text = """સ્વાધ્યાય
1. નીચેના પ્રશ્નોના એક-એક વાક્યમાં ઉત્તર લખો :
(1) સમગ્ર બ્રહ્માંડમાં કોણ વ્યાપેલું છે?
(2) પરમાત્માએ વૈવિધ્યપૂર્ણ સૃષ્ટિનું સર્જન શા માટે કર્યું છે?
"""
    questions = find_gujarati_numbered_questions(text)
    assert questions == [
        "સમગ્ર બ્રહ્માંડમાં કોણ વ્યાપેલું છે?",
        "પરમાત્માએ વૈવિધ્યપૂર્ણ સૃષ્ટિનું સર્જન શા માટે કર્યું છે?",
    ]


def test_wrapped_definition_preserves_complete_sentence():
    text = (
        "Some of the proteins are composed of two or more polypeptide\n"
        "chains referred to as sub-units. The spatial\n"
        "arrangement of these subunits with respect to each\n"
        "other is known as quaternary structure."
    )

    drafts, _ = gen([page(text)])

    matches = [
        d for d in drafts
        if d.question == "What is meant by quaternary structure?"
    ]

    assert len(matches) == 1
    assert matches[0].answer == (
        "The spatial arrangement of these subunits "
        "with respect to each other is known as "
        "quaternary structure."
    )


def test_numbered_heading_stays_separate_from_prose():
    from eduos_ocr.generate import normalize_page
    from eduos_ocr.rules import SENT

    text = (
        "2. Williamson synthesis\n"
        "It is an important laboratory method for the preparation of\n"
        "symmetrical and unsymmetrical ethers."
    )

    normalized = normalize_page(text)

    assert "2. Williamson synthesis" + SENT in normalized

    drafts, _ = gen([page(text)])

    assert not any(
        "Williamson synthesis It" in d.question
        for d in drafts
    )


def test_multiline_figure_caption_does_not_contaminate_definition():
    text = (
        "Fig. 10.4: Primary,\n"
        "secondary, tertiary\n"
        "and quaternary\n"
        "structures of\n"
        "haemoglobin\n"
        "Protein found in a biological system with a unique three-dimensional\n"
        "structure and biological activity is called a native protein."
    )

    drafts, _ = gen([page(text)])

    matches = [
        d for d in drafts
        if d.question == "What is meant by native protein?"
    ]

    assert len(matches) == 1
    assert matches[0].answer == (
        "Protein found in a biological system with a unique "
        "three-dimensional structure and biological activity "
        "is called a native protein."
    )


def test_hindi_danda_separates_definitions():
    from eduos_ocr.generate import find_definitions

    text = (
        "प्रकाश संश्लेषण की परिभाषा: पौधों द्वारा भोजन बनाने की प्रक्रिया। "
        "गुरुत्वाकर्षण की परिभाषा: वस्तुओं के बीच आकर्षण का बल।"
    )

    definitions = find_definitions(text, "hin", [])

    assert len(definitions) == 2

    assert definitions[0]["question"] == (
        "प्रकाश संश्लेषण की परिभाषा लिखिए।"
    )
    assert definitions[0]["answer"] == (
        "पौधों द्वारा भोजन बनाने की प्रक्रिया।"
    )

    assert definitions[1]["question"] == (
        "गुरुत्वाकर्षण की परिभाषा लिखिए।"
    )
    assert definitions[1]["answer"] == (
        "वस्तुओं के बीच आकर्षण का बल।"
    )