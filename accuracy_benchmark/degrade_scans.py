from pathlib import Path
from PIL import Image, ImageFilter, ImageEnhance

ROOT = Path(__file__).parent
SOURCE = ROOT / "generated"
OUT = ROOT / "degraded"
OUT.mkdir(exist_ok=True)

LANGUAGES = ["english", "hindi", "gujarati"]

for language in LANGUAGES:
    image = Image.open(SOURCE / f"{language}_clean.png").convert("L")

    # 1. Reduced resolution
    low_res = image.resize(
        (image.width // 2, image.height // 2),
        Image.Resampling.LANCZOS
    )
    low_res = low_res.resize(image.size, Image.Resampling.BILINEAR)
    low_res.save(OUT / f"{language}_low_resolution.png")

    # 2. Mild blur
    blurred = image.filter(ImageFilter.GaussianBlur(radius=1.2))
    blurred.save(OUT / f"{language}_blurred.png")

    # 3. Reduced contrast
    low_contrast = ImageEnhance.Contrast(image).enhance(0.45)
    low_contrast.save(OUT / f"{language}_low_contrast.png")

    # 4. Combined degradation
    combined = low_res.filter(ImageFilter.GaussianBlur(radius=0.8))
    combined = ImageEnhance.Contrast(combined).enhance(0.55)
    combined.save(OUT / f"{language}_degraded.png")

    print(f"Degraded samples created for {language}")

print("All degraded scan images generated.")