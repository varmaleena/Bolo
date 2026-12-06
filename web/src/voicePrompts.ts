import type { VoiceLanguage } from './voiceCopy.ts';

export type RolePrompts = { ask_doc: string; ask_work: string; ask_photo_damaged: string; ask_photo_ok: string; unit_label: string };
const prompts: Record<VoiceLanguage, string[]> = {
  English: ['Please upload the delivery challan or invoice.', 'How much arrived, and how much was damaged?', 'Please take a photo of the damaged goods.', 'Please take a photo of the received goods.', 'Units'],
  Hinglish: ['Delivery challan ya invoice upload karein.', 'Kitna maal aaya aur kitna damaged hai?', 'Damaged maal ki photo lein.', 'Aaye hue maal ki photo lein.', 'Units'],
  'हिंदी': ['कृपया डिलीवरी चालान या बिल भेजिए।', 'कितना माल मिला और कितना खराब है?', 'कृपया खराब माल की तस्वीर लें।', 'कृपया मिले हुए माल की तस्वीर लें।', 'इकाइयाँ'],
  'తెలుగు': ['దయచేసి డెలివరీ చలాన్ లేదా బిల్లు పంపండి.', 'ఎంత సరుకు వచ్చింది, ఎంత పాడైంది చెప్పండి.', 'దయచేసి పాడైన సరుకు ఫోటో తీయండి.', 'దయచేసి వచ్చిన సరుకు ఫోటో తీయండి.', 'యూనిట్లు'],
  'தமிழ்': ['டெலிவரி சலான் அல்லது விலைப்பட்டியலை அனுப்புங்கள்.', 'எவ்வளவு சரக்கு வந்தது, எவ்வளவு சேதமடைந்தது?', 'சேதமடைந்த சரக்கைப் படம் எடுங்கள்.', 'வந்த சரக்கைப் படம் எடுங்கள்.', 'அலகுகள்'],
};

export function fallbackVoicePrompts(language: VoiceLanguage): RolePrompts {
  const [ask_doc, ask_work, ask_photo_damaged, ask_photo_ok, unit_label] = prompts[language];
  return { ask_doc, ask_work, ask_photo_damaged, ask_photo_ok, unit_label };
}

export function isOldDocumentGreeting(text:string):boolean {
  const value=text.trim();
  return value.length<240 && /^(?:hello|namaste|नमस्ते|నమస్తే|வணக்கம்)\s/i.test(value)
    && /challan|invoice|bilty|चालान|बिल्टी|बिल|చలాన్|బిల్లు|சலான்|விலைப்பட்டியல்/i.test(value);
}

export function clearOpeningGreetings<T extends {role:string;text:string}>(messages:T[]):T[] {
  const firstWorker=messages.findIndex(message=>message.role==='worker');
  return messages.filter((message,index)=>{
    if(message.role!=='assistant' || (firstWorker>=0 && index>=firstWorker))return true;
    const value=message.text.trim();
    const welcome=value.length<240 && /^(?:hello|namaste|नमस्ते|నమస్తే|வணக்கம்)\s/i.test(value)
      && /help|madad|मदद|सहायता|సహాయం|உதவ/i.test(value);
    return !welcome && !isOldDocumentGreeting(value);
  });
}

export function deliveryGreeting(language: VoiceLanguage, name: string): string {
  return {
    English:`Hello ${name}. How can I help you?`,
    Hinglish:`Namaste ${name}. Main aapki kya madad kar sakta hoon?`,
    'हिंदी':`नमस्ते ${name}। मैं आपकी कैसे मदद कर सकता हूँ?`,
    'తెలుగు':`నమస్తే ${name}. నేను మీకు ఎలా సహాయం చేయగలను?`,
    'தமிழ்':`வணக்கம் ${name}. நான் உங்களுக்கு எப்படி உதவ முடியும்?`,
  }[language];
}

export function driverStatusGreeting(language: VoiceLanguage,status:string): string | undefined {
  const messages:Record<VoiceLanguage,string[]>={
    English:['Your gate entry is saved. Please wait for unloading.','Your proof of delivery is ready. Shall we review the receiving remarks?','Your delivery dispute is awaiting manager review.','Your previous trip is complete. Are you starting a new delivery?','Your previous vehicle entry was refused. Are you reporting another delivery?'],
    Hinglish:['Aapki gate entry save hai. Unloading ka intezar karein.','Aapki delivery ki rasid taiyar hai. Kya remarks dekh lein?','Aapke delivery aitraaz ko manager dekhenge.','Pichhla trip poora ho gaya. Kya nayi delivery shuru kar rahe hain?','Pichhli gaadi mana ki gayi thi. Kya doosri delivery bata rahe hain?'],
    'हिंदी':['आपका वाहन प्रवेश दर्ज है। उतराई का इंतज़ार करें।','आपकी डिलीवरी की पावती तैयार है। क्या हम उसकी टिप्पणी जाँचें?','आपकी डिलीवरी की आपत्ति प्रबंधक की समीक्षा में है।','आपकी पिछली यात्रा पूरी हो गई। क्या नई डिलीवरी शुरू कर रहे हैं?','पिछला वाहन प्रवेश अस्वीकार किया गया था। क्या दूसरी डिलीवरी बता रहे हैं?'],
    'తెలుగు':['మీ వాహన ప్రవేశం నమోదైంది. సరుకు దింపే వరకు వేచి ఉండండి.','మీ డెలివరీ రసీదు సిద్ధంగా ఉంది. స్వీకరణ వ్యాఖ్యలు పరిశీలిద్దామా?','మీ డెలివరీ అభ్యంతరం మేనేజర్ సమీక్ష కోసం వేచి ఉంది.','మీ గత ప్రయాణం పూర్తయింది. కొత్త డెలివరీ ప్రారంభిస్తున్నారా?','గత వాహన ప్రవేశం తిరస్కరించబడింది. మరో డెలివరీ నివేదిస్తున్నారా?'],
    'தமிழ்':['உங்கள் வாகன நுழைவு பதிவாகியுள்ளது. சரக்கு இறக்குவதற்காக காத்திருங்கள்.','உங்கள் விநியோக ஒப்புகை தயார். பெறுதல் குறிப்புகளை சரிபார்க்கலாமா?','உங்கள் விநியோக ஆட்சேபனை மேலாளர் பரிசீலனைக்காக காத்திருக்கிறது.','உங்கள் முந்தைய பயணம் முடிந்தது. புதிய விநியோகத்தை தொடங்குகிறீர்களா?','முந்தைய வாகன நுழைவு மறுக்கப்பட்டது. வேறு விநியோகத்தை தெரிவிக்கிறீர்களா?'],
  };
  const index=['at_dock','unloaded','disputed','gated_out','refused'].indexOf(status);
  return index<0?undefined:messages[language][index];
}

export function dockGreeting(language: VoiceLanguage,documentAvailable=true): string {
  if(!documentAvailable)return {
    English:'A vehicle is waiting at the dock. Please provide its delivery challan or invoice.',
    Hinglish:'Gaadi dock par hai. Uska challan ya invoice dein.',
    'हिंदी':'गाड़ी गोदाम पर है। कृपया उसका डिलीवरी चालान या बिल भेजें।',
    'తెలుగు':'వాహనం డాక్ వద్ద ఉంది. దయచేసి దాని డెలివరీ చలాన్ లేదా బిల్లు పంపండి.',
    'தமிழ்':'வாகனம் வந்துள்ளது. அதன் டெலிவரி சலான் அல்லது விலைப்பட்டியலை அனுப்புங்கள்.',
  }[language];
  return {
    English: 'A vehicle is waiting at the dock. Its document is already uploaded. Is the seal intact, and how much arrived?',
    Hinglish: 'Gaadi dock par hai aur document mil gaya hai. Seal theek hai? Kitna maal aaya?',
    'हिंदी': 'गाड़ी गोदाम पर है और उसका दस्तावेज़ मिल गया है। क्या सील सही है और कितना माल मिला?',
    'తెలుగు': 'వాహనం డాక్ వద్ద ఉంది, పత్రం అందింది. సీల్ సరిగ్గా ఉందా? ఎంత సరుకు వచ్చింది?',
    'தமிழ்': 'வாகனம் வந்துள்ளது, ஆவணம் கிடைத்துவிட்டது. சீல் சரியாக உள்ளதா? எவ்வளவு சரக்கு வந்தது?',
  }[language];
}
