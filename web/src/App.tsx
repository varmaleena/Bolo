import MobileDrawer from "./MobileDrawer";
import JudgeView from "./JudgeView";
import CompetitionEvidence from "./CompetitionEvidence";
import { AccountMenu } from "./IdentityGate";
import { fallbackVoicePrompts, deliveryGreeting, dockGreeting, driverStatusGreeting, isOldDocumentGreeting, clearOpeningGreetings, type RolePrompts } from "./voicePrompts";
import { managerCopy } from "./managerCopy";
import { workerPhase, workerUx } from "./workerUx";
import ApprovalReview from "./ApprovalReview";
import DocumentPreview from "./DocumentPreview";
import { useMembership } from "./useIdentity";
import { DockPanel, DriverPanel } from "./DockPhones";
import {dockCopy} from "./dockCopy";
import { jobLabel, uiText } from "./uiLanguage";
import { workerFlowCopy, workerWelcome } from "./workerFlowCopy";
import { hasWorkerProfile, workerEntryView } from "./workerProfile";
import { updateMemberProfile } from "./identity";
import { voiceCopy, workerReply, workflowReply, documentLabels, cleanChatText } from "./voiceCopy";
import VoiceOnboarding from "./VoiceOnboarding";
import ReviewDocuments from "./ReviewDocuments";
import { getIdentity, getMembership, identityAPI } from "./identity";
import { useDraft, readDraft, filterApprovals, statusLabel, type WorkspaceContext } from "./uiState";
import { LiveAgent, type AgentEvent } from "./liveAgent";
import { useEffect, useRef, useState } from "react";
import { IconCamera, IconCheck, IconMic, IconBolo, IconSparkles, IconUpload } from "./icons";

type ViewId = "home" | "onboard" | "phone" | "review" | "receipt" | "manager";
type LangId = "తెలుగు" | "Hinglish" | "हिंदी" | "தமிழ்" | "English";

const LANGUAGES: LangId[] = ["తెలుగు", "Hinglish", "हिंदी", "தமிழ்", "English"];
const SAMPLE_CHALLAN: Record<LangId,{title:string;hint:string;use:string;view:string}> = {
  English:{title:"No challan handy?",hint:"Use our fictional sample invoice + lorry receipt (Sharma Traders, 30 cartons).",use:"Use sample challan",view:"View"},
  Hinglish:{title:"Challan paas nahi hai?",hint:"Hamara sample invoice + LR use karein (Sharma Traders, 30 carton). Yeh kalpanik hai.",use:"Sample challan bhejein",view:"Dekhein"},
  "हिंदी":{title:"चालान पास नहीं है?",hint:"हमारा काल्पनिक नमूना इनवॉइस + एलआर इस्तेमाल करें (शर्मा ट्रेडर्स, 30 कार्टन)।",use:"नमूना चालान भेजें",view:"देखें"},
  "తెలుగు":{title:"చలాన్ దగ్గర లేదా?",hint:"మా కల్పిత నమూనా ఇన్వాయిస్ + LR వాడండి (శర్మ ట్రేడర్స్, 30 కార్టన్లు).",use:"నమూనా చలాన్ పంపండి",view:"చూడండి"},
  "தமிழ்":{title:"சலான் கையில் இல்லையா?",hint:"எங்கள் கற்பனை மாதிரி இன்வாய்ஸ் + LR பயன்படுத்துங்கள் (ஷர்மா டிரேடர்ஸ், 30 அட்டைப்பெட்டிகள்).",use:"மாதிரி சலானை அனுப்பு",view:"பார்க்க"},
};
const OCCUPATIONS = ["Warehouse Supervisor", "Lorry Unloading", "Mandi / Agri Trader", "Store / Pharmacy Staff"];

const ONBOARD_PROMPTS: Record<LangId, { askName: string; askRole: string; askCompany: string; welcome: (n: string) => string }> = {
  తెలుగు: {
    askName: "మీ పేరు ఏమిటి?",
    askRole: "మీరు ఏ పని చేస్తారు?",
    askCompany: "మీ కంపెనీ పేరు చెప్పండి",
    welcome: (n) => `నమస్కారం ${n}. లారీ నుండి ఏమి అన్‌లోడ్ చేశారో చెప్పండి.`,
  },
  Hinglish: {
    askName: "Aapka naam kya hai?",
    askRole: "Aapka kaam / occupation kya hai?",
    askCompany: "Apni company ka naam boliye",
    welcome: (n) => `Namaste ${n}. Lorry se kya unload hua, boliye.`,
  },
  हिंदी: {
    askName: "आपका नाम क्या है?",
    askRole: "आप क्या काम करते हैं?",
    askCompany: "अपनी कंपनी का नाम बोलिए",
    welcome: (n) => `नमस्ते ${n}। गाड़ी से क्या उतरा है, बोलिए।`,
  },
  தமிழ்: {
    askName: "உங்கள் பெயர் என்ன?",
    askRole: "நீங்கள் என்ன வேலை செய்கிறீர்கள்?",
    askCompany: "உங்கள் நிறுவனத்தின் பெயரைச் சொல்லுங்கள்",
    welcome: (n) => `வணக்கம் ${n}. லாரியில் இருந்து என்ன இறக்கப்பட்டது என்று சொல்லுங்கள்.`,
  },
  English: {
    askName: "What is your name?",
    askRole: "What is your occupation?",
    askCompany: "Say or type your company name",
    welcome: (n) => `Hello ${n}. Tell me what was unloaded from the lorry.`,
  },
};

type ChatMessage = {
  id: string;
  role: "worker" | "assistant";
  text: string;
  imageUrl?: string | null;
  correction?: string;
};

const UI_LABELS: Record<LangId, {
  tapMic: string;
  listening: string;
  processing: string;
  allOk: (n: number, unit: string) => string;
  reportDamage: string;
  received: string;
  damaged: string;
  saveCount: string;
  yesConfirm: string;
  creatingReceipt: string;
  reviewTitle: string;
  readySubmit: string;
  confirmGenerate: string;
  backChat: string;
  receiptDone: string;
  newDelivery: string;
}> = {
  తెలుగు: {
    tapMic: "మాట్లాడటానికి మైక్ నొక్కండి...",
    listening: "వింటున్నాను... మాట్లాడండి",
    processing: "ప్రాసెస్ అవుతోంది...",
    allOk: (n, u) => `అన్నీ ${n} ${u} సరిగ్గా ఉన్నాయి`,
    reportDamage: "డ్యామేజ్ నమోదు",
    received: "అందినవి",
    damaged: "పాడైనవి",
    saveCount: "లెక్క సేవ్ చేయండి",
    yesConfirm: "అవును, నిర్ధారించండి",
    creatingReceipt: "రశీదు తయారవుతోంది...",
    reviewTitle: "వివరాలు సరిచూడండి",
    readySubmit: "సబ్మిట్ చేయడానికి సిద్ధం",
    confirmGenerate: "నిర్ధారించి రశీదు సృష్టించండి",
    backChat: "వెనక్కి వెళ్ళండి",
    receiptDone: "రశీదు సిద్ధమైంది",
    newDelivery: "కొత్త డెలివరీ",
  },
  हिंदी: {
    tapMic: "बोलने के लिए माइक दबाएं...",
    listening: "सुन रहा हूँ... बोलिए",
    processing: "प्रोसेस हो रहा है...",
    allOk: (n, u) => `सभी ${n} ${u} ठीक हैं`,
    reportDamage: "नुकसान दर्ज करें",
    received: "प्राप्त",
    damaged: "खराब",
    saveCount: "गिनती सेव करें",
    yesConfirm: "हाँ, कन्फर्म करें",
    creatingReceipt: "रसीद बन रही है...",
    reviewTitle: "विवरण जांचें",
    readySubmit: "सबमिट के लिए तैयार",
    confirmGenerate: "कन्फर्म करें और रसीद बनाएं",
    backChat: "चैट पर वापस जाएं",
    receiptDone: "रसीद बन गई",
    newDelivery: "नई डिलीवरी",
  },
  தமிழ்: {
    tapMic: "பேச மைக்கைத் தட்டவும்...",
    listening: "கேட்கிறேன்... பேசுங்கள்",
    processing: "செயலாக்கப்படுகிறது...",
    allOk: (n, u) => `அனைத்து ${n} ${u} சரியாக உள்ளன`,
    reportDamage: "சேதம் பதிவு",
    received: "பெற்றவை",
    damaged: "சேதமானவை",
    saveCount: "எண்ணிக்கையை சேமி",
    yesConfirm: "ஆம், உறுதிப்படுத்து",
    creatingReceipt: "ரசீது உருவாகிறது...",
    reviewTitle: "விவரங்களை சரிபார்க்கவும்",
    readySubmit: "சமர்ப்பிக்க தயார்",
    confirmGenerate: "உறுதிப்படுத்தி ரசீது உருவாக்கு",
    backChat: "அரட்டைக்கு திரும்பு",
    receiptDone: "ரசீது தயார்",
    newDelivery: "புதிய டெலிவரி",
  },
  Hinglish: {
    tapMic: "Bolne ke liye mic dabayein...",
    listening: "Sun raha hoon... boliye",
    processing: "Process ho raha hai...",
    allOk: (n, u) => `Sabhi ${n} ${u} OK hain`,
    reportDamage: "Damage Report",
    received: "Received",
    damaged: "Damaged",
    saveCount: "Count Save Karein",
    yesConfirm: "Haan, Confirm Karein",
    creatingReceipt: "Receipt ban rahi hai...",
    reviewTitle: "DETAILS CHECK KAREIN",
    readySubmit: "Ready to Submit",
    confirmGenerate: "Confirm & Receipt Banayein",
    backChat: "Chat pe wapas",
    receiptDone: "Receipt Ban Gayi",
    newDelivery: "Nayi Delivery",
  },
  English: {
    tapMic: "Tap mic to speak...",
    listening: "Listening... speak now",
    processing: "Processing...",
    allOk: (n, u) => `All ${n} ${u} OK`,
    reportDamage: "Report Damage",
    received: "Received",
    damaged: "Damaged",
    saveCount: "Save Count",
    yesConfirm: "Yes, Confirm",
    creatingReceipt: "Creating Receipt...",
    reviewTitle: "REVIEW UNLOADED DETAILS",
    readySubmit: "Ready to Submit",
    confirmGenerate: "Confirm & Generate Receipt",
    backChat: "Back to Chat",
    receiptDone: "Receipt Generated",
    newDelivery: "New Delivery",
  },
};

let _playbackCtx: AudioContext | null = null;
let _currentSource: AudioBufferSourceNode | null = null;

function unlockPlaybackAudio() {
  try {
    const Ctx = window.AudioContext || (window as any).webkitAudioContext;
    if (!Ctx) return;
    if (!_playbackCtx) _playbackCtx = new Ctx();
    if (_playbackCtx.state === "suspended") _playbackCtx.resume();
  } catch {
    // ignore
  }
}

async function speakAloud(text: string, lang: LangId) {
  if (!text.trim()) return;
  try {
    unlockPlaybackAudio();
    if (_currentSource) {
      try { _currentSource.stop(); } catch { /* ignore */ }
      _currentSource = null;
    }
    const resp = await fetch("/api/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language: lang }),
    });
    if (resp.ok && _playbackCtx) {
      if (_playbackCtx.state === "suspended") await _playbackCtx.resume();
      const buf = await resp.arrayBuffer();
      const audioBuf = await _playbackCtx.decodeAudioData(buf);
      const src = _playbackCtx.createBufferSource();
      src.buffer = audioBuf;
      src.connect(_playbackCtx.destination);
      _currentSource = src;
      src.start(0);
      return;
    }
  } catch {
    // fallback below
  }
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang === "తెలుగు" ? "te-IN" : lang === "தமிழ்" ? "ta-IN" : lang === "English" ? "en-IN" : "hi-IN";
    const matchingVoice = window.speechSynthesis.getVoices().find(voice => voice.lang.toLowerCase().startsWith(u.lang.slice(0, 2).toLowerCase()));
    // Never read Telugu/Tamil text through an unrelated system voice.
    if (!matchingVoice) return;
    u.voice = matchingVoice;
    window.speechSynthesis.speak(u);
  }
}

export default function App({ page, onNavigate, onContext }: { page?: "home" | "worker" | "manager"; onNavigate?: (page: "home" | "worker" | "manager") => void; onContext?: (context: WorkspaceContext) => void }) {
  const isDemoConsole = new URLSearchParams(window.location.search).get("demo") === "1";
  const liveMember=useMembership();
  const demoRole = new URLSearchParams(window.location.search).get("demo_role");
  const demoRoleMatches = !demoRole || (liveMember?.access_role === "employee" && (demoRole === "driver" ? liveMember.job_role === "Driver" : liveMember.job_role !== "Driver"));
  const profileComplete=hasWorkerProfile(getMembership(),getIdentity()?.organization);
  const initialView: ViewId = (page === "worker" || !page && ["/worker","/demo"].includes(window.location.pathname)) ? workerEntryView(profileComplete,readDraft("workerView","onboard")) : window.location.pathname === "/manager" || page === "manager" ? "manager" : "home";
  const [view, setView] = useState<ViewId>(initialView);
  useEffect(()=>{if(profileComplete && view==='onboard') setView('phone');},[profileComplete,view]);
  const embedded = (!!page && page !== "home") || new URLSearchParams(window.location.search).has("embed");
  const [savedWorkerView, saveWorkerView] = useDraft<ViewId>("workerView", "onboard");
  const workerView = useRef<ViewId>(workerEntryView(profileComplete,savedWorkerView));
  useEffect(() => {
    if (page === "manager") setView("manager");
    else if (page === "worker") setView(workerView.current);
    else if (page === "home") setView("home");
  }, [page]);
  useEffect(() => {
    if (view !== "manager" && view !== "home") { workerView.current = view; saveWorkerView(view); }
  }, [view]);

  const onboardingMicHandoff = useRef(false);
  const [language, setLanguageState] = useState<LangId>((getMembership()?.language as LangId) || readDraft<LangId>("language","English"));
  function setLanguage(value:LangId) { setLanguageState(value);updateMemberProfile({language:value}); }
  useEffect(()=>{if(liveMember?.language && Object.hasOwn(voiceCopy,liveMember.language)) setLanguageState(liveMember.language as LangId);},[liveMember?.language]);
  const localizedVoice = voiceCopy[language];
  const flowText=workerFlowCopy[language];
  const ux=workerUx(language);
  const reviewText=managerCopy(language);
  const docLabels = documentLabels[language];
  const [workerName, setWorkerName] = useState(getMembership()?.name || readDraft("workerName",""));
  const [occupation, setOccupation] = useState(getMembership()?.job_role || readDraft("occupation",OCCUPATIONS[0]));
  const [companyQuery] = useDraft("companyQuery", "");
  const [selectedOrg, setSelectedOrg] = useState<any | null>(getIdentity()?.organization || readDraft("selectedOrg",null));

  // iPhone Worker Chat state
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputText, setInputText] = useState("");
  const [listening, setListening] = useState(false);
  const [micBlocked,setMicBlocked]=useState(false);
  const [micHint, setMicHint] = useState<string | null>(null);
  const [showCounter, setShowCounter] = useState(false);
  const [countReceived, setCountReceived] = useState<number | null>(null);
  const [countDamaged, setCountDamaged] = useState(0);
  const recRef = useRef<any>(null);
  const mediaRecRef = useRef<MediaRecorder | null>(null);
  const [imageAnalysis, setImageAnalysis] = useState<any | null>(null);
  const [challan, setChallan] = useState<any | null>(null);
  const [damagePhotoUrl, setDamagePhotoUrl] = useState<string | null>(null);
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [lastCorrection, setLastCorrection] = useState<{ line: string; at: number } | null>(null);
  // Delivery conversations are scoped to this mounted screen, never restored from an older visit.
  const [savedSessionId, setSavedSessionId] = useState(() => `sess-${crypto.randomUUID()}`);
  const liveSessionId = useRef(savedSessionId);
  const resettingEntry = useRef(false);
  const [entryStartedAt,setEntryStartedAt]=useState(0);
  const agentRef = useRef<LiveAgent | null>(null);
  const [liveOn, setLiveOn] = useState(false);
  const liveOnRef = useRef(false);
  liveOnRef.current = liveOn;
  const [liveState, setLiveState] = useState({ connected: false, listening: false, speaking: false, thinking:false });
  const curWorkerMsg = useRef<string | null>(null);
  const curBotMsg = useRef<string | null>(null);
  const pendingChip = useRef<string | null>(null);
  const greetingRef = useRef<string | null>(null);
  const resumeVoiceContextRef = useRef<string | null>(null);
  const onAgentEventRef = useRef<(e: AgentEvent) => void>(() => undefined);
  const [voiceLatency,setVoiceLatency]=useState<{last:number;p50:number;count:number}|null>(null);
  const activeTaskIdRef = useRef<string | null>(null);
  const confirmationProof = useRef<{taskId:string;version:number;started:number;turnId:string}|null>(null);
  const reportProof=useRef<{taskId:string|null;started:number}|null>(null);
  activeTaskIdRef.current = activeTaskId;
  const languageRef = useRef<LangId>(language);
  languageRef.current = language;
  const [pendingConfirm, setPendingConfirm] = useState<{
    plan_version?: number;
    supplier: string;
    po_ref: string;
    received: number;
    damaged: number;
    claim_inr: number;
    sentence: string;
  } | null>(null);
  const [generatedReceipt, setGeneratedReceipt] = useState<{
    gr_number: string;
    supplier: string;
    po_ref: string;
    received: number;
    damaged: number;
    claim_inr: number;
    status: string;
    sent_via: string;
    erp_line?: string;
  } | null>(null);
  const [homeMenuOpen,setHomeMenuOpen]=useState(false);
  const [audioBlocked,setAudioBlocked]=useState(false);
  const [busy, setBusy] = useState(false);
  const [applyingCorrection,setApplyingCorrection]=useState(false);

  useEffect(() => {
    if (view === "review" && !pendingConfirm) setView(generatedReceipt ? "receipt" : "phone");
    if (view === "receipt" && !generatedReceipt) setView("phone");
  }, [view, pendingConfirm, generatedReceipt]);

  // Manager Approvals & Analytics
  const [approvals, setApprovals] = useState<any[]>([]);
  const [deliveryFocus,setDeliveryFocus]=useState<string|null>(null);
  const [managerTab, setManagerTab] = useState<"approvals" | "documents" | "analytics">("approvals");
  const [insightsData, setInsightsData] = useState<any | null>(null);
  const [authToken, setAuthToken] = useState<string | null>(() => { try { return sessionStorage.getItem("bolo_worker_token"); } catch { return null; } });
  useEffect(() => { try { if (authToken) sessionStorage.setItem("bolo_worker_token", authToken); } catch { /* Memory-only session. */ } }, [authToken]);
  const [managerToken, setManagerToken] = useState<string | null>(() => {
    try {
      return sessionStorage.getItem("bolo_manager_token");
    } catch {
      return null;
    }
  });
  const [pinRequired, setPinRequired] = useState(false);
  const [pinInput, setPinInput] = useState("");
  const [pinError, setPinError] = useState<string | null>(null);
  useEffect(() => {
    fetch("/api/auth/config")
      .then((r) => (r.ok ? r.json() : null))
      .then((c) => setPinRequired(!!c?.manager_pin_required))
      .catch(() => undefined);
  }, []);
  // Prompts belong to a language and job, never to a previous browser draft.
  const [loadedRoleConfig, setLoadedRoleConfig] = useState<{ language: string; role: string; config: RolePrompts } | null>(null);
  const roleConfig = loadedRoleConfig?.language === language && loadedRoleConfig.role === occupation
    ? loadedRoleConfig.config : fallbackVoicePrompts(language);
  useEffect(() => {
    let cancelled = false;
    fetch(`/api/role-config?role=${encodeURIComponent(occupation)}&language=${encodeURIComponent(language)}`)
      .then(async response => {
        if (!response.ok) return;
        const config = await response.json();
        if (!cancelled) setLoadedRoleConfig({ language, role: occupation, config });
      }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [occupation, language]);

  // Live Camera Capture (getUserMedia)
  const [cameraTarget, setCameraTarget] = useState<"challan" | "damage" | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const challanRef = useRef<HTMLInputElement | null>(null);
  const damageRef = useRef<HTMLInputElement | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const [approvalQuery, setApprovalQuery] = useState("");
  const [approvalStatus, setApprovalStatus] = useState("pending");
  const [approvalPage, setApprovalPage] = useState(1);
  const [approvalError, setApprovalError] = useState<string | null>(null);
  const [approvalLoading, setApprovalLoading] = useState(false);
  const [selectedApproval,setSelectedApproval]=useState<string|null>(null);
  const [decisionBusy, setDecisionBusy] = useState<string | null>(null);
  const [taskStatus, setTaskStatus] = useState("");
  const filteredApprovals = filterApprovals(approvals, approvalQuery, approvalStatus);
  const pageCount = Math.max(1, Math.ceil(filteredApprovals.length / 10));
  const currentApprovalPage = Math.min(approvalPage, pageCount);
  const visibleApprovals = filteredApprovals.slice((currentApprovalPage - 1) * 10, currentApprovalPage * 10);
  useEffect(() => setApprovalPage(1), [approvalQuery, approvalStatus]);

  useEffect(() => {
    if (!selectedOrg?.id) return;
    // Verified session identity is authoritative. An empty directory/search result must
    // not clear an authenticated worker's profile or restart their onboarding.
    if (getIdentity()?.tenant_id === selectedOrg.id) return;
    let cancelled = false;
    fetch("/api/orgs/lookup").then(response => response.ok ? response.json() : null).then(rows => {
      if (cancelled || !Array.isArray(rows) || rows.some((row: any) => row.id === selectedOrg.id)) return;
      // An old fixture profile is not a real registered workspace. Keep database records intact.
      setSelectedOrg(null); setWorkerName(""); setMessages([]); setChallan(null); setImageAnalysis(null);
      setPendingConfirm(null); setGeneratedReceipt(null); setActiveTaskId(null);
      workerView.current = "onboard"; saveWorkerView("onboard");
      if (page === "worker") setView("onboard");
    }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [selectedOrg?.id]);

  async function refreshApprovals() {
    if (getMembership()?.access_role === "employee") { setApprovals([]); return; }
    if (getMembership()?.access_role === "employee") return;
    setApprovalLoading(true);
    try {
      const tenant = encodeURIComponent(selectedOrg?.id || "workspace");
      const response = await fetch(`/api/approvals?tenant_id=${tenant}`);
      if (!response.ok) throw new Error("Unable to load approvals. Please retry.");
      setApprovals(await response.json());
      setApprovalError(null);
      const insights = await fetch(`/api/insights/query?tenant_id=${tenant}`);
      if (insights.ok) setInsightsData(await insights.json());
    } catch (error) { setApprovalError(error instanceof Error ? error.message : "Unable to connect. Please retry."); }
    finally { setApprovalLoading(false); }
  }

  useEffect(() => {
    let cancelled = false;
    const sync = async () => {
      if (!activeTaskId) { setTaskStatus(""); return; }
      try {
        const response = await fetch(`/api/tasks?tenant_id=${encodeURIComponent(selectedOrg?.id || "workspace")}`);
        if (!response.ok || cancelled) return;
        const tasks = await response.json();
        const task = tasks.find((row: any) => (row.id || row.task_id) === activeTaskId);
        if (task && !cancelled) {
          setTaskStatus(task.status);
          if (["done", "failed", "cancelled", "rejected", "awaiting_approval"].includes(task.status)) {
            setPendingConfirm(null);
            setGeneratedReceipt(receipt => receipt ? { ...receipt, gr_number: task.gr_number || receipt.gr_number, status: statusLabel(task.status), sent_via: task.status === "done" ? "Saved to Bolo ERP; claim drafts are not sent" : receipt.sent_via } : ["done","awaiting_approval"].includes(task.status) ? {gr_number:task.gr_number || "",supplier:task.entities.supplier,po_ref:task.entities.po_ref || "",received:task.entities.cartons_received,damaged:task.entities.cartons_damaged,claim_inr:task.claim_inr,status:statusLabel(task.status),sent_via:task.status==="done"?"Saved to Bolo ERP; claim drafts are not sent":"Awaiting manager review"} : receipt);
          }
        }
      } catch { /* The connection status provides retry guidance; keep the saved draft. */ }
    };
    sync();
    const timer = window.setInterval(sync, 8000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [activeTaskId, selectedOrg?.id]);

  useEffect(() => {
    refreshApprovals();
    const timer = window.setInterval(refreshApprovals, 15000);
    return () => window.clearInterval(timer);
  }, [selectedOrg?.id]);

  useEffect(() => {
    onContext?.({ worker: view === "onboard" ? "" : workerName, organization: view === "onboard" ? "" : selectedOrg?.name || "", managerSignedIn: !!managerToken,
      pending: approvals.filter(row => row.status === "pending").length, taskId: view === "onboard" ? null : activeTaskId,
      taskStatus: pendingConfirm ? "Review required" : taskStatus ? statusLabel(taskStatus) : generatedReceipt?.status || (activeTaskId ? "Task submitted" : "No active task"), connected: liveState.connected });
  }, [view, workerName, selectedOrg?.name, managerToken, approvals, activeTaskId, taskStatus, pendingConfirm, generatedReceipt, liveState.connected, onContext]);

  async function openLiveCamera(target: "challan" | "damage") {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      streamRef.current = stream;
      setCameraTarget(target);
      setTimeout(() => {
        if (videoRef.current) videoRef.current.srcObject = stream;
      }, 50);
    } catch {
      // Fallback to file picker if camera permission denied or unavailable
      if (target === "challan") challanRef.current?.click();
      else damageRef.current?.click();
    }
  }

  function closeLiveCamera() {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setCameraTarget(null);
  }

  function captureCameraFrame() {
    if (!videoRef.current || !cameraTarget) return;
    const canvas = document.createElement("canvas");
    canvas.width = videoRef.current.videoWidth || 640;
    canvas.height = videoRef.current.videoHeight || 480;
    canvas.getContext("2d")?.drawImage(videoRef.current, 0, 0);
    const target = cameraTarget;
    closeLiveCamera();
    canvas.toBlob((blob) => {
      if (blob) {
        uploadPhoto(new File([blob], `${target}_capture.jpg`, { type: "image/jpeg" }), target);
      }
    }, "image/jpeg");
  }

  useEffect(() => {
    refreshApprovals();
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/events`);
    ws.onmessage = (ev) => {
      let e: any = null;
      try {
        e = JSON.parse(ev.data);
      } catch {
        return;
      }
      // Only approval-related events change the manager list; transcripts and cursor events stream constantly.
      if (["approval", "task_status", "notification", "plan"].includes(e?.type)) refreshApprovals();
      // The same receipt entered in the company's existing ERP through its web screens.
      if (e?.type === "erp_post" && e.task_id === activeTaskIdRef.current) {
        const trace=confirmationProof.current;
        if(trace && e.status==='posted' && trace.taskId===e.task_id){
          confirmationProof.current=null;
          const end=performance.now();
          const report=reportProof.current;
          void fetch(`/api/tasks/${encodeURIComponent(e.task_id)}/client-proof`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({turn_id:trace.turnId,plan_version:trace.version,milliseconds:Math.round(end-trace.started),report_milliseconds:report&&report.taskId===e.task_id?Math.round(end-report.started):null})}).catch(()=>undefined);
        }
        const line = e.status === "running" ? "Entering in company ERP…" : e.status === "queued" ? "Queued for company ERP…"
          : e.status === "posted" || e.status === "posted_unverified" ? `Company ERP: ${e.external_gr}${e.path === "computer_use" ? " · screen changed, Gemini computer use completed it" : e.path === "learned_skill" ? " · learned skill" : ""}`
          : e.status === "failed" ? "Company ERP entry failed · Bolo record saved, manager can retry" : "";
        if (line) setGeneratedReceipt((r) => (r ? { ...r, erp_line: line } : r));
      }
      // Close the loop for the worker: the manager's decision comes back as a spoken result (SPEC 2A step 7).
      if (e?.type === "task_status" && e.worker_line && e.task_id === activeTaskIdRef.current) {
        setGeneratedReceipt((r) =>
          r
            ? {
                ...r,
                gr_number: e.gr_number || r.gr_number,
                status: e.status === "done" ? "Completed" : e.status === "failed" ? "Failed · Manager notified" : "Rejected",
                sent_via: e.status === "done" ? "Saved to Bolo. External delivery has its own status." : r.sent_via,
              }
            : r
        );
        if (!liveOnRef.current) {
          // In a live conversation Bolo itself speaks this outcome; otherwise show and read it.
          setMessages((prev) => [...prev, { id: `res-${Date.now()}`, role: "assistant", text: e.worker_line }]);
          speakAloud(e.worker_line, languageRef.current);
        }
      }
    };
    return () => ws.close();
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, pendingConfirm]);

  function playMicBeep(on: boolean) {
    try {
      const Ctx = window.AudioContext || (window as any).webkitAudioContext;
      if (!Ctx) return;
      const ctx = new Ctx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(on ? 660 : 520, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(on ? 880 : 380, ctx.currentTime + 0.12);
      gain.gain.setValueAtTime(0.12, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.14);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.15);
    } catch {
      // audio feedback optional
    }
  }

  const liveWsRef = useRef<WebSocket | null>(null);
  const liveAudioCtxRef = useRef<AudioContext | null>(null);
  const liveStreamRef = useRef<MediaStream | null>(null);
  const backupMrRef = useRef<MediaRecorder | null>(null);
  const backupChunksRef = useRef<BlobPart[]>([]);
  const liveDoneRef = useRef<boolean>(false);

  function stopLiveAudio() {
    try {
      liveWsRef.current?.close();
    } catch {
      // ignore
    }
    liveWsRef.current = null;
    try {
      liveAudioCtxRef.current?.close();
    } catch {
      // ignore
    }
    liveAudioCtxRef.current = null;
    try {
      if (backupMrRef.current && backupMrRef.current.state !== "inactive") {
        backupMrRef.current.stop();
      }
    } catch {
      // ignore
    }
    try {
      liveStreamRef.current?.getTracks().forEach((t) => t.stop());
    } catch {
      // ignore
    }
    liveStreamRef.current = null;
    setListening(false);
  }

  async function startMic(onTranscript: (txt: string) => void) {
    unlockPlaybackAudio();
    if (listening) {
      playMicBeep(false);
      liveDoneRef.current = false;
      stopLiveAudio();
      const pending = inputText.trim();
      if (pending) {
        liveDoneRef.current = true;
        setMicHint(null);
        onTranscript(pending);
      }
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      liveStreamRef.current = stream;
      liveDoneRef.current = false;
      backupChunksRef.current = [];

      // Parallel MediaRecorder backup so stopping early or WS hiccup never loses speech
      try {
        const mr = new MediaRecorder(stream);
        backupMrRef.current = mr;
        mr.ondataavailable = (ev) => {
          if (ev.data.size > 0) backupChunksRef.current.push(ev.data);
        };
        mr.onstop = async () => {
          if (liveDoneRef.current || backupChunksRef.current.length === 0) return;
          try {
            const blob = new Blob(backupChunksRef.current, { type: mr.mimeType || "audio/webm" });
            const fd = new FormData();
            fd.append("file", blob, "voice.webm");
            fd.append("language", language);
            const resp = await fetch("/api/transcribe", { method: "POST", body: fd });
            if (resp.ok) {
              const d = await resp.json();
              if (d.text && !liveDoneRef.current) {
                liveDoneRef.current = true;
                setMicHint(null);
                onTranscript(d.text);
              }
            }
          } catch {
            // ignore
          }
        };
        mr.start();
      } catch {
        // MediaRecorder optional if unsupported
      }

      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${window.location.host}/ws/live-audio?language=${encodeURIComponent(language)}`);
      liveWsRef.current = ws;

      let transcriptAcc = "";
      setListening(true);
      setMicHint(null);
      playMicBeep(true);

      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "input_transcript" && msg.text) {
            transcriptAcc += (transcriptAcc && !transcriptAcc.endsWith(" ") ? " " : "") + msg.text;
            setInputText(transcriptAcc.trim());
            if (msg.finished && transcriptAcc.trim()) {
              liveDoneRef.current = true;
              const finalTxt = transcriptAcc.trim();
              playMicBeep(false);
              stopLiveAudio();
              onTranscript(finalTxt);
            }
          } else if (msg.type === "turn_complete" && transcriptAcc.trim()) {
            liveDoneRef.current = true;
            const finalTxt = transcriptAcc.trim();
            playMicBeep(false);
            stopLiveAudio();
            onTranscript(finalTxt);
          } else if (msg.type === "error") {
            stopLiveAudio();
          }
        } catch {
          // ignore non-json
        }
      };

      ws.onerror = () => {
        stopLiveAudio();
      };

      ws.onopen = async () => {
        const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
        const ctx = new AudioCtx();
        if (ctx.state === "suspended") await ctx.resume();
        liveAudioCtxRef.current = ctx;
        const source = ctx.createMediaStreamSource(stream);
        const proc = ctx.createScriptProcessor(4096, 1, 1);
        const inRate = ctx.sampleRate;
        const targetRate = 16000;

        proc.onaudioprocess = (e) => {
          if (ws.readyState !== WebSocket.OPEN) return;
          const input = e.inputBuffer.getChannelData(0);
          const ratio = inRate / targetRate;
          const outLen = Math.floor(input.length / ratio);
          const pcm16 = new Int16Array(outLen);
          for (let i = 0; i < outLen; i++) {
            const s = Math.max(-1, Math.min(1, input[Math.floor(i * ratio)]));
            pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
          }
          const bytes = new Uint8Array(pcm16.buffer);
          let bin = "";
          for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
          ws.send(JSON.stringify({ type: "audio_pcm16", data: btoa(bin) }));
        };

        source.connect(proc);
        proc.connect(ctx.destination);
      };
    } catch {
      stopLiveAudio();
      setMicHint("Microphone permission denied. Allow mic in browser.");
    }
  }

  const languageState = language;
  const occupationState = occupation;
  const selectedOrgState = selectedOrg;

  async function finishOnboarding(preset?: { name: string; lang: LangId; occ: string; org: any }) {
    const member = getMembership();
    if (member && preset) preset = { ...preset, occ: member.job_role, org: getIdentity()!.organization };
    agentRef.current?.stop();
    agentRef.current = null;
    if (!preset) unlockPlaybackAudio();
    const name = preset?.name || workerName.trim() || "Worker";
    const language = preset?.lang || languageState;
    const occupation = preset?.occ || occupationState;
    const selectedOrg = preset?.org || selectedOrgState;
    if (preset) {
      setLanguage(preset.lang);
      setOccupation(preset.occ);
      setSelectedOrg(preset.org);
    }
    setWorkerName(name);
    if (member) { await identityAPI("profile", { name, language }, "PATCH");updateMemberProfile({name,language}); }
    setChallan(null);
    setDamagePhotoUrl(null);
    setPendingConfirm(null);
    try {
      const tokResp = getIdentity() ? null : await fetch("/api/auth/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subject: name, tenant_id: selectedOrg?.id || "workspace", role: "worker" }),
      });
      if (tokResp?.ok) {
        const t = await tokResp.json();
        setAuthToken(t.access_token);
      }
    } catch {
      // optional auth token
    }
    let activeCfg = fallbackVoicePrompts(language);
    try {
      const cfgResp = await fetch(`/api/role-config?role=${encodeURIComponent(occupation)}&language=${encodeURIComponent(language)}`);
      if (cfgResp.ok) {
        activeCfg = await cfgResp.json();
        setLoadedRoleConfig({ language, role: occupation, config: activeCfg });
      }
    } catch {
      // use default
    }
    // Bolo greets the worker inside the live conversation (agent_ready), so no separate text-to-speech call here.
    greetingRef.current = deliveryGreeting(language, name);
    setMessages([]);
    setView("phone");
  }

  // Public demo only: upload the fictional sample invoice + LR through the same path as a real photo.
  async function useSampleChallan() {
    try {
      const response = await fetch("/demo/sample-challan.png");
      if (!response.ok) throw Error();
      await uploadPhoto(new File([await response.blob()], "sample-challan.png", { type: "image/png" }), "challan");
    } catch {
      setMessages(previous=>[...previous,{id:`sample-error-${Date.now()}`,role:"assistant",text:workerReply[language].error}]);
    }
  }

  async function uploadPhoto(file: File, kind: "challan" | "damage") {
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const endpoint = kind === "challan" ? "/api/challan/upload" : "/api/damage/upload";
      const resp = await fetch(`${endpoint}?session_id=${encodeURIComponent(liveSessionId.current)}&tenant_id=${encodeURIComponent(selectedOrg?.id || "workspace")}&language=${encodeURIComponent(language)}`, { method: "POST", body: fd });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({}));
        throw new Error(errBody.detail || `Upload rejected (${resp.status})`);
      }
      if (liveOnRef.current) {
        // In a live conversation the gateway hands the photo to Bolo, who talks about it; just show the image.
        const data = await resp.json();
        if (data.invalidated_task_id) { setPendingConfirm(null);setActiveTaskId(null);setGeneratedReceipt(null); }
        if (kind === "challan" && data.is_valid_document) { setChallan(data); setCountReceived(null); setCountDamaged(0); setShowCounter(false); }
        else if (data.document_type === "goods") setDamagePhotoUrl(data.image_url);
        setImageAnalysis(data);
        setMessages((prev) => [
          ...prev,
          { id: `u-${Date.now()}`, role: "worker", text: data.document_type === "goods" ? workerReply[language].damage : workerReply[language].challan, imageUrl: data.image_url },
        ]);
        return;
      }
      const data = await resp.json();
      if (data.invalidated_task_id) { setPendingConfirm(null);setActiveTaskId(null);setGeneratedReceipt(null); }
      setImageAnalysis(data);
      if (!data.is_valid_document && kind === "challan") {
        setMessages(previous => [...previous, { id: `image-${Date.now()}`, role: "assistant", text: data.summary, imageUrl: data.image_url }]);
        return;
      }
      if (kind === "challan") {
        setChallan(data);
        setCountReceived(null);
        setCountDamaged(0);
        setShowCounter(false);
        const itemSummary = Array.isArray(data.items) && data.items.length > 0
          ? data.items.map((it: any) => it.description || "").filter(Boolean).join(", ")
          : "";
        const details = [
          `${docLabels[0]}:`,
          `• ${docLabels[1]}: ${data.supplier || "—"}`,
          data.challan_no ? `• ${docLabels[2]}: ${data.challan_no}` : null,
          data.po_ref ? `• ${docLabels[3]}: ${data.po_ref}` : null,
          data.buyer ? `• ${docLabels[4]}: ${data.buyer}${data.location ? ` (${data.location})` : ""}` : null,
          data.vehicle_no ? `• ${docLabels[5]}: ${data.vehicle_no}${data.transport_mode ? ` (${data.transport_mode})` : ""}` : null,
          itemSummary ? `• ${docLabels[6]}: ${itemSummary}` : null,
          `• ${docLabels[7]}: ${data.invoice_qty} ${roleConfig.unit_label}`,
          data.total_amount ? `• ${docLabels[8]}: ${data.total_amount}` : null,
        ].filter(Boolean).join("\n");
        const askUnload = roleConfig.ask_work;
        setMessages((prev) => [
          ...prev,
          { id: `u-${Date.now()}`, role: "worker", text: workerReply[language].challan, imageUrl: data.image_url },
          { id: `a1-${Date.now()}`, role: "assistant", text: details },
          { id: `a2-${Date.now()}`, role: "assistant", text: askUnload },
        ]);
        speakAloud(askUnload, language);
      } else {
        if (!pendingConfirm) {
          const msg = challan
            ? roleConfig.ask_work
            : roleConfig.ask_doc.replace("{name}", workerName);
          setMessages((prev) => [...prev, { id: `err-${Date.now()}`, role: "assistant", text: msg }]);
          speakAloud(msg, language);
          return;
        }
        setDamagePhotoUrl(data.image_url);
        setMessages((prev) => [
          ...prev,
          { id: `u-${Date.now()}`, role: "worker", text: workerReply[language].damage, imageUrl: data.image_url },
          { id: `a-${Date.now()}`, role: "assistant", text: workerReply[language].updated },
        ]);
        // Re-submit task with the real damage_photo_url attached if task exists
        const taskResp = await fetch("/api/tasks", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            tenant_id: selectedOrg?.id || "workspace",
            utterance_summary: `${pendingConfirm.supplier} ${pendingConfirm.received} received, ${pendingConfirm.damaged} damaged`,
            supplier: pendingConfirm.supplier,
            cartons_received: pendingConfirm.received,
            cartons_damaged: pendingConfirm.damaged,
            po_ref: pendingConfirm.po_ref === "N/A" ? null : pendingConfirm.po_ref,
            language,
            damage_photo_url: data.image_url,
          }),
        });
        if (taskResp.ok) {
          const tdata = await taskResp.json();
          if (tdata.task_id) setActiveTaskId(tdata.task_id);
        }
        setView("phone");
      }
      } catch (err: any) {
      const errMsg = workerReply[language].error;
      setMessages((prev) => [
        ...prev,
        { id: `err-${Date.now()}`, role: "assistant", text: errMsg },
      ]);
      speakAloud(errMsg, language);
    } finally {
      setBusy(false);
    }
  }

  // ---------------- Real-time voice agent (Gemini Live) ----------------
  function appendAgentText(role: "worker" | "assistant", text: string) {
    const idRef = role === "worker" ? curWorkerMsg : curBotMsg;
    const otherRef = role === "worker" ? curBotMsg : curWorkerMsg;
    otherRef.current = null;
    if (!idRef.current) {
      const id = `${role}-live-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      idRef.current = id;
      const correction = role === "assistant" ? pendingChip.current || undefined : undefined;
      if (correction) pendingChip.current = null;
      setMessages((prev) => [...(role === "assistant" ? prev.filter(message=>!message.id.startsWith("welcome-sess-")) : prev), { id, role, text: text.trimStart(), correction }]);
    } else {
      const id = idRef.current;
      setMessages((prev) => prev.map((m) => (m.id === id ? { ...m, text: m.text + text } : m)));
    }
  }

  function onAgentEvent(e: AgentEvent) {
    if(e.type==="audio_blocked")setAudioBlocked(true);
    if(e.type==="audio_unlocked")setAudioBlocked(false);
    if(e.type==='tool_call' && e.name==='apply_correction')setApplyingCorrection(true);
    if(e.type==='task_update' || e.type==='tool_result' && e.name==='apply_correction' || ['error','closed','reconnecting'].includes(e.type))setApplyingCorrection(false);
    if (e.type === "latency" && e.input_kind==='audio' && typeof e.last_ms === "number") setVoiceLatency({last:e.last_ms,p50:e.p50_ms,count:e.count});
    switch (e.type) {
      case 'tool_call':
        if(e.name==='submit_task' && !activeTaskIdRef.current && !reportProof.current && typeof e.client_speech_end_ms==='number' && performance.now()-e.client_speech_end_ms<30000)reportProof.current={taskId:null,started:e.client_speech_end_ms};
        if(e.name==='confirm' && e.args?.decision==='yes' && activeTaskIdRef.current && pendingConfirm?.plan_version && typeof e.client_speech_end_ms==='number' && performance.now()-e.client_speech_end_ms<30000){
          confirmationProof.current={taskId:activeTaskIdRef.current,version:pendingConfirm.plan_version,started:e.client_speech_end_ms,turnId:crypto.randomUUID()};
        }
        break;
      case "preview_invalidated":
        setPendingConfirm(null); setGeneratedReceipt(null); setTaskStatus("awaiting_confirm");
        if (e.task_id === activeTaskId) setActiveTaskId(null);
        break;
      case "input_transcript":
        appendAgentText("worker", e.text);
        break;
      case "output_transcript":
        appendAgentText("assistant", e.text);
        break;
      case "turn_complete":
        curWorkerMsg.current = null;
        curBotMsg.current = null;
        break;
      case "task_update": {
        const rb = e.read_back || {};
        if(reportProof.current && !reportProof.current.taskId)reportProof.current.taskId=e.task_id;
        setActiveTaskId(e.task_id);
        setPendingConfirm({
          plan_version: rb.plan_version,
          supplier: rb.supplier,
          po_ref: rb.po_ref || challan?.po_ref || "N/A",
          received: rb.cartons_received,
          damaged: rb.cartons_damaged,
          claim_inr: rb.claim_inr,
          sentence: rb.sentence,
        });
        if (e.correction) {
          const label = e.correction.field === "cartons_received" ? "Cartons" : e.correction.field === "cartons_damaged" ? "Damaged" : e.correction.field;
          pendingChip.current = `${label} → ${e.correction.new_value}`;
          setLastCorrection({ line: pendingChip.current, at: Date.now() });
        }
        break;
      }
      case "task_result": {
        if (e.status === "awaiting_approval" || e.status === "done") {
          setPendingConfirm(null);
          setGeneratedReceipt((prev) => ({
            gr_number: e.gr_number || prev?.gr_number || "",
            supplier: pendingConfirm?.supplier || prev?.supplier || "",
            po_ref: pendingConfirm?.po_ref || "N/A",
            received: pendingConfirm?.received ?? 0,
            damaged: pendingConfirm?.damaged ?? 0,
            claim_inr: pendingConfirm?.claim_inr ?? 0,
            status: e.status === "awaiting_approval" ? "Pending Manager Approval" : "Completed",
            sent_via: e.status === "awaiting_approval" ? "Awaiting manager review" : "Saved to Bolo ERP; claim draft remains unsent",
          }));
          setMessages((prev) => [
            ...prev,
            {
              id: `rcpt-${Date.now()}`,
              role: "assistant",
              text: e.status === "awaiting_approval" ? workerReply[language].pending(e.gr_number || "") : workerReply[language].done(e.gr_number || ""),
            },
          ]);
        }
        break;
      }
      case "barge_in":
      case "interrupted":
        curBotMsg.current = null;
        break;
      case "error":
        setMicHint(null);
        break;
      case "agent_ready":
        setMicHint(null);
        if (onboardingMicHandoff.current) {
          onboardingMicHandoff.current = false;
          agentRef.current?.enableMic();
        }
        if (activeTaskId) agentRef.current?.sendContext(`The worker has an existing task ${activeTaskId}. Ask what they need. Do not create or confirm another task automatically; get explicit confirmation for changes.`);
        if (resumeVoiceContextRef.current) {
          agentRef.current?.sendContext(resumeVoiceContextRef.current);
          resumeVoiceContextRef.current=null;greetingRef.current=null;
        } else if (greetingRef.current) {
          agentRef.current?.sendContext(
            `Speak only in ${languageRef.current}, starting with the very first word. Say this greeting without an English introduction: ${greetingRef.current}`
          );
          greetingRef.current = null;
        }
        break;
      case "closed":
        if (resettingEntry.current) break;
        setLiveOn(false);
        break;
      case "new_entry_requested":
        void startNewEntry();
        break;
      case "reconnecting":
        setMicHint(localizedVoice.connecting);
        break;
      case "agent_ready_resumed":
        break;
      case "missed_reply":
        agentRef.current?.sendContext("The human just opened this phone and did not hear what you said while it was off screen. Repeat that message now in their preferred language, briefly and completely, including any question you asked, such as the proof of delivery remarks and whether they accept. Do not mention that the screen was closed.");
        break;
      case "mic_unavailable":
        setMicBlocked(true);
        setMicHint(null);
        break;
    }
  }

  // On the /demo console the parent says which phone is on screen; the others stay muted.
  const offScreenRef = useRef(window.parent !== window && !!window.frameElement?.closest("[hidden]"));
  const [phoneVisible,setPhoneVisible] = useState(!offScreenRef.current && !document.hidden);
  useEffect(() => {
    const onMsg = (e: MessageEvent) => {
      if (e.source !== window.parent || e.origin !== window.location.origin) return;
      if(e.data?.type === "bolo-demo-reset-error") {
        resettingEntry.current=false;setBusy(false);setLiveOn(false);
        setMessages(previous=>[...previous,{id:`reset-error-${Date.now()}`,role:"assistant",text:workerReply[languageRef.current].error}]);
        return;
      }
      if (e.data?.type === "bolo-demo-language" && Object.hasOwn(voiceCopy,e.data.language)) { setLanguage(e.data.language); return; }
      if (e.data?.type !== "bolo-demo-visible") return;
      offScreenRef.current = !e.data.visible;
      setPhoneVisible(!offScreenRef.current && !document.hidden);
      agentRef.current?.setBackground(offScreenRef.current || document.hidden);
      if (offScreenRef.current) stopLiveAudio();
    };
    const onVisibility = () => { setPhoneVisible(!offScreenRef.current && !document.hidden); agentRef.current?.setBackground(offScreenRef.current || document.hidden); if(document.hidden) stopLiveAudio(); };
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("message", onMsg);
    if (window.parent !== window) window.parent.postMessage({ type: "bolo-demo-hello" }, window.location.origin);
    return () => { window.removeEventListener("message", onMsg); document.removeEventListener("visibilitychange", onVisibility); };
  }, []);

  function ensureAgent(): LiveAgent {
    if (agentRef.current) {
      if (!agentRef.current.isConnected) agentRef.current.connect();
      return agentRef.current;
    }
    const agent = new LiveAgent({
      language,
      worker: workerName || "Worker",
      tenantId: selectedOrg?.id || "workspace",
      sessionId: liveSessionId.current,
      ui: new URLSearchParams(window.location.search).get("ui") || undefined,
      onEvent: (ev) => {if(agentRef.current===agent)onAgentEventRef.current(ev);},
      onState: (st) => {if(agentRef.current!==agent)return;setLiveState(st);if(st.listening)setMicBlocked(false);},
    });
    agentRef.current = agent;
    if (offScreenRef.current) agent.setBackground(true);
    agent.connect();
    return agent;
  }

  const agentLanguage=useRef(language);
  // Open the live session as soon as the worker phone is on screen, so it is ready before the first word.
  useEffect(() => {
    if (view !== "phone" || !selectedOrg || !demoRoleMatches || !phoneVisible) return;
    stopLiveAudio();
    if(agentLanguage.current!==language){
      curBotMsg.current=null;curWorkerMsg.current=null;
      const conversation=clearOpeningGreetings(messages);
      setMessages(conversation);
      if(conversation.length || challan || activeTaskId){greetingRef.current=null;resumeVoiceContextRef.current=`The human changed the preferred language to ${language}. Continue the current workflow in that language, as Bolo. Do not greet again, restart profile setup or ask for facts already supplied. Check the saved workflow state and ask only the next relevant question.`;}
      else {resumeVoiceContextRef.current=null;greetingRef.current=deliveryGreeting(language,workerName);}
    }
    const switching=agentLanguage.current!==language;
    agentLanguage.current=language;
    if (!activeTaskId && !challan && !messages.length && !greetingRef.current) greetingRef.current=deliveryGreeting(language, workerName);
    let active = true;
    const begin = async () => {
      if (getMembership()?.job_role !== "Driver" && !activeTaskId && !challan && !messages.length) {
        try {
          const response = await fetch('/api/arrivals?scope=open');
          const waiting = response.ok ? await response.json() : [];
          if (active && waiting.length) greetingRef.current = dockGreeting(language,Boolean(waiting[0].document_id));
        } catch { /* The saved profile still permits a normal new-delivery greeting. */ }
      }
      if(getMembership()?.job_role === 'Driver' && !activeTaskId && !challan && !messages.length){
        try{
          const response=await fetch('/api/arrivals?scope=mine');
          const rows=response.ok?await response.json():[];
          const current=rows.find((row:{status:string})=>['at_dock','unloaded','disputed'].includes(row.status)) || rows[0];
          if(active&&current)greetingRef.current=driverStatusGreeting(language,current.status)||greetingRef.current;
        }catch{ /* Keep the ordinary greeting if saved delivery status is unavailable. */ }
      }
      if (!active) return;
      if (switching && agentRef.current) void agentRef.current.switchLanguage(language);
      else ensureAgent();
      setLiveOn(true);
    };
    void begin();
    return () => { active = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, selectedOrg?.id, language, demoRoleMatches, phoneVisible]);

  useEffect(
    () => () => {
      agentRef.current?.stop();
      agentRef.current = null;
    },
    []
  );

  async function toggleLive() {
    const agent = ensureAgent();
    window.speechSynthesis?.cancel();
    setLiveOn(true);
    if (agent.micOn) agent.disableMic();
    else await agent.enableMic();
  }

  onAgentEventRef.current = onAgentEvent;

  async function handleWorkerUtterance(text: string) {
    const clean = text.trim();
    if (!clean) return;
    if(liveOnRef.current && agentRef.current && !liveState.connected){setInputText(clean);setMicHint(localizedVoice.connecting);return;}
    setInputText("");
    if (liveOnRef.current && agentRef.current) {
      curBotMsg.current = null;
      setMessages((prev) => [...prev, { id: `w-${Date.now()}`, role: "worker", text: clean }]);
      agentRef.current.sendText(clean);
      return;
    }
    setMessages((prev) => [...prev, { id: `w-${Date.now()}`, role: "worker", text: clean }]);

    // While a task awaits read-back, a follow-up is a correction, a confirmation, a cancel, or a new statement.
    if (pendingConfirm && activeTaskId) {
      setBusy(true);
      let followup: { kind: string; changes: { field: string; new_value: any; old_value: any }[]; heard_as: string } | null = null;
      try {
        const fr = await fetch("/api/interpret-followup", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: clean,
            language,
            role: occupation,
            tenant_id: selectedOrg?.id || "workspace",
            current: {
              supplier: pendingConfirm.supplier,
              cartons_received: pendingConfirm.received,
              cartons_damaged: pendingConfirm.damaged,
              po_ref: pendingConfirm.po_ref,
            },
          }),
        });
        if (fr.ok) followup = await fr.json();
      } catch {
        followup = null;
      }
      setBusy(false);
      if (followup?.kind === "confirm") {
        await confirmReceipt();
        return;
      }
      if (followup?.kind === "cancel") {
        await fetch(`/api/tasks/${activeTaskId}/confirm`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tenant_id: selectedOrg?.id || "workspace", decision: "no", plan_version: pendingConfirm.plan_version }),
        });
        setPendingConfirm(null);
        setActiveTaskId(null);
        const msg = workerReply[language].cancelled;
        setMessages((prev) => [...prev, { id: `a-${Date.now()}`, role: "assistant", text: msg }]);
        speakAloud(msg, language);
        return;
      }
      if (followup?.kind === "correction" && followup.changes.length > 0) {
        setBusy(true);
        let readBack: any = null;
        for (const ch of followup.changes) {
          const cr = await fetch(`/api/tasks/${activeTaskId}/correction`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              tenant_id: selectedOrg?.id || "workspace",
              field: ch.field,
              new_value: ch.new_value,
              heard_as: followup.heard_as,
            }),
          });
          if (cr.ok) readBack = (await cr.json()).read_back;
        }
        setBusy(false);
        if (readBack) {
          const labels: Record<string, string> = {
            cartons_received: roleConfig.unit_label || "Cartons",
            cartons_damaged: "Damaged",
            supplier: "Supplier",
            po_ref: "PO",
          };
          const changeLine = followup.changes
            .map((c) => `${labels[c.field] || c.field} ${c.old_value} → ${c.new_value}`)
            .join(", ");
          setPendingConfirm({
            ...pendingConfirm,
            plan_version: readBack.plan_version,
            supplier: readBack.supplier,
            received: readBack.cartons_received,
            damaged: readBack.cartons_damaged,
            claim_inr: readBack.claim_inr,
            sentence: readBack.sentence,
          });
          setLastCorrection({ line: changeLine, at: Date.now() });
          const msg = `${workerReply[language].updated} ${readBack.sentence}`;
          setMessages((prev) => [...prev, { id: `a-${Date.now()}`, role: "assistant", text: msg, correction: changeLine }]);
          speakAloud(readBack.sentence, language);
          return;
        }
      }
    }

    setBusy(true);
    const parsedResp = await fetch("/api/parse-utterance", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: clean,
        language,
        role: occupation,
        tenant_id: selectedOrg?.id || "workspace",
        challan_supplier: challan?.supplier ?? null,
        challan_po_ref: challan?.po_ref ?? null,
        session_id: liveSessionId.current,
        challan_qty: challan?.invoice_qty ?? null,
      }),
    });
    if (!parsedResp.ok) {
      const errBody = await parsedResp.json().catch(() => ({}));
      const msg = parsedResp.status === 400 ? workerReply[language].blocked : workerReply[language].error;
      setMessages((prev) => [...prev, { id: `sec-${Date.now()}`, role: "assistant", text: msg }]);
      speakAloud(msg, language);
      setBusy(false);
      return;
    }
    const parsed = await parsedResp.json();
    if (Number.isInteger(parsed.cartons_received)) setCountReceived(parsed.cartons_received);
    if (Number.isInteger(parsed.cartons_damaged)) setCountDamaged(parsed.cartons_damaged);
    if (parsed.answer && parsed.cartons_received == null && parsed.cartons_damaged == null) {
      setMessages(previous => [...previous, { id: `answer-${Date.now()}`, role: "assistant", text: parsed.answer }]);
      speakAloud(parsed.answer, language);
      setBusy(false);
      return;
    }

    const taskResp = await fetch("/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tenant_id: selectedOrg?.id || "workspace",
        session_id: liveSessionId.current,
        utterance_summary: clean,
        supplier: parsed.supplier || challan?.supplier || "",
        cartons_received: parsed.cartons_received,
        cartons_damaged: parsed.cartons_damaged,
        operational_details: parsed.operational_details,
        items: parsed.items,
        po_ref: parsed.po_ref || challan?.po_ref || null,
        language,
        confidence: { supplier: parsed.confidence || 0.94 },
      }),
    });
    const data = await taskResp.json();
    if (!taskResp.ok || data.needs_clarification) {
      const question = data.question || workerReply[language].error;
      setMessages(previous => [...previous, { id: `clarify-${Date.now()}`, role: "assistant", text: question }]);
      speakAloud(question, language);
      setBusy(false);
      return;
    }
    setActiveTaskId(data.task_id);
    const sentence =
      data.read_back?.sentence ||
      `${parsed.supplier}: ${parsed.cartons_received} received, ${parsed.cartons_damaged} damaged. Confirm?`;

    setPendingConfirm({
      plan_version: data.read_back?.plan_version,
      supplier: data.read_back?.supplier || parsed.supplier || challan?.supplier || "",
      po_ref: parsed.po_ref || challan?.po_ref || "N/A",
      received: data.read_back?.cartons_received,
      damaged: data.read_back?.cartons_damaged,
      claim_inr: data.read_back?.claim_inr ?? 0,
      sentence,
    });
    const photoPrompt = data.read_back.cartons_damaged > 0 ? roleConfig.ask_photo_damaged : roleConfig.ask_photo_ok;
    setMessages((prev) => [...prev, { id: `a-${Date.now()}`, role: "assistant", text: photoPrompt }]);
    speakAloud(photoPrompt, language);
    setBusy(false);
  }

  async function startNewEntry() {
    if (resettingEntry.current) return;
    resettingEntry.current=true;
    setBusy(true);
    if(window.parent!==window && window.name.startsWith("bolo-demo-")) {
      // All role screens belong to one demo delivery, so reset them together.
      const previous=agentRef.current;agentRef.current=null;previous?.stop();
      stopLiveAudio();
      window.parent.postMessage({type:"bolo-demo-new-delivery"},location.origin);
      return;
    }
    const next=`sess-${crypto.randomUUID()}`;
    const resumeVoice=liveOnRef.current;
    const previousAgent=agentRef.current;
    const resumeMic=previousAgent?.micOn || false;
    // Detach callbacks before closing the old socket; late captions cannot restore the old entry.
    agentRef.current=null;
    previousAgent?.stop();
    setInputText("");
    pendingChip.current=null;
    stopLiveAudio();
    try {
      if (getIdentity()) {
        const response=await fetch("/api/workflows/reset",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({session_id:liveSessionId.current,next_session_id:next}),signal:AbortSignal.timeout(10000)});
        if (!response.ok) throw new Error("Could not close the previous entry.");
      }
      setEntryStartedAt(Date.now()/1000);
      liveSessionId.current=next;setSavedSessionId(next);
      reportProof.current=null;confirmationProof.current=null;activeTaskIdRef.current=null;setActiveTaskId(null);setTaskStatus("");
      setGeneratedReceipt(null);setPendingConfirm(null);setChallan(null);setImageAnalysis(null);setDamagePhotoUrl(null);
      setCountReceived(null);setCountDamaged(0);setShowCounter(false);setLastCorrection(null);
      curWorkerMsg.current=null;curBotMsg.current=null;
      setMessages([]);
      resumeVoiceContextRef.current=null;
      setApplyingCorrection(false);
      setMicHint(null);
      const greeting=deliveryGreeting(language, workerName);
      // A reset must be visibly complete even when microphone playback is paused.
      setMessages([{id:`welcome-${next}`,role:"assistant",text:greeting}]);
      greetingRef.current=greeting;
      onboardingMicHandoff.current=resumeMic;
      setView("phone");
      if (resumeVoice) ensureAgent();
      setLiveOn(resumeVoice);
    } catch {
      setLiveOn(false);
      setMessages(previous=>[...previous,{id:`reset-error-${Date.now()}`,role:"assistant",text:workerReply[language].error}]);
    }
    finally {resettingEntry.current=false;setBusy(false);}
  }

  async function confirmReceipt() {
    if (!activeTaskId || !pendingConfirm) return;
    setBusy(true);
    try {
      const resp = await fetch(`/api/tasks/${activeTaskId}/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tenant_id: selectedOrg?.id || "workspace",
          decision: "yes",
          plan_version: pendingConfirm.plan_version,
          // /demo?ui=v2 renames the ERP field so the jury sees the computer-use recovery live.
          ui_version: new URLSearchParams(window.location.search).get("ui") === "v2" ? "v2" : "v1",
        }),
      });
      if (!resp.ok) {
        if (resp.status === 409 || resp.status === 428) {
          const latest=await fetch(`/api/tasks/${activeTaskId}/read_back?tenant_id=${encodeURIComponent(selectedOrg?.id || "workspace")}`);
          if (latest.ok) {
            const current=await latest.json();
            setPendingConfirm({...pendingConfirm,...current});
            const message=`${workflowReply[language].changed} ${current.sentence}`;
            setMessages(previous=>[...previous,{id:`changed-${Date.now()}`,role:"assistant",text:message}]);
            speakAloud(message,language);setView("phone");return;
          }
        }
        const errBody = await resp.json().catch(() => ({}));
        throw new Error(errBody.detail || `Receipt creation failed (${resp.status})`);
      }
      const data = await resp.json();
      if (data.status === "queued" || data.status === "running") {
        setPendingConfirm(null);setTaskStatus(data.status);setView("phone");
        setMessages(previous=>[...previous,{id:`queued-${Date.now()}`,role:"assistant",text:workflowReply[language].queued}]);
        speakAloud(workflowReply[language].queued,language);return;
      }
      if (data.status === "failed" || data.status === "blocked") {
        const msg =
          data.status === "blocked"
            ? workerReply[language].blocked
            : workerReply[language].failed;
        setMessages((prev) => [...prev, { id: `fail-${Date.now()}`, role: "assistant", text: msg }]);
        speakAloud(msg, language);
        setPendingConfirm(null);
        setView("phone");
        return;
      }
      const erpStep = (data.results || []).find((r: any) => r.app === "erp" && r.output?.gr_number);
      const gr = erpStep?.output?.gr_number || data.gr_number || "";

      const awaiting = data.status === "awaiting_approval";
      setGeneratedReceipt({
        gr_number: gr,
        supplier: pendingConfirm.supplier,
        po_ref: pendingConfirm.po_ref,
        received: pendingConfirm.received,
        damaged: pendingConfirm.damaged,
        claim_inr: pendingConfirm.claim_inr,
        status: awaiting ? "Pending Manager Approval" : "Completed",
        sent_via: awaiting ? "Awaiting manager review" : "Saved to Bolo ERP; claim draft remains unsent",
      });
      setPendingConfirm(null);

      const msg = awaiting
        ? workerReply[language].pending(gr)
        : workerReply[language].done(gr);
      speakAloud(msg, language);
      await refreshApprovals();
      setView("phone");
    } catch (err: any) {
      const errMsg = workerReply[language].error;
      setMessages((prev) => [...prev, { id: `rcpt-err-${Date.now()}`, role: "assistant", text: errMsg }]);
      speakAloud(errMsg, language);
      setView("phone");
    } finally {
      setBusy(false);
    }
  }

  async function managerSignIn() {
    setPinError(null);
    try {
    const resp = await fetch("/api/auth/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ subject: "manager", role: "manager", tenant_id: selectedOrg?.id || "workspace", pin: pinInput }),
    });
    if (!resp.ok) {
      setPinError("Wrong PIN");
      return;
    }
    const t = await resp.json();
    setManagerToken(t.access_token);
    try {
      sessionStorage.setItem("bolo_manager_token", t.access_token);
    } catch {
      /* storage unavailable: token stays in memory */
    }
    setPinInput("");
    } catch { setPinError("Unable to connect. Please try again."); }
  }

  async function decideApproval(id: string, decision: "approved" | "rejected",reason="") {
    if (decisionBusy) return;
    setDecisionBusy(id);
    setApprovalError(null);
    try {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    const token = managerToken || authToken;
    if (token) headers["Authorization"] = `Bearer ${token}`;
    const resp = await fetch(`/api/approvals/${id}/decision`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        tenant_id: selectedOrg?.id || "workspace",
        decision,
        approver: selectedOrg?.approver || "Manager",
        reason: reason || decision,
      }),
    });
    if (resp.status === 401 || resp.status === 403) {
      setManagerToken(null);
      try {
        sessionStorage.removeItem("bolo_manager_token");
      } catch {
        /* ignore */
      }
    }
    if (!resp.ok) throw new Error(resp.status === 401 || resp.status === 403 ? "Your session expired. Sign in again to make a decision." : "The decision could not be saved. Please retry.");
    await refreshApprovals();
    if(decision==="approved"){setDeliveryFocus(approvals.find(row=>row.id===id)?.task_id || null);setManagerTab("documents");}
    } catch (error) { setApprovalError(error instanceof Error ? error.message : "Unable to save the decision. Please retry."); }
    finally { setDecisionBusy(null); }
  }

  const pendingCount = approvals.filter((a) => a.status === "pending").length;
  const phase=workerPhase({status:taskStatus,pending:!!pendingConfirm,receipt:generatedReceipt?.status,document:!!challan});
  const voiceLabel=!liveState.connected?(liveOn?localizedVoice.connecting:localizedVoice.disconnected):liveState.speaking?localizedVoice.speaking:liveState.thinking?ux.thinking:liveState.listening?localizedVoice.listening:ux.paused;

  if (!demoRoleMatches) return <main className="identity-page"><section className="identity-card"><h1>{demoRole === "driver" ? "Driver account required" : "Supervisor account required"}</h1><p>This account has a different job assignment. Sign out of this panel and sign in with the assigned {demoRole === "driver" ? "driver" : "supervisor"} account.</p><AccountMenu /></section></main>;

  if (view === "manager" && liveMember?.access_role === "employee") return <main className="identity-page"><section className="identity-card"><h1>Manager sign-in required</h1><p>This account belongs to an employee. Sign out here and use the manager’s account to review approvals.</p><AccountMenu /></section></main>;

  return (
    <div>
      {!embedded && (<header className="nav-bar">
        <a className="brand-row" href="/" style={{color:"inherit",textDecoration:"none"}}>
          <div className="logo-mark"><IconBolo /></div>
          <span className="brand-name">Bolo</span>
        </a>
        <button className="home-menu-toggle" aria-label="Open navigation" aria-expanded={homeMenuOpen} aria-controls="home-navigation" onClick={()=>setHomeMenuOpen(true)}>☰</button>
        <div className="nav-actions">
          {selectedOrg && (
            <a className="btn-outline" href="/worker">Worker Phone</a>
          )}
          <a className="btn-outline" href="/manager">
            Manager Approvals {pendingCount > 0 ? `(${pendingCount})` : ""}
          </a>
          {view === "home" && (
            <button className="btn-primary" onClick={() => window.location.assign("/worker")}>Get Started</button>
          )}
        </div>
      </header>)}
      {!embedded && <MobileDrawer id="home-navigation" open={homeMenuOpen} onClose={()=>setHomeMenuOpen(false)}><nav className="home-drawer-links" aria-label="Main navigation"><a href="/">Home</a><a href="/demo#driver">Try the demo</a><a href="/worker">Employee workspace</a><a href="/manager">Manager approvals</a><a href="/organization">Organization</a></nav></MobileDrawer>}

      {/* 1. FROSTED GLASS ELEVENLABS-STYLE HOMEPAGE (SCREEN-FITTING & CLEAR) */}
      {view === "home" && (
        <div className="home-ambient">
          <div className="aurora-blob aurora-1" />
          <div className="aurora-blob aurora-2" />
          <div className="aurora-blob aurora-3" />

          <main className="home-container">
            <div>
              <div className="home-kicker">
                <IconSparkles />
                <span>Voice Assistant for Warehouse &amp; Delivery Teams</span>
              </div>
              <h1 className="home-title">
                <span className="home-title-accent">Tell Bolo what arrived.</span>
                <br />
                <span style={{ fontWeight: 500, color: "#52525b" }}>Leave the paperwork to Bolo.</span>
              </h1>
              <p className="home-sub">
                A delivery arrives. Take a photo of the challan and say what you received—in your language.
                Bolo prepares the receipt, flags shortages and damage, and asks you to check before saving.
              </p>
              <div style={{ display: "flex", justifyContent: "center", gap: 10, flexWrap: "wrap" }}>
                <button
                  className="btn-primary"
                  style={{ padding: "11px 24px", fontSize: 13.5, boxShadow: "0 10px 24px rgba(9,9,11,0.18)" }}
                  onClick={() => window.location.assign("/worker")}
                >
                  Start with a delivery
                </button>
                <button
                  className="btn-outline"
                  style={{ padding: "11px 20px", fontSize: 13.5, background: "rgba(255,255,255,0.75)", backdropFilter: "blur(12px)" }}
                  onClick={() => { refreshApprovals(); window.location.assign("/manager"); }}
                >
                  Review manager approvals
                </button>
              </div>
              {/* For judges and demos: every screen of the process in one place. */}
              <a href="/demo" className="home-demo-card">
                <span className="home-demo-dot" />
                <span>
                  <b>Open the live demo console</b>
                  <small>Driver phone · Supervisor phone · Manager approvals · Company ERP · No sign-in</small>
                </span>
                <span aria-hidden="true">→</span>
              </a>
            </div>

            <div className="home-stage-3col">
              {/* Left: Simple 2-step explanation */}
              <div className="frost-float-stack">
                <div className="frost-mini-card">
                  <div style={{ fontSize: 11, color: "#71717a", fontWeight: 700 }}>1. SPEAK &amp; SNAP</div>
                  <div style={{ fontSize: 13.5, fontWeight: 700, margin: "3px 0" }}>Tell Bolo what arrived</div>
                  <div style={{ fontSize: 12, color: "#52525b" }}>
                    Upload the delivery challan. Say how many cartons arrived and what was damaged.
                  </div>
                </div>
                <div className="frost-mini-card">
                  <div style={{ fontSize: 11, color: "#71717a", fontWeight: 700 }}>2. VOICE CONFIRM</div>
                  <div style={{ fontSize: 13.5, fontWeight: 700, margin: "3px 0" }}>Check before saving</div>
                  <div style={{ fontSize: 12, color: "#52525b" }}>
                    Bolo reads back the quantities and claim amount. Correct anything, then confirm.
                  </div>
                </div>
              </div>

              {/* Center: Realistic iPhone hardware peek */}
              <div className="iphone-hardware-wrap">
                <div className="iphone-btn-left-1" />
                <div className="iphone-btn-left-2" />
                <div className="iphone-btn-left-3" />
                <div className="iphone-btn-right" />
                <div className="hero-iphone-peek" role="button" tabIndex={0} onKeyDown={event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); window.location.assign("/worker"); } } } onClick={() => window.location.assign("/worker")}>
                  <div style={{ width: "100%", display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 11, fontWeight: 700, marginBottom: 8 }}>
                    <span>9:41</span>
                    <div className="dynamic-island" style={{ width: 80, height: 20 }}>
                      <div className="island-lens" />
                    </div>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                      <svg width="13" height="10" viewBox="0 0 14 10" fill="currentColor"><rect x="0" y="6" width="2.2" height="4" rx="0.5"/><rect x="3.5" y="4" width="2.2" height="6" rx="0.5"/><rect x="7" y="2" width="2.2" height="8" rx="0.5"/><rect x="10.5" y="0" width="2.2" height="10" rx="0.5"/></svg>
                      <svg width="18" height="10" viewBox="0 0 20 10" fill="none" stroke="currentColor" strokeWidth="1.2"><rect x="0.8" y="1" width="16" height="8" rx="2"/><rect x="2.4" y="2.6" width="11" height="4.8" rx="1" fill="currentColor"/><path d="M18.2 3.5v3" strokeLinecap="round"/></svg>
                    </span>
                  </div>
                  <div style={{ fontSize: 12, fontWeight: 700, color: "#09090b" }}>Bolo Voice Assistant</div>
                  <div className="peek-pill-grid" style={{ margin: "12px 0 16px" }}>
                    <span className="peek-pill active">Lorry Unloading</span>
                    <span className="peek-pill">Warehouse</span>
                    <span className="peek-pill">Mandi</span>
                    <span className="peek-pill">Store</span>
                  </div>
                  <div className="peek-orb" style={{ width: 68, height: 68 }} />
                </div>
              </div>

              {/* Right: Step 3 + Tap to Speak */}
              <div style={{ display: "flex", flexDirection: "column", gap: 12, alignItems: "flex-start" }}>
                <div className="frost-mini-card">
                  <div style={{ fontSize: 11, color: "#71717a", fontWeight: 700 }}>3. RECEIPT &amp; APPROVAL</div>
                  <div style={{ fontSize: 13.5, fontWeight: 700, margin: "3px 0" }}>Keep your team in the loop</div>
                  <div style={{ fontSize: 12, color: "#52525b" }}>
                    Save confirmed deliveries in Bolo ERP. Claims that need review go to your manager for approval.
                  </div>
                </div>
                <a className="frost-action-pill" href="/worker" style={{ width: 260, color: "inherit", textDecoration: "none" }}>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13 }}>Set up your assistant</div>
                    <div style={{ fontSize: 11.5, color: "#71717a" }}>English, Hindi, Telugu, Tamil &amp; Hinglish</div>
                  </div>
                  <div className="wispr-mic-btn" style={{ width: 34, height: 34 }}>
                    <IconMic />
                  </div>
                </a>
              </div>
            </div>
          </main>
        </div>
      )}

      {/* 2. One continuous, language-aware voice setup conversation. */}
      {view === "onboard" && <VoiceOnboarding language={language} onLanguage={setLanguage} onComplete={async profile => {
        onboardingMicHandoff.current = true;
        await finishOnboarding(profile);
      }} />}

      {/* 3. CLEAN IPHONE WORKER SCREEN (WISPR FLOW STYLE) */}
      {view === "phone" && (
        <main className="phone-stage worker-phone-stage">
          <div className="iphone-hardware-wrap">
            <span className="employee-preview-label">{ux.mobilePreview}</span>
            <div className="iphone-btn-left-1" />
            <div className="iphone-btn-left-2" />
            <div className="iphone-btn-left-3" />
            <div className="iphone-btn-right" />
            <div className="iphone-shell">
              <div className="iphone-statusbar">
                <span>9:41</span>
                <div className="dynamic-island"><div className="island-lens" /></div>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                  <svg width="13" height="10" viewBox="0 0 14 10" fill="currentColor"><rect x="0" y="6" width="2.2" height="4" rx="0.5"/><rect x="3.5" y="4" width="2.2" height="6" rx="0.5"/><rect x="7" y="2" width="2.2" height="8" rx="0.5"/><rect x="10.5" y="0" width="2.2" height="10" rx="0.5"/></svg>
                  <svg width="18" height="10" viewBox="0 0 20 10" fill="none" stroke="currentColor" strokeWidth="1.2"><rect x="0.8" y="1" width="16" height="8" rx="2"/><rect x="2.4" y="2.6" width="11" height="4.8" rx="1" fill="currentColor"/><path d="M18.2 3.5v3" strokeLinecap="round"/></svg>
                </span>
              </div>

            <div className="iphone-subheader">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span className="phone-app-mark" aria-hidden="true"><IconBolo/></span>
                <div>
                  <div style={{ fontWeight: 700, fontSize: 12.5 }}>{selectedOrg?.name || companyQuery || "Organization"}</div>
                  <div style={{ fontSize: 11, color: "#71717a" }}>{workerName}</div>
                </div>
              </div>
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", padding: "0 12px 6px" }}><button className="btn-outline" data-testid="new-delivery" disabled={busy} onClick={()=>void startNewEntry()}>{flowText.newEntry}</button></div>
            <div className="voice-status-line" role="status" data-voice-state={!liveState.connected?'disconnected':liveState.speaking?'speaking':liveState.thinking?'thinking':liveState.listening?'listening':'paused'}><span className="voice-status-dot" aria-hidden="true"/>{voiceLabel}{liveState.connected&&voiceLatency&&<span className="voice-latency" title={`End of your speech to Bolo's first audio, measured on this device. Median ${voiceLatency.p50} ms over ${voiceLatency.count} replies.`}>{(voiceLatency.last/1000).toFixed(2)} s reply · median {(voiceLatency.p50/1000).toFixed(2)} s</span>}{!liveState.connected&&<button className="btn-outline" onClick={()=>{agentRef.current?.stop();agentRef.current=null;ensureAgent();setLiveOn(true);}}>{localizedVoice.retry}</button>}</div>
            {audioBlocked && <section className="voice-entry-prompt" role="status"><button className="btn-primary" onClick={()=>void ensureAgent().enableAudio()}>{({English:"Tap to hear Bolo",Hinglish:"Bolo ki awaaz sunne ke liye tap karein","हिंदी":"बोलो की आवाज़ सुनने के लिए टैप करें","తెలుగు":"బోలో మాట వినడానికి నొక్కండి","தமிழ்":"போலோவின் குரலைக் கேட்கத் தட்டவும்"})[language]}</button></section>}
            {!audioBlocked && liveState.connected && !liveState.listening && !liveState.speaking && !micBlocked && (messages.length > 0 || !!challan || !!imageAnalysis || !!activeTaskId) && <section className="voice-entry-prompt"><button className="btn-primary" onClick={()=>void toggleLive()}><IconMic/>{dockCopy(language).voiceStart}</button><p>{dockCopy(language).voiceHint}</p></section>}
            {micBlocked&&<div className="microphone-help" role="alert"><p>{ux.micHelp}</p><button className="btn-outline" onClick={()=>void ensureAgent().enableMic()}>{ux.enableMic}</button></div>}
            <ol className="worker-progress" aria-label={uiText(language).activity}>{flowText.steps.map((label,index)=>{
              const step=['processing','pending','complete','failed','cancelled'].includes(phase)?3:phase==='confirm'?2:phase==='describe'?1:0;
              return <li key={label} aria-current={index===step?'step':undefined} className={index<=step?'reached':''}><span aria-hidden="true">{index+1}</span>{label}</li>;
            })}</ol>
            <div className="iphone-chat" role="log" aria-label="Conversation with Bolo" aria-live="polite">
              {(phase!=="upload" || busy) && <p className="worker-guidance" aria-live="polite">{busy?UI_LABELS[language].processing:ux[phase]}</p>}
              {!messages.length && !imageAnalysis && !challan && !activeTaskId && <section className="worker-empty">
                <span className="worker-empty-icon" aria-hidden="true"><IconMic/></span>
                <h1>{workerWelcome[language].title}</h1><p>{workerWelcome[language].hint}</p>
                <button className="btn-primary" onClick={()=>void toggleLive()}><IconMic/>{workerWelcome[language].start}</button>
              </section>}
              {imageAnalysis && <section className="image-analysis-card" aria-label="Uploaded image analysis">
                <strong>{["other", "goods"].includes(imageAnalysis.document_type) ? docLabels[6] : docLabels[0]}</strong>
                <p>{imageAnalysis.summary}</p>
                <DocumentPreview url={imageAnalysis.image_url} label={imageAnalysis.document_type==='goods'?ux.evidence:ux.source} openLabel={ux.open} firstPageLabel={ux.firstPage}/>
                {imageAnalysis.is_valid_document && <dl>{[[docLabels[1],imageAnalysis.supplier],[docLabels[2],imageAnalysis.invoice_no || imageAnalysis.challan_no],[docLabels[3],imageAnalysis.po_ref],[docLabels[7],imageAnalysis.invoice_qty],[docLabels[8],imageAnalysis.total_amount]].filter(row=>row[1] !== null && row[1] !== undefined && row[1] !== "").map(([label,value])=><div key={String(label)}><dt>{label}</dt><dd>{String(value)}</dd></div>)}</dl>}
                {imageAnalysis.items?.length > 0 && <details><summary>{docLabels[6]} ({imageAnalysis.items.length})</summary>{imageAnalysis.items.map((item:any,index:number)=><p key={index}>{item.description} {item.qty == null ? "" : ` · ${item.qty} ${item.unit || ""}`} {item.total_amount || ""}</p>)}</details>}
              </section>}
              {messages.filter((m,index) => {
                const firstWorker=messages.findIndex(message=>message.role==='worker');
                if(m.role==='assistant' && (firstWorker<0 || index<firstWorker) && isOldDocumentGreeting(m.text))return false;
                return m.imageUrl || cleanChatText(m.text);
              }).map((m) => (
                <div key={m.id} className={`chat-bubble ${m.role}`}>
                  {m.imageUrl && (m.imageUrl.split("?")[0].endsWith(".pdf") ? <a href={m.imageUrl} target="_blank" rel="noreferrer">PDF</a> : <img
                      src={m.imageUrl}
                      alt="Attachment"
                      style={{ width: "100%", maxHeight: 110, objectFit: "cover", borderRadius: 10, marginBottom: 6 }}
                    />
                  )}
                  {m.correction && <div className="correction-chip">{m.correction}</div>}
                  <div style={{ whiteSpace: "pre-line" }}>{cleanChatText(m.text)}</div>
                </div>
              ))}

              {busy && (
                <div className="chat-bubble assistant" style={{ opacity: 0.7, fontStyle: "italic" }}>
                  {UI_LABELS[language].processing}
                </div>
              )}

              {!busy && challan && !pendingConfirm && !generatedReceipt && !["queued","running"].includes(taskStatus) && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 4 }}>
                  <button
                    className="choice-pill"
                    disabled={!challan.invoice_qty || challan.invoice_qty <= 0}
                    style={{ fontSize: 12, padding: "6px 12px" }}
                    onClick={() => handleWorkerUtterance(`${challan.supplier || "Supplier"} ${challan.invoice_qty || 0} ${roleConfig.unit_label} received, 0 damaged`)}
                  >
                    {UI_LABELS[language].allOk(challan.invoice_qty || 0, roleConfig.unit_label)}
                  </button>
                  <button
                    className="choice-pill"
                    style={{ fontSize: 12, padding: "6px 12px" }}
                    onClick={() => setShowCounter((v) => !v)}
                  >
                    {UI_LABELS[language].reportDamage}
                  </button>
                </div>
              )}

              {!busy && challan && !pendingConfirm && showCounter && (
                <div className="chat-confirm-card" style={{ display: "grid", gap: 8 }}>
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                    <span style={{ fontSize: 12.5, fontWeight: 600 }}>{UI_LABELS[language].received}</span>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <button className="btn-outline" style={{ width: 28, height: 28, padding: 0 }} aria-label={`− ${UI_LABELS[language].received}`} onClick={() => setCountReceived((n) => Math.max(0, (n ?? 1) - 1))}>-</button>
                      <input className="receiving-count-input" aria-label={UI_LABELS[language].received} type="number" min="0" max="1000000000" step="1" value={countReceived ?? ""} placeholder="—" onChange={e => setCountReceived(e.target.value === "" ? null : Number(e.target.value))} />
                      <button className="btn-outline" style={{ width: 28, height: 28, padding: 0 }} aria-label={`+ ${UI_LABELS[language].received}`} onClick={() => setCountReceived((n) => Math.min(1000000000, (n ?? 0) + 1))}>+</button>
                    </div>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                    <span style={{ fontSize: 12.5, fontWeight: 600, color: "#dc2626" }}>{UI_LABELS[language].damaged}</span>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <button className="btn-outline" style={{ width: 28, height: 28, padding: 0 }} aria-label={`− ${UI_LABELS[language].damaged}`} onClick={() => setCountDamaged((n) => Math.max(0, n - 1))}>-</button>
                      <strong style={{ minWidth: 22, textAlign: "center", color: "#dc2626" }}>{countDamaged}</strong>
                      <button className="btn-outline" style={{ width: 28, height: 28, padding: 0 }} aria-label={`+ ${UI_LABELS[language].damaged}`} onClick={() => setCountDamaged((n) => Math.min(1000000000, n + 1))}>+</button>
                    </div>
                  </div>
                  <button
                    className="btn-primary"
                    style={{ width: "100%", padding: "8px", fontSize: 12.5 }}
                    disabled={countReceived == null || !Number.isInteger(countReceived) || countReceived < countDamaged || countReceived > 1000000000}
                    onClick={() => handleWorkerUtterance(`${challan.supplier || "Supplier"} ${countReceived} ${roleConfig.unit_label} received, ${countDamaged} damaged`)}
                  >
                    {UI_LABELS[language].saveCount} &rarr;
                  </button>
                </div>
              )}

              {isDemoConsole && getMembership()?.job_role === "Driver" && !challan && !activeTaskId && <section className="sample-challan" aria-label="Sample challan">
                <img src="/demo/sample-challan.png" alt="" aria-hidden="true"/>
                <div><strong>{SAMPLE_CHALLAN[language].title}</strong><p>{SAMPLE_CHALLAN[language].hint}</p>
                  <div className="sample-challan-actions"><button className="btn-primary" disabled={busy} onClick={()=>void useSampleChallan()}>{SAMPLE_CHALLAN[language].use}</button><a href="/demo/sample-challan.png" target="_blank" rel="noreferrer">{SAMPLE_CHALLAN[language].view}</a></div></div>
              </section>}
              {getMembership()?.job_role === "Driver" ? <DriverPanel key={savedSessionId} entryStartedAt={entryStartedAt} language={language} source={challan || undefined} documentId={challan?.analysis_id} /> : getMembership() ? <DockPanel key={savedSessionId} language={language} source={challan || undefined} /> : null}
              {pendingConfirm && (
                <div className="chat-confirm-card">
                  <div style={{ fontWeight: 700, marginBottom: 4 }}>{pendingConfirm.supplier}</div>
                  <div>PO: {pendingConfirm.po_ref}</div>
                  <div>{UI_LABELS[language].received}: {pendingConfirm.received} &bull; {UI_LABELS[language].damaged}: {pendingConfirm.damaged}</div>
                  <div style={{ fontWeight: 700, margin: "6px 0 8px" }}>
                    {flowText.claim}: ₹{pendingConfirm.claim_inr.toLocaleString("en-IN")}
                  </div>
                  <button className="btn-outline" onClick={()=>{const agent=ensureAgent();if(!agent.micOn)void agent.enableMic();agent.sendContext("The worker wants to correct this pending delivery. Ask what needs changing in the selected language, then apply only their explicit correction. Do not confirm or execute it.");}}>{ux.edit}</button>
                  <button className="btn-primary" style={{ width: "100%" }} disabled={busy||applyingCorrection} onClick={confirmReceipt}>
                    <IconCheck /> {busy ? UI_LABELS[language].creatingReceipt : UI_LABELS[language].yesConfirm}
                  </button>
                </div>
              )}
              {!pendingConfirm && (generatedReceipt || ['queued','running','failed','blocked','rejected','undone','cancelled'].includes(taskStatus)) && <section className="chat-confirm-card worker-result" aria-live="polite">
                <strong>{phase==='processing'?flowText.processing:phase==='pending'?flowText.pending:phase==='failed'||phase==='cancelled'?ux[phase]:flowText.done}</strong>
                {generatedReceipt?.gr_number && <p>{generatedReceipt.gr_number}</p>}
                {generatedReceipt?.erp_line && <p data-testid="erp-post-inline" className="erp-post-inline">{generatedReceipt.erp_line}</p>}
                {generatedReceipt && <p>{generatedReceipt.supplier} · {UI_LABELS[language].received}: {generatedReceipt.received} · {UI_LABELS[language].damaged}: {generatedReceipt.damaged}</p>}
                <button className="btn-outline" disabled={busy} onClick={()=>void startNewEntry()}>{flowText.newEntry}</button>
              </section>}
              <div ref={chatEndRef} />
            </div>

            {micHint && (
              <div style={{ margin: "0 16px 4px", fontSize: 11.5, color: "#b91c1c", textAlign: "center" }}>
                {micHint}
              </div>
            )}

            <div className="wispr-dock">
              <div className="phone-capture-tools">
                <button
                  className="icon-btn"
                  onClick={() => openLiveCamera(pendingConfirm ? "damage" : "challan")}
                  title={pendingConfirm ? ux.evidence : ux.source}
                  aria-label={pendingConfirm ? ux.evidence : ux.source}
                >
                  <IconCamera />
                </button>
                <button
                  className="icon-btn"
                  onClick={() => (pendingConfirm ? damageRef.current?.click() : challanRef.current?.click())}
                  title={pendingConfirm ? ux.evidence : ux.source}
                  aria-label={pendingConfirm ? ux.evidence : ux.source}
                >
                  <IconUpload />
                </button>
                <input
                  ref={challanRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp,application/pdf"
                  style={{ display: "none" }}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) uploadPhoto(f, "challan");
                    e.target.value = "";
                  }}
                />
                <input
                  ref={damageRef}
                  type="file"
                  accept="image/*"
                  style={{ display: "none" }}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) uploadPhoto(f, "damage");
                    e.target.value = "";
                  }}
                />
              </div>
              <div className="wispr-pill">
                <input
                  className="wispr-input"
                  aria-label={localizedVoice.type}
                  placeholder={liveOn ? !liveState.connected ? localizedVoice.connecting : liveState.speaking ? localizedVoice.speaking : liveState.thinking ? ux.thinking : liveState.listening ? localizedVoice.listening : localizedVoice.type : listening ? localizedVoice.listening : localizedVoice.type}
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleWorkerUtterance(inputText)}
                />
                <button
                  className={`wispr-mic-btn ${liveState.listening ? "listening" : ""} ${liveState.speaking ? "speaking" : ""}`}
                  onClick={() => toggleLive()}
                  title={liveState.listening ? ux.mute : ux.talk}
                  aria-label={liveState.listening ? ux.mute : ux.talk}
                  aria-pressed={liveState.listening}
                >
                  {liveState.listening ? (
                    <div className="wispr-wave"><span /><span /><span /><span /></div>
                  ) : (
                    <IconMic />
                  )}
                </button>
              </div>
              <div className="ios-home-indicator" />
            </div>
          </div>
          </div>
        </main>
      )}

      {/* 3B. REVIEW & APPROVE SCREEN (ALL DETAILS + PHOTOS CLEARLY) */}
      {view === "review" && pendingConfirm && (
        <main className="onboard-wrap">
          <div className="onboard-card">
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
              <span style={{ fontSize: 12, fontWeight: 700, color: "#71717a" }}>REVIEW UNLOADED DETAILS</span>
              <span className="status-pill status-warn">Ready to Submit</span>
            </div>

            <div className="clean-card" style={{ padding: 14, marginBottom: 14, background: "#fafafa" }}>
              <div style={{ display: "grid", gap: 6, fontSize: 13 }}>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span style={{ color: "#71717a" }}>Supplier</span>
                  <strong>{pendingConfirm.supplier}</strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span style={{ color: "#71717a" }}>PO Reference</span>
                  <strong>{pendingConfirm.po_ref}</strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span style={{ color: "#71717a" }}>Unloaded Quantity</span>
                  <strong>{pendingConfirm.received}</strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span style={{ color: "#71717a" }}>Damaged Quantity</span>
                  <strong style={{ color: pendingConfirm.damaged > 0 ? "#dc2626" : "#16a34a" }}>{pendingConfirm.damaged}</strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", borderTop: "1px solid #e4e4e7", paddingTop: 8, marginTop: 4 }}>
                  <span style={{ color: "#71717a" }}>Claim Value</span>
                  <strong>₹{pendingConfirm.claim_inr.toLocaleString("en-IN")}</strong>
                </div>
              </div>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginBottom: 16 }}>
              {challan?.image_url && (
                <div>
                  <div style={{ fontSize: 11, color: "#71717a", marginBottom: 4 }}>Invoice / Challan</div>
                  <img src={challan.image_url} alt="Invoice" style={{ width: "100%", height: 96, objectFit: "cover", borderRadius: 8, border: "1px solid #e4e4e7" }} />
                </div>
              )}
              {damagePhotoUrl && (
                <div>
                  <div style={{ fontSize: 11, color: "#71717a", marginBottom: 4 }}>Goods / Damage Photo</div>
                  <img src={damagePhotoUrl} alt="Goods" style={{ width: "100%", height: 96, objectFit: "cover", borderRadius: 8, border: "1px solid #e4e4e7" }} />
                </div>
              )}
            </div>

            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn-primary" style={{ flex: 1 }} disabled={busy||applyingCorrection} onClick={confirmReceipt}>
                <IconCheck /> {busy ? "Creating Invoice & Receipt..." : "Approve & Create Receipt"}
              </button>
              <button className="btn-outline" onClick={() => setView("phone")}>
                Edit in Chat
              </button>
            </div>
          </div>
        </main>
      )}

      {/* 4. RECEIPT GENERATED SCREEN (AUTO-SENT TO MANAGER) */}
      {view === "receipt" && generatedReceipt && (
        <main className="onboard-wrap">
          <div className="onboard-card">
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
              <span style={{ fontSize: 12, fontWeight: 600, color: "#71717a" }}>DIGITAL GOODS RECEIPT</span>
              <span className={`status-pill ${generatedReceipt.status === "Completed" ? "status-ok" : "status-warn"}`}>
                {generatedReceipt.status}
              </span>
            </div>

            <h2 style={{ margin: "0 0 4px", fontSize: 22, letterSpacing: "-0.02em" }}>
              {generatedReceipt.gr_number}
            </h2>
            <p style={{ margin: "0 0 18px", fontSize: 13, color: "#16a34a", fontWeight: 600 }}>
              {generatedReceipt.sent_via}
            </p>
            {generatedReceipt.erp_line && (
              <p data-testid="erp-post-line" style={{ margin: "-12px 0 18px", fontSize: 12, color: generatedReceipt.erp_line.includes("failed") ? "#b91c1c" : "#2563eb", fontWeight: 600 }}>
                {generatedReceipt.erp_line}
              </p>
            )}

            <div className="clean-card" style={{ padding: 14, marginBottom: 18, background: "#fafafa" }}>
              <div style={{ display: "grid", gap: 6, fontSize: 13 }}>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span style={{ color: "#71717a" }}>Supplier</span>
                  <strong>{generatedReceipt.supplier}</strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span style={{ color: "#71717a" }}>PO Reference</span>
                  <strong>{generatedReceipt.po_ref}</strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span style={{ color: "#71717a" }}>Received</span>
                  <strong>{generatedReceipt.received}</strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span style={{ color: "#71717a" }}>Damaged</span>
                  <strong>{generatedReceipt.damaged}</strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", borderTop: "1px solid #e4e4e7", paddingTop: 8, marginTop: 4 }}>
                  <span style={{ color: "#71717a" }}>Claim Value</span>
                  <strong>₹{generatedReceipt.claim_inr.toLocaleString("en-IN")}</strong>
                </div>
              </div>
            </div>

            <div style={{ display: "flex", gap: 8 }}>

              <button
                className="btn-outline"
                disabled={busy}
                onClick={() => void startNewEntry()}
              >
                New Entry
              </button>
            </div>
          </div>
        </main>
      )}

      {/* 5. MANAGER APPROVALS & ANALYTICS (MATCHING ELEVENLABS THEME) */}
      {view === "manager" && pinRequired && !managerToken && (
        <main className="manager-wrap">
          <div className="clean-card" style={{ maxWidth: 360, margin: "40px auto", padding: 20 }}>
            <h2 style={{ fontSize: 18, margin: "0 0 6px" }}>Manager sign-in</h2>
            <p style={{ fontSize: 13, color: "#71717a", margin: "0 0 12px" }}>Enter the manager PIN to approve claims.</p>
            <input
              className="text-input"
              type="password"
              inputMode="numeric"
              aria-label="Manager PIN"
              placeholder="PIN"
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && managerSignIn()}
            />
            {pinError && <div style={{ color: "#dc2626", fontSize: 12, marginTop: 6 }}>{pinError}</div>}
            <button className="btn-primary" style={{ width: "100%", marginTop: 12 }} onClick={() => managerSignIn()}>
              Sign in
            </button>
          </div>
        </main>
      )}

      {view === "manager" && (!pinRequired || managerToken) && (
        <main className="manager-wrap">
          <div className="manager-header">
            <h2>{reviewText.console}</h2>
            <div style={{ display: "flex", gap: 6 }}>
              <button
                className={managerTab === "approvals" ? "btn-primary" : "btn-outline"}
                onClick={() => setManagerTab("approvals")}
              >
                {reviewText.approvals} ({pendingCount})
              </button>
              <button className={managerTab === "documents" ? "btn-primary" : "btn-outline"} onClick={()=>setManagerTab("documents")}>Deliveries</button>
              <button
                className={managerTab === "analytics" ? "btn-primary" : "btn-outline"}
                onClick={() => { refreshApprovals(); setManagerTab("analytics"); }}
              >
                {reviewText.analytics}
              </button>
            </div>
          </div>

          {getIdentity() && managerTab === "documents" && <ReviewDocuments focusTask={deliveryFocus} automation={<JudgeView compact technicalOnly/>}/>}
          {managerTab === "analytics" && (
            <div className="clean-card" style={{ marginBottom: 16 }}>
              <strong style={{ fontSize: 14 }}>Receiving scorecard</strong>
              <p style={{ fontSize: 12, color: "#71717a", margin: "4px 0 12px" }}>
                Supplier totals and measured workflow evidence for your team.
              </p>
              <CompetitionEvidence/>
              {(insightsData?.supplier_scorecard || []).length === 0 ? (
                <div style={{ fontSize: 13, color: "#71717a" }}>No completed tasks yet.</div>
              ) : (
                <div style={{ display: "grid", gap: 8 }}>
                  {insightsData.supplier_scorecard.map((row: any) => (
                    <div key={row.supplier} style={{ display: "flex", justifyContent: "space-between", padding: "8px 10px", background: "#fafafa", borderRadius: 8, border: "1px solid #e4e4e7", fontSize: 13 }}>
                      <div>
                        <strong>{row.supplier}</strong>
                        <div style={{ fontSize: 11.5, color: "#71717a" }}>Received: {row.received} &bull; Damaged: {row.damaged}</div>
                      </div>
                      <div style={{ textAlign: "right" }}>
                        <strong>₹{Number(row.claim_inr || 0).toLocaleString("en-IN")}</strong>
                        <div style={{ fontSize: 11.5, color: "#b45309" }}>Damage rate: {(row.damage_rate * 100).toFixed(1)}%</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {approvalError && <div className="queue-error" role="alert">{approvalError} <button className="btn-outline" onClick={refreshApprovals}>{reviewText.retry}</button></div>}
          {managerTab === "approvals" && <div className="queue-toolbar">
            <label>{reviewText.search}<input className="text-input" type="search" value={approvalQuery} onChange={event => setApprovalQuery(event.target.value)} placeholder={reviewText.searchHint} /></label>
            <label>{reviewText.status}<select className="text-input" value={approvalStatus} onChange={event => setApprovalStatus(event.target.value)}><option value="pending">{reviewText.pending}</option><option value="all">{reviewText.allStatuses}</option><option value="approved">{reviewText.approved}</option><option value="rejected">{reviewText.rejected}</option></select></label>
            <button className="btn-outline" onClick={refreshApprovals} disabled={approvalLoading}>{approvalLoading ? reviewText.refreshing : reviewText.refresh}</button>
            <span role="status">{reviewText.approvals}: {filteredApprovals.length} · {reviewText.pending}: {pendingCount}</span>
          </div>}
          {managerTab === "approvals" && (filteredApprovals.length === 0 ? (
            <div className="clean-card" style={{ color: "#71717a", textAlign: "center", padding: 32 }}>
              {approvalLoading ? reviewText.loadingRequests : approvals.length ? reviewText.noMatches : reviewText.empty}
            </div>
          ) : (
            visibleApprovals.map(apr=><ApprovalReview key={apr.id} approval={apr} expanded={selectedApproval===apr.id} onOpen={()=>setSelectedApproval(selectedApproval===apr.id?null:apr.id)} onDecision={decideApproval} busy={decisionBusy!==null}/>)
          ))}
          {managerTab === "approvals" && filteredApprovals.length > 0 && <nav className="queue-pagination" aria-label="Approval pages"><button className="btn-outline" disabled={currentApprovalPage === 1} onClick={() => setApprovalPage(currentApprovalPage - 1)}>{reviewText.previous}</button><span>{currentApprovalPage} / {pageCount}</span><button className="btn-outline" disabled={currentApprovalPage === pageCount} onClick={() => setApprovalPage(currentApprovalPage + 1)}>{reviewText.next}</button></nav>}
        </main>
      )}

      {cameraTarget && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(9,9,11,0.65)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 50 }}>
          <div className="onboard-card" style={{ maxWidth: 400, textAlign: "center" }}>
            <strong style={{ fontSize: 15 }}>{ux.camera} · {cameraTarget==="challan"?ux.source:ux.evidence}</strong>
            <video ref={videoRef} autoPlay playsInline style={{ width: "100%", borderRadius: 12, margin: "12px 0", background: "#09090b" }} />
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn-primary" style={{ flex: 1 }} onClick={captureCameraFrame}>{ux.capture}</button>
              <button className="btn-outline" onClick={() => { const t = cameraTarget; closeLiveCamera(); if (t === "challan") challanRef.current?.click(); else damageRef.current?.click(); }}>{ux.uploadFile}</button>
              <button className="btn-outline" onClick={closeLiveCamera}>{ux.cancel}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
