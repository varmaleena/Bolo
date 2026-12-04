import type { VoiceLanguage } from './voiceCopy.ts';
const keys=['worker','workspace','manager','erp','organization','home','screens','close','currentTask','review','activity','signOut','signOutError','employee','admin','owner','notificationsError','readError','noNotifications'] as const;
const values:Record<VoiceLanguage,string[]>={
 English:['Worker','Live workspace','Manager','Bolo ERP','Organization','Home','Screens','Close navigation','Current task','Review details','View activity','Sign out','Could not sign out. Reconnect and try again.','Employee','Administrator','Owner','Unable to load notifications.','Unable to mark notification read.','No notifications yet.'],
 Hinglish:['Worker','Live workspace','Manager','Bolo ERP','Organization','Home','Screens','Menu band karein','Abhi ka kaam','Details dekhein','Activity dekhein','Sign out','Sign out nahi hua. Connection aane par dobara koshish karein.','Employee','Administrator','Owner','Notifications load nahi hue.','Notification mark nahi hua.','Abhi koi notification nahi hai.'],
 'हिंदी':['कर्मचारी','कार्यस्थल','प्रबंधक','बोलो ईआरपी','संगठन','मुख्य पृष्ठ','पृष्ठ','मेन्यू बंद करें','मौजूदा काम','विवरण देखें','गतिविधि देखें','साइन आउट','साइन आउट नहीं हुआ। कनेक्शन आने पर फिर कोशिश करें।','कर्मचारी','प्रशासक','मालिक','सूचनाएं लोड नहीं हुईं।','सूचना पढ़ी गई चिह्नित नहीं हुई।','अभी कोई सूचना नहीं है।'],
 'తెలుగు':['ఉద్యోగి','పని ప్రదేశం','మేనేజర్','బోలో ఈఆర్‌పీ','సంస్థ','ముఖ్య పేజీ','పేజీలు','మెనూ మూసివేయండి','ప్రస్తుత పని','వివరాలు చూడండి','కార్యాచరణ చూడండి','సైన్ అవుట్','సైన్ అవుట్ కాలేదు. కనెక్షన్ వచ్చిన తర్వాత మళ్లీ ప్రయత్నించండి.','ఉద్యోగి','నిర్వాహకుడు','యజమాని','సూచనలు లోడ్ కాలేదు.','సూచనను చదివినట్లు గుర్తించలేకపోయాము.','ఇంకా సూచనలు లేవు.'],
 'தமிழ்':['பணியாளர்','பணியிடம்','மேலாளர்','போலோ ஈஆர்பி','நிறுவனம்','முகப்பு','பக்கங்கள்','மெனுவை மூடவும்','தற்போதைய பணி','விவரங்களைக் காண்க','செயல்பாட்டைக் காண்க','வெளியேறு','வெளியேற முடியவில்லை. இணைப்பு வந்ததும் மீண்டும் முயற்சிக்கவும்.','பணியாளர்','நிர்வாகி','உரிமையாளர்','அறிவிப்புகளை ஏற்ற முடியவில்லை.','அறிவிப்பைப் படித்ததாகக் குறிக்க முடியவில்லை.','இன்னும் அறிவிப்புகள் இல்லை.'],
};
const roleKeys=['Warehouse Supervisor','Lorry Unloading','Dock Clerk','Mandi Trader','Grain Weighbridge','Dispatch Lead','Pharmacy Stockist','Cold-Chain Receiver','Returns Clerk','Store Receiving'];
const roles:Partial<Record<VoiceLanguage,string[]>>={
 'हिंदी':['गोदाम पर्यवेक्षक','ट्रक से माल उतारना','माल प्रवेश कर्मचारी','मंडी व्यापारी','अनाज तौल कर्मचारी','माल भेजने के प्रभारी','दवा भंडार कर्मचारी','शीत श्रृंखला प्राप्तकर्ता','वापसी कर्मचारी','दुकान में माल प्राप्ति'],
 'తెలుగు':['గోదాం పర్యవేక్షకుడు','లారీ సరుకు దించడం','సరుకు ప్రవేశ ఉద్యోగి','మార్కెట్ వ్యాపారి','ధాన్యం తూకం ఉద్యోగి','సరుకు పంపిణీ అధికారి','మందుల నిల్వ ఉద్యోగి','శీతల సరుకు స్వీకర్త','వాపసుల ఉద్యోగి','దుకాణం సరుకు స్వీకరణ'],
 'தமிழ்':['கிடங்கு மேற்பார்வையாளர்','லாரி சரக்கு இறக்குதல்','சரக்கு நுழைவு எழுத்தர்','சந்தை வியாபாரி','தானிய எடை பணியாளர்','சரக்கு அனுப்பும் பொறுப்பாளர்','மருந்து இருப்பு பணியாளர்','குளிர் சரக்கு பெறுநர்','திரும்பும் சரக்கு பணியாளர்','கடை சரக்கு பெறுதல்'],
};
export function uiLanguage(language?:string):VoiceLanguage{return Object.hasOwn(values,language||'') ? language as VoiceLanguage : 'English';}
export function uiText(language?:string){const entries=values[uiLanguage(language)];return Object.fromEntries(keys.map((key,index)=>[key,entries[index]])) as Record<typeof keys[number],string>;}
export function jobLabel(role:string|undefined,language?:string){const index=roleKeys.indexOf(role||'');return roles[uiLanguage(language)]?.[index] || role || '';}
export function accessLabel(role:string|undefined,language?:string){const text=uiText(language);return role==='manager'?text.manager:role==='admin'?text.admin:role==='owner'?text.owner:text.employee;}
