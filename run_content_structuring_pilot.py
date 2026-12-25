
"""Generate and verify final EduOS structuring pilot outputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile

from pathlib import Path

from eduos_ocr.structuring_finalization import (
    finalize_content_structuring,
    verify_finalized_outputs,
)


DEFAULT_INPUT = Path(
    "output/development_pilot/"
    "chemistry_eng_cleaned_v11/cleaned_pages.json"
)

DEFAULT_OUTPUT = Path(
    "output/development_pilot/"
    "chemistry_eng_structured_v1"
)


def encode_json(value):

    return (
        json.dumps(
            value,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    ).encode("utf-8")


def sha256_bytes(data):

    return hashlib.sha256(data).hexdigest()


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args()

    source_bytes = args.input.read_bytes()

    pages = json.loads(
        source_bytes.decode("utf-8")
    )

    outputs = finalize_content_structuring(pages)

    verify_finalized_outputs(
        pages,
        outputs,
    )

    destination = args.output.resolve()

    if destination.exists():

        raise FileExistsError(
            f"Output already exists: {destination}. "
            "Use a new output directory to preserve "
            "previous results."
        )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with tempfile.TemporaryDirectory(
        prefix="structuring_",
        dir=destination.parent,
    ) as temporary:

        stage = Path(temporary) / "deliverables"

        stage.mkdir()

        file_manifest = {}

        restored = {}

        for name, value in outputs.items():

            filename = f"{name}.json"

            data = encode_json(value)

            path = stage / filename

            path.write_bytes(data)

            actual = path.read_bytes()

            restored[name] = json.loads(
                actual.decode("utf-8")
            )

            if restored[name] != value:

                raise ValueError(
                    f"JSON round-trip failed: {filename}"
                )

            file_manifest[filename] = {
                "bytes": len(actual),
                "sha256": sha256_bytes(actual),
            }

        verify_finalized_outputs(
            pages,
            restored,
        )

        if args.input.read_bytes() != source_bytes:

            raise ValueError(
                "Original input file changed"
            )

        manifest = {
            "schema_version": "1.0",
            "input_sha256": sha256_bytes(
                source_bytes
            ),
            "files": file_manifest,
            "json_round_trip_verified": True,
            "structural_integrity_verified": True,
            "scientific_correctness_verified": False,
        }

        (stage / "output_manifest.json").write_bytes(
            encode_json(manifest)
        )

        # Publish the complete verified directory together.
        os.rename(stage, destination)

    print("\nFINAL STRUCTURING REPORT\n")

    print(json.dumps(
        outputs["structuring_report"],
        indent=2,
        ensure_ascii=True,
    ))

    print("\nOUTPUT FILES\n")

    for filename, details in file_manifest.items():

        print(
            filename,
            details["bytes"],
            "bytes",
        )

    print("\nOutput directory:", destination)

    print("Original input unchanged: True")

    print("JSON output validation: PASSED")

    print("FINAL STRUCTURING PILOT: PASSED")


if __name__ == "__main__":
    main()
