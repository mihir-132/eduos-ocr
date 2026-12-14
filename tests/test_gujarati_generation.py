
"""Gujarati-specific normalization and question generation regression tests."""

from eduos_ocr.generate import normalize_page


def test_wrapped_gujarati_sentence_preserves_complete_meaning():
    text = (
        "એમાઇન સંયોજનો તેના નાઇટ્રોજન પરમાણુ પર રહેલા\n"
        "અબંધકારક ઇલેક્ટ્રોનયુગ્મને કારણે\n"
        "લુઈસ બેઇઝ તરીકે વર્તે છે."
    )

    expected = (
        "એમાઇન સંયોજનો તેના નાઇટ્રોજન પરમાણુ પર રહેલા "
        "અબંધકારક ઇલેક્ટ્રોનયુગ્મને કારણે "
        "લુઈસ બેઇઝ તરીકે વર્તે છે."
    )

    normalized = normalize_page(text)

    assert normalized == expected



def test_gujarati_numbered_heading_stays_separate():
    from eduos_ocr.rules import SENT

    text = (
        "8.8 ભૌતિક ગુણધર્મો\n"
        "કાર્બોક્સિલિક એસિડ સંયોજનોના ઉત્કલનબિંદુ "
        "ઊંચા હોય છે."
    )

    normalized = normalize_page(text)

    assert normalized == (
        "8.8 ભૌતિક ગુણધર્મો"
        + SENT
        + "કાર્બોક્સિલિક એસિડ સંયોજનોના ઉત્કલનબિંદુ "
        "ઊંચા હોય છે."
    )


def test_gujarati_figure_caption_stays_separate():
    from eduos_ocr.rules import SENT

    text = (
        "આકૃતિ 8.1: કાર્બોનિલ સમૂહનું બંધારણ\n"
        "કાર્બોનિલ કાર્બન અને તેને જોડાયેલા "
        "ત્રણ પરમાણુઓ એક જ સમતલમાં હોય છે."
    )

    normalized = normalize_page(text)

    assert normalized == (
        "આકૃતિ 8.1: કાર્બોનિલ સમૂહનું બંધારણ"
        + SENT
        + "કાર્બોનિલ કાર્બન અને તેને જોડાયેલા "
        "ત્રણ પરમાણુઓ એક જ સમતલમાં હોય છે."
    )



def test_reject_generic_gujarati_question():
    from eduos_ocr.question_quality import assess_gujarati_candidate

    result = assess_gujarati_candidate(
        "અહીં શું છે?",
        "આલ્કોહોલ સંયોજનોના ઉત્કલનબિંદુ ઊંચા હોય છે.",
    )

    assert result.decision == "reject"


def test_reject_contextless_gujarati_question():
    from eduos_ocr.question_quality import assess_gujarati_candidate

    result = assess_gujarati_candidate(
        "આનું કારણ શું છે?",
        "ઈથરનો ઓક્સિજન પરમાણુ હાઇડ્રોજન બંધ બનાવે છે.",
    )

    assert result.decision == "reject"


def test_reject_corrupted_gujarati_question():
    from eduos_ocr.question_quality import assess_gujarati_candidate

    result = assess_gujarati_candidate(
        "wgld 65: ૭ શું છે?",
        "તરતું પદાર્થ છે.",
    )

    assert result.decision == "reject"


def test_flag_unexpected_script_in_gujarati_answer():
    from eduos_ocr.question_quality import assess_gujarati_candidate

    result = assess_gujarati_candidate(
        "વિસ્થાપન પ્રક્રિયા કોને કહેવાય?",
        "એક સમૂહનું विस्थापन થાય છે.",
    )

    assert result.decision == "review"
    assert "unexpected_script" in result.flags


def test_preserve_chemical_formula_in_gujarati_answer():
    from eduos_ocr.question_quality import assess_gujarati_candidate

    result = assess_gujarati_candidate(
        "સોડિયમ હાઇડ્રોક્સાઇડનું સૂત્ર શું છે?",
        "સોડિયમ હાઇડ્રોક્સાઇડનું સૂત્ર NaOH છે.",
    )

    assert result.decision == "accept"


def test_accept_clean_gujarati_definition():
    from eduos_ocr.question_quality import assess_gujarati_candidate

    result = assess_gujarati_candidate(
        "પ્રકાશસંશ્લેષણ એટલે શું?",
        "લીલા છોડ પ્રકાશની હાજરીમાં પોતાનો ખોરાક બનાવે છે.",
    )

    assert result.decision == "accept"
    assert result.flags == []



def test_generator_rejects_invalid_gujarati_question():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    text = (
        "અહીં એ નોંધવું રસપ્રદ છે કે આલ્કોહોલ "
        "સંયોજનોના ઉત્કલનબિંદુ ઊંચા હોય છે."
    )

    drafts, _ = generate_drafts(
        [page(text, lang="guj")],
        settings(),
    )

    assert not any(
        d.question == "અહીં શું છે?"
        for d in drafts
    )


def test_generator_logs_rejected_gujarati_candidate():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    text = "અહીં એ નોંધવું રસપ્રદ છે."

    drafts, issues = generate_drafts(
        [page(text, lang="guj")],
        settings(),
    )

    assert not drafts

    rejected = [
        issue for issue in issues
        if issue.issue_type == "question_quality_rejected"
    ]

    assert rejected
    assert "અહીં શું છે?" in rejected[0].details
    assert "નોંધવું રસપ્રદ છે." in rejected[0].details
    assert "ambiguous_question" in rejected[0].details


def test_generator_preserves_gujarati_review_flags():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    text = (
        "એક સમૂહનું विस्थापन થાય છે તેને "
        "વિસ્થાપન પ્રક્રિયા કહે છે."
    )

    drafts, _ = generate_drafts(
        [page(text, lang="guj")],
        settings(),
    )

    matches = [
        d for d in drafts
        if d.question == "વિસ્થાપન પ્રક્રિયા કોને કહેવાય?"
    ]

    assert len(matches) == 1
    assert "unexpected_script" in matches[0].flags
    assert matches[0].answer == text


def test_generator_preserves_valid_gujarati_definition():
    from eduos_ocr.generate import generate_drafts
    from helpers import page, settings

    text = (
        "પ્રકાશસંશ્લેષણ એટલે લીલા છોડ પ્રકાશની "
        "હાજરીમાં પોતાનો ખોરાક બનાવે છે."
    )

    drafts, _ = generate_drafts(
        [page(text, lang="guj")],
        settings(),
    )

    matches = [
        d for d in drafts
        if d.question == "પ્રકાશસંશ્લેષણ એટલે શું?"
    ]

    assert len(matches) == 1
    assert matches[0].question_language == "guj"
    assert matches[0].question_type == "definition"
    assert matches[0].answer == (
        "લીલા છોડ પ્રકાશની હાજરીમાં "
        "પોતાનો ખોરાક બનાવે છે."
    )
    assert matches[0].flags == []


def test_gujarati_quality_validation_preserves_other_languages():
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

    drafts, issues = generate_drafts(pages, settings())

    assert len(drafts) == 2

    english = [
        d for d in drafts
        if d.question_language == "eng"
    ]

    hindi = [
        d for d in drafts
        if d.question_language == "hin"
    ]

    assert len(english) == 1
    assert len(hindi) == 1

    assert english[0].question == "What is meant by Force?"
    assert english[0].answer == "a push or pull."

    assert hindi[0].question == (
        "गुरुत्वाकर्षण की परिभाषा लिखिए।"
    )
    assert hindi[0].answer == (
        "वस्तुओं के बीच आकर्षण का बल।"
    )

    assert not any(
        issue.issue_type == "question_quality_rejected"
        for issue in issues
    )



def test_gu_etle_preserves_genuine_definition():
    from eduos_ocr.generate import find_definitions

    text = (
        "પ્રકાશસંશ્લેષણ એટલે લીલા છોડ પ્રકાશની "
        "હાજરીમાં પોતાનો ખોરાક બનાવે છે."
    )

    items = find_definitions(text, "guj", [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_etle"
    assert items[0]["question"] == (
        "પ્રકાશસંશ્લેષણ એટલે શું?"
    )
    assert items[0]["answer"] == (
        "લીલા છોડ પ્રકાશની હાજરીમાં "
        "પોતાનો ખોરાક બનાવે છે."
    )


def test_gu_etle_rejects_fermentation_explanation():
    from eduos_ocr.generate import find_definitions

    text = (
        "આથવણ અજારક પરિસ્થિતિ એટલે કે "
        "હવાની ગેરહાજરીમાં થાય છે."
    )

    items = find_definitions(text, "guj", [])

    assert not any(
        item["rule"] == "gu_etle"
        for item in items
    )


def test_gu_etle_rejects_electron_pair_explanation():
    from eduos_ocr.generate import find_definitions

    text = (
        "ઈથર સંયોજનોમાં ચાર ઇલેક્ટ્રોનયુગ્મો "
        "એટલે કે બે બંધકારક અને બે અબંધકારક "
        "ઇલેક્ટ્રોનયુગ્મો હોય છે."
    )

    items = find_definitions(text, "guj", [])

    assert not any(
        item["rule"] == "gu_etle"
        for item in items
    )


def test_gu_etle_rejects_context_dependent_explanation():
    from eduos_ocr.generate import find_definitions

    text = (
        "આ પ્રાથમિક બંધારણમાં કોઈ પણ ફેરફાર "
        "એટલે કે એમિનો એસિડના ક્રમમાં ફેરફાર "
        "જુદું પ્રોટીન બનાવે છે."
    )

    items = find_definitions(text, "guj", [])

    assert not any(
        item["rule"] == "gu_etle"
        for item in items
    )


def test_gu_etle_allows_alternative_definition_rule():
    from eduos_ocr.generate import find_definitions

    text = (
        "પદાર્થનું દહન એટલે કે ઓક્સિજન સાથેની "
        "પ્રક્રિયા થાય છે તેને ઓક્સિડેશન કહે છે."
    )

    items = find_definitions(text, "guj", [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_tene_kahevay"
    assert items[0]["question"] == (
        "ઓક્સિડેશન કોને કહેવાય?"
    )
    assert items[0]["answer"] == text


def test_gu_etle_distinguishes_ke_from_longer_word():
    from eduos_ocr.generate import find_definitions

    text = (
        "કેન્દ્રક એટલે કેન્દ્રમાં આવેલો ભાગ."
    )

    items = find_definitions(text, "guj", [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_etle"
    assert items[0]["question"] == (
        "કેન્દ્રક એટલે શું?"
    )
    assert items[0]["answer"] == (
        "કેન્દ્રમાં આવેલો ભાગ."
    )
