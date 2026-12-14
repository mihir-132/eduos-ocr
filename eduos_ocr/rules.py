"""Regular-expression rules (Python `re` only) for definitions, explicit Q&A and review flags.

Every rule is deliberately conservative: it only fires on explicit wording such as
"X is defined as ...", "प्रश्न: ... उत्तर: ...", "X એટલે ...". Anything looser is either
skipped or marked as a weak pattern so a reviewer knows to double-check it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SENT = "\u2029"  # paragraph separator inserted between blank-line separated blocks

# ----------------------------------------------------------------------------- Q&A markers
Q_MARKERS = {
    "eng": r"(?<![A-Za-z])(?:Question|Q)\s*\.?\s*\d{0,3}\s*[:.)\-\u2013]",
    "hin": r"(?<![\u0900-\u097F])(?:प्रश्न|प्र)\s*\.?\s*\d{0,3}\s*[:.)\-\u2013]",
    "guj": r"(?<![\u0A80-\u0AFF])(?:પ્રશ્ન|પ્ર)\s*\.?\s*\d{0,3}\s*[:.)\-\u2013]",
}
A_MARKERS = {
    "eng": r"(?<![A-Za-z])(?:Answer|Ans)\s*\.?\s*\d{0,3}\s*[:.\-\u2013]|(?<![A-Za-z])A\s*\d{0,3}\s*:",
    "hin": r"(?<![\u0900-\u097F])(?:उत्तर|उ)\s*\.?\s*\d{0,3}\s*[:.)\-\u2013]",
    "guj": r"(?<![\u0A80-\u0AFF])(?:જવાબ|ઉત્તર)\s*\.?\s*\d{0,3}\s*[:.)\-\u2013]",
}
INLINE_Q = re.compile(r"([^.!?।]*\?)$")  # a question sentence directly before an answer marker


def marker_regexes(lang: str) -> tuple[re.Pattern, re.Pattern]:
    langs = {"eng"} | ({lang} if lang in Q_MARKERS else set(Q_MARKERS))
    ordered = [l for l in ("eng", "hin", "guj") if l in langs]
    q = re.compile("|".join(f"(?:{Q_MARKERS[l]})" for l in ordered))
    a = re.compile("|".join(f"(?:{A_MARKERS[l]})" for l in ordered))
    return q, a


# ----------------------------------------------------------------------------- definitions
@dataclass(frozen=True)
class DefRule:
    rule_id: str
    lang: str
    regex: re.Pattern
    template: str          # question text; {term} is filled from the source wording
    answer_group: str      # "ans" -> that group; "sentence" -> whole source sentence
    weak: bool = False


_E_TERM = r"[A-Za-z][^,;:.]{0,60}?"
DEFINITION_RULES: list[DefRule] = [
    # ---- English
    DefRule("en_defined_as", "eng",
            re.compile(rf"^(?:Definition\s*[:\-\u2013]\s*)?(?P<term>{_E_TERM})\s+(?:is|are)\s+defined\s+as\s+(?P<ans>.+)$"),
            "Define {term}.", "ans"),
    DefRule("en_refers_to", "eng",
            re.compile(rf"^(?P<term>{_E_TERM})\s+(?:refers|refer)\s+to\s+(?P<ans>.+)$"),
            "What is meant by {term}?", "ans"),
    DefRule("en_definition_of", "eng",
            re.compile(r"^Definition\s+of\s+(?P<term>[^:\u2013\-]{1,60}?)\s*[:\u2013\-]\s*(?P<ans>.+)$", re.I),
            "Define {term}.", "ans"),
    DefRule("en_definition_label", "eng",
            re.compile(r"^Definition\s*[:\-\u2013]\s*(?P<term>[A-Za-z][^:\u2013\u2014]{0,60}?)\s+[\u2013\u2014-]\s+(?P<ans>.+)$"),
            "Define {term}.", "ans"),
    DefRule("en_is_called", "eng",
            re.compile(r"^(?P<pre>.+?),?\s+(?:is|are)\s+(?:called|known\s+as|termed)\s+"
                       r"(?P<term>(?:(?:a|an|the)\s+)?[A-Za-z][A-Za-z\- ]{0,40}?)\s*[.]?$", re.I),
            "What is meant by {term}?", "sentence"),
    DefRule("en_is_a_weak", "eng",
            re.compile(r"^(?P<term>(?:The\s+|A\s+|An\s+)?[A-Z][A-Za-z\-]*(?:\s+[A-Za-z\-]+){0,3})\s+"
                       r"(?:is|are)\s+(?P<ans>(?:a|an|the)\s+.+)$"),
            "What is {term}?", "ans", weak=True),
    # ---- Hindi
    DefRule("hi_vah_hai", "hin",
            re.compile(r"^(?P<term>[^,।:]{2,60}?)\s+(?P<ans>(?:वह|वे|वो)\s+.+)$"),
            "{term} की परिभाषा लिखिए।", "ans"),
    DefRule("hi_use_kahte_hain", "hin",
            re.compile(r"^(?P<pre>.+?),?\s+(?:उसे|इसे|उन्हें)\s+(?P<term>[^,।:]{2,50}?)\s+"
                       r"(?:कहते|कहा\s+जाता|कहलाता|कहलाती|कहलाते)\s*(?:है|हैं)?\s*[।.]?$"),
            "{term} किसे कहते हैं?", "sentence"),
    DefRule("hi_paribhasha", "hin",
            re.compile(r"^(?P<term>[^:।]{2,60}?)\s+की\s+परिभाषा\s*[:\-\u2013]\s*(?P<ans>.+)$"),
            "{term} की परिभाषा लिखिए।", "ans"),
    DefRule("hi_paribhasha_label", "hin",
            re.compile(r"^परिभाषा\s*[:\-\u2013]\s*(?P<term>[^:\u2013\u2014]{2,60}?)\s+[\u2013\u2014-]\s+(?P<ans>.+)$"),
            "{term} की परिभाषा लिखिए।", "ans"),
    DefRule("hi_se_tatparya", "hin",
            re.compile(r"^(?P<term>[^,।:]{2,60}?)\s+से\s+(?:तात्पर्य|अभिप्राय|आशय)\s+(?P<ans>.+)$"),
            "{term} से क्या तात्पर्य है?", "ans"),
    DefRule("hi_ek_hai_weak", "hin",
            re.compile(r"^(?P<term>[^,।\s]+(?:\s+[^,।\s]+){0,3})\s+(?P<ans>एक\s+.+(?:है|हैं)\s*[।.]?)$"),
            "{term} क्या है?", "ans", weak=True),
    # ---- Gujarati

    DefRule("gu_etle", "guj",
            re.compile(
                r"^(?P<term>[^,.:]{2,60}?)\s+એટલે"
                r"(?!\s+કે(?![\u0A80-\u0AFF]))"
                r"\s+(?P<ans>.+)$"
            ),
            "{term} એટલે શું?", "ans"),

    DefRule("gu_tene_kahevay", "guj",
            re.compile(r"^(?P<pre>.+?),?\s+તેને\s+(?P<term>[^,.:]{2,50}?)\s+"
                       r"(?:કહેવાય\s+છે|કહે\s+છે|કહેવામાં\s+આવે\s+છે|કહેવાય)\s*[.]?$"),
            "{term} કોને કહેવાય?", "sentence"),
    DefRule("gu_vyakhya", "guj",
            re.compile(r"^(?P<term>[^:.]{2,60}?)\s+ની\s+વ્યાખ્યા\s*[:\-\u2013]\s*(?P<ans>.+)$"),
            "{term}ની વ્યાખ્યા આપો.", "ans"),
    DefRule("gu_e_chhe_weak", "guj",
            re.compile(r"^(?P<term>\S+(?:\s+\S+){0,3}?)\s+એ\s+(?P<ans>.+\s+છે\s*[.]?)$"),
            "{term} શું છે?", "ans", weak=True),
]

WEAK_TERM_BLOCK = re.compile(
    r"^(?:it|this|that|there|these|those|which|who|he|she|they|we|you|i|"
    r"यह|वह|ये|वे|इस|उस|आ|તે|આ)\b", re.I)
MAX_TERM_WORDS = 6


def rules_for(lang: str) -> list[DefRule]:
    if lang in ("eng", "hin", "guj"):
        return [r for r in DEFINITION_RULES if r.lang == lang]
    return list(DEFINITION_RULES)


def clean_term(term: str) -> str:
    term = term.strip().strip("\"'\u201c\u201d\u2018\u2019").strip()
    term = re.sub(r"^(?:the|a|an)\s+", "", term, flags=re.I)
    return term.strip(" ,;:-")


# ----------------------------------------------------------------------------- review flags
DIAGRAM_RE = re.compile(
    r"\b(?:diagram|sketch|draw|labell?ed|labell?ing|fig(?:ure)?\.?\s*\d+|circuit\s+diagram|ray\s+diagram)\b"
    r"|चित्र|आकृति|रेखाचित्र|नामांकित|आरेख|બનાવો|ચિત્ર|આકૃતિ|રેખાચિત્ર|નામાંકિત|દોરો|આલેખ|દોરી",
    re.I)
WORKED_Q_RE = re.compile(
    r"\b(?:derive|derivation|prove|proof|show\s+that|solve|calculate|compute|numerical|"
    r"explain|justify|with\s+the\s+help\s+of)\b"
    r"|सिद्ध|व्युत्पन्न|हल\s+कीजिए|गणना|समझाइए|स्पष्ट\s+कीजिए|उदाहरण\s+सहित|"
    r"સાબિત|સમજાવો|ગણતરી|ઉકેલો|તારવો|સ્પષ્ટ\s+કરો",
    re.I)
WORKED_A_RE = re.compile(r"\bstep\s*\d|\bstep[- ]by[- ]step\b|चरण\s*\d|પગલું\s*\d|પગલાં\s*\d", re.I)
MCQ_RE = re.compile(r"\((?:a|A|अ|અ)\).{0,200}?\((?:b|B|ब|બ)\)", re.S)
Q_LIKE_RE = re.compile(r"\?")
