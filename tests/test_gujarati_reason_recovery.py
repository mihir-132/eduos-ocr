
"""Regression tests for Gujarati Reason question recovery."""

from eduos_ocr.gujarati_generation import find_gujarati_reasons


def test_karane_preserves_object_before_causal_phrase():
    text = (
        "ઓર્થો અને પેરા સમઘટકોને તેઓના "
        "ગલનબિંદુમાં મોટા તફાવતના કારણે "
        "સહેલાઈથી અલગ કરી શકાય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "ઓર્થો અને પેરા સમઘટકોને "
        "સહેલાઈથી અલગ કરી શકાય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text
    assert items[0]["rule"] == "gu_reason_karane"


def test_karane_preserves_named_subject():
    text = (
        "આયોડિન તેના મોટા કદના કારણે "
        "વધુ યોગ્ય અવશિષ્ટ સમૂહ છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "આયોડિન વધુ યોગ્ય અવશિષ્ટ સમૂહ છે "
        "— કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_karane_preserves_multiword_subject():
    text = (
        "એમાઇન સંયોજનો નાઇટ્રોજન પરના "
        "અબંધકારક ઇલેક્ટ્રોનયુગ્મના કારણે "
        "લુઈસ બેઈઝ તરીકે વર્તે છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "એમાઇન સંયોજનો લુઈસ બેઈઝ તરીકે "
        "વર્તે છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_hovathi_preserves_named_subject():
    text = (
        "એમાઇન સંયોજનો પાસે અબંધકારક "
        "ઇલેક્ટ્રોનયુગ્મ હોવાથી "
        "કેન્દ્રાનુરાગી પ્રક્રિયક તરીકે વર્તે છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "એમાઇન સંયોજનો કેન્દ્રાનુરાગી "
        "પ્રક્રિયક તરીકે વર્તે છે — કારણ આપો."
    )
    assert items[0]["answer"] == text
    assert items[0]["rule"] == "gu_reason_hovathi"


def test_recovery_does_not_duplicate_existing_subject():
    text = (
        "હાઇડ્રોજન બંધના કારણે "
        "આલ્કોહોલ સંયોજનોના ઉત્કલનબિંદુ "
        "ઊંચા હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "આલ્કોહોલ સંયોજનોના ઉત્કલનબિંદુ "
        "ઊંચા હોય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_recovery_does_not_invent_missing_subject():
    text = (
        "અબંધકારક ઇલેક્ટ્રોનયુગ્મના કારણે "
        "લુઈસ બેઈઝ તરીકે વર્તે છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1

    assert items[0]["question"] == (
        "લુઈસ બેઈઝ તરીકે વર્તે છે — કારણ આપો."
    )

    assert "context_required" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_recovery_preserves_complete_effect_clause():
    text = (
        "પાણીના અણુઓ વચ્ચે હાઇડ્રોજન બંધ "
        "હોય છે, તેથી પાણીનું ઉત્કલનબિંદુ "
        "ઊંચું હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "પાણીનું ઉત્કલનબિંદુ ઊંચું હોય છે "
        "— કારણ આપો."
    )
    assert items[0]["answer"] == text


def test_recovery_respects_explicit_qa_boundary():
    text = (
        "આયોડિન તેના મોટા કદના કારણે "
        "વધુ યોગ્ય અવશિષ્ટ સમૂહ છે."
    )

    items = find_gujarati_reasons(
        text,
        [(0, len(text))],
    )

    assert items == []



def test_recovery_avoids_ambiguous_possessive_phrase():
    text = (
        "પ્રક્રિયા દરમિયાન તેના ઊંચા તાપમાનના કારણે "
        "વધુ ઝડપથી વિઘટન થાય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1

    assert items[0]["question"] == (
        "વધુ ઝડપથી વિઘટન થાય છે — કારણ આપો."
    )

    assert "context_required" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_recovery_preserves_comparative_effect_subject():
    text = (
        "આયોડિન તેના મોટા કદના કારણે "
        "વધુ મોટા અણુઓ વચ્ચે આકર્ષણબળ પ્રબળ હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1

    assert items[0]["question"] == (
        "વધુ મોટા અણુઓ વચ્ચે "
        "આકર્ષણબળ પ્રબળ હોય છે — કારણ આપો."
    )

    assert items[0]["answer"] == text



def test_recovery_flags_corrupted_subject_prefix():
    text = (
        "ન્ન આયોડિન તેના મોટા કદના કારણે "
        "વધુ યોગ્ય અવશિષ્ટ સમૂહ છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "ન્ન" not in items[0]["question"]
    assert "suspected_ocr_corruption" in items[0]["flags"]
    assert "context_required" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_recovery_handles_introductory_phrase():
    text = (
        "આનાથી વિશેષ, એમાઇન સંયોજનો "
        "અબંધકારક ઇલેક્ટ્રોનયુગ્મની હાજરીના કારણે "
        "કેન્દ્રાનુરાગી પ્રક્રિયક તરીકે વર્તે છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "એમાઇન સંયોજનો કેન્દ્રાનુરાગી "
        "પ્રક્રિયક તરીકે વર્તે છે — કારણ આપો."
    )
    assert "context_required" not in items[0]["flags"]
    assert items[0]["answer"] == text


def test_recovery_handles_association_predicate():
    text = (
        "પ્રાથમિક અને હિતીયક એમાઈન સંયોજનો તેમના "
        "એક અણુના નાઇટ્રોજન પરમાણુ અને બીજા અણુના "
        "હાઇડ્રોજન પરમાણુ વચ્ચેના હાઇડ્રોજન બંધના કારણે "
        "આંતરઆણ્વીય જોડાણમાં રહેલા હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "પ્રાથમિક અને હિતીયક એમાઈન સંયોજનો "
        "આંતરઆણ્વીય જોડાણમાં રહેલા હોય છે — કારણ આપો."
    )
    assert items[0]["answer"] == text
