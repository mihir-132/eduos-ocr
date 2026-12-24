
"""Execute and evaluate the English Chemistry cleaning pilot."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from eduos_ocr.content_cleaning import clean_pages, clean_page, replay_changes


ROOT = Path(__file__).resolve().parents[1]

INPUT = (
    ROOT
    / "output/development_pilot/chemistry_eng_auto/pages.json"
)

OUTPUT = (
    ROOT
    / "output/development_pilot/chemistry_eng_cleaned_v11"
)

EXPECTED_HASH = (
    "e7aedb4059f435db596bd76015684fa1186"
    "be8d6bee4ee4a6c3f2e81f58585be"
)

METADATA = {
    "board": "CBSE",
    "standard": 12,
    "medium": "English",
    "subject": "Chemistry",
    "chapter_number": 7,
    "chapter_name": "Alcohols, Phenols and Ethers",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main():
    print("Starting content cleaning pilot...")

    # Preserve the original extraction.
    original_bytes = INPUT.read_bytes()
    input_hash = hashlib.sha256(original_bytes).hexdigest()

    pages = json.loads(
        original_bytes.decode("utf-8-sig")
    )

    require(len(pages) == 34, "Unexpected page count")

    require(
        [p["page_number"] for p in pages]
        == list(range(1, 35)),
        "Missing or unordered physical pages",
    )

    require(
        all(p["sha256"] == EXPECTED_HASH for p in pages),
        "Unexpected source hash",
    )

    require(
        all(p["language"] == "eng" for p in pages),
        "Unexpected source language",
    )

    cleaned = clean_pages(pages, METADATA)

    require(
        len(cleaned) == len(pages),
        "Page count changed during cleaning",
    )

    # Validate preservation and eligibility safeguards.
    for original, result in zip(pages, cleaned):
        require(replay_changes(original["text"], result["applied_changes"]) == result["cleaned_text"], "Audit replay failed")
        second = clean_page({**original, "text": result["cleaned_text"]}, METADATA)
        require(second["cleaned_text"] == result["cleaned_text"] and not second["applied_changes"], "Idempotence failed")
        require(
            result["raw_text"] == original["text"],
            "Original text was not preserved",
        )

        require(
            result["source_sha256"] == original["sha256"],
            "Source hash changed",
        )

        require(
            result["page_number"] == original["page_number"],
            "Physical page number changed",
        )

        require(
            result["source_filename"]
            == original["source_filename"],
            "Source filename changed",
        )

        require(
            result["original_issues"] == original["issues"],
            "Original issues changed",
        )

        require(
            result["generation_eligibility"] == "pending",
            "Unexpected generation eligibility",
        )

        require(
            result["review_status"] == "pending",
            "Unexpected review status",
        )

        require(
            bool(result["cleaned_text"].strip()),
            "Cleaning produced an empty page",
        )

    require(
        INPUT.read_bytes() == original_bytes,
        "Original extraction file was modified",
    )

    rule_counts = Counter(
        change["rule_id"]
        for page in cleaned
        for change in page["applied_changes"]
    )

    flag_counts = Counter(
        flag
        for page in cleaned
        for flag in page["quality_flags"]
    )

    raw_chars = sum(
        len(p["raw_text"]) for p in cleaned
    )

    cleaned_chars = sum(
        len(p["cleaned_text"]) for p in cleaned
    )

    report = {
        "pilot": "chemistry_eng_cleaning_v11",
        "metadata": METADATA,
        "source_sha256": EXPECTED_HASH,
        "input_pages_json_sha256": input_hash,
        "input_pages": len(pages),
        "output_pages": len(cleaned),
        "raw_characters": raw_chars,
        "cleaned_characters": cleaned_chars,
        "character_reduction": raw_chars - cleaned_chars,
        "character_reduction_percent": round(
            (raw_chars - cleaned_chars)
            / max(raw_chars, 1) * 100,
            2,
        ),
        "pages_modified": sum(
            p["raw_text"] != p["cleaned_text"]
            for p in cleaned
        ),
        "pages_unchanged": sum(
            p["raw_text"] == p["cleaned_text"]
            for p in cleaned
        ),
        "total_applied_changes": sum(
            rule_counts.values()
        ),
        "changes_by_rule": dict(sorted(rule_counts.items())),
        "pages_with_quality_flags": sum(
            bool(p["quality_flags"]) for p in cleaned
        ),
        "pages_without_quality_flags": sum(
            not p["quality_flags"] for p in cleaned
        ),
        "quality_flag_counts": dict(
            sorted(flag_counts.items())
        ),
        "empty_cleaned_pages": sum(
            not p["cleaned_text"].strip()
            for p in cleaned
        ),
        "review_status_counts": dict(
            Counter(p["review_status"] for p in cleaned)
        ),
        "generation_eligibility_counts": dict(
            Counter(
                p["generation_eligibility"]
                for p in cleaned
            )
        ),
        "sequential_audit_replay_verified": True,
        "idempotence_verified": True,
        "raw_text_preserved": True,
        "source_provenance_preserved": True,
        "original_input_unchanged": True,
    }

    page_report = [
        {
            "page_number": p["page_number"],
            "raw_characters": len(p["raw_text"]),
            "cleaned_characters": len(p["cleaned_text"]),
            "change_count": len(p["applied_changes"]),
            "quality_flags": p["quality_flags"],
            "review_status": p["review_status"],
        }
        for p in cleaned
    ]

    audit = [
        {
            "source_filename": p["source_filename"],
            "source_sha256": p["source_sha256"],
            "page_number": p["page_number"],
            "change_index": index,
            **change,
        }
        for p in cleaned
        for index, change in enumerate(
            p["applied_changes"], start=1
        )
    ]

    OUTPUT.mkdir(parents=True, exist_ok=True)

    write_json(OUTPUT / "cleaned_pages.json", cleaned)
    write_json(OUTPUT / "cleaning_report.json", report)
    write_json(OUTPUT / "page_quality_report.json", page_report)
    write_json(OUTPUT / "cleaning_audit.json", audit)

    print(json.dumps(report, ensure_ascii=False, indent=2))

    print("\nOutput directory:", OUTPUT)
    print("Content cleaning pilot completed successfully.")


if __name__ == "__main__":
    main()
