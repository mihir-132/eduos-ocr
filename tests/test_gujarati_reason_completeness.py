
import pytest

from eduos_ocr.gujarati_generation import (
    find_gujarati_reasons,
)


@pytest.mark.parametrize(
    "text",
    [
        # Page 130: unfinished relational phrase.
        (
            "યુગ્મ નીચે દર્શાવ્યા મુજબ સસપંદનના કારણે "
            "ઓક્સિજન પરમાણુ સાથે"
        ),

        # Page 38: truncated statement.
        (
            "ડિ-હાઇડ્રોજન પરમાણુ સંકળાયેલો હોવાથી "
            "તેને સામન્ય રીતે ડિ-વિલોપન પણ"
        ),

        # Page 50: unfinished possessive phrase.
        (
            "CH, બધા હાઇડ્રોજન પરમાણુઓ સમાન છે, "
            "તેથી કોઈ પણ એક હાઇડ્રોજનનું"
        ),

        # Page 127: missing predicate.
        (
            "જોડાયેલો હોય છે, તેથી નાઇટ્રોજન "
            "પરમાણુ પર રહેલું અબંધકારક ઇલેક્ટ્રોનયુગ્મ"
        ),

        # Page 62: incomplete main clause.
        (
            "બંધની હાજરીના કારણે હોય છે, જે ઈથર "
            "અને હાઇડ્રોકાર્બન સંયોજનોમાં ગેરહાજર હોય છે."
        ),
    ],
)
def test_completeness_flags_incomplete_question(text):
    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "incomplete_clause" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_completeness_flags_severely_truncated_source():
    text = (
        "ડિ-હાઇડ્રોજન પરમાણુ સંકળાયેલો હોવાથી "
        "તેને સામન્ય રીતે ડિ-વિલોપન પણ"
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "incomplete_clause" in items[0]["flags"]
    assert "source_recheck_required" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_completeness_flags_incomplete_answer():
    text = (
        "સૌથી ઓછા પ્રતિક્રિયાત્મક હોય છે, "
        "કારણ કે મોટા સમૂઢો કેન્દ્રાનુરાગી પ્રક્રિયક"
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "incomplete_answer" in items[0]["flags"]
    assert "source_recheck_required" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_completeness_flags_corrupted_negation():
    text = (
        "વધુ પડતા વિટામિન સંયોજનો પણ "
        "નુકસાનકર્તા હોય છે અને તેથી ડોક્ટરની "
        "સલાહ સિવાય વિટામિનની ટીકડીઓ "
        "(ગોળીઓ-[1115) લેવી જોઈએ નિ."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "suspected_ocr_corruption" in items[0]["flags"]
    assert "source_recheck_required" in items[0]["flags"]
    assert items[0]["answer"] == text


@pytest.mark.parametrize(
    "text",
    [
        (
            "ફ્લોરિનની ઊંચી પ્રતિક્રિયાત્મકતાના કારણે "
            "આ પદ્ધતિથી ફ્લોરો સંયોજનો બનાવી શકાતા નથી."
        ),
        (
            "જોકે 1940ના અંતમાં DDT અધિક ઉપયોગના "
            "કારણે સમસ્યાઓ ઉત્પન્ન થતી જોવા મળી."
        ),
        (
            "માત્ર બ્યુટેન-1-ઓલ અણુઓ વ્યાપક "
            "આંતરઆણ્વીય હાઇડ્રોજન બંધનથી જોડાયેલા "
            "હોય છે. તેથી બ્યુટેન-1-ઓલનું "
            "ઉત્કલનબિંદુ સૌથી ઊંચું હશે."
        ),
        (
            "જેને ફોસ્જિન પણ કહે છે. "
            "તેથી તેનો સંગ્રહ ઘેરા રંગવાળી બોટલમાં "
            "પૂર્ણ ભરીને કરવામાં આવે છે જેથી તેમાં "
            "હવા રહે નહીં."
        ),
    ],
)
def test_completeness_preserves_valid_endings(text):
    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "incomplete_clause" not in items[0]["flags"]
    assert "source_recheck_required" not in items[0]["flags"]
    assert items[0]["answer"] == text


@pytest.mark.parametrize(
    "text",
    [
        # Page 26: antecedent already in the question.
        (
            "હેલોજન વ્યુત્પન્નોમાં વધુ ધ્રુવીયતા અને "
            "ઊંચા આણ્વીય દળના કારણે જનક હાઇડ્રોકાર્બનની "
            "સરખામણીમાં આંતરઆણ્વીય આકર્ષણબળ "
            "પ્રબળ હોય છે. તેથી ક્લોરાઈડ, બ્રોમાઇડ "
            "અને આયોડાઇડ સંયોજનોના ઉત્કલનબિદુ "
            "તેઓને સમતુલ્ય આણ્વીય દળ ધરાવતા "
            "હાઇડ્રોકાર્બન સંયોજનોના ઉત્કલનબિદુ "
            "કરતાં ઊંચા હોય છે."
        ),

        # Page 47: internally resolved plural reference.
        (
            "પ્રબળ હિધ્ુવ-દિધુવ અને વાન્‌ ડર વાલ્સ "
            "આકર્ષણબળોના કારણે કાર્બ-હેલોજન "
            "સંયોજનોના ઉત્કલનબિંદુ તેમને અનુવર્તી "
            "હાઇડ્રોકાર્બન સંયોજનોની સરખામણીમાં "
            "ઊંચા હોય છે."
        ),
    ],
)
def test_completeness_preserves_internal_antecedent(text):
    items = find_gujarati_reasons(text, [])

    assert len(items) >= 1

    item = items[-1]

    assert "context_required" not in item["flags"]
    assert item["answer"] == text
