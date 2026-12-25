
"""Reusable source ownership safeguards for EduOS.

All intervals use half-open Unicode character offsets.
These functions never modify original source text.
"""

from __future__ import annotations


def validate_interval(interval):
    """Validate a half-open source interval."""

    start, end = interval

    if type(start) is not int or type(end) is not int:
        raise ValueError(
            "Source offsets must be integers"
        )

    if start < 0 or end <= start:
        raise ValueError(
            f"Invalid source interval: {interval}"
        )

    return start, end


def intervals_overlap(first, second):
    """Return whether two source intervals overlap."""

    first_start, first_end = validate_interval(
        first
    )

    second_start, second_end = validate_interval(
        second
    )

    return (
        first_start < second_end
        and second_start < first_end
    )


def subtract_intervals(intervals, excluded):
    """Remove excluded ranges from source intervals.

    Returns discontiguous intervals where necessary.
    Does not modify source text or input intervals.
    """

    remaining = [
        validate_interval(interval)
        for interval in intervals
    ]

    exclusions = sorted(
        validate_interval(interval)
        for interval in excluded
    )

    for excluded_start, excluded_end in exclusions:

        updated = []

        for start, end in remaining:

            if (
                excluded_end <= start
                or excluded_start >= end
            ):
                updated.append((start, end))
                continue

            if start < excluded_start:
                updated.append((
                    start,
                    excluded_start,
                ))

            if excluded_end < end:
                updated.append((
                    excluded_end,
                    end,
                ))

        remaining = updated

    return remaining


def build_heading_interval_map(manifest):
    """Index verified heading intervals by page."""

    result = {}

    for heading in manifest["heading_occurrences"]:

        page_number = heading["page_number"]

        interval = validate_interval((
            heading["start_offset"],
            heading["end_offset"],
        ))

        result.setdefault(
            page_number,
            [],
        ).append(interval)

    for intervals in result.values():
        intervals.sort()

    return result


def verify_no_reserved_overlap(
    owned_intervals,
    reserved_intervals,
    reserved_name="reserved source",
):
    """Reject ownership conflicts with reserved spans."""

    for page_number, intervals in (
        owned_intervals.items()
    ):

        reserved = reserved_intervals.get(
            page_number,
            [],
        )

        for interval in intervals:

            for reserved_interval in reserved:

                if intervals_overlap(
                    interval,
                    reserved_interval,
                ):
                    raise ValueError(
                        f"Source ownership overlaps "
                        f"{reserved_name} on page "
                        f"{page_number}: "
                        f"{interval} conflicts with "
                        f"{reserved_interval}"
                    )

    return True
