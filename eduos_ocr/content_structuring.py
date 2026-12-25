
"""Deterministic educational content structuring."""

from __future__ import annotations

import hashlib
import json
import re


SCHEMA_VERSION = "1.0"

PILOT_SOURCE_SHA256 = (
    "e7aedb4059f435db596bd76015684fa1186be8d6bee4ee4a6c3f2e81f58585be"
)

PILOT_METADATA = {
    "board": "CBSE",
    "standard": 12,
    "medium": "English",
    "language": "eng",
    "subject": "Chemistry",
    "chapter_number": 7,
    "chapter_name": "Alcohols, Phenols and Ethers",
}

PILOT_CHAPTER_ID = "CBSE-STD12-CHEM-U07-ENG"

PILOT_TOPICS = (
    ("7.1", "Classification"),
    ("7.1.1", "Alcohols"),
    ("7.1.2", "Phenols"),
    ("7.1.3", "Ethers"),
    ("7.2", "Nomenclature"),
    ("7.3", "Structures of Functional Groups"),
    ("7.4", "Alcohols and Phenols"),
    ("7.4.1", "Preparation of Alcohols"),
    ("7.4.2", "Preparation of Phenols"),
    ("7.4.3", "Physical Properties"),
    ("7.4.4", "Chemical Reactions"),
    ("7.5", "Some Commercially Important Alcohols"),
    ("7.6", "Ethers"),
    ("7.6.1", "Preparation of Ethers"),
    ("7.6.2", "Physical Properties"),
    ("7.6.3", "Chemical Reactions"),
)

HEADING_PROFILES = {
    PILOT_SOURCE_SHA256: {
        "profile_id": "CBSE-CHEM-U07-ENG-V1",
        "chapter_id": PILOT_CHAPTER_ID,
        "metadata": PILOT_METADATA,
        "topics": PILOT_TOPICS,
    }
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


def fingerprint_cleaned_pages(pages: list[dict]) -> str:
    """Fingerprint the complete canonical cleaned dataset."""

    canonical = json.dumps(
        pages,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    return sha256_text(canonical)


def validate_cleaned_pages(pages: list[dict]) -> None:
    """Validate the supported cleaned input structure."""

    if not isinstance(pages, list) or not pages:
        raise ValueError("Expected a non-empty list of cleaned pages")

    required = {
        "schema_version",
        "source_filename",
        "source_sha256",
        "page_number",
        "board",
        "standard",
        "medium",
        "language",
        "subject",
        "chapter_number",
        "chapter_name",
        "cleaned_text",
        "quality_flags",
        "review_status",
        "generation_eligibility",
    }

    seen = set()
    previous_page = 0
    first = pages[0]

    if not isinstance(first, dict):
        raise ValueError("Invalid cleaned page record")

    identity_fields = (
        "source_filename",
        "source_sha256",
        "board",
        "standard",
        "medium",
        "language",
        "subject",
        "chapter_number",
        "chapter_name",
    )

    for page in pages:

        if not isinstance(page, dict):
            raise ValueError("Invalid cleaned page record")

        missing = required - page.keys()

        if missing:
            raise ValueError(
                f"Missing required fields: {sorted(missing)}"
            )

        if page["schema_version"] != "1.1":
            raise ValueError("Unsupported cleaning schema")

        number = page["page_number"]

        if type(number) is not int or number < 1:
            raise ValueError("Invalid physical page number")

        if number in seen:
            raise ValueError("Duplicate physical page number")

        if number <= previous_page:
            raise ValueError("Pages are not in extraction order")

        seen.add(number)
        previous_page = number

        digest = page["source_sha256"]

        if (
            not isinstance(digest, str)
            or not re.fullmatch(r"[a-f0-9]{64}", digest)
        ):
            raise ValueError("Invalid source SHA-256")

        if (
            not isinstance(page["source_filename"], str)
            or not page["source_filename"].strip()
        ):
            raise ValueError("Invalid source filename")

        if not isinstance(page["cleaned_text"], str):
            raise ValueError("Invalid cleaned text")

        flags = page["quality_flags"]

        if not isinstance(flags, list) or not all(
            isinstance(flag, str) for flag in flags
        ):
            raise ValueError("Invalid quality flags")

        for field in identity_fields:
            if page[field] != first[field]:
                raise ValueError(
                    f"Inconsistent document metadata: {field}"
                )

        if page["review_status"] != "pending":
            raise ValueError(
                "Expected pending cleaned-page review status"
            )

        if page["generation_eligibility"] != "pending":
            raise ValueError(
                "Expected pending generation eligibility"
            )


def select_heading_profile(pages: list[dict]) -> dict:
    """Select an explicitly supported source profile."""

    validate_cleaned_pages(pages)

    first = pages[0]
    profile = HEADING_PROFILES.get(first["source_sha256"])

    if profile is None:
        raise ValueError(
            "No verified heading profile for this source"
        )

    for field, expected in profile["metadata"].items():
        actual = first[field]

        if type(actual) is not type(expected) or actual != expected:
            raise ValueError(
                f"Heading profile metadata mismatch: {field}"
            )

    return profile


def compile_heading_pattern(
    section_number: str,
    topic_name: str,
) -> re.Pattern:
    """Match a numbered heading, including split title lines."""

    words = topic_name.split()

    title_pattern = r"[ \t\n]+".join(
        re.escape(word) for word in words
    )

    return re.compile(
        r"(?m)^[ \t]*"
        + re.escape(section_number)
        + r"[ \t\n]+"
        + title_pattern
        + r"(?=[ \t\n\u2014\u2013:()]|$)"
    )


def make_topic_id(
    chapter_id: str,
    section_number: str,
) -> str:
    return f"{chapter_id}-T{section_number}"


def detect_topic_headings(pages: list[dict]) -> dict:
    """Discover topic headings without modifying source text."""

    profile = select_heading_profile(pages)

    chapter_id = profile["chapter_id"]
    expected_topics = profile["topics"]

    curriculum_positions = {
        section: index
        for index, (section, _) in enumerate(expected_topics)
    }

    occurrences = []

    for page in pages:

        text = page["cleaned_text"]
        page_hash = sha256_text(text)

        for section, name in expected_topics:

            pattern = compile_heading_pattern(section, name)

            for match in pattern.finditer(text):

                occurrences.append({
                    "topic_id": make_topic_id(
                        chapter_id, section
                    ),
                    "section_number": section,
                    "topic_name": name,
                    "heading_text": match.group(),
                    "source_filename": page["source_filename"],
                    "source_sha256": page["source_sha256"],
                    "page_number": page["page_number"],
                    "start_offset": match.start(),
                    "end_offset": match.end(),
                    "offset_basis": "cleaned_text",
                    "cleaned_page_sha256": page_hash,
                    "curriculum_order": (
                        curriculum_positions[section] + 1
                    ),
                    "structuring_flags": [],
                    "review_status": "pending",
                })

    occurrences.sort(
        key=lambda item: (
            item["page_number"],
            item["start_offset"],
            item["end_offset"],
        )
    )

    seen_sections = set()
    highest_position = -1
    uncertain_pages = set()

    for index, heading in enumerate(occurrences, start=1):

        heading["extraction_order"] = index

        section = heading["section_number"]
        position = curriculum_positions[section]

        if section in seen_sections:
            heading["structuring_flags"].append(
                "duplicate_heading"
            )

        if position < highest_position:
            heading["structuring_flags"].append(
                "reading_order_uncertain"
            )
            uncertain_pages.add(heading["page_number"])

        seen_sections.add(section)
        highest_position = max(highest_position, position)

    topics = []

    for section, name in expected_topics:

        matches = [
            item for item in occurrences
            if item["section_number"] == section
        ]

        parent = (
            section.rsplit(".", 1)[0]
            if section.count(".") > 1
            else None
        )

        topics.append({
            "topic_id": make_topic_id(chapter_id, section),
            "section_number": section,
            "topic_name": name,
            "parent_topic_id": (
                make_topic_id(chapter_id, parent)
                if parent is not None
                else None
            ),
            "curriculum_order": (
                curriculum_positions[section] + 1
            ),
            "heading_page": (
                matches[0]["page_number"]
                if matches else None
            ),
            "heading_occurrence_count": len(matches),
            "detection_status": (
                "missing" if not matches
                else "detected" if len(matches) == 1
                else "duplicate"
            ),
            "review_status": "pending",
        })

    missing_sections = [
        section for section, _ in expected_topics
        if section not in seen_sections
    ]

    duplicate_sections = [
        topic["section_number"]
        for topic in topics
        if topic["heading_occurrence_count"] > 1
    ]

    return {
        "schema_version": SCHEMA_VERSION,
        "chapter_id": chapter_id,
        "heading_profile_id": profile["profile_id"],
        **profile["metadata"],
        "cleaned_input_sha256": (
            fingerprint_cleaned_pages(pages)
        ),
        "source_documents": [{
            "source_filename": pages[0]["source_filename"],
            "source_sha256": pages[0]["source_sha256"],
            "page_count": len(pages),
        }],
        "topics": topics,
        "heading_occurrences": occurrences,
        "detection_report": {
            "expected_topics": len(expected_topics),
            "detected_topics": len(seen_sections),
            "total_heading_occurrences": len(occurrences),
            "missing_sections": missing_sections,
            "duplicate_sections": duplicate_sections,
            "reading_order_uncertain_pages": sorted(
                uncertain_pages
            ),
        },
        "review_status": "pending",
    }



# ---------------------------------------------------------
# Lossless content segmentation
# ---------------------------------------------------------

PILOT_EXPECTED_PAGE_COUNT = 34

PILOT_READING_ORDER_REVIEW_PAGES = frozenset({
    3, 7, 22, 23, 29
})

CONTENT_TYPES = frozenset({
    "chapter_heading",
    "section_heading",
    "learning_objective",
    "explanation",
    "definition",
    "worked_example",
    "worked_solution",
    "intext_question",
    "exercise_question",
    "textbook_answer",
    "formula",
    "chemical_reaction",
    "table",
    "figure_caption",
    "summary",
    "unclassified",
    "layout_separator",
})

SECTION_MARKER_PATTERNS = (
    (
        "worked_example",
        re.compile(
            r"(?m)^[ \t]*Example[ \t]+"
            r"\d+\.\d+(?![\d.])"
            r"(?:[ \t]*Example[ \t]+"
            r"\d+\.\d+(?![\d.]))*"
        ),
    ),
    (
        "worked_solution",
        re.compile(
            r"(?m)^[ \t]*Solution"
            r"(?:[ \t]*Solution)*\b"
        ),
    ),
    (
        "intext_question",
        re.compile(
            r"(?m)^[ \t]*Intext[ \t]+Questions?\b"
        ),
    ),
    (
        "exercise_question",
        re.compile(
            r"(?m)^[ \t]*Exercises\b"
        ),
    ),
    (
        "textbook_answer",
        re.compile(
            r"(?mi)^[ \t]*Answers[ \t\n]+to"
            r"[ \t\n]+Intext[ \t\n]+Questions\b"
        ),
    ),
    (
        "summary",
        re.compile(
            r"(?m)^[ \t]*Summary\b"
        ),
    ),
)


def validate_page_completeness(
    pages: list[dict],
) -> None:
    """Require complete physical pages for the pilot."""

    validate_cleaned_pages(pages)

    if pages[0]["source_sha256"] == PILOT_SOURCE_SHA256:

        actual = [
            page["page_number"]
            for page in pages
        ]

        expected = list(
            range(1, PILOT_EXPECTED_PAGE_COUNT + 1)
        )

        if actual != expected:
            raise ValueError(
                "Pilot requires physical pages 1 through 34"
            )


def make_block_id(
    chapter_id: str,
    source_spans: list[dict],
) -> str:
    """Create a deterministic source-based block ID."""

    identity = {
        "schema_version": SCHEMA_VERSION,
        "chapter_id": chapter_id,
        "source_spans": source_spans,
    }

    canonical = json.dumps(
        identity,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    return "BLK-" + sha256_text(canonical)


def make_source_span(
    page: dict,
    start: int,
    end: int,
) -> dict:
    """Create an exact cleaned-text source reference."""

    text = page["cleaned_text"]

    if (
        type(start) is not int
        or type(end) is not int
        or not 0 <= start < end <= len(text)
    ):
        raise ValueError("Invalid source span")

    return {
        "source_filename": page["source_filename"],
        "source_sha256": page["source_sha256"],
        "page_number": page["page_number"],
        "start_offset": start,
        "end_offset": end,
        "offset_basis": "cleaned_text",
        "cleaned_page_sha256": sha256_text(text),
    }


def detect_section_markers(text: str) -> list[dict]:
    """Identify candidate educational section boundaries."""

    markers = []

    for content_type, pattern in SECTION_MARKER_PATTERNS:

        for match in pattern.finditer(text):

            markers.append({
                "start_offset": match.start(),
                "end_offset": match.end(),
                "content_type": content_type,
                "marker_text": match.group(),
            })

    return sorted(
        markers,
        key=lambda item: (
            item["start_offset"],
            item["end_offset"],
            item["content_type"],
        ),
    )


def make_content_block(
    page: dict,
    chapter_id: str,
    start: int,
    end: int,
    content_type: str,
    topic_id: str | None = None,
    flags: list[str] | None = None,
) -> dict:
    """Create a lossless, pending-review content block."""

    if content_type not in CONTENT_TYPES:
        raise ValueError(
            f"Unsupported content type: {content_type}"
        )

    span = make_source_span(page, start, end)
    source_spans = [span]

    text = page["cleaned_text"][start:end]

    structuring_flags = set(flags or [])

    if not text.strip():
        content_type = "layout_separator"
        topic_id = None

    if content_type == "unclassified":
        structuring_flags.add(
            "unclassified_content"
        )

    if topic_id is None and content_type not in {
        "chapter_heading",
        "layout_separator",
    }:
        structuring_flags.add(
            "topic_assignment_uncertain"
        )

    inherited_flags = sorted(
        set(page["quality_flags"])
    )

    all_flags = (
        set(inherited_flags)
        | structuring_flags
    )

    context_types = set()

    if "visual_context_review_required" in all_flags:
        context_types.add("visual")

    if "table_context_review_required" in all_flags:
        context_types.add("table")

    if all_flags.intersection({
        "scientific_context_review_required",
        "split_hybridisation_notation",
        "ambiguous_ligature_or_reaction_symbol",
        "private_use_symbol",
    }):
        context_types.add("scientific")

    return {
        "schema_version": SCHEMA_VERSION,
        "block_id": make_block_id(
            chapter_id,
            source_spans,
        ),
        "chapter_id": chapter_id,
        "topic_id": topic_id,
        "content_type": content_type,
        "text": text,
        "source_spans": source_spans,
        "topic_assignment_status": (
            "candidate"
            if topic_id is not None
            else "unresolved"
        ),
        "classification_status": "candidate",
        "inherited_quality_flags": inherited_flags,
        "structuring_flags": sorted(
            structuring_flags
        ),
        "context_required": (
            True if context_types else None
        ),
        "context_types": sorted(context_types),
        "related_block_ids": [],
        "review_status": "pending",
        "generation_eligibility": "pending",
    }


def split_layout_boundaries(
    text: str,
    start: int,
    end: int,
) -> list[tuple[int, int]]:
    """Split paragraph separators without removing text."""

    if start >= end:
        return []

    boundaries = {start, end}

    fragment = text[start:end]

    for match in re.finditer(
        r"\n[ \t]*\n+",
        fragment,
    ):
        boundaries.add(start + match.start())
        boundaries.add(start + match.end())

    ordered = sorted(boundaries)

    return [
        (left, right)
        for left, right in zip(
            ordered,
            ordered[1:],
        )
        if left < right
    ]


def segment_cleaned_pages(
    pages: list[dict],
) -> dict:
    """Partition every cleaned character exactly once."""

    validate_page_completeness(pages)

    manifest = detect_topic_headings(pages)

    chapter_id = manifest["chapter_id"]

    headings_by_page = {}

    for heading in manifest["heading_occurrences"]:

        headings_by_page.setdefault(
            heading["page_number"],
            [],
        ).append(heading)

    uncertain_pages = set(
        manifest["detection_report"][
            "reading_order_uncertain_pages"
        ]
    )

    if pages[0]["source_sha256"] == PILOT_SOURCE_SHA256:
        uncertain_pages.update(
            PILOT_READING_ORDER_REVIEW_PAGES
        )

    blocks = []

    active_topic = None

    for page in pages:

        number = page["page_number"]
        text = page["cleaned_text"]

        if not text:
            continue

        page_uncertain = number in uncertain_pages

        if page_uncertain:
            active_topic = None

        headings = headings_by_page.get(number, [])

        events = []

        for heading in headings:

            events.append({
                "kind": "heading",
                "start_offset": heading["start_offset"],
                "end_offset": heading["end_offset"],
                "topic_id": heading["topic_id"],
                "content_type": "section_heading",
                "flags": heading["structuring_flags"],
            })

        for marker in detect_section_markers(text):

            events.append({
                "kind": "marker",
                "start_offset": marker["start_offset"],
                "end_offset": marker["end_offset"],
                "topic_id": None,
                "content_type": marker["content_type"],
                "flags": [],
            })

        events.sort(
            key=lambda item: (
                item["start_offset"],
                0 if item["kind"] == "heading" else 1,
                -item["end_offset"],
            )
        )

        accepted_events = []
        last_end = 0

        for event in events:

            if event["start_offset"] < last_end:
                raise ValueError(
                    f"Overlapping structural markers "
                    f"on page {number}"
                )

            accepted_events.append(event)
            last_end = event["end_offset"]

        cursor = 0
        active_type = "unclassified"

        page_flags = (
            ["reading_order_uncertain"]
            if page_uncertain
            else []
        )

        def emit_region(
            start: int,
            end: int,
            content_type: str,
            topic_id: str | None,
            extra_flags: list[str] | None = None,
        ) -> None:

            flags = (
                page_flags
                + list(extra_flags or [])
            )

            for left, right in split_layout_boundaries(
                text,
                start,
                end,
            ):
                blocks.append(
                    make_content_block(
                        page=page,
                        chapter_id=chapter_id,
                        start=left,
                        end=right,
                        content_type=content_type,
                        topic_id=topic_id,
                        flags=flags,
                    )
                )

        for event in accepted_events:

            start = event["start_offset"]
            end = event["end_offset"]

            emit_region(
                cursor,
                start,
                active_type,
                None if page_uncertain else active_topic,
            )

            if event["kind"] == "heading":

                blocks.append(
                    make_content_block(
                        page=page,
                        chapter_id=chapter_id,
                        start=start,
                        end=end,
                        content_type="section_heading",
                        topic_id=event["topic_id"],
                        flags=(
                            page_flags
                            + event["flags"]
                        ),
                    )
                )

                active_topic = event["topic_id"]

                # A heading does not prove that following
                # text is purely explanatory material.
                active_type = "unclassified"

            else:

                blocks.append(
                    make_content_block(
                        page=page,
                        chapter_id=chapter_id,
                        start=start,
                        end=end,
                        content_type=event["content_type"],
                        topic_id=(
                            None if page_uncertain
                            else active_topic
                        ),
                        flags=(
                            page_flags
                            + ["section_marker_only"]
                        ),
                    )
                )

                # Section bodies need separate analysis.
                # Do not assume everything after a marker
                # belongs to that educational category.
                active_type = "unclassified"

            cursor = end

        emit_region(
            cursor,
            len(text),
            active_type,
            None if page_uncertain else active_topic,
        )

        if page_uncertain:
            active_topic = None

    for index, block in enumerate(blocks, start=1):
        block["extraction_order"] = index

    coverage = verify_content_coverage(
        pages,
        blocks,
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "chapter_manifest": manifest,
        "content_blocks": blocks,
        "coverage_report": coverage,
    }


def verify_content_coverage(
    pages: list[dict],
    blocks: list[dict],
) -> dict:
    """Verify exact, non-overlapping source reconstruction."""

    validate_cleaned_pages(pages)

    page_map = {
        (
            page["source_sha256"],
            page["page_number"],
        ): page
        for page in pages
    }

    intervals = {
        key: []
        for key in page_map
    }

    seen_ids = set()

    for block in blocks:

        block_id = block["block_id"]

        if block_id in seen_ids:
            raise ValueError("Duplicate content block ID")

        seen_ids.add(block_id)

        spans = block["source_spans"]

        if not spans:
            raise ValueError("Block has no source spans")

        reconstructed = []

        for span in spans:

            key = (
                span["source_sha256"],
                span["page_number"],
            )

            if key not in page_map:
                raise ValueError("Unknown source page")

            page = page_map[key]
            text = page["cleaned_text"]

            start = span["start_offset"]
            end = span["end_offset"]

            expected_span = make_source_span(
                page,
                start,
                end,
            )

            if span != expected_span:
                raise ValueError(
                    "Source span metadata mismatch"
                )

            fragment = text[start:end]

            reconstructed.append(fragment)

            intervals[key].append(
                (start, end, fragment)
            )

        if "".join(reconstructed) != block["text"]:
            raise ValueError("Block text mismatch")

        if block_id != make_block_id(
            block["chapter_id"],
            spans,
        ):
            raise ValueError("Invalid deterministic ID")

        if block["review_status"] != "pending":
            raise ValueError("Unexpected review approval")

        if block["generation_eligibility"] != "pending":
            raise ValueError(
                "Unexpected generation approval"
            )

    total_characters = 0
    covered_characters = 0

    for key, page in page_map.items():

        text = page["cleaned_text"]
        total_characters += len(text)

        cursor = 0
        fragments = []

        for start, end, fragment in sorted(
            intervals[key]
        ):

            if start < cursor:
                raise ValueError(
                    f"Overlapping content on page {key[1]}"
                )

            if start > cursor:
                raise ValueError(
                    f"Missing content on page {key[1]}"
                )

            fragments.append(fragment)
            covered_characters += end - start
            cursor = end

        if cursor != len(text):
            raise ValueError(
                f"Incomplete coverage on page {key[1]}"
            )

        if "".join(fragments) != text:
            raise ValueError(
                f"Page reconstruction failed: {key[1]}"
            )

    return {
        "input_pages": len(pages),
        "covered_pages": len(pages),
        "total_cleaned_characters": total_characters,
        "covered_characters": covered_characters,
        "missing_characters": 0,
        "overlapping_characters": 0,
        "duplicate_block_ids": 0,
        "total_blocks": len(blocks),
        "character_coverage_percent": (
            100.0 if total_characters else None
        ),
        "exact_page_reconstruction_verified": True,
    }
