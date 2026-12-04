import type { VoiceLanguage } from './voiceCopy.ts';

export type RolePrompts = { ask_doc: string; ask_work: string; ask_photo_damaged: string; ask_photo_ok: string; unit_label: string };
const prompts: Record<VoiceLanguage, string[]> = {
  English: ['Hello {name}, please upload the delivery challan or invoice.', 'How much arrived, and how much was damaged?', 'Please take a photo of the damaged goods.', 'Please take a photo of the received goods.', 'Units'],
  Hinglish: ['Namaste {name}, delivery challan ya invoice upload karein.', 'Kitna maal aaya aur kitna damaged hai?', 'Damaged maal ki photo lein.', 'Aaye hue maal ki photo lein.', 'Units'],
  'हिंदी': ['नमस्ते {name}, कृपया डिलीवरी चालान या बिल भेजिए।', 'कितना माल मिला और कितना खराब है?', 'कृपया खराब माल की तस्वीर लें।', 'कृपया मिले हुए माल की तस्वीर लें।', 'इकाइयाँ'],
  'తెలుగు': ['నమస్తే {name}, దయచేసి డెలివరీ చలాన్ లేదా బిల్లు పంపండి.', 'ఎంత సరుకు వచ్చింది, ఎంత పాడైంది చెప్పండి.', 'దయచేసి పాడైన సరుకు ఫోటో తీయండి.', 'దయచేసి వచ్చిన సరుకు ఫోటో తీయండి.', 'యూనిట్లు'],
  'தமிழ்': ['வணக்கம் {name}, டெலிவரி சலான் அல்லது விலைப்பட்டியலை அனுப்புங்கள்.', 'எவ்வளவு சரக்கு வந்தது, எவ்வளவு சேதமடைந்தது?', 'சேதமடைந்த சரக்கைப் படம் எடுங்கள்.', 'வந்த சரக்கைப் படம் எடுங்கள்.', 'அலகுகள்'],
};

export function fallbackVoicePrompts(language: VoiceLanguage): RolePrompts {
  const [ask_doc, ask_work, ask_photo_damaged, ask_photo_ok, unit_label] = prompts[language];
  return { ask_doc, ask_work, ask_photo_damaged, ask_photo_ok, unit_label };
}

export function deliveryGreeting(language: VoiceLanguage, name: string): string {
  return fallbackVoicePrompts(language).ask_doc.replace('{name}', name);
}
