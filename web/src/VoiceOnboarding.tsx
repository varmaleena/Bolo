import { voiceCopy, cleanChatText } from "./voiceCopy";
import { useEffect, useRef, useState } from "react";
import { LiveAgent, type AgentEvent } from "./liveAgent";
import { IconCheck, IconMic, IconBolo } from "./icons";

export type SetupLanguage = "తెలుగు" | "Hinglish" | "हिंदी" | "தமிழ்" | "English";
export type VoiceProfile = { name: string; lang: SetupLanguage; occ: string; org: any };
const languages: { id: SetupLanguage; label: string; english: string }[] = [
  { id: "తెలుగు", label: "తెలుగు", english: "Telugu" },
  { id: "हिंदी", label: "हिन्दी", english: "Hindi" },
  { id: "தமிழ்", label: "தமிழ்", english: "Tamil" },
  { id: "Hinglish", label: "Hinglish", english: "Hindi + English" },
  { id: "English", label: "English", english: "English" },
];
const copy: Record<SetupLanguage, { title: string; subtitle: string; connecting: string; listening: string; speaking: string; ready: string; pause: string; resume: string; retry: string; error: string; denied: string; type: string; send: string; confirm: string }> = {
  English: { title: "Let’s get to know you.", subtitle: "Tell Bolo your name and company. Just speak—we’ll take it from there.", connecting: "Connecting to Bolo…", listening: "I’m listening. Go ahead.", speaking: "Bolo is speaking. You can interrupt.", ready: "Getting your workspace ready…", pause: "Pause microphone", resume: "Resume microphone", retry: "Try again", error: "The voice connection stopped. Reconnect to continue.", denied: "Microphone access is needed to talk. Allow it in your browser, or type below.", type: "Prefer to type?", send: "Send", confirm: "Bolo will check your details with you before continuing." },
  Hinglish: { title: "Chaliye, pehchaan kar lein.", subtitle: "Apna naam aur company boliye. Baaki Bolo sambhaal lega.", connecting: "Bolo se jud rahe hain…", listening: "Sun raha hoon. Boliye.", speaking: "Bolo bol raha hai. Beech mein bhi bol sakte hain.", ready: "Aapka workspace taiyaar ho raha hai…", pause: "Mic band karein", resume: "Mic chalu karein", retry: "Dobara koshish karein", error: "Voice connection ruk gaya. Dobara judkar baat karein.", denied: "Baat karne ke liye browser mein mic ki anumati dein, ya neeche type karein.", type: "Type karna hai?", send: "Bhejein", confirm: "Aage badhne se pehle Bolo aapki jaankari poochkar pakki karega." },
  हिंदी: { title: "आइए, आपका परिचय जानें।", subtitle: "अपना नाम और कंपनी बताइए। बाकी बोलो संभाल लेगा।", connecting: "बोलो से जुड़ रहे हैं…", listening: "सुन रहा हूँ। बोलिए।", speaking: "बोलो बोल रहा है। आप बीच में बोल सकते हैं।", ready: "आपका कार्यस्थल तैयार हो रहा है…", pause: "माइक बंद करें", resume: "माइक चालू करें", retry: "दोबारा कोशिश करें", error: "आवाज़ का कनेक्शन टूट गया। दोबारा जुड़ें।", denied: "बात करने के लिए ब्राउज़र में माइक की अनुमति दें, या नीचे लिखें।", type: "लिखना चाहते हैं?", send: "भेजें", confirm: "आगे बढ़ने से पहले बोलो आपसे जानकारी की पुष्टि करेगा।" },
  తెలుగు: { title: "ముందుగా పరిచయం చేసుకుందాం.", subtitle: "మీ పేరు, కంపెనీ చెప్పండి. మిగతాది బోలో చూసుకుంటుంది.", connecting: "బోలోకి కనెక్ట్ అవుతోంది…", listening: "వింటున్నాను. చెప్పండి.", speaking: "బోలో మాట్లాడుతోంది. మధ్యలో కూడా మాట్లాడవచ్చు.", ready: "మీ కార్యస్థలాన్ని సిద్ధం చేస్తున్నాం…", pause: "మైక్ ఆపండి", resume: "మైక్ ఆన్ చేయండి", retry: "మళ్లీ ప్రయత్నించండి", error: "వాయిస్ కనెక్షన్ ఆగిపోయింది. మళ్లీ కనెక్ట్ అవ్వండి.", denied: "మాట్లాడటానికి బ్రౌజర్‌లో మైక్ అనుమతి ఇవ్వండి, లేదా కింద టైప్ చేయండి.", type: "టైప్ చేయాలనుకుంటున్నారా?", send: "పంపండి", confirm: "కొనసాగించే ముందు బోలో మీ వివరాలను అడిగి నిర్ధారిస్తుంది." },
  தமிழ்: { title: "முதலில் அறிமுகம் செய்து கொள்வோம்.", subtitle: "உங்கள் பெயரையும் நிறுவனத்தையும் சொல்லுங்கள். மற்றதை போலோ கவனித்துக் கொள்ளும்.", connecting: "போலோவுடன் இணைகிறது…", listening: "கேட்கிறேன். சொல்லுங்கள்.", speaking: "போலோ பேசுகிறது. நீங்கள் இடையில் பேசலாம்.", ready: "உங்கள் பணியிடம் தயாராகிறது…", pause: "மைக்ரோஃபோனை நிறுத்து", resume: "மைக்ரோஃபோனை இயக்கு", retry: "மீண்டும் முயற்சிக்கவும்", error: "குரல் இணைப்பு துண்டிக்கப்பட்டது. மீண்டும் இணையுங்கள்.", denied: "பேச உலாவியில் மைக்ரோஃபோன் அனுமதி கொடுங்கள், அல்லது கீழே எழுதுங்கள்.", type: "எழுத விரும்புகிறீர்களா?", send: "அனுப்பு", confirm: "தொடரும் முன் போலோ உங்கள் விவரங்களை உறுதி செய்யும்." },
};
export default function VoiceOnboarding({ language, onLanguage, onComplete }: { language: SetupLanguage; onLanguage: (language: SetupLanguage) => void; onComplete: (profile: VoiceProfile) => Promise<void> }) {
  const [audioBlocked,setAudioBlocked]=useState(false);
  const [started, setStarted] = useState(false);
  const [state, setState] = useState({ connected: false, listening: false, speaking: false });
  const [prompt, setPrompt] = useState("");
  const [heard, setHeard] = useState("");
  const [error, setError] = useState<"connection" | "mic" | null>(null);
  const [finishing, setFinishing] = useState(false);
  const [confirmedProfile, setConfirmedProfile] = useState<VoiceProfile | null>(null);
  const [countdown, setCountdown] = useState(5);
  const [typed, setTyped] = useState("");
  const agent = useRef<LiveAgent | null>(null);
  const generation = useRef(0);
  const completed = useRef(false);
  const turnComplete = useRef(true);
  const onCompleteRef = useRef(onComplete);
  onCompleteRef.current = onComplete;
  const text = copy[language];
  useEffect(() => () => { generation.current++; agent.current?.stop(); }, []);

  useEffect(() => {
    if (!confirmedProfile) return;
    const startedAt = Date.now();
    const interval = window.setInterval(() => setCountdown(Math.max(0, 5 - Math.floor((Date.now() - startedAt) / 1000))), 200);
    const timer = window.setTimeout(() => {
      onCompleteRef.current(confirmedProfile).catch(() => { completed.current = false; setConfirmedProfile(null); setFinishing(false); setError("connection"); });
    }, 5000);
    return () => { window.clearInterval(interval); window.clearTimeout(timer); };
  }, [confirmedProfile]);

  async function begin(chosen: SetupLanguage) {
    const version = ++generation.current;
    agent.current?.stop();
    onLanguage(chosen);
    setConfirmedProfile(null); setCountdown(5); setStarted(true); setPrompt(""); setHeard(""); setError(null); setFinishing(false);
    setState({connected:false,listening:false,speaking:false});
    completed.current = false; turnComplete.current = true;
    const handle = (event: AgentEvent) => {
      if (generation.current !== version) return;
      if(event.type==="audio_blocked")setAudioBlocked(true);
      if(event.type==="audio_unlocked")setAudioBlocked(false);
      if (event.type === "agent_ready") {
        setError(previous => previous === "mic" ? previous : null);
        if (!event.resumed) connection.sendContext(`Begin setup now as Bolo. Greet the human in ${chosen} and ask the human user's name. Ask only one question at a time. All speech must be in ${chosen}.`);
      }
      if (event.type === "output_transcript") {
        const fresh = turnComplete.current;
        turnComplete.current = false;
        setPrompt(previous => fresh ? event.text || "" : previous + (event.text || ""));
      }
      if (event.type === "input_transcript") setHeard(previous => event.finished ? event.text || previous : previous + (event.text || ""));
      if (event.type === "turn_complete") { turnComplete.current = true; setHeard(""); }
      if (event.type === "mic_unavailable") setError("mic");
      if (event.type === "error" || event.type === "closed") setError("connection");
      if (event.type === "onboarding_complete" && event.profile && !completed.current) {
        completed.current = true;
        setFinishing(true);
        // Keep the gesture-authorized audio context until the worker's live mic is opened.
        connection.disableMic();
        setConfirmedProfile(event.profile);
      }
    };
    const connection = new LiveAgent({ language: chosen, worker: "New worker", tenantId: "onboarding", sessionId: `setup-${crypto.randomUUID()}`, endpoint: "/ws/onboarding", onEvent: handle, onState: next => { if (generation.current === version) setState(next); } });
    agent.current = connection;
    try { await connection.enableMic(); }
    catch { if (generation.current === version) setError("mic"); }
  }

  return <main className="voice-setup" lang={language === "తెలుగు" ? "te" : language === "தமிழ்" ? "ta" : language === "हिंदी" ? "hi" : "en"}>
    <div className="voice-setup-heading"><span className="voice-setup-brand"><IconBolo /> Bolo</span><h1>{started ? text.title : "Your voice is all you need."}</h1><p>{started ? text.subtitle : "Choose the language you’re comfortable with. Bolo will ask the rest."}</p></div>
    {confirmedProfile ? <section className="voice-conversation-card profile-confirmation" aria-live="polite">
      <span className="profile-confirm-icon"><IconCheck /></span><h2>{voiceCopy[language].saved}</h2>
      <dl><div><dt>{voiceCopy[language].name}</dt><dd>{confirmedProfile.name}</dd></div><div><dt>{voiceCopy[language].company}</dt><dd>{confirmedProfile.org.name}</dd></div><div><dt>{voiceCopy[language].language}</dt><dd>{language}</dd></div></dl>
      <p>{voiceCopy[language].continuing} <strong>{countdown}</strong>…</p><div className="profile-countdown" aria-hidden="true"><span /></div>
    </section> : !started ? <section className="voice-language-card" aria-label="Choose your spoken language"><div className="voice-language-orb" aria-hidden="true"><IconMic /></div><div className="voice-language-grid">{languages.map(item => <button key={item.id} onClick={() => begin(item.id)}><span>{item.label}</span><small>{item.english}</small></button>)}</div><p className="voice-permission-note">One tap to begin. Allow the microphone, then just speak.</p></section> : <section className="voice-conversation-card" aria-label="Spoken setup">
      <button className={`voice-setup-orb ${state.speaking ? "speaking" : state.listening ? "listening" : ""}`} disabled={finishing} aria-label={state.listening ? text.pause : text.resume} aria-pressed={state.listening} onClick={() => { if (state.listening) agent.current?.disableMic(); else agent.current?.enableMic(); }}><IconMic /><span className="voice-orb-ring" /></button>
      {audioBlocked && <button className="btn-primary" onClick={()=>void agent.current?.enableAudio()}>{text.resume}</button>}
      <div className="voice-setup-status" role="status">{finishing ? text.ready : error ? error === "mic" ? text.denied : text.error : !state.connected ? text.connecting : state.speaking ? text.speaking : state.listening ? text.listening : text.resume}</div>
      <div className="voice-current-prompt" aria-live="polite">{cleanChatText(prompt) || (finishing ? text.ready : "")}</div>
      {heard && <div className="voice-heard">“{heard}”</div>}
      {error && <button className="btn-outline" onClick={() => begin(language)}>{text.retry}</button>}
      <p className="voice-confirm-note">{text.confirm}</p>
      <details className="voice-typing-fallback"><summary>{text.type}</summary><form onSubmit={event => { event.preventDefault(); if (typed.trim()) { agent.current?.sendText(typed.trim()); setTyped(""); } }}><input className="text-input" value={typed} onChange={event => setTyped(event.target.value)} aria-label={text.type} /><button className="btn-primary" disabled={!state.connected || !typed.trim()}>{text.send}</button></form></details>
      <button className="voice-change-language" onClick={() => { generation.current++; agent.current?.stop(); agent.current = null; setStarted(false); }}>తెలుగు · हिन्दी · தமிழ் · Hinglish · English</button>
    </section>}
  </main>;
}

