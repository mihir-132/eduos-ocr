
from eduos_ocr.gujarati_generation import (
    find_gujarati_reasons,
)


def test_context_resolves_explicit_plural_subject():
    text = (
        "સાયનાઇડ અને નાઇટ્રાઇટ જેવા સમૂહો "
        "બે કેન્‍દ્રાનુરાગી કેન્દ્રો ધરાવે છે "
        "તેથી તેઓ ઉભયદંતી કેન્દ્રાનુરાગી "
        "પ્રક્રિયકો કહેવાય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "સાયનાઇડ અને નાઇટ્રાઇટ જેવા સમૂહો "
        "ઉભયદંતી કેન્દ્રાનુરાગી પ્રક્રિયકો "
        "કહેવાય છે — કારણ આપો."
    )
    assert "context_required" not in items[0]["flags"]
    assert items[0]["answer"] == text


def test_context_resolves_genitive_plural_subject():
    text = (
        "આલ્કોહોલ, ફિનોલ અને ઈથર સંયોજનોની "
        "પાણી સાથે આંતરઆણ્વીય હાઈડ્રોજનબંધ "
        "બનાવવાની ક્ષમતાના કારણે તેઓ "
        "પાણીમાં દ્રાવ્ય થાય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "આલ્કોહોલ, ફિનોલ અને ઈથર સંયોજનો "
        "પાણીમાં દ્રાવ્ય થાય છે — કારણ આપો."
    )
    assert "context_required" not in items[0]["flags"]
    assert items[0]["answer"] == text


def test_context_flags_unresolved_possessive():
    text = (
        "તેમના મોટા ભાગના સંયોજનોનું "
        "સામાન્‍ય સૂત્ર C,(H,0), છે અને પહેલા "
        "તેઓને કાર્બનના હાઇડ્રેટ ગણવામાં આવતા "
        "હોવાથી તેમનું નામ કાબોહાઇડ્રેટ પડયું છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert "context_required" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_context_does_not_invent_missing_antecedent():
    text = (
        "તેનું બંધારણ એમાઇલોપેક્ટિનને સમાન "
        "હોવાથી તે પ્રાણીજ સ્ટાર્ચ તરીકે ઓળખાય છે "
        "અને તે એમાઈલોપેક્ટિન કરતાં વધુ શાખિત હોય છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "તે પ્રાણીજ સ્ટાર્ચ તરીકે ઓળખાય છે "
        "અને તે એમાઈલોપેક્ટિન કરતાં વધુ શાખિત "
        "હોય છે — કારણ આપો."
    )
    assert "context_required" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_context_does_not_use_unrelated_nearest_noun():
    text = (
        "જેને ફોસ્જિન પણ કહે છે. "
        "તેથી તેનો સંગ્રહ ઘેરા રંગવાળી બોટલમાં "
        "પૂર્ણ ભરીને કરવામાં આવે છે જેથી તેમાં "
        "હવા રહે નહીં."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "તેનો સંગ્રહ ઘેરા રંગવાળી બોટલમાં "
        "પૂર્ણ ભરીને કરવામાં આવે છે જેથી તેમાં "
        "હવા રહે નહીં — કારણ આપો."
    )
    assert "context_required" in items[0]["flags"]
    assert items[0]["answer"] == text


def test_context_preserves_complete_named_subject():
    text = (
        "ગ્રિગ્નાડ પ્રક્રિયકમાં કાર્બન-મેગ્નેશિયમ "
        "બંધ સહસંયોજક છે પણ તે વધુ ધ્રુવીય છે, "
        "કારણ કે કાર્બન ઈલેક્ટ્રોનધનમય મેગ્નેશિયમ "
        "પરથી ઇલેક્ટ્રોન ખેંચે છે."
    )

    items = find_gujarati_reasons(text, [])

    assert len(items) == 1
    assert items[0]["question"] == (
        "ગ્રિગ્નાડ પ્રક્રિયકમાં કાર્બન-મેગ્નેશિયમ "
        "બંધ સહસંયોજક છે પણ તે વધુ ધ્રુવીય છે "
        "— કારણ આપો."
    )
    assert "context_required" not in items[0]["flags"]
    assert items[0]["answer"] == text
