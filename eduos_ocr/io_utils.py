"""Reading and writing pages.json, draft_questions.csv and issues.csv."""
from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from .models import Draft, Issue, PageRecord

PAGE_FIELDS = ("source_filename", "sha256", "page_number", "language",
               "extraction_method", "text", "issues")
ISSUE_COLUMNS = ["stage", "source_filename", "sha256", "page_number", "issue_type",
                 "severity", "details", "status"]
DRAFT_COLUMNS = ["draft_id", "status", "reuse_status", "question_language", "question_type",
                 "question", "answer", "source_filename", "source_sha256", "page_number",
                 "extraction_method", "rule_id", "flags", "duplicate_of", "source_excerpt",
                 "reviewer_check", "reviewer_notes"]


def write_pages_json(path: Path, pages: list[PageRecord]) -> None:
    data = [p.to_dict() for p in pages]
    with Path(path).open("w", encoding="utf-8", newline="\n") as fh:   # UTF-8, no BOM
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def read_pages_json(path: Path) -> list[dict]:
    with Path(path).open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise ValueError("pages.json must contain a JSON array")
    for i, rec in enumerate(data):
        missing = [f for f in PAGE_FIELDS if f not in rec]
        if missing:
            raise ValueError(f"pages.json record {i} is missing fields: {missing}")
    return data


def write_issues_csv(path: Path, issues: list[Issue], encoding: str = "utf-8-sig") -> None:
    with Path(path).open("w", encoding=encoding, newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=ISSUE_COLUMNS)
        w.writeheader()
        for i in issues:
            row = asdict(i)
            w.writerow({k: row[k] for k in ISSUE_COLUMNS})


def read_issues_csv(path: Path, encoding: str = "utf-8-sig") -> list[Issue]:
    if not Path(path).is_file():
        return []
    with Path(path).open("r", encoding=encoding, newline="") as fh:
        return [Issue(r["stage"], r["source_filename"], r["sha256"], int(r["page_number"]),
                      r["issue_type"], r["severity"], r["details"], r["status"])
                for r in csv.DictReader(fh)]


def write_drafts_csv(path: Path, drafts: list[Draft], encoding: str = "utf-8-sig") -> None:
    with Path(path).open("w", encoding=encoding, newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=DRAFT_COLUMNS)
        w.writeheader()
        for d in drafts:
            row = asdict(d)
            row["flags"] = ";".join(d.flags)
            w.writerow({k: row[k] for k in DRAFT_COLUMNS})


def read_drafts_csv(path: Path, encoding: str = "utf-8-sig") -> list[dict]:
    with Path(path).open("r", encoding=encoding, newline="") as fh:
        return list(csv.DictReader(fh))
