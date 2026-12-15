
import pytest

from eduos_ocr.gujarati_generation import (
    find_gujarati_reasons,
)


@pytest.mark.parametrize(
    "text",
    [
        # Page 118: numerical comparison.
        (
            "દ્રિતીયક અને તૃતીયક સંયોજનોમાં, "
            "જો બે કે તેથી વધુ સમાન સમૂડો હોય તો "
            "આલ્કાઈલ સમૂહના નામની પૂર્વે ડાય "
            "અથવા ટ્રાય UA લગાવવામાં આવે છે."
        ),

        # Page 123: numerical comparison.
        (
            "પ્રાથમિક એમાઇન સંયોજનો ત્રણ કે તેથી "
            "વધુ કાર્બન પરમાણુઓ ધરાવતા પ્રવાહી છે "
            "અને તેનાથી ઉચ્ચતર એમાઇન સંયોજનો "
            "ઘન હોય છે."
        ),

        # Synthetic numerical comparison.
        (
            "આ સંયોજનમાં ત્રણ કે તેથી ઓછા "
            "કાર્બન પરમાણુઓ હોય છે."
        ),
    ],
)
def test_disambiguation_rejects_numerical_comparison(text):
    items = find_gujarati_reasons(text, [])

    assert items == []


def test_disambiguation_preserves_later_causal_marker():
    text = (
        "સંયોજનો બે કે તેથી વધુ હાઇડ્રોજન બંધ "
        "બનાવે છે તેથી તેમનું ઉત્કલનબિંદુ "
        "ઊંચું હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "તેમનું ઉત્કલનબિંદુ ઊંચું હોય છે"
        " — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_disambiguation_preserves_comparison_inside_cause():
    text = (
        "અણુઓમાં બે કે તેથી વધુ હાઇડ્રોજન બંધ "
        "હોવાથી સંયોજનોનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_reason_hovathi"
    assert items[0]["question"] == (
        "સંયોજનોનું ઉત્કલનબિંદુ ઊંચું હોય છે"
        " — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_disambiguation_preserves_genuine_tethi():
    text = (
        "પાણીના અણુઓ હાઇડ્રોજન બંધ બનાવે છે "
        "તેથી પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે"
        " — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_disambiguation_flags_multiple_independent_causes():
    text = (
        "ક્લોરિન પ્રેરકઅસરના કારણે ઇલેક્ટ્રોનને "
        "આકર્ષે છે અને સસ્પંદનના કારણે "
        "ઇલેક્ટ્રોનને મુક્ત કરે છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "ambiguous_causal_structure" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_disambiguation_rejects_negated_causal_split():
    text = (
        "તેનો ઉપયોગ શરૂઆતમાં જીવાણુનાશી "
        "(antiseptic) તરીકે થતો હતો, પરંતુ "
        "આયોડોફોર્મનો આ જીવાણુનાશી ગુણધર્મ "
        "તેના પોતાના કારણે નહીં પણ ઉત્પન્ન "
        "થતા મુક્ત આયોડિનના કારણે હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert items == []


def test_disambiguation_rejects_instructional_transition():
    text = (
        "સંયોજનોનું વર્ગીકરણ તેમના અભ્યાસને "
        "પદ્ધતિસરનું અને સરળ બનાવે છે. "
        "તેથી ચાલો આપણે સૌપ્રથમ આલ્કોહોલ, "
        "ફિનોલ અને ઈથર સંયોજનોનું વર્ગીકરણ "
        "કેવી રીતે થઈ શકે તે શીખીએ."
    )

    items = find_gujarati_reasons(text, [])

    assert items == []


def test_disambiguation_flags_redundant_causal_intro():
    text = (
        "આમ થવાનું કારણ હેલોજન પરમાણુના કદ "
        "અને દળમાં વધારો થવાના કારણે "
        "Al ડર વાલ્સ બળોની માત્રામાં "
        "થતો વધારો છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "ambiguous_causal_structure" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_disambiguation_preserves_nested_explanation():
    text = (
        "ફિનોલ ઓછું બાષ્પશીલ છે, કારણ કે "
        "તેમાં આંતરઆણ્વીય હાઇડ્રોજન બંધ રહેલો છે, "
        "જેના કારણે અણુઓ એકબીજા સાથે જોડાયેલા રહે છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "ફિનોલ ઓછું બાષ્પશીલ છે"
        " — કારણ આપો."
    )
    assert "ambiguous_causal_structure" not in items[0]["flags"]
    assert items[0]["answer"] == text


def test_disambiguation_preserves_cross_sentence_chain():
    first = (
        "કાર્બન પરમાણુ કરતાં હેલોજન પરમાણુઓની "
        "વિદ્યુતઋણતા વધુ હોવાથી આલ્કાઇલ હેલાઇડ "
        "સંયોજનમાં કાર્બન-હેલોજન બંધ "
        "ધ્રુવીય હોય છે."
    )

    second = (
        "તેથી કાર્બન પરમાણુ આંશિક "
        "ધનવીજભાર ધરાવે છે."
    )

    text = first + " " + second

    items = find_gujarati_reasons(text, [])

    assert len(items) == 2
    assert items[0]["answer"] == first
    assert items[1]["answer"] == text

    assert items[1]["rule"] == "gu_reason_cross_tethi"

    for item in items:
        assert "ambiguous_causal_structure" not in item["flags"]


def test_disambiguation_preserves_valid_past_predicate():
    text = (
        "વિશિષ્ટ ગુણધર્મોના કારણે આ સંયોજનનો "
        "ઉપયોગ કરવામાં આવ્યો હતો."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "incomplete_clause" not in items[0]["flags"]
    assert "incomplete_answer" not in items[0]["flags"]
    assert "source_recheck_required" not in items[0]["flags"]
    assert items[0]["answer"] == text


def test_disambiguation_preserves_marker_word_boundary():
    text = (
        "એમાઇન સંયોજનો અબંધકારક "
        "ઇલેક્ટ્રોનયુગ્મની હાજરીના કારણે "
        "કેન્દ્રાનુરાગી પ્રક્રિયક તરીકે વર્તે છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["rule"] == "gu_reason_karane"
    assert items[0]["question"] == (
        "એમાઇન સંયોજનો કેન્દ્રાનુરાગી "
        "પ્રક્રિયક તરીકે વર્તે છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_disambiguation_does_not_hide_unrelated_reference():
    text = (
        "પ્રબળ આંતરઆણ્વીય આકર્ષણબળોના કારણે "
        "કાર્બ-હેલોજન સંયોજનોના ઉત્કલનબિંદુ "
        "તેમને અનુવર્તી હાઇડ્રોકાર્બન સંયોજનોની "
        "અને તેના વ્યુત્પન્નોની સરખામણીમાં "
        "ઊંચા હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "context_required" in items[0]["flags"]
    assert items[0]["answer"] == text
