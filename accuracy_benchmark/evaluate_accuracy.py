import json
import re
import unicodedata
import csv
from pathlib import Path

ROOT = Path(__file__).parent

REFERENCE_FILES = {
    "eng": ROOT / "english_reference.txt",
    "hin": ROOT / "hindi_reference.txt",
    "guj": ROOT / "gujarati_reference.txt",
}

LANGUAGE_NAMES = {
    "eng": "english",
    "hin": "hindi",
    "guj": "gujarati",
}

CONDITIONS = {
    "clean": "_clean.png",
    "low_resolution": "_low_resolution.png",
    "blurred": "_blurred.png",
    "low_contrast": "_low_contrast.png",
    "combined_degradation": "_degraded.png",
}

def normalize(text):
    text = unicodedata.normalize("NFC", text)
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip()

def edit_distance(a, b):
    previous = list(range(len(b) + 1))

    for i, char_a in enumerate(a, 1):
        current = [i]

        for j, char_b in enumerate(b, 1):
            cost = 0 if char_a == char_b else 1
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + cost,
                )
            )

        previous = current

    return previous[-1]

def calculate_cer(reference, hypothesis):
    return edit_distance(reference, hypothesis) / max(len(reference), 1) * 100

def calculate_wer(reference, hypothesis):
    ref_words = reference.split()
    hyp_words = hypothesis.split()
    return edit_distance(ref_words, hyp_words) / max(len(ref_words), 1) * 100

def main():
    results = []

    clean_pages = json.loads(
        (ROOT / "ocr_clean" / "pages.json").read_text(encoding="utf-8")
    )

    degraded_pages = json.loads(
        (ROOT / "ocr_degraded" / "pages.json").read_text(encoding="utf-8")
    )

    for language, reference_file in REFERENCE_FILES.items():
        reference = normalize(
            reference_file.read_text(encoding="utf-8")
        )

        language_name = LANGUAGE_NAMES[language]

        for condition, suffix in CONDITIONS.items():
            pages = clean_pages if condition == "clean" else degraded_pages

            expected_filename = f"{language_name}{suffix}"

            matching = [
                page for page in pages
                if page["language"] == language
                and page["source_filename"] == expected_filename
            ]

            if not matching:
                print(f"Missing OCR result: {expected_filename}")
                continue

            hypothesis = normalize(matching[0]["text"])

            results.append({
                "condition": condition,
                "language": language,
                "CER_percent": round(calculate_cer(reference, hypothesis), 2),
                "WER_percent": round(calculate_wer(reference, hypothesis), 2),
            })

    report = ROOT / "accuracy_results.csv"

    with report.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["condition", "language", "CER_percent", "WER_percent"],
        )
        writer.writeheader()
        writer.writerows(results)

    print("\nOCR Accuracy Evaluation")
    print("-" * 70)

    for result in results:
        print(
            f"{result['condition']:22} | {result['language']} | "
            f"CER: {result['CER_percent']:6.2f}% | "
            f"WER: {result['WER_percent']:6.2f}%"
        )

    print(f"\nTotal results: {len(results)} / 15")
    print(f"Results saved to: {report}")

if __name__ == "__main__":
    main()