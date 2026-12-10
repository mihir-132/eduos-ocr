from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).parent
OUT = ROOT / "generated"
OUT.mkdir(exist_ok=True)

FONT_PATH = r"C:\Windows\Fonts\Nirmala.ttc"
FONT_SIZE = 30
PAGE_SIZE = (1275, 1650)  # 300 DPI equivalent of 4.25 x 5.5 inches
MARGIN = 100
LINE_SPACING = 18

LANGUAGES = {
    "english": ("english_reference.txt", "C:\\Windows\\Fonts\\arial.ttf"),
    "hindi": ("hindi_reference.txt", FONT_PATH),
    "gujarati": ("gujarati_reference.txt", FONT_PATH),
}


def create_scan(language, reference_file, font_path):
    text = (ROOT / reference_file).read_text(encoding="utf-8")
    font = ImageFont.truetype(font_path, FONT_SIZE)

    image = Image.new("RGB", PAGE_SIZE, "white")
    draw = ImageDraw.Draw(image)

    y = MARGIN
    max_width = PAGE_SIZE[0] - 2 * MARGIN

    for paragraph in text.splitlines():
        if not paragraph.strip():
            y += FONT_SIZE + LINE_SPACING
            continue

        words = paragraph.split()
        line = ""

        for word in words:
            test_line = f"{line} {word}".strip()

            if draw.textbbox((0, 0), test_line, font=font)[2] <= max_width:
                line = test_line
            else:
                draw.text((MARGIN, y), line, fill="black", font=font)
                y += FONT_SIZE + LINE_SPACING
                line = word

        if line:
            draw.text((MARGIN, y), line, fill="black", font=font)
            y += FONT_SIZE + LINE_SPACING

    png_path = OUT / f"{language}_clean.png"
    pdf_path = OUT / f"{language}_clean.pdf"

    image.save(png_path, dpi=(300, 300))

    pdf = canvas.Canvas(str(pdf_path), pagesize=(612, 792))
    pdf.drawImage(str(png_path), 0, 0, width=612, height=792)
    pdf.save()

    print(f"Generated: {png_path}")
    print(f"Generated: {pdf_path}")


for language, (reference_file, font_path) in LANGUAGES.items():
    create_scan(language, reference_file, font_path)

print("All clean baseline scans generated.")