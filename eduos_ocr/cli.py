"""Command line interface: run | extract | generate | check-ocr | compare."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import io_utils as io
from .config import LANGUAGE_ALIASES, Settings
from .ocr import check_setup
from . import pipeline


def _settings(args) -> Settings:
    return Settings.load(getattr(args, "config", None),
                         tessdata_dir=getattr(args, "tessdata", None),
                         ocr_mode=getattr(args, "ocr_mode", None),
                         dpi=getattr(args, "dpi", None),
                         ocr_backend=getattr(args, "ocr_backend", None))


def _language(value: str | None) -> str | None:
    if value in (None, "auto"):
        return None
    if value.lower() not in LANGUAGE_ALIASES:
        raise SystemExit(f"Unknown language '{value}'. Use auto, eng, hin or guj.")
    return LANGUAGE_ALIASES[value.lower()]


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", help="TOML settings file (default: ./eduos.toml if present)")
    p.add_argument("--tessdata", help="folder with eng/hin/guj .traineddata (default: ./tessdata)")
    p.add_argument("--ocr-mode", choices=["auto", "always", "never"])
    p.add_argument("--ocr-backend", choices=["auto", "tesserocr", "cli"])
    p.add_argument("--dpi", type=int)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="eduos_ocr", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="extract pages and generate drafts in one go")
    r.add_argument("--input", required=True, help="a PDF/image file or a folder of them")
    r.add_argument("--output", required=True, help="output folder (created if needed)")
    r.add_argument("--language", default="auto",
                   help="auto (folder/file name, then script detection), eng, hin or guj")
    r.add_argument("--input-label", default="unlabelled input set",
                   help="free text recorded in the summary, e.g. 'instructor evaluation set'")
    _common(r)

    e = sub.add_parser("extract", help="write pages.json and issues.csv only")
    e.add_argument("--input", required=True)
    e.add_argument("--output", required=True)
    e.add_argument("--language", default="auto")
    _common(e)

    g = sub.add_parser("generate", help="read pages.json and write draft_questions.csv")
    g.add_argument("--pages", required=True, help="path to pages.json")
    g.add_argument("--output", required=True)
    _common(g)

    c = sub.add_parser("check-ocr", help="verify tesserocr can load eng, hin and guj")
    _common(c)

    k = sub.add_parser("compare", help="compare two output folders (reproducibility check)")
    k.add_argument("run_a")
    k.add_argument("run_b")
    return ap


def compare_runs(a: Path, b: Path, encoding: str = "utf-8-sig") -> tuple[bool, list[str]]:
    msgs, ok = [], True
    da, db = io.read_drafts_csv(a / "draft_questions.csv", encoding), io.read_drafts_csv(b / "draft_questions.csv", encoding)
    ids_a, ids_b = [d["draft_id"] for d in da], [d["draft_id"] for d in db]
    for label, same in (("draft counts", len(ids_a) == len(ids_b)), ("draft IDs", ids_a == ids_b),
                        ("pages.json bytes", (a / "pages.json").read_bytes() == (b / "pages.json").read_bytes())):
        msgs.append(f"{'MATCH' if same else 'DIFFERENT'}: {label}")
        ok &= same
    msgs.append(f"drafts: A={len(ids_a)} B={len(ids_b)}")
    return ok, msgs


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles
    args = build_parser().parse_args(argv)
    if getattr(args, "input", None) and not Path(args.input).exists():
        print(f"Input path not found: {args.input}", file=sys.stderr)
        return 2
    if args.cmd == "run":
        s = _settings(args)
        summary = pipeline.run(Path(args.input), Path(args.output), s, _language(args.language),
                               args.input_label)
        print(f"Pages by language: {summary['pages_by_language']}")
        print(f"Drafts by language: {summary['drafts_by_language']} (total {summary['drafts_total']})")
        print(f"Unresolved issues: {len(summary['unresolved_issues'])}  -> {args.output}/issues.csv")
        return 0 if summary.get("input_file_count") else 2
    if args.cmd == "extract":
        s = _settings(args)
        out = Path(args.output)
        out.mkdir(parents=True, exist_ok=True)
        pages, issues, inputs, _ = pipeline.extract_stage(Path(args.input), s, _language(args.language))
        io.write_pages_json(out / "pages.json", pages)
        io.write_issues_csv(out / "issues.csv", issues, s.csv_encoding)
        print(f"{len(pages)} pages from {len(inputs)} files -> {out}")
        return 0 if inputs else 2
    if args.cmd == "generate":
        n = pipeline.generate_only(Path(args.pages), Path(args.output), _settings(args))
        print(f"{n} drafts written to {args.output}/draft_questions.csv")
        return 0
    if args.cmd == "check-ocr":
        report = check_setup(_settings(args))
        for r in report:
            state = "OK" if r["tesserocr_loads"] else "NOT OK"
            print(f"{r['language']}: {state}  file_present={r['file_present']}  {r['detail']}")
        return 0 if all(r["tesserocr_loads"] for r in report) else 1
    if args.cmd == "compare":
        ok, msgs = compare_runs(Path(args.run_a), Path(args.run_b))
        print("\n".join(msgs))
        return 0 if ok else 1
    return 2
