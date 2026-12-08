"""Download the eng / hin / guj Tesseract language packs into ./tessdata and record checksums.

    python scripts/download_tessdata.py                 # tessdata_best (default)
    python scripts/download_tessdata.py --variant fast  # smaller, faster, less accurate
    python scripts/download_tessdata.py --from-dir "C:\\Program Files\\Tesseract-OCR\\tessdata"

Use ONE variant for all three languages so every machine compares like with like.
tessdata/MANIFEST.json records the source and SHA-256 of each file for reproducibility.
(--from-dir copies already-downloaded files instead of using the network.)
"""
import argparse
import hashlib
import json
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("eng", "hin", "guj")
URL = "https://github.com/tesseract-ocr/tessdata_{variant}/raw/main/{lang}.traineddata"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant", choices=["best", "fast"], default="best")
    ap.add_argument("--dest", default=str(ROOT / "tessdata"))
    ap.add_argument("--from-dir", help="copy the packs from this existing tessdata folder")
    ap.add_argument("--force", action="store_true", help="re-download even if the file exists")
    args = ap.parse_args()
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    manifest, failed = {}, []
    for lang in LANGS:
        target = dest / f"{lang}.traineddata"
        source = ""
        try:
            if target.exists() and not args.force:
                source = "already present (not re-downloaded)"
            elif args.from_dir:
                src = Path(args.from_dir) / f"{lang}.traineddata"
                shutil.copyfile(src, target)
                source = f"copied from {src}"
            else:
                url = URL.format(variant=args.variant, lang=lang)
                print(f"downloading {url}")
                urllib.request.urlretrieve(url, target)
                source = url
        except Exception as exc:  # noqa: BLE001
            failed.append(lang)
            print(f"FAILED {lang}: {type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        manifest[lang] = {"source": source, "bytes": target.stat().st_size, "sha256": sha256(target)}
        print(f"{lang}: {manifest[lang]['bytes']:,} bytes  sha256={manifest[lang]['sha256'][:16]}...")
    (dest / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
