"""Plain data containers shared by the extraction and generation stages."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

# Issue severities. "info" rows are informational (e.g. an OCR fallback that
# worked); "warning" and "error" rows are unresolved problems for a human.
INFO, WARNING, ERROR = "info", "warning", "error"


@dataclass
class Issue:
    stage: str            # "extraction" or "generation"
    source_filename: str
    sha256: str
    page_number: int      # one-based physical PDF page; 0 = whole file / whole run
    issue_type: str
    severity: str
    details: str
    status: str = "Open"  # "Info" for informational rows

    def __post_init__(self) -> None:
        if self.severity == INFO:
            self.status = "Info"

    def page_issue(self) -> dict[str, str]:
        """Compact form stored inside a pages.json record."""
        return {"type": self.issue_type, "severity": self.severity, "detail": self.details}


@dataclass
class PageRecord:
    source_filename: str
    sha256: str
    page_number: int
    language: str
    extraction_method: str
    text: str
    issues: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Draft:
    draft_id: str
    question_language: str
    question_type: str    # "definition" or "qa"
    question: str
    answer: str
    source_filename: str
    source_sha256: str
    page_number: int
    extraction_method: str
    rule_id: str
    flags: list[str]
    duplicate_of: str
    source_excerpt: str
    status: str = "Draft"
    reuse_status: str = "Unknown"
    reviewer_check: str = "Pending"
    reviewer_notes: str = ""
