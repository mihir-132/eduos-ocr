import json
import pytest
from eduos_ocr.generation_schema import validate_question, strict_json

@pytest.mark.parametrize('language_text',['Hydroxyl','હાઇડ્રોક્સિલ','हाइड्रॉक्सिल'])
def test_unicode(language_text):
    q={'question':language_text+'?','answer':language_text,'explanation':language_text,'options':[]}
    assert validate_question(json.dumps(q,ensure_ascii=False),'short_answer')==q

@pytest.mark.parametrize('options,answer',[(['a','a','b','c'],'a'),(['a','b','c','d'],'e'),(['a'],'a')])
def test_invalid_mcq(options,answer):
    with pytest.raises(ValueError): validate_question(json.dumps(dict(question='Q?',answer=answer,explanation='E',options=options)),'mcq')

def test_duplicate_key():
    with pytest.raises(ValueError): strict_json('{"a":1,"a":2}')
