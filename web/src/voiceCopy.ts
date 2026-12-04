export type VoiceLanguage = "తెలుగు" | "Hinglish" | "हिंदी" | "தமிழ்" | "English";
export const voiceCopy: Record<VoiceLanguage, { connecting: string; speaking: string; listening: string; ready: string; disconnected: string; retry: string; type: string; saved: string; name: string; company: string; language: string; continuing: string }> = {
  English: { connecting:"Connecting…", speaking:"Bolo is speaking…", listening:"I’m listening…", ready:"Connected", disconnected:"Voice disconnected", retry:"Reconnect", type:"Speak or type a message", saved:"Your details are confirmed", name:"Name", company:"Company", language:"Language", continuing:"Opening your workspace in" },
  Hinglish: { connecting:"Bolo se jud rahe hain…", speaking:"Bolo bol raha hai…", listening:"Sun raha hoon… boliye", ready:"Connected", disconnected:"Voice connection ruk gaya", retry:"Dobara judein", type:"Boliye ya message likhiye", saved:"Aapki jaankari confirm ho gayi", name:"Naam", company:"Company", language:"Bhasha", continuing:"Workspace khulne mein" },
  हिंदी: { connecting:"कनेक्ट हो रहा है…", speaking:"बोलो बोल रहा है…", listening:"सुन रहा हूँ… बोलिए", ready:"कनेक्ट है", disconnected:"आवाज़ का कनेक्शन टूट गया", retry:"फिर जुड़ें", type:"बोलिए या संदेश लिखिए", saved:"आपकी जानकारी की पुष्टि हो गई", name:"नाम", company:"कंपनी", language:"भाषा", continuing:"आपका कार्यस्थल खुलने में" },
  తెలుగు: { connecting:"కనెక్ట్ అవుతోంది…", speaking:"బోలో మాట్లాడుతోంది…", listening:"వింటున్నాను… చెప్పండి", ready:"కనెక్ట్ అయింది", disconnected:"వాయిస్ కనెక్షన్ ఆగిపోయింది", retry:"మళ్లీ కనెక్ట్ అవ్వండి", type:"మాట్లాడండి లేదా సందేశం రాయండి", saved:"మీ వివరాలు నిర్ధారించబడ్డాయి", name:"పేరు", company:"కంపెనీ", language:"భాష", continuing:"మీ కార్యస్థలం తెరవడానికి" },
  தமிழ்: { connecting:"இணைகிறது…", speaking:"போலோ பேசுகிறது…", listening:"கேட்கிறேன்… சொல்லுங்கள்", ready:"இணைக்கப்பட்டது", disconnected:"குரல் இணைப்பு துண்டிக்கப்பட்டது", retry:"மீண்டும் இணை", type:"பேசுங்கள் அல்லது செய்தி எழுதுங்கள்", saved:"உங்கள் விவரங்கள் உறுதி செய்யப்பட்டன", name:"பெயர்", company:"நிறுவனம்", language:"மொழி", continuing:"உங்கள் பணியிடம் திறக்க" },
};
export function cleanChatText(text: string): string {
  return text.replace(/\[BOLO EVENT\][^\n]*/gi, "").replace(/<ctrl\d+>/g, "").replace(/={3,}/g, "").replace(/\b(?:svg\s*){2,}\b/gi, "").trim();
}

export const workflowReply: Record<VoiceLanguage,{queued:string;changed:string}> = {
  English:{queued:"Your confirmed delivery is queued for processing. Its progress will appear here.",changed:"The preview changed. Please review these current details and confirm again."},
  Hinglish:{queued:"Aapki confirm delivery processing ke liye queue mein hai. Progress yahan dikhegi.",changed:"Preview badal gaya hai. Nayi jaankari dekh kar dobara confirm karein."},
  हिंदी:{queued:"आपकी पुष्टि की गई डेलिवरी प्रोसेसिंग के लिए कतार में है। प्रगति यहाँ दिखेगी।",changed:"विवरण बदल गए हैं। कृपया नए विवरण देखकर फिर पुष्टि करें।"},
  తెలుగు:{queued:"మీరు నిర్ధారించిన డెలివరీ ప్రాసెసింగ్ కోసం క్యూలో ఉంది. పురోగతి ఇక్కడ కనిపిస్తుంది.",changed:"వివరాలు మారాయి. కొత్త వివరాలను చూసి మళ్లీ నిర్ధారించండి."},
  தமிழ்:{queued:"நீங்கள் உறுதிப்படுத்திய டெலிவரி செயலாக்க வரிசையில் உள்ளது. முன்னேற்றம் இங்கே தெரியும்.",changed:"விவரங்கள் மாறியுள்ளன. புதிய விவரங்களைப் பார்த்து மீண்டும் உறுதிப்படுத்துங்கள்."},
};

export const workerReply: Record<VoiceLanguage, { cancelled: string; blocked: string; failed: string; error: string; updated: string; challan: string; damage: string; pending: (receipt: string) => string; done: (receipt: string) => string }> = {
  English: { cancelled:"The task is cancelled. Nothing was saved.", blocked:"The task was stopped by policy. Please speak to your manager.", failed:"The delivery could not be completed. Please check its status or contact your manager.", error:"Something went wrong. Please try again.", updated:"Updated.", challan:"Delivery challan photo", damage:"Goods or damage photo", pending:r=>`Your delivery is waiting for manager approval.`, done:r=>`Done. Receipt ${r} is ready.` },
  Hinglish: { cancelled:"Theek hai, task cancel kar diya. Kuch bhi save nahi hua.", blocked:"Policy ne task rok diya. Manager se baat karein.", failed:"Delivery poori nahi hui. Status dekhein ya manager se baat karein.", error:"Kuch dikkat hui. Dobara koshish karein.", updated:"Badal diya.", challan:"Delivery challan ki photo", damage:"Maal ya damage ki photo", pending:r=>`Delivery ke liye manager ki approval ka intezaar hai.`, done:r=>`Ho gaya. Receipt ${r} taiyaar hai.` },
  हिंदी: { cancelled:"अनुरोध रद्द कर दिया गया। कुछ भी सेव नहीं हुआ।", blocked:"नीति के कारण काम रोक दिया गया। कृपया प्रबंधक से बात करें।", failed:"डेलिवरी पूरी नहीं हो सकी। स्थिति देखें या प्रबंधक से बात करें।", error:"कुछ गड़बड़ी हुई। कृपया फिर कोशिश करें।", updated:"बदल दिया।", challan:"डेलिवरी चालान की तस्वीर", damage:"माल या नुकसान की तस्वीर", pending:r=>`डेलिवरी के लिए प्रबंधक की मंज़ूरी की प्रतीक्षा है।`, done:r=>`हो गया। रसीद ${r} तैयार है।` },
  తెలుగు: { cancelled:"పని రద్దు చేశాం. ఏదీ సేవ్ చేయలేదు.", blocked:"నియమాల కారణంగా పని ఆగిపోయింది. మేనేజర్‌తో మాట్లాడండి.", failed:"డెలివరీ పూర్తి కాలేదు. స్థితిని చూడండి లేదా మేనేజర్‌తో మాట్లాడండి.", error:"సమస్య వచ్చింది. దయచేసి మళ్లీ ప్రయత్నించండి.", updated:"వివరాలు మార్చాం.", challan:"డెలివరీ చలాన్ ఫోటో", damage:"సరుకు లేదా నష్టం ఫోటో", pending:r=>`డెలివరీకి మేనేజర్ ఆమోదం కోసం వేచి ఉన్నాం.`, done:r=>`పూర్తయింది. రశీదు ${r} సిద్ధమైంది.` },
  தமிழ்: { cancelled:"வேலை ரத்து செய்யப்பட்டது. எதுவும் சேமிக்கப்படவில்லை.", blocked:"விதிமுறையால் வேலை நிறுத்தப்பட்டது. மேலாளரிடம் பேசுங்கள்.", failed:"டெலிவரியை முடிக்க முடியவில்லை. நிலையைப் பார்க்கவும் அல்லது மேலாளரைத் தொடர்புகொள்ளவும்.", error:"சிக்கல் ஏற்பட்டது. மீண்டும் முயற்சிக்கவும்.", updated:"விவரங்கள் மாற்றப்பட்டன.", challan:"டெலிவரி சலான் படம்", damage:"சரக்கு அல்லது சேதத்தின் படம்", pending:r=>`டெலிவரிக்கு மேலாளர் ஒப்புதலுக்காகக் காத்திருக்கிறோம்.`, done:r=>`முடிந்தது. ரசீது ${r} தயார்.` },
};

export const documentLabels: Record<VoiceLanguage, string[]> = {
  English: ['Delivery details','Supplier','Challan','Purchase order','Buyer','Vehicle','Item','Quantity','Total'],
  Hinglish: ['Delivery ki jaankari','Supplier','Challan','Purchase order','Buyer','Gaadi','Maal','Quantity','Kul rakam'],
  हिंदी: ['डेलिवरी का विवरण','सप्लायर','चालान','खरीद आदेश','खरीदार','वाहन','वस्तु','मात्रा','कुल'],
  తెలుగు: ['డెలివరీ వివరాలు','సరఫరాదారు','చలాన్','కొనుగోలు ఆర్డర్','కొనుగోలుదారు','వాహనం','సరుకు','పరిమాణం','మొత్తం'],
  தமிழ்: ['டெலிவரி விவரங்கள்','சப்ளையர்','சலான்','கொள்முதல் ஆணை','வாங்குபவர்','வாகனம்','பொருள்','அளவு','மொத்தம்'],
};
