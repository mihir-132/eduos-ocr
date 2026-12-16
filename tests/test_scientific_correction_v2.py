
"""Regression tests for scientific correction V2."""

import pytest

from eduos_ocr.correction import CorrectionSession
from eduos_ocr.scientific_correction import (
    apply_scientific_corrections,
)


def make_session(answer, language="guj", question=None):

    if question is None:
        question = "રાસાયણિક પ્રક્રિયા સમજાવો."

    return CorrectionSession(
        {
            "draft_id": "DQ-SCIENCE-V2",
            "question_language": language,
            "question_type": "reason",
            "question": question,
            "answer": answer,
            "source_filename": "chemistry.pdf",
            "source_sha256": "a" * 64,
            "page_number": 1,
            "source_excerpt": answer,
            "flags": "suspected_scientific_notation_corruption",
            "status": "Draft",
            "reviewer_check": "Pending",
        }
    )


# Contextual chemical formula corrections.


@pytest.mark.parametrize(
    "original,replacement",
    [
        (
            "ઇલેક્ટ્રોન મુક્ત કરનાર સમૂહ "
            "(—CH,, —C,H,) ઓક્સિજન પરમાણુ પર "
            "ઇલેક્ટ્રોન ઘનતા વધારે છે.",

            "ઇલેક્ટ્રોન મુક્ત કરનાર સમૂહ "
            "(—CH₃, —C₂H₅) ઓક્સિજન પરમાણુ પર "
            "ઇલેક્ટ્રોન ઘનતા વધારે છે.",
        ),
        (
            "થાયોનિલ ક્લોરાઇડ (SOCI,) "
            "પ્રક્રિયામાં વપરાય છે.",

            "થાયોનિલ ક્લોરાઇડ (SOCl₂) "
            "પ્રક્રિયામાં વપરાય છે.",
        ),
        (
            "થાયોનિલ ક્લોરાઈડ (SOCI,) "
            "અભિકર્મક તરીકે વપરાય છે.",

            "થાયોનિલ ક્લોરાઈડ (SOCl₂) "
            "અભિકર્મક તરીકે વપરાય છે.",
        ),
        (
            "લિથિયમ એલ્યુમિનિયમ હાઇડ્રાઇડ "
            "(LiAIH,) અપચયન માટે વપરાય છે.",

            "લિથિયમ એલ્યુમિનિયમ હાઇડ્રાઇડ "
            "(LiAlH₄) અપચયન માટે વપરાય છે.",
        ),
        (
            "ફિનોલમાં HBr અથવા 111 નો ઉપયોગ "
            "હાઇડ્રોજન હેલાઇડ તરીકે થાય છે.",

            "ફિનોલમાં HBr અથવા HI નો ઉપયોગ "
            "હાઇડ્રોજન હેલાઇડ તરીકે થાય છે.",
        ),
    ],
)
def test_contextual_formula_correction(
    original,
    replacement,
):

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == replacement
    assert session.original_answer == original
    assert session.has_corrections
    assert session.source_verified is False


# Greek notation corrections.


@pytest.mark.parametrize(
    "original,replacement",
    [
        (
            "આલ્ડિહાઇડ અને કિટોન સંયોજનોના "
            "૦-હાઇડ્રોજન પરમાણુઓની એસિડિકતા.",

            "આલ્ડિહાઇડ અને કિટોન સંયોજનોના "
            "α-હાઇડ્રોજન પરમાણુઓની એસિડિકતા.",
        ),
        (
            "કિટોન સંયોજનોના "
            "0-હાઇડ્રોજન પરમાણુઓ એસિડિક છે.",

            "કિટોન સંયોજનોના "
            "α-હાઇડ્રોજન પરમાણુઓ એસિડિક છે.",
        ),
        (
            "ગ્લાયસીન સિવાયના કુદરતી રીતે "
            "પ્રાપ્ય બધા %-એમિનો એસિડ "
            "પ્રકાશ ક્રિયાશીલ હોય છે.",

            "ગ્લાયસીન સિવાયના કુદરતી રીતે "
            "પ્રાપ્ય બધા α-એમિનો એસિડ "
            "પ્રકાશ ક્રિયાશીલ હોય છે.",
        ),
        (
            "આલ્ડોલ સંઘનન દ્વારા "
            "o- હાઇડ્રોક્સિઆલ્ડિહાઇડ બને છે.",

            "આલ્ડોલ સંઘનન દ્વારા "
            "β-હાઇડ્રોક્સિઆલ્ડિહાઇડ બને છે.",
        ),
        (
            "આલ્ડોલ સંઘનન દ્વારા "
            "%-હાઇડ્રોક્સિકિટોન બને છે.",

            "આલ્ડોલ સંઘનન દ્વારા "
            "β-હાઇડ્રોક્સિકિટોન બને છે.",
        ),
    ],
)
def test_contextual_greek_correction(
    original,
    replacement,
):

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == replacement
    assert session.original_answer == original
    assert session.has_corrections


# Chemical bond corrections.


@pytest.mark.parametrize(
    "original,replacement",
    [
        (
            "હેલોઆલ્કેનમાં €-(| બંધલંબાઈ "
            "177 pm છે, જયારે હેલોએરિનમાં "
            "તે 169 pm છે.",

            "હેલોઆલ્કેનમાં C-Cl બંધલંબાઈ "
            "177 pm છે, જયારે હેલોએરિનમાં "
            "તે 169 pm છે.",
        ),
        (
            "આલ્કોહોલમાં -011 સમૂહ "
            "હાઇડ્રોક્સિલ સમૂહ તરીકે ઓળખાય છે.",

            "આલ્કોહોલમાં -OH સમૂહ "
            "હાઇડ્રોક્સિલ સમૂહ તરીકે ઓળખાય છે.",
        ),
        (
            "હાઇડ્રોજન બંધનને કારણે "
            "11-બંધન રચાય છે.",

            "હાઇડ્રોજન બંધનને કારણે "
            "H-બંધન રચાય છે.",
        ),
    ],
)
def test_contextual_bond_correction(
    original,
    replacement,
):

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == replacement


# Hybridization notation corrections.


@pytest.mark.parametrize(
    "original,replacement",
    [
        (
            "હેલોએરિનમાં 5[72સંકૃત કાર્બન "
            "વધુ s-લાક્ષણિકતા ધરાવે છે.",

            "હેલોએરિનમાં sp²-સંકૃત કાર્બન "
            "વધુ s-લાક્ષણિકતા ધરાવે છે.",
        ),
        (
            "હેલોઆલ્કેનમાં 5[9-સંકૃત કાર્બન "
            "ઓછી s-લાક્ષણિકતા ધરાવે છે.",

            "હેલોઆલ્કેનમાં sp³-સંકૃત કાર્બન "
            "ઓછી s-લાક્ષણિકતા ધરાવે છે.",
        ),
        (
            "કાર્બોનિલ કાર્બન "
            "5[72સંકૃત હોય છે.",

            "કાર્બોનિલ કાર્બન "
            "sp²-સંકૃત હોય છે.",
        ),
    ],
)
def test_contextual_hybridization_correction(
    original,
    replacement,
):

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == replacement


# Reaction mechanism corrections.


@pytest.mark.parametrize(
    "original,replacement",
    [
        (
            "ન્યુક્લિયોફિલિક વિસ્થાપનની "
            "એકઅણુકીય 51 પ્રક્રિયા થાય છે.",

            "ન્યુક્લિયોફિલિક વિસ્થાપનની "
            "એકઅણુકીય SN1 પ્રક્રિયા થાય છે.",
        ),
        (
            "ન્યુક્લિયોફિલિક વિસ્થાપનની "
            "દ્વિઅણુકીય 52 પ્રક્રિયા થાય છે.",

            "ન્યુક્લિયોફિલિક વિસ્થાપનની "
            "દ્વિઅણુકીય SN2 પ્રક્રિયા થાય છે.",
        ),
        (
            "ન્યુક્લિયોફિલિક વિસ્થાપનની "
            "એકઅણુકીય 5, 1 પ્રક્રિયા થાય છે.",

            "ન્યુક્લિયોફિલિક વિસ્થાપનની "
            "એકઅણુકીય SN1 પ્રક્રિયા થાય છે.",
        ),
        (
            "ન્યુક્લિયોફિલિક વિસ્થાપનની "
            "દ્વિઅણુકીય 5, 2 પ્રક્રિયા થાય છે.",

            "ન્યુક્લિયોફિલિક વિસ્થાપનની "
            "દ્વિઅણુકીય SN2 પ્રક્રિયા થાય છે.",
        ),
    ],
)
def test_contextual_reaction_mechanism_correction(
    original,
    replacement,
):

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == replacement


# Amine functional group corrections.
# Preserve structural notation rather than
# inventing a particular molecular compound.


@pytest.mark.parametrize(
    "original,replacement",
    [
        (
            "પ્રાથમિક એમાઇન (-NH,) સંયોજન છે.",

            "પ્રાથમિક એમાઇન (-NH₂) સંયોજન છે.",
        ),
        (
            "દ્વિતીયક એમાઇન (ON-H) સંયોજન છે.",

            "દ્વિતીયક એમાઇન (R₂NH) સંયોજન છે.",
        ),
        (
            "તૃતીયક એમાઇન (ON-) સંયોજન છે.",

            "તૃતીયક એમાઇન (R₃N) સંયોજન છે.",
        ),
    ],
)
def test_contextual_amine_correction(
    original,
    replacement,
):

    session = make_session(original)

    apply_scientific_corrections(session)

    assert session.corrected_answer == replacement


# Ambiguous expressions must not be guessed.


@pytest.mark.parametrize(
    "text",
    [
        "CH, સમૂહ વિશે સમજાવો.",
        "C,H, સંયોજન વિશે સમજાવો.",
        "FeCl, સંયોજન છે.",
        "SOCI, શબ્દ અહીં આપેલો છે.",
        "LiAIH, અક્ષરોનો સમૂહ છે.",
        "HBr અથવા 111 નો ઉલ્લેખ છે.",
        "૦-હાઇડ્રોજન શબ્દ અહીં આપેલો છે.",
        "%-એમિનો શબ્દ અહીં આપેલો છે.",
        "o-હાઇડ્રોક્સિ સંયોજન છે.",
        "€-(| બંધનો ઉલ્લેખ છે.",
        "-011 સમૂહનો ઉલ્લેખ છે.",
        "11-બંધન શબ્દનો ઉલ્લેખ છે.",
        "5[72સંકૃત શબ્દ આપેલો છે.",
        "5[9-સંકૃત શબ્દ આપેલો છે.",
        "51 પ્રક્રિયાઓ પૂર્ણ થઈ છે.",
        "52 પ્રક્રિયાઓ પૂર્ણ થઈ છે.",
        "ON-H બંધારણ છે.",
        "ON- શબ્દ આપેલો છે.",
        "-NH, સમૂહનો ઉલ્લેખ છે.",
        "1800નું ભ્રમણ થાય છે.",
    ],
)
def test_ambiguous_expressions_preserved(text):

    session = make_session(text)

    apply_scientific_corrections(session)

    assert session.corrected_answer == text
    assert not session.has_corrections


# Existing valid content must remain unchanged.


@pytest.mark.parametrize(
    "text",
    [
        "આલ્કાઇલ સમૂહ —CH₃ અને —C₂H₅ છે.",
        "થાયોનિલ ક્લોરાઇડ (SOCl₂) વપરાય છે.",
        "થાયોનિલ ક્લોરાઇડ (SOCl2) વપરાય છે.",
        "લિથિયમ એલ્યુમિનિયમ હાઇડ્રાઇડ LiAlH₄ છે.",
        "કિટોનમાં α-હાઇડ્રોજન હોય છે.",
        "કુદરતી α-એમિનો એસિડ હોય છે.",
        "આલ્ડોલ સંઘનનથી β-હાઇડ્રોક્સિઆલ્ડિહાઇડ બને છે.",
        "હેલોએરિનમાં sp²-સંકૃત કાર્બન હોય છે.",
        "હેલોઆલ્કેનમાં sp³-સંકૃત કાર્બન હોય છે.",
        "C-Cl બંધલંબાઈ 177 pm છે.",
        "ન્યુક્લિયોફિલિક વિસ્થાપનની SN1 પ્રક્રિયા.",
        "ન્યુક્લિયોફિલિક વિસ્થાપનની SN2 પ્રક્રિયા.",
        "પ્રાથમિક એમાઇન (-NH₂) છે.",
        "દ્વિતીયક એમાઇન (R₂NH) છે.",
        "તૃતીયક એમાઇન (R₃N) છે.",
        "o-નાઇટ્રોફિનોલ સંયોજન છે.",
        "10% દ્રાવણ તૈયાર કરવામાં આવે છે.",
        "1800 ગ્રામ પદાર્થ છે.",
    ],
)
def test_valid_content_preserved(text):

    session = make_session(text)

    apply_scientific_corrections(session)

    assert session.corrected_answer == text
    assert not session.has_corrections


# Audit and safety requirements.


def test_v2_preserves_original_content():

    answer = (
        "થાયોનિલ ક્લોરાઇડ (SOCI,) "
        "પ્રક્રિયામાં વપરાય છે."
    )

    session = make_session(answer)

    apply_scientific_corrections(session)

    assert session.original_answer == answer
    assert session.source_excerpt == answer
    assert session.has_corrections


def test_v2_audit_records():

    session = make_session(
        "થાયોનિલ ક્લોરાઇડ (SOCI,) "
        "પ્રક્રિયામાં વપરાય છે."
    )

    apply_scientific_corrections(session)

    assert len(session.records) == 1

    record = session.records[0]

    assert record.original == "SOCI,"
    assert record.replacement == "SOCl₂"
    assert record.field == "answer"
    assert record.method == "rule"
    assert record.correction_type == "scientific_notation"
    assert record.source_verified is False
    assert record.reason


def test_v2_idempotence():

    session = make_session(
        "થાયોનિલ ક્લોરાઇડ (SOCI,) "
        "પ્રક્રિયામાં વપરાય છે."
    )

    apply_scientific_corrections(session)

    first_records = list(session.records)
    first_answer = session.corrected_answer

    assert first_records

    apply_scientific_corrections(session)

    assert session.records == first_records
    assert session.corrected_answer == first_answer


def test_v2_preserves_review_status():

    session = make_session(
        "થાયોનિલ ક્લોરાઇડ (SOCI,) "
        "પ્રક્રિયામાં વપરાય છે."
    )

    apply_scientific_corrections(session)

    assert session.has_corrections
    assert session.review_status == "Pending"
    assert session.validation_status == "Not validated"
    assert session.source_verified is False


def test_v2_repeated_expression_not_guessed():

    answer = (
        "થાયોનિલ ક્લોરાઇડ (SOCI,) "
        "અને SOCI, નો ઉલ્લેખ છે."
    )

    session = make_session(answer)

    apply_scientific_corrections(session)

    assert session.corrected_answer == answer
    assert not session.has_corrections


def test_v2_language_isolation():

    answer = "Thionyl chloride (SOCI,) is mentioned."

    session = make_session(
        answer,
        language="eng",
        question="Explain the reaction.",
    )

    apply_scientific_corrections(session)

    assert session.corrected_answer == answer
    assert not session.has_corrections


def test_v2_multiple_corrections():

    session = make_session(
        "ઇલેક્ટ્રોન મુક્ત કરનાર સમૂહ "
        "(—CH,, —C,H,) ઓક્સિજન પરમાણુ પર "
        "ઇલેક્ટ્રોન ઘનતા વધારે છે."
    )

    apply_scientific_corrections(session)

    assert "—CH₃" in session.corrected_answer
    assert "—C₂H₅" in session.corrected_answer
    assert len(session.records) >= 1
    assert session.source_verified is False
