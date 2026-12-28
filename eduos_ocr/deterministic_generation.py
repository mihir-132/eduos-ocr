"""Conservative full-passage rules; unsupported inputs are not errors or guesses."""
import re
from decimal import Decimal, localcontext
from .unified_source import validate_source
from .unified_adapters import from_rules

class UnsupportedRule(ValueError):
    pass

# Full matches intentionally reject additional context and ambiguous operands.
UNIT = {
 'eng': r'The SI unit of (?:electric resistance|electric current|potential difference) is the (?P<a>[A-Za-z]+) \([^()]+\)\.',
 'guj': r'વિદ્યુત પ્રવાહનો SI એકમ (?P<a>[^ ()]+) \(A\) છે\.',
 'hin': r'विद्युत विभवांतर का SI मात्रक (?P<a>[^ ()]+) \(V\) है।',
}
SYMMETRIC = {
 'eng': 'A square matrix is symmetric if its transpose equals the original matrix.',
 'guj': 'ચોરસ આવ્યૂહનો પરિવર્તિત આવ્યૂહ મૂળ આવ્યૂહ જેટલો હોય તો તેને સમમિત આવ્યૂહ કહેવાય છે.',
 'hin': 'यदि किसी वर्ग आव्यूह का परिवर्त उसका मूल आव्यूह है, तो वह सममित आव्यूह है।',
}
N = r'([0-9]{1,8}(?:\.[0-9]{1,6})?)'
OHM = {
 'eng': (rf'For an ohmic resistor at constant temperature, V = IR\. A resistor of {N} Ω carries a current of {N} A\.', 'At constant temperature, calculate the potential difference across a {r} Ω ohmic resistor carrying {i} A.'),
 'guj': (rf'અચળ તાપમાને ઓહ્મના નિયમ મુજબ V = IR\. {N} Ω અવરોધમાંથી {N} A પ્રવાહ પસાર થાય છે\.', 'અચળ તાપમાને {r} Ω અવરોધમાંથી {i} A પ્રવાહ પસાર થાય છે. વિભવાંતર શોધો.'),
 'hin': (rf'स्थिर तापमान पर ओम के नियम के अनुसार V = IR। {N} Ω के प्रतिरोध में {N} A धारा बहती है।', 'स्थिर तापमान पर {r} Ω के प्रतिरोध में {i} A धारा बहती है। विभवांतर ज्ञात कीजिए।'),
}
AREA = {
 'guj': (rf'લંબચોરસનું ક્ષેત્રફળ લંબાઈ અને પહોળાઈના ગુણાકાર જેટલું હોય છે\. એક બગીચાની લંબાઈ {N} m અને પહોળાઈ {N} m છે\.', 'એક લંબચોરસ બગીચાની લંબાઈ {r} m અને પહોળાઈ {i} m છે. તેનું ક્ષેત્રફળ શોધો.'),
 'hin': (rf'आयत का क्षेत्रफल उसकी लंबाई और चौड़ाई का गुणनफल है। एक कमरे की लंबाई {N} m और चौड़ाई {N} m है।', 'एक आयताकार कमरे की लंबाई {r} m और चौड़ाई {i} m है। क्षेत्रफल ज्ञात कीजिए।'),
 'eng': (rf'The area of a rectangle is the product of its length and width\. A rectangle has length {N} m and width {N} m\.', 'Find the area of a rectangle with length {r} m and width {i} m.'),
}
COST = rf'For a linear cost model C = {N} \+ {N}n, {N} is the fixed cost and {N} is the cost per item\. Here n is the number of items and C is in rupees\.'

def generate(source, kind, difficulty, marks):
    validate_source(source)
    t, lang = source['text'], source['language']
    def emit(q,a,e,rule):
        return from_rules(source,dict(question=q,answer=a,explanation=e,options=[]),kind,difficulty,marks,rule+':1.0')
    if kind=='fill_blank' and lang in UNIT:
        m=re.fullmatch(UNIT[lang],t)
        if m:
            a=m['a']; q=t[:m.start('a')]+'____'+t[m.end('a'):]
            return emit(q,a,t,'si_unit')
    if kind=='true_false' and t==SYMMETRIC.get(lang):
        return emit(t,'true',t,'symmetric_definition')
    registry=OHM if kind=='numerical' else AREA if kind=='application' else {}
    if lang in registry:
        pattern,template=registry[lang]; m=re.fullmatch(pattern,t)
        if m:
            r,i=m.groups()
            if Decimal(r)>0 and Decimal(i)>0:
                with localcontext() as ctx:
                    ctx.prec=40
                    result=format(Decimal(r)*Decimal(i),'f')
                unit='V' if kind=='numerical' else 'm²'
                formula='V = IR' if kind=='numerical' else 'A = l × w'
                return emit(template.format(r=r,i=i),result+' '+unit,f'{formula} = {r} × {i} = {result} {unit}', 'ohm' if kind=='numerical' else 'rectangle_area')
    if kind=='application' and lang=='eng':
        m=re.fullmatch(COST,t)
        if m and m[1]==m[3] and m[2]==m[4]:
            return emit(f'In the cost model C = {m[1]} + {m[2]}n (C in rupees, n items), what is the fixed cost?',m[1]+' rupees',t,'linear_cost')
    raise UnsupportedRule('No supported unambiguous source pattern')
