
import argparse
import csv
from collections import Counter
from pathlib import Path

from eduos_ocr.question_quality import (
    _scientific_notation_problems,
    _scientific_notation_v2_problems,
)


SCIENCE_FLAG = "suspected_scientific_notation_corruption"


REPORT_FIELDS = [
    "review_id",
    "draft_id",
    "source_filename",
    "source_sha256",
    "page_number",
    "question_language",
    "question_type",
    "rule_id",
    "affected_field",
    "suspicious_expression",
    "detection_reason",
    "detector_version",
    "question",
    "answer",
    "source_excerpt",
    "draft_flags",
    "review_status",
    "source_verified",
    "verified_notation",
    "reviewer_notes",
]


def build_review_report(input_path, output_path):
    input_path = Path(input_path)
    output_path = Path(output_path)

    if input_path.resolve() == output_path.resolve():
        raise ValueError(
            "Input and output paths must be different."
        )

    with input_path.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        drafts = list(csv.DictReader(file))

    review_rows = []
    flagged_draft_ids = set()
    detected_draft_ids = set()
    seen = set()

    gujarati_drafts = [
        row for row in drafts
        if row["question_language"] == "guj"
    ]

    for draft in gujarati_drafts:
        draft_id = draft["draft_id"]

        if SCIENCE_FLAG in draft["flags"].split(";"):
            flagged_draft_ids.add(draft_id)

        for field in ("question", "answer"):
            text = draft[field]

            problems = _scientific_notation_problems(
                text
            )

            v2_problems = set(
                _scientific_notation_v2_problems(text)
            )

            for problem in problems:
                reason, separator, expression = (
                    problem.partition(": ")
                )

                if not separator:
                    expression = problem
                    reason = "Scientific notation review"

                key = (
                    draft_id,
                    field,
                    expression,
                    reason,
                )

                if key in seen:
                    continue

                seen.add(key)
                detected_draft_ids.add(draft_id)

                version = (
                    "V2"
                    if problem in v2_problems
                    else "V1"
                )

                review_rows.append({
                    "review_id": (
                        f"SR-{len(review_rows) + 1:05d}"
                    ),
                    "draft_id": draft_id,
                    "source_filename": draft[
                        "source_filename"
                    ],
                    "source_sha256": draft[
                        "source_sha256"
                    ],
                    "page_number": draft[
                        "page_number"
                    ],
                    "question_language": draft[
                        "question_language"
                    ],
                    "question_type": draft[
                        "question_type"
                    ],
                    "rule_id": draft["rule_id"],
                    "affected_field": field,
                    "suspicious_expression": expression,
                    "detection_reason": reason,
                    "detector_version": version,
                    "question": draft["question"],
                    "answer": draft["answer"],
                    "source_excerpt": draft[
                        "source_excerpt"
                    ],
                    "draft_flags": draft["flags"],
                    "review_status": "Pending",
                    "source_verified": "No",
                    "verified_notation": "",
                    "reviewer_notes": "",
                })

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=REPORT_FIELDS,
        )

        writer.writeheader()
        writer.writerows(review_rows)

    unique_expressions = {
        (
            row["draft_id"],
            row["suspicious_expression"],
        )
        for row in review_rows
    }

    source_pages = {
        (
            row["source_sha256"],
            row["page_number"],
        )
        for row in review_rows
    }

    missing_findings = (
        flagged_draft_ids - detected_draft_ids
    )

    missing_flags = (
        detected_draft_ids - flagged_draft_ids
    )

    print("SCIENTIFIC NOTATION REVIEW REPORT")
    print("-" * 50)

    print("Input drafts:", len(drafts))
    print("Gujarati drafts:", len(gujarati_drafts))
    print(
        "Scientific flagged drafts:",
        len(flagged_draft_ids),
    )
    print(
        "Drafts with detailed findings:",
        len(detected_draft_ids),
    )
    print(
        "Detailed review rows:",
        len(review_rows),
    )
    print(
        "Distinct expressions by draft:",
        len(unique_expressions),
    )
    print(
        "Affected physical source pages:",
        len(source_pages),
    )
    print(
        "Flagged drafts without findings:",
        len(missing_findings),
    )
    print(
        "Detected drafts without flags:",
        len(missing_flags),
    )

    print("\nFindings by detector version:")

    for version, count in sorted(
        Counter(
            row["detector_version"]
            for row in review_rows
        ).items()
    ):
        print(f"  {version}: {count}")

    print("\nFindings by affected field:")

    for field, count in sorted(
        Counter(
            row["affected_field"]
            for row in review_rows
        ).items()
    ):
        print(f"  {field}: {count}")

    print("\nFindings by detection reason:")

    for reason, count in Counter(
        row["detection_reason"]
        for row in review_rows
    ).most_common():
        print(f"  {reason}: {count}")

    print("\nSource-verified findings: 0")
    print("Report:", output_path)

    return review_rows


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Export detailed scientific notation "
            "review findings."
        )
    )

    parser.add_argument(
        "--input",
        required=True,
        help="Input draft_questions.csv",
    )

    parser.add_argument(
        "--output",
        required=True,
        help="Output scientific review CSV",
    )

    args = parser.parse_args()

    build_review_report(
        args.input,
        args.output,
    )


if __name__ == "__main__":
    main()
