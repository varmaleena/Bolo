"""Role-specific observed facts; safety-sensitive operations require manager review."""
import math
from datetime import date
from fastapi import HTTPException
from voice.languages import normalize_language

REQUIRED={
 'Lorry Unloading':['vehicle_no','unload_location'],
 'Dock Clerk':['gate_pass','seal_status'],
 'Mandi Trader':['net_weight_kg','grade'],
 'Grain Weighbridge':['gross_weight_kg','tare_weight_kg'],
 'Dispatch Lead':['vehicle_no','destination'],
 'Pharmacy Stockist':['batches'],
 'Cold-Chain Receiver':['temperature_c','temperature_condition'],
 'Returns Clerk':['return_reason','return_disposition','original_reference'],
 'Store Receiving':['receiving_location'],
}
LABELS={
 'vehicle_no':('vehicle number','गाड़ी का नंबर','వాహనం నంబర్','வாகன எண்'),
 'unload_location':('unloading location','माल उतारने की जगह','దించే ప్రదేశం','இறக்கும் இடம்'),
 'gate_pass':('gate pass number','गेट पास नंबर','గేట్ పాస్ నంబర్','கேட் பாஸ் எண்'),
 'seal_status':('seal condition','सील की स्थिति','సీల్ పరిస్థితి','சீல் நிலை'),
 'net_weight_kg':('net weight in kilograms','किलोग्राम में शुद्ध वजन','కిలోలలో నికర బరువు','கிலோகிராமில் நிகர எடை'),
 'grade':('produce grade or condition','माल की गुणवत्ता','సరుకు నాణ్యత','பொருளின் தரம்'),
 'gross_weight_kg':('gross weight in kilograms','किलोग्राम में कुल वजन','కిలోలలో మొత్తం బరువు','கிலோகிராமில் மொத்த எடை'),
 'tare_weight_kg':('empty vehicle weight in kilograms','खाली गाड़ी का वजन','ఖాళీ వాహనం బరువు','காலி வாகன எடை'),
 'destination':('dispatch destination','माल भेजने की जगह','పంపే ప్రదేశం','அனுப்பும் இடம்'),
 'batches':('batch number and expiry date for every medicine line','हर दवा का बैच नंबर और समाप्ति तारीख','ప్రతి మందు బ్యాచ్ నంబర్ మరియు గడువు తేదీ','ஒவ்வொரு மருந்தின் தொகுதி எண் மற்றும் காலாவதி தேதி'),
 'temperature_c':('measured temperature in Celsius','मापा गया तापमान सेल्सियस में','కొలిచిన ఉష్ణోగ్రత సెల్సియస్‌లో','அளவிடப்பட்ட செல்சியஸ் வெப்பநிலை'),
 'temperature_condition':('temperature condition or excursion','तापमान की स्थिति','ఉష్ణోగ్రత పరిస్థితి','வெப்பநிலை நிலை'),
 'return_reason':('return reason','वापसी का कारण','తిరిగి ఇచ్చే కారణం','திருப்பும் காரணம்'),
 'return_disposition':('return disposition: quarantine or return to supplier','वापसी का निपटारा: अलग रखना या सप्लायर को लौटाना','వేరుగా ఉంచాలా లేదా సరఫరాదారుకు తిరిగి ఇవ్వాలా','தனிமைப்படுத்தலா அல்லது வழங்குநருக்கு திருப்புவதா'),
 'original_reference':('original invoice or receipt reference','मूल बिल या रसीद नंबर','అసలు బిల్లు లేదా రసీదు నంబర్','அசல் விலைப்பட்டியல் அல்லது ரசீது எண்'),
 'receiving_location':('receiving store or location','माल लेने की दुकान या जगह','సరుకు తీసుకునే దుకాణం లేదా ప్రదేశం','பெறும் கடை அல்லது இடம்'),
}


def question(language,field):
    lang=normalize_language(language);labels=LABELS[field]
    index={'हिंदी':1,'తెలుగు':2,'தமிழ்':3}.get(lang,0);label=labels[index]
    return {'हिंदी':f'कृपया {label} बताएं।','తెలుగు':f'దయచేసి {label} చెప్పండి.','தமிழ்':f'{label} கூறுங்கள்.','Hinglish':f'Please {label} batayein.','English':f'Please tell me the {label}.'}[lang]


def validate(role,details,source,language):
    details=dict(details or {})
    for key in REQUIRED.get(role,[]):
        if details.get(key) is None or details.get(key)=='' or details.get(key)==[]:
            if key=='vehicle_no' and source.get(key): details[key]=source[key]
            elif key=='original_reference' and (source.get('invoice_no') or source.get('challan_no')): details[key]=source.get('invoice_no') or source['challan_no']
            else: return details,{'status':'needs_clarification','needs_clarification':True,'missing_field':'operational_details.'+key,'question':question(language,key)}
    for key,value in details.items():
        if key not in LABELS and key!='net_weight_kg': raise HTTPException(422,'Unsupported operational field: '+key)
        if key.endswith('_weight_kg') or key=='temperature_c':
            if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or abs(value)>1e9 or (key!='temperature_c' and value<0): raise HTTPException(422,'Invalid measured value: '+key)
        elif key!='batches' and (not isinstance(value,str) or not 1<=len(value.strip())<=500): raise HTTPException(422,'Invalid operational detail: '+key)
    if role=='Grain Weighbridge':
        if details['tare_weight_kg']>details['gross_weight_kg']: raise HTTPException(422,'Empty vehicle weight cannot exceed gross weight')
        details['net_weight_kg']=details['gross_weight_kg']-details['tare_weight_kg']
    if role=='Pharmacy Stockist':
        batches=details['batches'];items=source.get('items') or []
        if not isinstance(batches,list) or len(batches)!=len(items) or not items: return details,{'needs_clarification':True,'missing_field':'operational_details.batches','question':question(language,'batches')}
        seen=set()
        for batch in batches:
            if not isinstance(batch,dict) or type(batch.get('line_index')) is not int or not 0<=batch['line_index']<len(items) or batch['line_index'] in seen or not isinstance(batch.get('batch_no'),str) or not batch['batch_no'].strip(): raise HTTPException(422,'Specify a batch and expiry for every medicine line')
            seen.add(batch['line_index'])
            try: date.fromisoformat(batch['expiry_date'])
            except (ValueError,KeyError,TypeError): raise HTTPException(422,'Expiry dates must use YYYY-MM-DD')
    if role=='Returns Clerk' and details.get('return_disposition') not in {'quarantine','return_to_supplier'}: raise HTTPException(422,'Returns must be quarantined or returned to supplier')
    return details,None


def direction(role):
    return 'outbound' if role=='Dispatch Lead' else 'return_quarantine' if role=='Returns Clerk' else 'inbound'


def readback(details,language):
    index={'हिंदी':1,'తెలుగు':2,'தமிழ்':3}.get(normalize_language(language),0)
    parts=[]
    for key,value in details.items():
        label=LABELS[key][index]
        if key=='batches': value='; '.join(f"{item['line_index']+1}: {item['batch_no']}, {item['expiry_date']}" for item in value)
        parts.append(label+': '+str(value))
    return '; '.join(parts)
