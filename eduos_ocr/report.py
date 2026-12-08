"""Run summary: input list, counts by language, unresolved issues, exact command."""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from collections import Counter, defaultdict
from importlib import metadata
from pathlib import Path

from .config import LANGUAGES, LANGUAGE_NAMES, Settings
from .models import Draft, Issue, PageRecord, WARNING


def language_gap_issues(pages: list[PageRecord]) -> list[Issue]:
    """Log missing language / format coverage for the evaluation set."""
    issues = []
    have = defaultdict(lambda: Counter())
    for p in pages:
        kind = "selectable" if p.extraction_method == "pypdf" else "scanned"
        have[p.language][kind] += 1
    for lang in LANGUAGES:
        if not have[lang]:
            issues.append(Issue("run", "(input set)", "", 0, "language_coverage_gap", WARNING,
                                f"no pages in {LANGUAGE_NAMES[lang]} ({lang}) were found in the input set"))
            continue
        for kind in ("selectable", "scanned"):
            if not have[lang][kind]:
                issues.append(Issue("run", "(input set)", "", 0, "language_format_gap", WARNING,
                                    f"no {kind} {LANGUAGE_NAMES[lang]} ({lang}) pages in the input set"))
    return issues


def _sha_file(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


def build_summary(pages: list[PageRecord], drafts: list[Draft], issues: list[Issue],
                  input_label: str) -> dict:
    files: dict[str, dict] = {}
    for p in pages:
        f = files.setdefault(p.source_filename, {"source_filename": p.source_filename,
                                                 "sha256": p.sha256, "pages": 0,
                                                 "languages": set(), "methods": Counter()})
        f["pages"] += 1
        f["languages"].add(p.language)
        f["methods"][p.extraction_method] += 1
    file_list = [{"source_filename": k, "sha256": v["sha256"], "pages": v["pages"],
                  "languages": sorted(v["languages"]), "methods": dict(sorted(v["methods"].items()))}
                 for k, v in sorted(files.items())]
    for i in issues:   # files that produced no pages at all
        if i.page_number == 0 and i.source_filename not in files and i.stage == "extraction":
            file_list.append({"source_filename": i.source_filename, "sha256": i.sha256, "pages": 0,
                              "languages": [], "methods": {}, "failed": i.issue_type})
    unresolved = sorted(((i.source_filename, i.page_number, i.issue_type, i.severity, i.details)
                         for i in issues if i.status == "Open"))
    return {
        "input_label": input_label,
        "input_files": file_list,
        "pages_by_language": dict(sorted(Counter(p.language for p in pages).items())),
        "pages_by_method": dict(sorted(Counter(p.extraction_method for p in pages).items())),
        "drafts_by_language": dict(sorted(Counter(d.question_language for d in drafts).items())),
        "drafts_total": len(drafts),
        "drafts_flagged": sum(1 for d in drafts if d.flags),
        "flag_counts": dict(sorted(Counter(f for d in drafts for f in d.flags).items())),
        "unresolved_issues": [dict(zip(("source_filename", "page_number", "issue_type",
                                        "severity", "details"), row)) for row in unresolved],
    }


def render_markdown(summary: dict, command: str) -> str:
    L = [f"# Run summary", "", f"**Input set:** {summary['input_label']}", "",
         "## Exact run command", "", "```", command, "```", "", "## Input files", "",
         "| File | Pages | Languages | Extraction methods | SHA-256 |", "|---|---|---|---|---|"]
    for f in summary["input_files"]:
        methods = ", ".join(f"{k}: {v}" for k, v in f["methods"].items()) or f.get("failed", "-")
        L.append(f"| {f['source_filename']} | {f['pages']} | {', '.join(f['languages']) or '-'} "
                 f"| {methods} | `{f['sha256'][:16]}…` |")
    L += ["", "## Page counts by language", ""]
    L += [f"- {k}: {v}" for k, v in summary["pages_by_language"].items()] or ["- none"]
    L += ["", "## Draft counts by language", ""]
    L += [f"- {k}: {v}" for k, v in summary["drafts_by_language"].items()] or ["- none"]
    L += [f"- total: {summary['drafts_total']} ({summary['drafts_flagged']} carry at least one flag)", "",
          "## Unresolved issues by file and page", ""]
    if summary["unresolved_issues"]:
        L += ["| File | Page | Type | Severity | Details |", "|---|---|---|---|---|"]
        L += [f"| {u['source_filename']} | {u['page_number'] or 'file/run'} | {u['issue_type']} "
              f"| {u['severity']} | {u['details']} |" for u in summary["unresolved_issues"]]
    else:
        L.append("None.")
    return "\n".join(L) + "\n"


def run_meta(settings: Settings, engine_name: str, elapsed: float, command: str) -> dict:
    def ver(pkg):
        try:
            return metadata.version(pkg)
        except metadata.PackageNotFoundError:
            return "not installed"
    packs = {}
    for lang in LANGUAGES:
        p = Path(settings.tessdata_dir) / f"{lang}.traineddata"
        packs[lang] = _sha_file(p) if p.is_file() else "missing"
    return {"command": command, "elapsed_seconds": round(elapsed, 2), "ocr_engine": engine_name,
            "python": sys.version.split()[0], "platform": platform.platform(),
            "libraries": {p: ver(p) for p in ("pypdf", "pypdfium2", "Pillow", "tesserocr", "pytest")},
            "language_pack_sha256": packs, "settings": settings.as_dict()}


def write_json(path: Path, data) -> None:
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
