"""Run the tool twice on the same input into two SEPARATE folders and compare the results.

    python scripts/reproducibility_check.py --input <folder> --out-a output/run_a --out-b output/run_b
Exit code 0 = identical draft IDs, counts and pages.json; 1 = something differs.
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eduos_ocr.cli import compare_runs  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out-a", required=True)
    ap.add_argument("--out-b", required=True)
    ap.add_argument("--input-label", default="unlabelled input set")
    ap.add_argument("extra", nargs="*", help="extra args passed to `run`, e.g. --language eng")
    args = ap.parse_args()
    if Path(args.out_a).resolve() == Path(args.out_b).resolve():
        raise SystemExit("--out-a and --out-b must be different folders")
    for out in (args.out_a, args.out_b):
        cmd = [sys.executable, "-m", "eduos_ocr", "run", "--input", args.input, "--output", out,
               "--input-label", args.input_label, *args.extra]
        print("RUN:", " ".join(cmd))
        if subprocess.run(cmd, cwd=ROOT).returncode not in (0,):
            return 2
    ok, msgs = compare_runs(Path(args.out_a), Path(args.out_b))
    report = "\n".join(["Reproducibility check", f"A = {args.out_a}", f"B = {args.out_b}", *msgs,
                        "RESULT: " + ("PASS" if ok else "FAIL")])
    print(report)
    Path(args.out_a).parent.joinpath("reproducibility_report.txt").write_text(report + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
