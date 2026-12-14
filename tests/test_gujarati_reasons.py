"""Regression tests for Gujarati Reason question generation."""

from eduos_ocr import rules as R


def test_reason_karan_ke():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "આલ્કોહોલ સંયોજનોના ઉત્કલનબિંદુ ઊંચા હોય છે, "
        "કારણ કે તેમના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_reason_karan_ke"
    assert items[0]["type"] == "reason"
    assert items[0]["question"] == (
        "આલ્કોહોલ સંયોજનોના ઉત્કલનબિંદુ "
        "ઊંચા હોય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_reason_karane_ke():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "કાર્બોકેટાયન વધુ સ્થાયી હોય છે "
        "કારણે કે તેની પાસે ઇલેક્ટ્રોનદાતા સમૂહો હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_reason_karan_ke"
    assert items[0]["question"] == (
        "કાર્બોકેટાયન વધુ સ્થાયી હોય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_reason_hovathi():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "હેલોજન પરમાણુની વિદ્યુતઋણતા વધુ હોવાથી "
        "કાર્બન-હેલોજન બંધ ધ્રુવીય હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_reason_hovathi"
    assert items[0]["question"] == (
        "કાર્બન-હેલોજન બંધ ધ્રુવીય હોય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_reason_karane():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "હાઇડ્રોજન બંધના કારણે "
        "આલ્કોહોલ સંયોજનોના ઉત્કલનબિંદુ ઊંચા હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_reason_karane"
    assert items[0]["question"] == (
        "આલ્કોહોલ સંયોજનોના ઉત્કલનબિંદુ "
        "ઊંચા હોય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_reason_tethi():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે, "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_reason_tethi"
    assert items[0]["question"] == (
        "પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_reason_cross_sentence_karan_ke():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "આલ્કોહોલ સંયોજનોના ઉત્કલનબિંદુ ઊંચા હોય છે. "
        "કારણ કે તેમના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_reason_cross_karan_ke"
    assert items[0]["question"] == (
        "આલ્કોહોલ સંયોજનોના ઉત્કલનબિંદુ "
        "ઊંચા હોય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_reason_cross_sentence_tethi():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે. "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_reason_cross_tethi"
    assert items[0]["question"] == (
        "પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_reason_flags_unresolved_context():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "ફ્લોરિનની ઊંચી પ્રતિક્રિયાત્મકતાના કારણે "
        "આ પદ્ધતિથી ફ્લોરો સંયોજનો બનાવી શકાતા નથી."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "context_required" in items[0]["flags"]


def test_reason_skips_missing_effect():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "કારણ કે તેમના અણુઓ વચ્ચે "
        "હાઇડ્રોજન બંધ હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert items == []


def test_reason_skips_missing_cause():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "તેથી આલ્કોહોલ સંયોજનોના "
        "ઉત્કલનબિંદુ ઊંચા હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert items == []


def test_reason_skips_explicit_qa_spans():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે, "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    items = find_gujarati_reasons(
        text,
        [(0, len(text))],
    )

    assert items == []


def test_reason_does_not_cross_paragraph_boundary():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે."
        + R.SENT
        + "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert items == []


def test_reason_preserves_source_answer():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે, "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert items

    for item in items:
        assert item["answer"] in text
        assert item["type"] == "reason"
        assert item["excerpt"]
        assert isinstance(item["flags"], list)


def test_reason_generates_multiple_distinct_questions():
    from eduos_ocr.gujarati_generation import find_gujarati_reasons

    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે, "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે. "
        "હેલોજન પરમાણુની વિદ્યુતઋણતા વધુ હોવાથી "
        "કાર્બન-હેલોજન બંધ ધ્રુવીય હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 2
    assert len({item["question"] for item in items}) == 2

    for item in items:
        assert item["answer"] in text



def test_generator_creates_gujarati_reason_question():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે, "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    drafts, issues = generate_drafts(
        [page(text, lang="guj")],
        settings(),
    )

    reasons = [
        d for d in drafts
        if d.question_type == "reason"
    ]

    assert len(reasons) == 1
    assert reasons[0].question_language == "guj"
    assert reasons[0].rule_id == "gu_reason_tethi"
    assert reasons[0].question == (
        "પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે — કારણ આપો."
    )
    assert reasons[0].answer == text
    assert reasons[0].page_number == 1
    assert reasons[0].status == "Draft"

    assert not any(
        i.issue_type == "answer_not_in_source"
        for i in issues
    )


def test_generator_preserves_definition_and_adds_reason():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    text = (
        "પ્રકાશસંશ્લેષણ એટલે લીલા છોડ પ્રકાશની "
        "હાજરીમાં પોતાનો ખોરાક બનાવે છે. "
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે, "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    drafts, _ = generate_drafts(
        [page(text, lang="guj")],
        settings(),
    )

    definitions = [
        d for d in drafts
        if d.question_type == "definition"
    ]

    reasons = [
        d for d in drafts
        if d.question_type == "reason"
    ]

    assert len(definitions) == 1
    assert len(reasons) == 1

    assert definitions[0].question == (
        "પ્રકાશસંશ્લેષણ એટલે શું?"
    )

    assert len(drafts) == 2


def test_generator_preserves_reason_context_flags():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    text = (
        "ફ્લોરિનની ઊંચી પ્રતિક્રિયાત્મકતાના કારણે "
        "આ પદ્ધતિથી ફ્લોરો સંયોજનો બનાવી શકાતા નથી."
    )

    drafts, _ = generate_drafts(
        [page(text, lang="guj")],
        settings(),
    )

    reasons = [
        d for d in drafts
        if d.question_type == "reason"
    ]

    assert len(reasons) == 1
    assert "context_required" in reasons[0].flags


def test_generator_applies_quality_validation_to_reasons():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે, "
        "તેથી પાણીનું ઉત્કલનબિંદુ अधिक હોય છે."
    )

    drafts, _ = generate_drafts(
        [page(text, lang="guj")],
        settings(),
    )

    reasons = [
        d for d in drafts
        if d.question_type == "reason"
    ]

    assert len(reasons) == 1
    assert "unexpected_script" in reasons[0].flags


def test_generator_preserves_cross_sentence_reason_answer():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ હોય છે. "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    drafts, issues = generate_drafts(
        [page(text, lang="guj")],
        settings(),
    )

    reasons = [
        d for d in drafts
        if d.question_type == "reason"
    ]

    assert len(reasons) == 1
    assert reasons[0].rule_id == "gu_reason_cross_tethi"
    assert reasons[0].answer == text

    assert not any(
        i.issue_type == "answer_not_in_source"
        for i in issues
    )


def test_reason_generation_preserves_other_languages():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    pages = [
        page(
            "Force refers to a push or pull.",
            lang="eng",
            number=1,
        ),
        page(
            "गुरुत्वाकर्षण की परिभाषा: "
            "वस्तुओं के बीच आकर्षण का बल।",
            lang="hin",
            number=2,
        ),
    ]

    drafts, _ = generate_drafts(pages, settings())

    assert len(drafts) == 2
    assert {d.question_language for d in drafts} == {
        "eng",
        "hin",
    }

    assert all(
        d.question_type == "definition"
        for d in drafts
    )

    assert not any(
        d.rule_id.startswith("gu_reason_")
        for d in drafts
    )
