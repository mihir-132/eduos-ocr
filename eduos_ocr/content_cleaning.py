
"""Conservative and auditable educational content cleaning."""

from __future__ import annotations

import re
import unicodedata
from copy import deepcopy


SCHEMA_VERSION = "1.1"

# Verified prose extraction artifacts.
PROSE_CORRECTIONS = {
    "prep aration": "preparation",
    "pr eparation": "preparation",
    "lear nt": "learnt",
    "mor e": "more",
    "gr oups": "groups",
    "r eaction": "reaction",
    "r eactions": "reactions",
    "fr om": "from",
    "commer cially": "commercially",
    "IUP AC": "IUPAC",
    "structur es": "structures",
    "tr eated": "treated",
    "br omine": "bromine",
    "hydr ogen": "hydrogen",
    "r eagents": "reagents",
}

# Restricted to known textbook heading labels.
HEADING_LABELS = (
    "Unit",
    "Classification",
    "Intext Questions",
    "Intext Question",
    "Solution",
    "Summary",
    "Mechanism",
)


# Exact observed extraction artifacts, scoped to source hash and physical page.
PILOT_HEADING_FIXES = {1: [('7\n'
      'Unit\n'
      '7\n'
      'AlcoholsAlcoholsAlcoholsAlcoholsAlcohols , ,, ,,     Phenols PhenolsPhenols '
      'PhenolsPhenols\n'
      'and andand andand      E EE EEther therther therther s ss ss\n'
      'Alcohols AlcoholsAlcohols AlcoholsAlcohols , ,, ,,     Phenols PhenolsPhenols '
      'PhenolsPhenols\n'
      'and andand andand      E EE EEther therther therther s ss ss',
      'Unit 7\nAlcohols, Phenols and Ethers')],
 2: [('7.1 7.1 7.1 7.1 7.1 ClassificationClassificationClassification\nClassification',
      '7.1 Classification')],
 3: [('7.2 Nomenclature7.2 Nomenclature7.2 Nomenclature7.2 Nomenclature7.2 '
      'Nomenclature',
      '7.2 Nomenclature')],
 6: [('7.3 7.37.3 7.37.3 Structures ofStructures ofStructures ofStructures '
      'ofStructures of\n'
      'Functional FunctionalFunctional FunctionalFunctional\n'
      'Groups GroupsGroups GroupsGroups',
      '7.3 Structures of Functional Groups'),
     ('Example 7.1 Example 7.1Example 7.1Example 7.1Example 7.1', 'Example 7.1')],
 7: [('7.4 7.47.4 7.47.4 Alcohols andAlcohols andAlcohols andAlcohols andAlcohols and\n'
      'Phenols PhenolsPhenolsPhenolsPhenols',
      '7.4 Alcohols and Phenols')],
 22: [('7.5 7.57.5 7.57.5 SomeSomeSome\n'
       'SomeSome\n'
       'CommerciallyCommerciallyCommerciallyCommerciallyCommercially\n'
       'Important ImportantImportant ImportantImportant\n'
       'Alcohols AlcoholsAlcohols AlcoholsAlcohols',
       '7.5 Some Commercially Important Alcohols')],
 23: [('7.6 7.67.6 7.67.6 Ethers EthersEthersEthersEthers', '7.6 Ethers')]}


def replay_changes(raw_text, changes):
    """Replay schema 1.1 changes in recorded order; reject mismatches."""
    text = raw_text
    for change in changes:
        offset = change["offset_before_change"]
        before, after = change["before"], change["after"]
        if (type(offset) is not int or offset < 0 or not before
                or offset + len(before) > len(text)
                or text[offset:offset + len(before)] != before):
            raise ValueError("Invalid audit change or offset")
        text = text[:offset] + after + text[offset + len(before):]
    return text


def _apply_rule(text, pattern, replacement, rule_id, changes):
    """Apply a rule and retain an audit record for every change."""

    delta = 0

    def replace(match):
        nonlocal delta
        before = match.group(0)
        after = (
            replacement(match)
            if callable(replacement)
            else replacement
        )

        if before != after:
            changes.append({
                "rule_id": rule_id,
                "before": before,
                "after": after,
                "offset_before_rule": match.start(),
                "offset_before_change": match.start() + delta,
            })

            delta += len(after) - len(before)

        return after

    return re.sub(pattern, replace, text)


def clean_page(page, metadata):
    """Return a new cleaned record without modifying the input."""

    required = {
        "source_filename",
        "sha256",
        "page_number",
        "language",
        "extraction_method",
        "text",
        "issues",
    }

    missing = required - page.keys()

    if missing:
        raise ValueError(
            f"Missing page fields: {sorted(missing)}"
        )

    if not isinstance(page["text"], str):
        raise ValueError("Page text must be a string")

    if (
        type(page["page_number"]) is not int
        or page["page_number"] < 1
    ):
        raise ValueError("Invalid physical page number")

    if not re.fullmatch(
        r"[a-fA-F0-9]{64}", page["sha256"]
    ):
        raise ValueError("Invalid source SHA-256")

    raw_text = page["text"]
    text = raw_text
    changes = []
    flags = set()

    # CLN-001: Normalize line endings.
    text = _apply_rule(
        text, r"\r\n?", "\n",
        "CLN-001", changes
    )

    # Source-specific rules are restricted to the verified pilot.
    is_pilot = (
        page["sha256"]
        == "e7aedb4059f435db596bd76015684fa1186be8d6bee4ee4a6c3f2e81f58585be"
        and page["language"] == "eng"
    )

    if is_pilot:
        # CLN-002: Remove verified running headers.
        text = _apply_rule(
            text,
            r"\A\d{3}\s*Chemistry[ \t]*\n",
            "",
            "CLN-002",
            changes,
        )

        text = _apply_rule(
            text,
            r"\A\d{3}[ \t]+Alcohols, Phenols and Ethers[ \t]*\n",
            "",
            "CLN-002",
            changes,
        )

        # Remove the verified reprint footer.
        text = _apply_rule(
            text,
            r"\nReprint 2026-27[ \t]*\n?\Z",
            "\n",
            "CLN-002",
            changes,
        )

        # CLN-003: Collapse repeated known heading labels.
        for label in HEADING_LABELS:
            escaped = re.escape(label)

            pattern = (
                rf"(?m)^([ \t]*)"
                rf"(?:{escaped}[ \t]*){{2,}}"
                rf"(?=\n|$)"
            )

            text = _apply_rule(
                text,
                pattern,
                lambda m: m.group(1) + label,
                "CLN-003",
                changes,
            )

        # CLN-004: Controlled English prose corrections.
        for before, after in sorted(
            PROSE_CORRECTIONS.items(),
            key=lambda item: len(item[0]),
            reverse=True,
        ):
            pattern = (
                r"(?<!\w)"
                + re.escape(before)
                + r"(?!\w)"
            )

            text = _apply_rule(
                text,
                pattern,
                after,
                "CLN-004",
                changes,
            )

    # CLN-005: Remove trailing horizontal whitespace only.
    # Preserve line boundaries and internal formula spacing.
    text = _apply_rule(
        text,
        r"(?m)[ \t]+$",
        "",
        "CLN-005",
        changes,
    )

    if is_pilot:
        for before, after in PILOT_HEADING_FIXES.get(page["page_number"], []):
            text = _apply_rule(text, r"(?m)^" + re.escape(before), after,
                               "CLN-011", changes)
        text = _apply_rule(text, r"(?<=\bhaloarenes) +,", ",", "CLN-012", changes)

    # CLN-006: Flag suspicious Unicode characters.
    if any(
        unicodedata.category(char) == "Co"
        for char in text
    ):
        flags.add("private_use_symbol")

    if any(
        unicodedata.category(char) == "Cc"
        and char not in "\n\t"
        for char in text
    ):
        flags.add("unexpected_control_character")

    if "\ufffd" in text:
        flags.add("replacement_character")

    # CLN-007: Potentially damaged scientific notation.
    if re.search(r"\bsp\s*\n\s*[23]\b", text):
        flags.add("split_hybridisation_notation")

    if "\ufb01" in text:
        flags.add("ambiguous_ligature_or_reaction_symbol")

    # CLN-008: Potential missing visual context.
    if re.search(
        r"\b(?:figure|fig(?=\.)|as shown|depicted|"
        r"following compounds|following structures|"
        r"following reactions|structures of|resonance structures|"
        r"following options|following reactants|given below|shown below)\b",
        text,
        re.IGNORECASE,
    ):
        flags.add("visual_context_review_required")

    # CLN-009: Preserve tables for later reconstruction.
    if re.search(r"\bTable\s+\d", text):
        flags.add("table_context_review_required")

    # CLN-010: Detect remaining repeated headings.
    if re.search(
        r"(?<![\d.])(\d+\.\d+)\s*\1(?![\d.])",
        text,
    ):
        flags.add("repeated_section_number")

    if re.search(
        r"\b([A-Za-z]{4,})\1{2,}\b",
        text,
    ):
        flags.add("repeated_text_artifact")

    if is_pilot and page["page_number"] in {10, 13, 17, 19, 24, 28, 33}:
        flags.add("scientific_context_review_required")

    if replay_changes(raw_text, changes) != text:
        raise ValueError("Cleaning audit replay mismatch")

    if not text.strip():
        flags.add("empty_cleaned_text")

    if page["issues"]:
        flags.add("existing_extraction_issues")

    return {
        "schema_version": SCHEMA_VERSION,
        "source_filename": page["source_filename"],
        "source_sha256": page["sha256"],
        "page_number": page["page_number"],
        "board": metadata["board"],
        "standard": metadata["standard"],
        "medium": metadata["medium"],
        "language": page["language"],
        "subject": metadata["subject"],
        "chapter_number": metadata["chapter_number"],
        "chapter_name": metadata["chapter_name"],
        "extraction_method": page["extraction_method"],
        "raw_text": raw_text,
        "cleaned_text": text,
        "original_issues": deepcopy(page["issues"]),
        "applied_changes": changes,
        "quality_flags": sorted(flags),
        "review_status": "pending",
        "generation_eligibility": "pending",
    }


def clean_pages(pages, metadata):
    """Clean a collection of extracted page records."""

    if not isinstance(pages, list):
        raise ValueError("Expected a list of page records")

    return [
        clean_page(page, metadata)
        for page in pages
    ]
