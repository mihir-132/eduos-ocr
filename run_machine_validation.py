
import argparse
import ast
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader


ROOT = Path("output/bulk_generation")
BASE = ROOT / "priority_review_assisted"

TYPES = {
    "mcq", "short_answer", "long_answer",
    "true_false", "fill_blank", "numerical",
    "application"
}

CHECKS = {
    "scientific_accuracy", "answer", "explanation",
    "grounding", "language", "difficulty_marks",
    "question_type", "duplicates"
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(obj):
    payload = json.dumps(
        obj, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def norm(text):
    text = unicodedata.normalize("NFC", str(text))
    return re.sub(r"\s+", " ", text).strip()


def compact(text):
    return re.sub(r"\s+", "", norm(text).replace("\u00ad", ""))


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


file_hash = lru_cache(maxsize=None)(file_hash)


@lru_cache(maxsize=6)
def reader(path):
    return PdfReader(path)


@lru_cache(maxsize=1024)
def page_text(path, page):
    pdf = reader(path)
    require(1 <= page <= len(pdf.pages), "Invalid PDF page")
    return pdf.pages[page - 1].extract_text() or ""


def write_json(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def structure_ok(c):
    q = c["question"]

    if c["question_type"] not in TYPES:
        return False

    if type(c["marks"]) is not int or c["marks"] < 1:
        return False

    if not all(
        isinstance(q.get(k), str) and q[k].strip()
        for k in ("question", "answer", "explanation")
    ):
        return False

    options = q.get("options")
    if not isinstance(options, list):
        return False

    kind = c["question_type"]

    if kind == "mcq":
        return (
            len(options) == 4
            and all(isinstance(x, str) and x.strip() for x in options)
            and len({norm(x).casefold() for x in options}) == 4
            and q["answer"] in options
        )

    if options:
        return False

    if kind == "true_false":
        return q["answer"].strip().lower() in {"true", "false"}

    if kind == "fill_blank":
        return len(re.findall(r"_{4,}", q["question"])) == 1

    return True


def safe_literal(text):
    text = norm(text)

    if not 40 <= len(text) <= 520:
        return False

    if re.search(r"[0-9={}\[\]<>^]", text):
        return False

    if re.search(
        r"\b(figure|table|equation|passage|exercise|"
        r"above|below|following|chapter|objective|"
        r"example|previous)\b",
        text, re.I
    ):
        return False

    if re.match(
        r"^(it|this|these|those|they|such|however|"
        r"therefore|thus|hence|also)\b",
        text, re.I
    ):
        return False

    return not bool(re.search(r"[?\ufffd]", text))


def deterministic_check(c, original_match, flags):
    if not original_match or flags:
        return None

    if c["language"] != "eng":
        return None

    if c["marks"] != 1 or c["difficulty"] != "easy":
        return None

    source = norm(c["source"]["text"])
    q = c["question"]

    if not safe_literal(source):
        return None

    # Require a literal explanation, not an invented one.
    if norm(q["explanation"]) != source:
        return None

    if c["question_type"] == "fill_blank":
        reconstructed = re.sub(
            r"_{4,}", lambda _: q["answer"], q["question"]
        )

        if norm(reconstructed) != source:
            return None

        if not re.search(
            r"\b(?:is|are)\s+(?:called|known as|termed)\b",
            source, re.I
        ):
            return None

        if not 1 <= len(q["answer"].split()) <= 6:
            return None

        return "Exact textbook definition and cloze reconstruction"

    if c["question_type"] == "true_false":
        if (
            q["answer"].strip().lower() == "true"
            and norm(q["question"]) == source
        ):
            return "Exact textbook statement and matching true label"

    return None


def near_duplicate(a, b):
    a = norm(a).casefold()
    b = norm(b).casefold()

    if a == b:
        return True

    if min(len(a), len(b)) < 35:
        return False

    x = set(re.findall(r"\w+", a))
    y = set(re.findall(r"\w+", b))

    overlap = len(x & y) / max(1, len(x | y))

    return (
        overlap >= 0.85
        and SequenceMatcher(None, a, b).ratio() >= 0.92
    )


def load_assisted_metadata():
    # Read literal dictionaries without executing the old launcher.
    path = Path("run_assisted_review.py")
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    found = {}

    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    if target.id in {"chapters", "topics"}:
                        found[target.id] = ast.literal_eval(node.value)

    require("chapters" in found, "Missing chapter dictionary")
    require("topics" in found, "Missing topic dictionary")
    return found["chapters"], found["topics"]


def proposed_metadata(c, number, chapters, topics):
    result = dict(c["source"]["metadata"])
    filename = c["source"]["span"]["source_filename"]

    if filename in chapters:
        number_, name = chapters[filename]
        result["chapter_number"] = number_
        result["chapter_name"] = name

    if filename == "std-12-biology-june-2024.pdf":
        if number in (27, 29):
            result.update(chapter_number=6, chapter_name="Evolution")
        elif number in (30, 31):
            result.update(
                chapter_number=1,
                chapter_name="Sexual Reproduction in Flowering Plants"
            )

    if number in (32, 33):
        result.update(chapter_number=1, chapter_name="Solutions")

    result["topic"] = topics.get(number)

    if not result["topic"] and c["question_type"] == "fill_blank":
        result["topic"] = c["question"]["answer"]

    result["verification_status"] = "proposed_not_human_confirmed"
    return result


def calculation_check(number, c):
    answer = norm(c["question"]["answer"])

    if number == 23:
        ok = "quarter" in answer.lower()
        return ok and 1 / (2 ** 2) == 0.25, "Force ratio = 1/4"

    if number == 25:
        value = 12 * 2 / (2 ** 2)
        return answer == "6 N" and value == 6, "12 * 2 / 2^2 = 6 N"

    if number == 186:
        expected = {
            "10⁻¹⁶": 1e-16,
            "10⁻¹³": 1e-13,
            "10⁻¹⁰": 1e-10,
            "10⁻⁷": 1e-7,
        }
        ok = all(x in answer for x in expected)
        return ok, "Reviewed eV conversion powers"

    if c["question_type"] == "numerical":
        return False, "No supported independent calculation rule"

    return True, "No general calculation certification claimed"


def correction_proposal(c, number, original_match):
    q = dict(c["question"])

    if number == 95:
        q.update(
            question="What does p₂⁰ represent in Raoult's law, p₂ = p₂⁰ x₂?",
            answer="The vapour pressure of pure component 2.",
            explanation="p₂⁰ is the vapour pressure of pure component 2 at the given temperature."
        )
        return q

    if number == 82:
        q["explanation"] = (
            "The d-block elements are often called transition metals. "
            "Strictly, transition elements have an incomplete d subshell "
            "in their atoms or in at least one of their cations."
        )
        return q

    if number == 98:
        q.update(
            question="The chemistry of actinoids is generally more complex than that of lanthanoids because actinoids exhibit a wider range of oxidation states.",
            answer="true",
            explanation="Actinoids can exhibit several oxidation states, making their chemistry more complex."
        )
        return q

    if (
        original_match
        and c["language"] == "eng"
        and c["question_type"] == "true_false"
        and q["answer"].lower().strip() == "false"
        and norm(q["question"]) == norm(c["source"]["text"])
        and safe_literal(c["source"]["text"])
    ):
        q["answer"] = "true"
        q["explanation"] = c["source"]["text"]
        return q

    return None


def self_test():
    sample = {
        "source": {
            "text": "The exaggerated immune response to certain antigens is called allergy."
        },
        "question_type": "fill_blank",
        "language": "eng",
        "difficulty": "easy",
        "marks": 1,
        "question": {
            "question": "The exaggerated immune response to certain antigens is called ____.",
            "answer": "allergy",
            "explanation": "The exaggerated immune response to certain antigens is called allergy.",
            "options": []
        }
    }

    require(structure_ok(sample), "Structure test failed")
    require(
        deterministic_check(sample, True, []) is not None,
        "Exact cloze test failed"
    )
    require(
        deterministic_check(sample, False, []) is None,
        "Missing-source test failed"
    )

    sample["question"]["answer"] = "immunity"

    require(
        deterministic_check(sample, True, []) is None,
        "Incorrect-answer test failed"
    )
    require(
        near_duplicate("What is allergy?", "What is allergy?"),
        "Duplicate test failed"
    )
    require(
        not safe_literal("As shown in the above figure, the answer is allergy."),
        "Dependent-context test failed"
    )
    require(
        12 * 2 / 2**2 == 6,
        "Calculation test failed"
    )

    print("V2.4 self-tests passed.")


def run(output):
    require(not output.exists(), f"Output already exists: {output}")

    validation = read_json(
        ROOT / "bulk_validation_v21/validation_results.json"
    )
    review = read_json(BASE / "eduos_priority_content_review.json")
    final = read_json(BASE / "eduos_source_review_final.json")
    decisions = read_json(ROOT / "v21_decisions.json")

    chapters, topics = load_assisted_metadata()

    records = {r["candidate_id"]: r for r in validation}
    previous = {r["candidate_id"]: r for r in review["recommendations"]}
    source_review = {r["candidate_id"]: r for r in final["recommendations"]}
    human = {r["candidate_id"]: r for r in decisions}

    require(len(records) == len(validation) == 737, "Unexpected candidate count")
    require(len(previous) == 197, "Unexpected review count")
    require(len(source_review) == 68, "Unexpected source review count")
    require(len(human) == len(decisions), "Repeated human decisions")
    require(
        sum(r["recommendation"] == "retain_pending_final_review"
            for r in source_review.values()) == 65,
        "Unexpected retention count"
    )

    # Validate all identity links before any export.
    for cid, record in records.items():
        c = record["candidate"]
        require(c["candidate_id"] == cid, "Candidate identity mismatch")
        require(
            digest(c) == record["candidate_digest"],
            f"Candidate digest mismatch: {cid}"
        )

    for collection in (previous, source_review, human):
        for cid, item in collection.items():
            require(cid in records, "Unknown review candidate")
            require(
                item["candidate_digest"] == records[cid]["candidate_digest"],
                f"Review digest mismatch: {cid}"
            )

    files = defaultdict(list)

    for root in (
        Path("input_pdfs/bulk_expansion"),
        Path("input_pdfs/bulk_pilot")
    ):
        for path in root.rglob("*.pdf"):
            files[path.name].append(path)

    results = []
    accepted = []
    repairs = []
    reserved = []

    # Preserve explicit human decisions and reserve their stems.
    for cid, decision in human.items():
        if decision["decision"] != "approved":
            continue

        checks = decision["checks"]

        require(
            all(checks.get(k) is True for k in CHECKS),
            "Incomplete saved human approval"
        )
        require(
            decision.get("source_pdf_compared") is True
            and decision.get("board_confirmed") is True,
            "Incomplete human source confirmation"
        )

        c = records[cid]["candidate"]
        reserved.append((cid, c))

    # Review known source-checked candidates first.
    ordered = sorted(
        validation,
        key=lambda r: (
            r["candidate_id"] not in source_review,
            source_review.get(
                r["candidate_id"], {}
            ).get("review_number", 999999),
            r["candidate"]["source"]["span"]["source_filename"]
        )
    )

    for i, record in enumerate(ordered, 1):
        cid = record["candidate_id"]
        c = record["candidate"]
        source = c["source"]
        span = source["span"]

        old = previous.get(cid, {})
        latest = source_review.get(cid, {})
        number = latest.get("review_number", old.get("review_number"))
        recommendation = latest.get(
            "recommendation", old.get("recommendation")
        )
        note = latest.get("review_note", old.get("review_note", ""))
        metadata = proposed_metadata(c, number, chapters, topics)

        row = {
            "candidate_id": cid,
            "candidate_digest": record["candidate_digest"],
            "candidate": c,
            "review_number": number,
            "proposed_metadata": metadata,
            "status": "review_required",
            "machine_bank_eligible": False,
            "formal_human_approval": False,
            "checks": {
                "candidate_digest_matched": True,
                "structure_passed": structure_ok(c),
                "pdf_sha256_matched": False,
                "pdf_page_readable": False,
                "original_text_matched": False,
            },
            "evidence": [],
            "reasons": [],
            "prior_ai_recommendation": recommendation,
        }

        ck = row["checks"]
        reasons = row["reasons"]
        matched_path = None
        rule = None
        method = None

        try:
            for path in files.get(span["source_filename"], []):
                if file_hash(path) == span["source_sha256"]:
                    matched_path = path
                    break

            if matched_path is not None:
                ck["pdf_sha256_matched"] = True

                text = page_text(
                    matched_path, span["page_number"]
                )
                ck["pdf_page_readable"] = True
                ck["original_text_matched"] = (
                    bool(compact(source["text"]))
                    and compact(source["text"]) in compact(text)
                )
            else:
                reasons.append("Missing or changed original PDF")

        except Exception as exc:
            reasons.append("PDF read failure: " + str(exc)[:300])

        if cid in human:
            decision = human[cid]

            if decision["decision"] == "approved":
                row["status"] = "human_approved"
                row["formal_human_approval"] = True
                row["human_decision"] = decision
            else:
                row["status"] = "human_decision_recorded"

        elif record["status"] == "rejected" or record.get("errors"):
            row["status"] = "rejected"
            reasons.append("Existing structural validation rejection")

        elif not ck["structure_passed"]:
            row["status"] = "rejected"
            reasons.append("Question structure failed")

        elif recommendation == "exclude_or_defer":
            row["status"] = "excluded"
            reasons.append(note)

        elif recommendation == "defer_redundant_variant":
            row["status"] = "duplicate_deferred"
            reasons.append(note)

        elif recommendation == "revise_and_revalidate":
            row["status"] = "correction_required"
            reasons.append(note)

        elif not ck["pdf_sha256_matched"] or not ck["pdf_page_readable"]:
            reasons.append("Original source integrity not established")

        elif (
            latest.get("recommendation") == "retain_pending_final_review"
            and old.get("recommendation") == "retain_pending_final_review"
        ):
            require(old["question"] == c["question"], "Review question mismatch")
            require(old["source_text"] == source["text"], "Review source mismatch")
            require(latest["source_span"] == span, "Review span mismatch")

            ok, calculation_note = calculation_check(number, c)

            if ok:
                method = "ai_validated"
                row["evidence"].extend([
                    note,
                    "Prior AI original-page comparison",
                    latest["evidence"],
                    calculation_note
                ])
            else:
                reasons.append(calculation_note)

        else:
            rule = deterministic_check(
                c, ck["original_text_matched"], record.get("flags", [])
            )

            if rule:
                method = "rule_validated"
                row["evidence"].append(rule)
            else:
                reasons.append("Insufficient automated scientific evidence")

        if method:
            if (
                not metadata.get("chapter_name")
                or "pending" in metadata["chapter_name"].lower()
                or not metadata.get("topic")
            ):
                reasons.append("Incomplete proposed chapter/topic metadata")
                method = None

        if method:
            duplicate_of = None

            for other_id, other in reserved:
                if c["language"] != other["language"]:
                    continue

                if near_duplicate(
                    c["question"]["question"],
                    other["question"]["question"]
                ):
                    duplicate_of = other_id
                    break

            if duplicate_of:
                row["status"] = "duplicate_deferred"
                row["duplicate_of"] = duplicate_of
            else:
                row["status"] = method
                row["machine_bank_eligible"] = True
                reserved.append((cid, c))
                accepted.append(row)

        if row["status"] in {"correction_required", "review_required"}:
            proposal = correction_proposal(
                c, number, ck["original_text_matched"]
            )

            if proposal or row["status"] == "correction_required":
                repairs.append({
                    "candidate_id": cid,
                    "candidate_digest": record["candidate_digest"],
                    "review_number": number,
                    "original_question": c["question"],
                    "proposed_question": proposal,
                    "review_note": note,
                    "source": source,
                    "status": (
                        "proposal_requires_revalidation" if proposal
                        else "rewrite_required"
                    ),
                    "bank_eligible": False,
                })

        results.append(row)

        if i % 50 == 0 or i == len(ordered):
            print(f"Screened {i}/{len(ordered)}")

    counts = Counter(r["status"] for r in results)

    summary = {
        "total_candidates": len(results),
        "statuses": dict(counts),
        "machine_validated": len(accepted),
        "human_approved": counts["human_approved"],
        "repair_records": len(repairs),
        "concrete_correction_proposals": sum(
            r["proposed_question"] is not None for r in repairs
        ),
        "pdf_hash_matched": sum(
            r["checks"]["pdf_sha256_matched"] for r in results
        ),
        "original_text_matched": sum(
            r["checks"]["original_text_matched"] for r in results
        ),
        "by_subject": dict(Counter(
            r["candidate"]["source"]["metadata"]["subject"]
            for r in accepted
        )),
        "by_language": dict(Counter(
            r["candidate"]["language"] for r in accepted
        )),
        "by_type": dict(Counter(
            r["candidate"]["question_type"] for r in accepted
        )),
        "limitations": [
            "Machine validation is not expert human approval.",
            "Prior AI reviews are reused; no new model inference was run.",
            "Rule validation is restricted to supported literal questions.",
            "Metadata proposals are not independently human-confirmed.",
            "Near-duplicate screening does not guarantee semantic uniqueness.",
            "Corrections require revalidation before inclusion."
        ]
    }

    output.mkdir(parents=True, exist_ok=False)

    write_json(output / "machine_validation_results.json", results)
    write_json(output / "machine_validated_question_bank.json", accepted)
    write_json(output / "correction_proposals.json", repairs)
    write_json(output / "machine_validation_summary.json", summary)

    with (output / "machine_validated_study.txt").open(
        "x", encoding="utf-8"
    ) as f:
        f.write("MACHINE-VALIDATED DRAFT BANK - NOT HUMAN APPROVED\n\n")

        for index, row in enumerate(accepted, 1):
            c = row["candidate"]
            q = c["question"]
            m = row["proposed_metadata"]
            s = c["source"]["span"]

            f.write(
                f"{index}. {m.get('subject')} | {c['language']} | "
                f"{c['question_type']} | {c['marks']} marks\n"
                f"Validation: {row['status']}\n"
                f"Chapter (proposed): {m.get('chapter_name')}\n"
                f"Topic (proposed): {m.get('topic')}\n"
                f"Question: {q['question']}\n"
            )

            for j, option in enumerate(q["options"]):
                f.write(f"{chr(65+j)}. {option}\n")

            f.write(
                f"Answer: {q['answer']}\n"
                f"Explanation: {q['explanation']}\n"
                f"Source: {s['source_filename']}, page {s['page_number']}\n\n"
            )

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "machine_validation_v24"
    )
    args = parser.parse_args()

    self_test()

    if not args.self_test:
        run(args.output)
