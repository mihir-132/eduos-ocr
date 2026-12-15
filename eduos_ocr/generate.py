"""Draft question generation from pages.json records (definitions + explicit Q&A)."""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict

from .config import Settings
from .models import INFO, WARNING, Draft, Issue
from . import rules as R
from .question_quality import assess_gujarati_candidate
from .gujarati_generation import find_gujarati_reasons

SKIP_ISSUE_TYPES = {"unreadable_page", "ocr_unavailable", "ocr_failed", "language_pack_missing",
                    "garbled_text", "blank_text", "pypdf_error"}
TEXT_FAIL_TYPES = {"unreadable_page", "ocr_unavailable", "ocr_failed", "language_pack_missing",
                   "garbled_text", "blank_text"}


_TERMINAL = tuple(".à¥¤!?:;,")



def _is_numbered_heading(line: str) -> bool:
    """Recognise short numbered English and Gujarati section headings."""
    if len(line) > 45 or line.endswith(_TERMINAL):
        return False

    return bool(
        re.match(
            r"^\d+(?:\.\d+)*[.)]?\s+[A-Z\u0A80-\u0AFF]",
            line,
        )
    )


def _is_figure_caption(line: str) -> bool:
    """Recognise English and Gujarati figure captions."""
    return bool(
        re.match(
            r"^(?:Fig\.?|Figure|આકૃતિ|આકૃ\.?)\s*\d",
            line,
            re.I,
        )
    )


def _is_heading_line(line: str) -> bool:
    """Identify short headings while preserving wrapped prose."""
    line = line.strip()

    if not line:
        return False

    # Structural headings take priority over prose checks.
    if _is_numbered_heading(line):
        return True

    if _is_figure_caption(line):
        return True

    if len(line) > 45 or line.endswith(_TERMINAL):
        return False

    # Gujarati has no uppercase or lowercase distinction.
    # Preserve Gujarati prose unless a structural rule matched.
    if re.match(r"^[\u0A80-\u0AFF]", line):
        return False

    # Preserve lowercase English sentence continuations.
    if re.match(r"^[a-z]", line):
        return False

    # Preserve lines containing ordinary sentence transitions.
    if re.search(r"[.!?]\s+[A-Z]", line):
        return False

    return True




def normalize_page(text: str) -> str:
    """Normalize wrapped prose while separating structural content."""
    out: list[str] = []

    for block in re.split(r"\n[ \t]*\n+", text.replace("\r\n", "\n")):
        cur: list[str] = []
        in_caption = False

        for line in block.split("\n"):
            line = re.sub(r"\s+", " ", line).strip()

            if not line:
                continue

            # Keep figure captions separate from ordinary prose.
            if _is_figure_caption(line):
                if cur:
                    out.append(" ".join(cur))
                    cur = []

                out.append(line)
                in_caption = True
                continue

            # Short lowercase lines may continue a figure caption.
            if in_caption:
                if len(line) <= 45 and re.match(r"^[a-z]", line):
                    out.append(line)
                    continue

                in_caption = False

            if _is_heading_line(line):
                if cur:
                    out.append(" ".join(cur))
                    cur = []

                out.append(line)
            else:
                cur.append(line)

        if cur:
            out.append(" ".join(cur))

    return R.SENT.join(out)

def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace(R.SENT, " ")).strip()


def _norm_key(text: str) -> str:
    text = re.sub(r"\s+", " ", text.casefold()).strip()
    return text.strip(" .à¥¤?!:;,-\u2013")


def _make_id(filename: str, sha: str, page: int, ordinal: int, rule_id: str, q: str, a: str) -> str:
    h = hashlib.sha256("\x1f".join([filename, sha, str(page), str(ordinal), rule_id, q, a])
                       .encode("utf-8")).hexdigest()
    return "DQ-" + h[:12].upper()


def _content_flags(question: str, answer: str) -> list[str]:
    flags = []
    if R.DIAGRAM_RE.search(question) or R.DIAGRAM_RE.search(answer):
        flags.append("needs_diagram")
    if R.WORKED_Q_RE.search(question) or R.WORKED_A_RE.search(answer):
        flags.append("needs_worked_explanation")
    if R.MCQ_RE.search(question) or R.MCQ_RE.search(answer):
        flags.append("unsupported_layout")
    return flags


# ----------------------------------------------------------------------------- Q&A
def find_qa(text: str, lang: str, max_answer: int):
    """Return (pairs, spans, notes). pairs: dicts with question/answer/rule/flags/excerpt."""
    q_re, a_re = R.marker_regexes(lang)
    tokens = [(m.start(), m.end(), "Q") for m in q_re.finditer(text)]
    tokens += [(m.start(), m.end(), "A") for m in a_re.finditer(text)]
    tokens.sort()
    cleaned, last_end = [], -1
    for tok in tokens:
        if tok[0] >= last_end:
            cleaned.append(tok)
            last_end = tok[1]
    tokens = cleaned
    pairs, spans, notes = [], [], []
    consumed_to = 0
    i = 0
    while i < len(tokens):
        s, e, kind = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        if kind == "Q":
            if nxt and nxt[2] == "A":
                q_text = text[e:nxt[0]].replace(R.SENT, " ").strip()
                a_start = nxt[1]
                after = tokens[i + 2][0] if i + 2 < len(tokens) else len(text)
                seg = text[a_start:after]
                first, sep, rest = seg.partition(R.SENT)
                ans = first.strip()
                flags = []
                if sep and rest.strip():
                    flags.append("answer_truncated_at_paragraph")
                end = a_start + len(first)
                i += 2
            else:
                q_text = text[e:(nxt[0] if nxt else len(text))].split(R.SENT)[0].strip()
                ans, flags, end = "", [], e + len(q_text)
                i += 1
            if len(q_text) < 3:
                continue
            pairs.append(_pair(q_text, ans, "qa_marker", flags, text[s:end], max_answer))
            spans.append((s, end))
            consumed_to = end
        else:  # answer marker with no question marker before it
            region_start = max(consumed_to, text.rfind(R.SENT, 0, s) + 1)
            region = text[region_start:s].strip()
            m = R.INLINE_Q.search(region)
            after = nxt[0] if nxt else len(text)
            first, sep, rest = text[e:after].partition(R.SENT)
            if m and len(m.group(1).strip()) >= 8:
                q_text = m.group(1).strip()
                flags = ["answer_truncated_at_paragraph"] if sep and rest.strip() else []
                end = e + len(first)
                begin = region_start + region.rfind(q_text) if q_text in region else s
                pairs.append(_pair(q_text, first.strip(), "qa_inline", flags, text[begin:end], max_answer))
                spans.append((begin, end))
                consumed_to = end
            else:
                notes.append("answer marker without a recognisable question")
            i += 1
    return pairs, spans, notes


def _pair(question, answer, rule, flags, excerpt, max_answer):
    flags = list(flags)
    if not answer:
        flags.append("missing_answer")
    elif len(answer) > max_answer:
        flags.append("long_answer")
    flags += _content_flags(question, answer)
    return {"question": question, "answer": answer, "rule": rule, "flags": flags,
            "excerpt": re.sub(r"\s+", " ", excerpt.replace(R.SENT, " ")).strip()[:400],
            "type": "qa"}


# ----------------------------------------------------------------------------- definitions
def find_definitions(text: str, lang: str, spans: list[tuple[int, int]]):
    work = list(text)

    for s, e in spans:
        for k in range(s, min(e, len(work))):
            work[k] = R.SENT

    text = "".join(work)
    rules = R.rules_for(lang)
    found = []

    # English terms that are usually incomplete or too generic.
    weak_english_terms = {
        "example",
        "examples",
        "thing",
        "things",
        "something",
        "someone",
        "somebody",
        "anything",
        "everything",
        "it",
        "this",
        "that",
        "they",
        "he",
        "she",
        "we",
        "you",
        "i",
    }

    # English words that should not appear at the end of a definition term.
    incomplete_term_endings = {
        "of",
        "for",
        "and",
        "or",
        "with",
        "its",
        "their",
        "the",
        "a",
        "an",
        "to",
        "in",
        "by",
        "from",
        "on",
        "at",
    }

    # Answers that are too vague or merely repeat the concept name.
    weak_answer_starters = (
        "this is called",
        "these are called",
        "these compounds are called",
        "it is called",
        "they are called",
        "this compound is called",
        "this process is called",
    )

    for sentence in re.split(
        r"(?<=[.\u0964!?])\s+|" + R.SENT,
        text,
    ):
        sentence = sentence.strip()

        if len(sentence) < 8 or sentence.endswith("?"):
            continue

        for rule in rules:
            m = rule.regex.match(sentence)

            if not m:
                continue

            term = R.clean_term(m.group("term"))

            if not term:
                continue

            if len(term.split()) > R.MAX_TERM_WORDS:
                continue

            if term.isdigit():
                continue

            # Existing weak-term blocking.
            if rule.weak and R.WEAK_TERM_BLOCK.match(term):
                continue

            # Reject incomplete English concept names.
            if lang == "eng":
                term_words = term.lower().split()

                if term_words[-1] in incomplete_term_endings:
                    continue

                normalized_term = term.lower().strip(" .?!,:;")

                if normalized_term in weak_english_terms:
                    continue

                # Prevent weak patterns from treating examples or assumptions
                # as definitions.
                if rule.rule_id == "en_is_a_weak":
                    bad_starters = (
                        "assume",
                        "further assume",
                        "roughly speaking",
                        "let",
                        "suppose",
                        "consider",
                        "therefore",
                    )

                    if term.lower().startswith(bad_starters):
                        continue

            answer = (
                sentence
                if rule.answer_group == "sentence"
                else m.group("ans").strip()
            )

            # For English definitions beginning with the term,
            # keep the full source sentence as the answer.
            if lang == "eng" and rule.rule_id == "en_is_a_weak":
                if sentence.lower().startswith(term.lower()):
                    answer = sentence.strip()

            # Remove textbook enumeration labels such as:
            # (i) Monosaccharides:
            # (ii) Oligosaccharides:
            # This preserves the definition wording after the label.
            if lang == "eng":
                answer = re.sub(
                    r"^\s*\([ivxlcdm]+\)\s*[^:]{1,60}:\s*",
                    "",
                    answer,
                    flags=re.I,
                ).strip()

            # Reject very short answers only when they appear incomplete.
            if lang == "eng" and len(answer.split()) < 5:
                if not answer.strip().endswith((".", "!", "?")):
                    continue

            # Reject incomplete English sentence fragments.
            if lang == "eng" and rule.rule_id == "en_is_called":
                if sentence and sentence[0].islower():
                    continue
            # Reject sentences that define multiple concepts together.
            if lang == "eng" and rule.rule_id == "en_is_called":
                multiple_definitions = re.search(
                    r"\b(?:is|are)\s+(?:known\s+as|called)\s+\w+"
                    r".{0,100}\band\b.{0,50}\b(?:is|are)\s+"
                    r"(?:known\s+as|called)\s+\w+",
                    answer,
                    re.I,
                )

                if multiple_definitions:
                    continue

            # Reject answers that are only circular labels instead
            # of explanations.
            if lang == "eng":
                answer_lower = answer.lower().strip()

                if answer_lower.startswith(weak_answer_starters):
                    continue

                # Reject answers ending with incomplete definition wording.
                if re.search(
                    r"\b(?:is|are|was|were)\s+"
                    r"(?:called|known as|defined as)\s*$",
                    answer_lower,
                ):
                    continue

            question = rule.template.format(term=term)

            flags = ["weak_pattern"] if rule.weak else []
            flags += _content_flags(question, answer)

            found.append(
                {
                    "question": question,
                    "answer": answer,
                    "rule": rule.rule_id,
                    "flags": flags,
                    "excerpt": sentence[:400],
                    "type": "definition",
                }
            )

            break

    return found
# ----------------------------------------------------------------------------- layout checks
def layout_notes(raw_text: str, flat_text: str, n_drafts: int, has_q_marker: bool) -> list[str]:
    notes = []
    lines = raw_text.split("\n")
    tabular = [l for l in lines if l.count("\t") >= 2 or l.count("|") >= 2
               or len(re.findall(r"\s{3,}", l.strip())) >= 2]
    if len(tabular) >= 3:
        notes.append("table-like layout detected; rows are not turned into questions")
    if R.MCQ_RE.search(flat_text):
        notes.append("multiple-choice option layout detected; options are not parsed")
    if n_drafts == 0 and (flat_text.count("?") >= 2 or has_q_marker):
        notes.append("question-like text found but no explicit Q&A pair or definition was recognised")
    return notes

def find_gujarati_numbered_questions(text: str) -> list[str]:
    """Detect numbered Gujarati questions without assuming answers."""
    pattern = re.compile(
        r"(?m)^\s*\(?\d{1,2}\)?[.)]?\s*"
        r"([^\n\u2029]{8,}?\?)"
    )

    return [
        match.group(1).strip()
        for match in pattern.finditer(text)
        if re.search(r"[\u0A80-\u0AFF]", match.group(1))
    ]
# ----------------------------------------------------------------------------- main entry
def generate_drafts(pages: list[dict], settings: Settings) -> tuple[list[Draft], list[Issue]]:
    drafts: list[Draft] = []
    issues: list[Issue] = []
    for page in pages:
        name, sha, number = page["source_filename"], page["sha256"], page["page_number"]
        lang, method = page["language"], page["extraction_method"]
        page_types = {i.get("type") for i in page.get("issues", [])}
        if page_types & SKIP_ISSUE_TYPES or not page["text"].strip():
            issues.append(Issue("generation", name, sha, number, "page_skipped", INFO,
                                "no drafts generated: page text is missing or unreliable "
                                f"({', '.join(sorted(page_types & SKIP_ISSUE_TYPES)) or 'empty text'})"))
            continue
        text = normalize_page(page["text"])
        flat_text = flat(text)

        pairs, spans, notes = find_qa(text, lang, settings.max_answer_chars)
        items = pairs + find_definitions(text, lang, spans)

        # Extend Gujarati generation beyond definitions.
        if lang == "guj":

            causal_rejections = []

            reason_items = find_gujarati_reasons(
                text,
                spans,
                rejections=causal_rejections,
            )

            for rejection in causal_rejections:
                issues.append(Issue(
                    "generation",
                    name,
                    sha,
                    number,
                    rejection["reason"],
                    WARNING,
                    f"Rule: {rejection['rule']}; "
                    f"Reason: {rejection['reason']}; "
                    f"Source: {rejection['source']}"
                ))

            for item in reason_items:
                if len(item["answer"]) <= settings.max_answer_chars:
                    item["flags"] = list(dict.fromkeys(
                        item["flags"] + _content_flags(
                            item["question"],
                            item["answer"],
                        )
                    ))
                    items.append(item)

        if lang == "guj":
            numbered_questions = find_gujarati_numbered_questions(text)


            for question in numbered_questions:
                if not any(
                    question in item["question"] or item["question"] in question
                    for item in items
                ):
                    issues.append(Issue(
                        "generation", name, sha, number,
                        "missing_answer", WARNING,
                        f"numbered Gujarati exercise question needs manual answer: {question}"
                    ))
        q_re, _ = R.marker_regexes(lang)
        layout = layout_notes(page["text"], flat_text, len(items), bool(q_re.search(text)))
        for note in notes + layout:
            issues.append(Issue("generation", name, sha, number, "unsupported_layout", WARNING, note))
        page_flags = []
        if "low_confidence_ocr" in page_types:
            page_flags.append("low_confidence_ocr")
        if any("table-like" in n for n in layout):
            page_flags.append("unsupported_layout")

        for ordinal, item in enumerate(items):
            answer = item["answer"]

            if not answer.strip():
                issues.append(Issue(
                    "generation", name, sha, number,
                    "missing_answer", WARNING,
                    f"question draft excluded: answer missing ({item['rule']}); "
                    f"question: {item['question']}"
                ))
                continue

            if answer not in flat_text:
                issues.append(Issue(
                    "generation", name, sha, number,
                    "answer_not_in_source", WARNING,
                    f"dropped draft: answer text not found verbatim on the page ({item['rule']})"
                ))
                continue


            # Apply Gujarati-specific question and answer validation.
            quality_flags = []

            if lang == "guj":
                quality = assess_gujarati_candidate(
                    item["question"],
                    answer,
                )

                if quality.decision == "reject":
                    issues.append(Issue(
                        "generation",
                        name,
                        sha,
                        number,
                        "question_quality_rejected",
                        WARNING,
                        f"Rule: {item['rule']}; "
                        f"Flags: {', '.join(quality.flags)}; "
                        f"Reasons: {'; '.join(quality.reasons)}; "
                        f"Question: {item['question']}; "
                        f"Answer: {answer}"
                    ))
                    continue

                quality_flags = quality.flags

            flags = list(dict.fromkeys(
                item["flags"] + page_flags + quality_flags
            ))

            drafts.append(Draft(
                draft_id=_make_id(name, sha, number, ordinal, item["rule"], item["question"], answer),
                question_language=lang, question_type=item["type"], question=item["question"],
                answer=answer, source_filename=name, source_sha256=sha, page_number=number,
                extraction_method=method, rule_id=item["rule"], flags=flags, duplicate_of="",
                source_excerpt=item["excerpt"]))
    mark_duplicates(drafts)
    return drafts, issues


def mark_duplicates(drafts: list[Draft]) -> None:
    """Exact (normalised) duplicates point at the first occurrence; same question with a
    different answer is flagged so a reviewer can pick the right one."""
    first_pair: dict[tuple[str, str], str] = {}
    answers_by_q: dict[str, set[str]] = defaultdict(set)
    for d in drafts:
        if d.answer:
            answers_by_q[_norm_key(d.question)].add(_norm_key(d.answer))
    for d in drafts:
        key = (_norm_key(d.question), _norm_key(d.answer))
        if key in first_pair:
            d.duplicate_of = first_pair[key]
            d.flags.append("duplicate")
        else:
            first_pair[key] = d.draft_id
        if len(answers_by_q.get(key[0], ())) > 1 and "same_question_different_answer" not in d.flags:
            d.flags.append("same_question_different_answer")
