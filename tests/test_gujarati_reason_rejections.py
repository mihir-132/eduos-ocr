
import pytest

from eduos_ocr.generate import generate_drafts
from eduos_ocr.gujarati_generation import (
    find_gujarati_reasons,
)
from tests.helpers import page, settings


@pytest.mark.parametrize(
    "text, expected_reason",
    [
        (
            "આ સંયોજનમાં ત્રણ કે તેથી વધુ "
            "કાર્બન પરમાણુઓ હોય છે.",
            "non_causal_marker",
        ),
        (
            "આયોડોફોર્મનો જીવાણુનાશી ગુણધર્મ "
            "તેના પોતાના કારણે નહીં પણ ઉત્પન્ન "
            "થતા મુક્ત આયોડિનના કારણે હોય છે.",
            "negated_causal_split",
        ),
        (
            "સંયોજનોનું વર્ગીકરણ અભ્યાસને "
            "સરળ બનાવે છે. તેથી ચાલો આપણે "
            "સંયોજનોનું વર્ગીકરણ શીખીએ.",
            "instructional_transition",
        ),
    ],
)
def test_rejection_collector_records_reason(
    text,
    expected_reason,
):
    rejections = []

    items = find_gujarati_reasons(
        text,
        [],
        rejections=rejections,
    )

    assert items == []
    assert len(rejections) == 1
    assert rejections[0]["reason"] == expected_reason
    assert rejections[0]["source"] == text


def test_rejection_collector_preserves_later_causal_marker():
    text = (
        "સંયોજનો બે કે તેથી વધુ હાઇડ્રોજન બંધ "
        "બનાવે છે તેથી તેમનું ઉત્કલનબિંદુ "
        "ઊંચું હોય છે."
    )

    rejections = []

    items = find_gujarati_reasons(
        text,
        [],
        rejections=rejections,
    )

    assert len(items) == 1
    assert items[0]["answer"] == text

    # Do not report a whole sentence as rejected
    # when another valid causal marker is found.
    assert rejections == []


def test_rejection_collector_preserves_valid_cause():
    text = (
        "પાણીના અણુઓ હાઇડ્રોજન બંધ બનાવે છે "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    rejections = []

    items = find_gujarati_reasons(
        text,
        [],
        rejections=rejections,
    )

    assert len(items) == 1
    assert rejections == []


def test_rejection_collector_avoids_duplicate_records():
    text = (
        "આ સંયોજનમાં ત્રણ કે તેથી વધુ "
        "કાર્બન પરમાણુઓ હોય છે."
    )

    rejections = []

    items = find_gujarati_reasons(
        text + " " + text,
        [],
        rejections=rejections,
    )

    assert items == []
    assert len(rejections) == 1


def test_rejection_collector_respects_qa_spans():
    text = (
        "આ સંયોજનમાં ત્રણ કે તેથી વધુ "
        "કાર્બન પરમાણુઓ હોય છે."
    )

    rejections = []

    items = find_gujarati_reasons(
        text,
        [(0, len(text))],
        rejections=rejections,
    )

    assert items == []
    assert rejections == []


def test_generator_reports_causal_rejection_issue():
    text = (
        "આ સંયોજનમાં ત્રણ કે તેથી વધુ "
        "કાર્બન પરમાણુઓ હોય છે."
    )

    source_page = page(text, "guj", number=7)

    drafts, issues = generate_drafts(
        [source_page],
        settings(),
    )

    assert not any(
        draft.question_type == "reason"
        for draft in drafts
    )

    rejected = [
        issue
        for issue in issues
        if issue.issue_type == "non_causal_marker"
    ]

    assert len(rejected) == 1

    issue = rejected[0]

    assert issue.stage == "generation"
    assert issue.page_number == 7
    assert issue.source_filename == (
        source_page["source_filename"]
    )
    assert issue.sha256 == source_page["sha256"]
    assert text in issue.details


def test_generator_preserves_english_issue_behavior():
    text = "Water is a compound."

    drafts, issues = generate_drafts(
        [page(text, "eng")],
        settings(),
    )

    rejection_types = {
        "non_causal_marker",
        "negated_causal_split",
        "instructional_transition",
    }

    assert not any(
        issue.issue_type in rejection_types
        for issue in issues
    )
