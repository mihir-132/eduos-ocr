"""Regenerate the SAMPLE fixture PDFs/images in tests/fixtures/sample_inputs/.

Needs the dev-only extras (reportlab) from requirements-dev.txt. The committed fixtures are
used by the tests, so you only run this if you change tests/fixture_texts.py.
Selectable Hindi/Gujarati PDFs are written code point by code point (no glyph shaping):
they exist to test TEXT EXTRACTION, not to look right. The scanned versions are rendered
with Pillow + raqm, which does shape the scripts correctly.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402

import fixture_texts as T  # noqa: E402

FONT = "/usr/share/fonts/truetype/freefont/FreeSerif.ttf"
OUT = ROOT / "tests" / "fixtures" / "sample_inputs"
pdfmetrics.registerFont(TTFont("FreeSerif", FONT))


def text_pdf(path: Path, pages, garbled_under_image=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)   # invariant = reproducible bytes
    for lines in pages:
        y = 800
        c.setFont("FreeSerif", 13)
        for line in lines:
            c.drawString(50, y, line)
            y -= 20
        c.showPage()
    c.save()


def render_page(lines, size=(1654, 2339), font_size=44):
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT, font_size, layout_engine=ImageFont.Layout.RAQM)
    y = 150
    for line in lines:
        if line:
            draw.text((120, y), line, fill="black", font=font)
        y += int(font_size * 1.7)
    return img


def scanned_pdf(path: Path, pages):
    path.parent.mkdir(parents=True, exist_ok=True)
    imgs = [render_page(p) for p in pages]
    imgs[0].save(path, "PDF", resolution=200.0, save_all=True, append_images=imgs[1:])


def garbled_pdf(path: Path, lines):
    """Page image shows real text; an invisible text layer holds undecodable characters."""
    img_path = path.with_suffix(".tmp.png")
    render_page(lines).save(img_path)
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    c.drawImage(str(img_path), 0, 0, width=A4[0], height=A4[1])
    t = c.beginText(50, 700)
    t.setTextRenderMode(3)
    t.setFont("FreeSerif", 12)
    t.textLine(T.GARBLED_LAYER)
    c.drawText(t)
    c.showPage()
    c.save()
    img_path.unlink()


def mixed_pdf(path: Path, text_lines, scan_lines):
    """Page 1 has a text layer, page 2 is image-only."""
    img_path = path.with_suffix(".tmp.png")
    render_page(scan_lines).save(img_path)
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    c.setFont("FreeSerif", 13)
    y = 800
    for line in text_lines:
        c.drawString(50, y, line)
        y -= 20
    c.showPage()
    c.drawImage(str(img_path), 0, 0, width=A4[0], height=A4[1])
    c.showPage()
    c.save()
    img_path.unlink()


if __name__ == "__main__":
    text_pdf(OUT / "en" / "en_selectable.pdf", T.EN_PAGES)
    text_pdf(OUT / "hi" / "hi_selectable.pdf", T.HI_PAGES)
    text_pdf(OUT / "gu" / "gu_selectable.pdf", T.GU_PAGES)
    scanned_pdf(OUT / "en" / "en_scanned.pdf", [T.EN_SCAN])
    scanned_pdf(OUT / "hi" / "hi_scanned.pdf", [T.HI_SCAN])
    scanned_pdf(OUT / "gu" / "gu_scanned.pdf", [T.GU_SCAN])
    garbled_pdf(OUT / "en" / "en_garbled_layer.pdf", T.EN_SCAN)
    mixed_pdf(OUT / "en" / "en_mixed.pdf", T.EN_PAGES[1], T.EN_SCAN)
    render_page(T.EN_SCAN).save(OUT / "en" / "en_scan_image.png")
    print("fixtures written to", OUT)
