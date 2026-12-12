"""Conservative recognition of explicit count corrections, never confirmations."""
import re
import unicodedata

NUMBERS={
    **dict(zip('zero one two three four five six seven eight nine ten'.split(),range(11))),
    **dict(zip('शून्य एक दो तीन चार पाँच छह सात आठ नौ दस'.split(),range(11))),
    **dict(zip('zero ek do teen chaar paanch chhe saat aath nau das'.split(),range(11))),
    'पांच':5,'छः':6,'ग्यारह':11,'बारह':12,'बीस':20,'पच्चीस':25,'पच्चिस':25,'सत्ताईस':27,'सत्ताइस':27,'अट्ठाईस':28,'अट्ठाइस':28,'तीस':30,
    'twenty-five':25,'twenty-seven':27,'twenty-eight':28,'thirty':30,
    'ఒకటి':1,'రెండు':2,'మూడు':3,'ஒன்று':1,'இரண்டு':2,'மூன்று':3,
}
NEGATIONS={'not','no','nahi','nahin','नहीं','नही','కాదు','இல்லை'}
CUES=NEGATIONS|{'ruko','rukiye','wait','actually','sorry','गलत','रुको','रुकिए','रुकिये','बदलो','maatru','kaadu','illa'}
DAMAGE={'damage','damaged','broken','kharab','डैमेज','डैमेज्ड','खराब','क्षतिग्रस्त','దెబ్బతిన్నాయి','சேதம்'}
RECEIVED={'received','arrived','aaye','aaya','मिले','आए','आये','प्राप्त','వచ్చాయి','வந்தன'}

def quantity(value):
    text=str(value).strip().casefold()
    if text in NUMBERS:return NUMBERS[text]
    try:return int(''.join(str(unicodedata.digit(char)) for char in text)) if text else None
    except (ValueError,TypeError):return None

def explicit_count_correction(text,current):
    tokens=[word for word in re.split(r'[\s,;.!?।:]+',text.casefold()) if word]
    if re.search(r"\bdo not\b|\bdon't\b",text,re.I):return None
    if '?' in text or set(tokens)&{'what','if','क्यों','क्या','अगर'} or not set(tokens)&CUES:return None
    bad=bool(set(tokens)&DAMAGE);received=bool(set(tokens)&RECEIVED)
    if bad==received:return None
    numbers=[(index,quantity(token)) for index,token in enumerate(tokens) if quantity(token) is not None]
    if not 1<=len(numbers)<=2:return None
    if len(numbers)==1 and not set(tokens)&(CUES-NEGATIONS):return None
    value=numbers[0][1]
    if len(numbers)==2:
        first,last=numbers[0][0],numbers[1][0]
        negatives=[i for i,token in enumerate(tokens) if token in NEGATIONS]
        if not negatives:return None
        n=negatives[0]
        if n<first:value=numbers[1][1]
        elif n>last:value=numbers[0][1]
        elif first<n<last:
            value=numbers[0][1] if set(tokens[first+1:n])&(DAMAGE|RECEIVED) else numbers[1][1]
        else:return None
    field='cartons_damaged' if bad else 'cartons_received'
    if value==current.get(field):return None
    return {'kind':'correction','changes':[{'field':field,'new_value':value}],'heard_as':text}

async def reconcile_spoken_count(session,text,apply):
    if session.session_kind!='delivery' or not session.task_id:return None
    correction=explicit_count_correction(text,session.current)
    if not correction:return None
    change=correction['changes'][0]
    return await apply({'field':change['field'],'new_value':str(change['new_value']),'heard_as':text})
