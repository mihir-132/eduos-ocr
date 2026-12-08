"""End-to-end run: extract -> pages.json -> generate -> draft_questions.csv + issues.csv."""
from __future__ import annotations

import shlex
import sys
import time
from pathlib import Path

from . import io_utils as io
from .config import Settings
from .extract import discover_inputs, process_file
from .generate import generate_drafts
from .models import Issue
from .ocr import get_engine
from .report import build_summary, language_gap_issues, render_markdown, run_meta, write_json


def exact_command() -> str:
    return "python -m eduos_ocr " + " ".join(shlex.quote(a) for a in sys.argv[1:]) \
        if sys.argv[0].endswith("__main__.py") or sys.argv[0].endswith("eduos_ocr") \
        else " ".join(shlex.quote(a) for a in ["python"] + sys.argv)


def extract_stage(input_path: Path, settings: Settings, language: str | None):
    engine = get_engine(settings)
    pages, issues = [], []
    try:
        inputs = discover_inputs(input_path)
        for path, rel in inputs:
            recs, iss = process_file(path, rel, settings, engine, language)
            pages.extend(recs)
            issues.extend(iss)
    finally:
        if engine:
            engine.close()
    return pages, issues, inputs, (engine.name if engine else "none")


def run(input_path: Path, output_dir: Path, settings: Settings, language: str | None = None,
        input_label: str = "unlabelled input set", command: str | None = None) -> dict:
    start = time.time()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    pages, issues, inputs, engine_name = extract_stage(Path(input_path), settings, language)
    io.write_pages_json(output_dir / "pages.json", pages)

    page_dicts = io.read_pages_json(output_dir / "pages.json")     # generation reads the file
    drafts, gen_issues = generate_drafts(page_dicts, settings)
    all_issues = issues + gen_issues + language_gap_issues(pages)
    io.write_drafts_csv(output_dir / "draft_questions.csv", drafts, settings.csv_encoding)
    io.write_issues_csv(output_dir / "issues.csv", all_issues, settings.csv_encoding)

    command = command or exact_command()
    summary = build_summary(pages, drafts, all_issues, input_label)
    summary["input_file_count"] = len(inputs)
    write_json(output_dir / "summary.json", summary)
    (output_dir / "summary.md").write_text(render_markdown(summary, command), encoding="utf-8")
    (output_dir / "run_command.txt").write_text(command + "\n", encoding="utf-8")
    write_json(output_dir / "run_meta.json", run_meta(settings, engine_name, time.time() - start, command))
    return summary


def generate_only(pages_path: Path, output_dir: Path, settings: Settings) -> int:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    pages = io.read_pages_json(pages_path)
    drafts, gen_issues = generate_drafts(pages, settings)
    io.write_drafts_csv(output_dir / "draft_questions.csv", drafts, settings.csv_encoding)
    existing = [i for i in io.read_issues_csv(output_dir / "issues.csv", settings.csv_encoding)
                if i.stage != "generation"]
    io.write_issues_csv(output_dir / "issues.csv", existing + gen_issues, settings.csv_encoding)
    return len(drafts)
