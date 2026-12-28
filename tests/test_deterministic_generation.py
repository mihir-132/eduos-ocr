import hashlib
import pytest
from eduos_ocr.unified_source import benchmark_source
from eduos_ocr.deterministic_generation import generate, UnsupportedRule

def source(text,kind='numerical',lang='eng'):
    return benchmark_source(dict(case_id='TEST',source_text=text,source_text_sha256=hashlib.sha256(text.encode()).hexdigest(),source_reference='Synthetic test',reviewer='Test fixture',review_status='reviewed',language=lang,question_type=kind,difficulty='medium',marks=3))

@pytest.mark.parametrize('r,i,answer',[('6','2','12 V'),('0.5','0.2','0.10 V'),('12','3','36 V')])
def test_ohm(r,i,answer):
    s=source(f'For an ohmic resistor at constant temperature, V = IR. A resistor of {r} Ω carries a current of {i} A.')
    q=generate(s,'numerical','medium',3)
    assert q['question']['answer']==answer
    assert q==generate(s,'numerical','medium',3)
    assert not q['bank_eligible'] and not q['scientific_correctness_verified']

@pytest.mark.parametrize('text',['V = IR. 6 Ω 2 A','For an ohmic resistor at constant temperature, V = IR. A resistor of 6 Ω carries a current of 2 mA.','For an ohmic resistor at constant temperature, V = IR. A resistor of 6 Ω carries a current of 2 A. Another current is 4 A.'])
def test_unsupported(text):
    with pytest.raises(UnsupportedRule): generate(source(text),'numerical','medium',3)
