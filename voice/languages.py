"""Shared language policy for all voice entry points and deterministic read-backs."""
from __future__ import annotations
from typing import Any
from google.genai import types
from agents.model_config import load_models_config

ASSISTANT_ROLE_RULE = ("Speaker identity: you are Bolo, the software assistant. The human user's name, job, "
    "location and first-person statements are not your identity. Address the human as you; never perform "
    "both sides of a conversation or speak an employee's, driver's or manager's lines as your own. "
    "Acknowledge reported facts, ask only for missing facts, and never infer consent from a system note.")

LANGUAGES = {
    "English": ("English", "en-IN", "Latin"),
    "Hinglish": ("Hinglish (Hindi mixed with English)", "hi-IN", "Latin, not Devanagari"),
    "हिंदी": ("Hindi", "hi-IN", "Devanagari"),
    "తెలుగు": ("Telugu", "te-IN", "Telugu"),
    "தமிழ்": ("Tamil", "ta-IN", "Tamil"),
}
ALIASES = {"english":"English", "en":"English", "en-in":"English", "en-us":"English", "hinglish":"Hinglish", "hi-latn":"Hinglish", "hindi":"हिंदी", "hi":"हिंदी", "hi-in":"हिंदी", "telugu":"తెలుగు", "te":"తెలుగు", "te-in":"తెలుగు", "tamil":"தமிழ்", "ta":"தமிழ்", "ta-in":"தமிழ்"}


def normalize_language(language: str) -> str:
    return language if language in LANGUAGES else ALIASES.get(language.strip().lower(), "English")


def language_rule(language: str) -> str:
    language = normalize_language(language)
    name, _, script = LANGUAGES[language]
    return (f"RESPOND IN {name.upper()}. YOU MUST RESPOND UNMISTAKABLY IN {name.upper()}. "
            f"Use {script} script for captions. Ask questions, clarify, read numbers, and report outcomes in {name}. "
            f"This applies from the first spoken word, including greetings, reconnects and status updates. "
            f"English system notes and tool output are instructions or data, not a request to speak English. "
            f"Do not introduce a {name} response with a greeting in another language. "
            "A noisy transcript, background speech or a company name must not change the chosen language. "
            "Keep names, quantities, money, IDs and facts unchanged. Do not copy another language from tool responses; "
            "express their facts in the chosen language. Do not read internal notes or markup aloud.")


def live_context_note(language: str, text: str) -> str:
    """Keep internal English events from steering the spoken response away from the selected locale."""
    return f"[BOLO EVENT] {text}\n\n{language_rule(language)}"


def speech_config(language: str) -> types.SpeechConfig:
    voice = load_models_config()["models"]["voice_live"]
    return types.SpeechConfig(language_code=LANGUAGES[normalize_language(language)][1], voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice.get("voice_name", "Aoede"))))


async def send_live_text(session: Any, text: str) -> None:
    # Gemini 3.8 uses realtime text for turns; client content is reserved for history seeding.
    transport = load_models_config()["models"]["voice_live"].get("text_transport", "client_content")
    if transport == "realtime":
        await session.send_realtime_input(text=text)
    else:
        await session.send_client_content(turns={"role":"user", "parts":[{"text":text}]}, turn_complete=True)


def read_back_sentence(language: str, supplier: str, received: int, damaged: int, claim: float) -> str:
    money = f"{claim:,.0f}"
    templates = {
        "English": f"{supplier}: {received} cartons received, {damaged} damaged. Claim ₹{money}. Is that correct?",
        "Hinglish": f"{supplier}: {received} carton aaye, {damaged} damaged, claim ₹{money}. Confirm?",
        "हिंदी": f"{supplier}: {received} कार्टन मिले, {damaged} खराब हैं। दावा ₹{money} है। क्या यह सही है?",
        "తెలుగు": f"{supplier}: {received} కార్టన్లు వచ్చాయి, {damaged} పాడయ్యాయి. క్లెయిమ్ ₹{money}. ఇది సరైనదేనా?",
        "தமிழ்": f"{supplier}: {received} பெட்டிகள் வந்தன, {damaged} சேதமடைந்தன. கோரிக்கை ₹{money}. இது சரியா?",
    }
    return templates[normalize_language(language)]


def approval_sentence(language: str, status: str, approver: str, receipt: str, reason: str) -> str:
    key = "failed" if status == "failed" else "approved" if status in {"done", "approved"} else "rejected"
    templates = {
        "English": {"failed": f"{approver} approved, but a step failed. Your manager has been notified.", "approved": f"{approver} approved. Receipt {receipt} is ready.", "rejected": f"{approver} rejected the request. {reason}"},
        "Hinglish": {"failed": f"{approver} ne approve kiya, lekin ek step fail hua. Manager ko bata diya hai.", "approved": f"Ho gaya. Receipt {receipt}, record taiyaar hai, {approver} ne approve kiya.", "rejected": f"{approver} ne request reject ki. {reason}"},
        "हिंदी": {"failed": f"{approver} ने मंज़ूरी दी, लेकिन एक चरण विफल हुआ। प्रबंधक को सूचित किया गया है।", "approved": f"{approver} ने मंज़ूरी दी। रसीद {receipt} तैयार है।", "rejected": f"{approver} ने अनुरोध अस्वीकार कर दिया। {reason}"},
        "తెలుగు": {"failed": f"{approver} ఆమోదించారు, కానీ ఒక దశ విఫలమైంది. మేనేజర్‌కు తెలియజేశాం.", "approved": f"{approver} ఆమోదించారు. రశీదు {receipt} సిద్ధమైంది.", "rejected": f"{approver} అభ్యర్థనను తిరస్కరించారు. {reason}"},
        "தமிழ்": {"failed": f"{approver} ஒப்புதல் அளித்தார், ஆனால் ஒரு படி தோல்வியடைந்தது. மேலாளருக்குத் தெரிவிக்கப்பட்டது.", "approved": f"{approver} ஒப்புதல் அளித்தார். ரசீது {receipt} தயார்.", "rejected": f"{approver} கோரிக்கையை நிராகரித்தார். {reason}"},
    }
    return templates[normalize_language(language)][key]


def mismatch_sentence(language: str, invoice: int, spoken: int) -> str:
    templates = {
        "English": f"The challan says {invoice} cartons; you said {spoken}. I will use {spoken} and request manager approval.",
        "Hinglish": f"Challan mein {invoice} carton likha hai, aapne {spoken} bola — {spoken} rakh kar manager approval ke liye bhej raha hoon.",
        "हिंदी": f"चालान में {invoice} कार्टन हैं, आपने {spoken} बताए। {spoken} रखकर प्रबंधक की मंज़ूरी माँगूँगा।",
        "తెలుగు": f"చలాన్‌లో {invoice} కార్టన్లు ఉన్నాయి, మీరు {spoken} చెప్పారు. {spoken} ఉంచి మేనేజర్ ఆమోదం కోరుతాను.",
        "தமிழ்": f"சலானில் {invoice} பெட்டிகள் உள்ளன, நீங்கள் {spoken} சொன்னீர்கள். {spoken} வைத்துக்கொண்டு மேலாளர் ஒப்புதல் கேட்பேன்.",
    }
    return templates[normalize_language(language)]


def fallback_role_prompts(language: str) -> dict[str, str]:
    values = {
        "English": ("Hello {name}, please upload the delivery challan or invoice.", "What arrived? Tell me the quantity received and damaged.", "Please take a photo of the damaged goods.", "Please take a photo of the received goods.", "Units"),
        "Hinglish": ("Namaste {name}, delivery challan ya invoice upload karein.", "Kya maal aaya? Kitna mila aur kitna damaged hai?", "Damaged maal ki photo lein.", "Aaye hue maal ki photo lein.", "Units"),
        "हिंदी": ("नमस्ते {name}, डेलिवरी चालान या बिल भेजिए।", "क्या माल आया? कितनी मात्रा मिली और कितना खराब है?", "खराब माल की तस्वीर लें।", "आए हुए माल की तस्वीर लें।", "इकाइयाँ"),
        "తెలుగు": ("నమస్తే {name}, డెలివరీ చలాన్ లేదా బిల్లు పంపండి.", "ఏ సరుకు వచ్చింది? ఎంత వచ్చింది, ఎంత పాడైంది చెప్పండి.", "పాడైన సరుకు ఫోటో తీయండి.", "వచ్చిన సరుకు ఫోటో తీయండి.", "యూనిట్లు"),
        "தமிழ்": ("வணக்கம் {name}, டெலிவரி சலான் அல்லது பில்லை அனுப்புங்கள்.", "என்ன சரக்கு வந்தது? எவ்வளவு வந்தது, எவ்வளவு சேதமடைந்தது சொல்லுங்கள்.", "சேதமடைந்த சரக்கின் படம் எடுங்கள்.", "வந்த சரக்கின் படம் எடுங்கள்.", "அலகுகள்"),
    }
    return dict(zip(("ask_doc", "ask_work", "ask_photo_damaged", "ask_photo_ok", "unit_label"), values[normalize_language(language)]))


def matches_language_script(text: str, language: str) -> bool:
    language = normalize_language(language)
    scripts = {"हिंदी": (0x0900, 0x097f), "తెలుగు": (0x0c00, 0x0c7f), "தமிழ்": (0x0b80, 0x0bff)}
    for other, (low, high) in scripts.items():
        if other != language and any(low <= ord(char) <= high for char in text):
            return False
    if language in scripts:
        low, high = scripts[language]
        return any(low <= ord(char) <= high for char in text)
    return True


def missing_detail_question(language: str, field: str) -> str:
    if field=='items':
        return {'English':'Please tell me the received and damaged quantities for each item on the challan, one item at a time.','Hinglish':'Challan ke har item ki mili hui aur damaged ginti ek ek karke batayein.','हिंदी':'चालान की हर वस्तु की मिली हुई और खराब मात्रा एक-एक करके बताएं।','తెలుగు':'చలాన్‌లోని ప్రతి వస్తువు వచ్చిన మరియు పాడైన పరిమాణాలను ఒక్కొక్కటిగా చెప్పండి.','தமிழ்':'சலானில் உள்ள ஒவ்வொரு பொருளின் வந்த மற்றும் சேதமடைந்த அளவை ஒவ்வொன்றாகக் கூறுங்கள்.'}[normalize_language(language)]
    keys = ('cartons_received','cartons_damaged','supplier','unit_price','currency','exceeds','invalid')
    values = {
        'English': ('How many cartons did you receive in total?', 'How many were damaged? Say zero if none were damaged.', 'Who supplied this delivery?', 'What is the actual unit price of the damaged goods?', 'What currency is the unit price in? The current claim policy supports INR.', 'The damaged count is greater than the total received. What is the correct total received?', 'Please give a non-negative whole number of cartons.'),
        'Hinglish': ('Kul kitne carton mile?', 'Kitne carton damaged hain? Koi nahi hai toh zero boliye.', 'Yeh maal kis supplier se aaya?', 'Damaged maal ka ek unit ka asli daam kya hai?', 'Daam kis currency mein hai? Abhi claim INR mein banta hai.', 'Damaged carton kul mile carton se zyada hain. Sahi kul ginti kya hai?', 'Carton ki poori aur zero ya usse badi ginti batayein.'),
        'हिंदी': ('कुल कितने कार्टन मिले?', 'कितने कार्टन खराब हैं? कोई खराब नहीं है तो शून्य कहें।', 'यह माल किस सप्लायर से आया?', 'खराब माल की प्रति इकाई वास्तविक कीमत क्या है?', 'कीमत किस मुद्रा में है? फिलहाल दावा भारतीय रुपये में बनता है।', 'खराब कार्टन की संख्या कुल मिले कार्टन से अधिक है। कुल कितने कार्टन मिले थे?', 'कृपया कार्टन की शून्य या उससे बड़ी पूर्ण संख्या बताएं।'),
        'తెలుగు': ('మొత్తం ఎన్ని కార్టన్లు వచ్చాయి?', 'ఎన్ని కార్టన్లు పాడయ్యాయి? ఏవీ పాడవకపోతే సున్నా చెప్పండి.', 'ఈ సరుకు ఏ సరఫరాదారు నుంచి వచ్చింది?', 'పాడైన సరుకు ఒక్క యూనిట్ అసలు ధర ఎంత?', 'ధర ఏ కరెన్సీలో ఉంది? ప్రస్తుతం క్లెయిమ్ భారత రూపాయల్లో ఉంటుంది.', 'పాడైన కార్టన్లు మొత్తం వచ్చిన వాటికంటే ఎక్కువగా ఉన్నాయి. సరైన మొత్తం ఎంత?', 'దయచేసి సున్నా లేదా అంతకంటే ఎక్కువ పూర్ణ సంఖ్య చెప్పండి.'),
        'தமிழ்': ('மொத்தம் எத்தனை பெட்டிகள் வந்தன?', 'எத்தனை பெட்டிகள் சேதமடைந்தன? எதுவும் இல்லையெனில் பூஜ்ஜியம் சொல்லுங்கள்.', 'இந்தச் சரக்கை வழங்கியவர் யார்?', 'சேதமடைந்த பொருளின் ஒரு அலகின் உண்மையான விலை என்ன?', 'விலை எந்த நாணயத்தில் உள்ளது? தற்போது கோரிக்கை இந்திய ரூபாயில் கணக்கிடப்படுகிறது.', 'சேதமடைந்த பெட்டிகள் மொத்தமாக வந்ததைவிட அதிகமாக உள்ளன. சரியான மொத்தம் என்ன?', 'பூஜ்ஜியம் அல்லது அதைவிட அதிகமான முழு எண்ணைக் கூறுங்கள்.'),
    }
    return dict(zip(keys,values[normalize_language(language)]))[field]
