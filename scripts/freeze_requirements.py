"""Rewrite requirements.txt with the exact installed versions of the five required libraries."""
from importlib import metadata
from pathlib import Path

LIBS = ["pypdf", "pypdfium2", "pillow", "tesserocr", "pytest"]
lines = ["# Pinned by scripts/freeze_requirements.py from the environment that ran the tests."]
missing = []
for lib in LIBS:
    try:
        lines.append(f"{lib}=={metadata.version(lib)}")
    except metadata.PackageNotFoundError:
        missing.append(lib)
if missing:
    raise SystemExit(f"Not installed, cannot pin: {', '.join(missing)}. Install them first (see README).")
Path(__file__).resolve().parents[1].joinpath("requirements.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
