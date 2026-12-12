import MobileDrawer from "./MobileDrawer";
import PhoneFrame from "./PhoneFrame";
import { IconBolo } from "./icons";
import { Fragment, useEffect, useRef, useState } from "react";

/** One demo workspace, independent server-issued roles, and one visible role screen at a time.
 * Business components are the same as the authenticated application; no business records are seeded.
 */
const PANELS = [
  { id: "driver", name: "Driver", job: "Gate entry and POD", src: "/worker?embed=1&demo_role=driver", slot: "1", phone: true },
  { id: "supervisor", name: "Supervisor", job: "Count and confirm", src: "/worker?embed=1&demo_role=supervisor", slot: "2", phone: true },
  { id: "manager", name: "Manager", job: "Approvals", src: "/manager?embed=1", slot: "3", phone: false },
  { id: "erp", name: "Company ERP", job: "Where Bolo enters receipts", src: "/connected-erp?panel=1", slot: "3", phone: false },
] as const;

type View = (typeof PANELS)[number]["id"];
const VIEWS: View[] = PANELS.map((p) => p.id);

function fromHash(): View {
  const hash=window.location.hash.slice(1);
  const h = (hash === "workspace" ? "manager" : hash) as View;
  return VIEWS.includes(h) ? h : "driver";
}


type Who = { state: "loading" | "signed_in" | "signed_out" | "error" | "wrong_role"; name?: string; role?: string; org?: string; orgId?: string };

async function slotGet(path: string, slot: string) {
  const r = await fetch(path, { headers: { "X-Bolo-Slot": slot || "3", "X-Bolo-Demo":"1" }, credentials: "same-origin" });
  if (!r.ok) throw Object.assign(new Error(String(r.status)), {status:r.status});
  return r.json();
}

/** Who is signed in on each screen, and what is waiting for them; refreshed every 8 s. */
function useDockStatus(ready: boolean) {
  const [who, setWho] = useState<Record<string, Who>>({});
  const [badges, setBadges] = useState<Record<string, number>>({});
  useEffect(() => {
    if (!ready) return;
    let live = true;
    let loading = false;
    const load = async () => {
      if (loading) return;
      loading = true;
      const next: Record<string, Who> = {};
      await Promise.all(PANELS.map(async (p) => {
        try {
          const me = await slotGet("/api/identity/me", p.slot);
          const m = (me.memberships || []).find((x: { tenant_id: string }) => x.tenant_id === me.tenant_id) || {};
          const correctRole = p.id === "driver" ? m.access_role === "employee" && m.job_role === "Driver" : p.id === "supervisor" ? m.access_role === "employee" && m.job_role !== "Driver" : ["manager","admin","owner"].includes(m.access_role);
          next[p.id] = { state: correctRole ? "signed_in" : "wrong_role", name: m.name || me.user?.name, role: ["manager","admin","owner"].includes(m.access_role) ? m.access_role[0].toUpperCase()+m.access_role.slice(1) : m.job_role || m.access_role, org: me.organization?.name, orgId: me.tenant_id };
        } catch (error) {
          next[p.id] = { state: (error as {status?:number}).status === 401 ? "signed_out" : "error" };
        }
      }));
      const b: Record<string, number> = {};
      try {
        const lorries = await slotGet("/api/arrivals?scope=open", PANELS[1].slot);
        b.supervisor = (lorries || []).filter((a: { status: string }) => a.status === "at_dock").length;
      } catch { /* not signed in */ }
      try {
        const approvals = await slotGet("/api/approvals", "");
        b.manager = (approvals || []).filter((a: { status: string }) => a.status === "pending").length;
      } catch { /* not a manager */ }
      if (live) { setWho(next); setBadges(b); }
      loading = false;
    };
    load();
    const t = window.setInterval(load, 8000);
    return () => { live = false; window.clearInterval(t); };
  }, [ready]);
  return { who, badges };
}

let openingDemo: Promise<{language?:string}> | null = null;
export default function DemoLayout() {
  const [mobileOptions,setMobileOptions]=useState(false);
  const [ready,setReady] = useState(false);
  const [openError,setOpenError] = useState("");
  const [demoLanguage,setDemoLanguage] = useState("English");
  const [languageBusy,setLanguageBusy] = useState(false);
  useEffect(()=>{
    let active=true;
    openingDemo ||= fetch('/api/demo-sandbox',{method:'POST'}).then(async response=>{
      if(!response.ok) throw Error(response.status===404 ? 'The public demo is not enabled on this deployment.' : 'Could not open your isolated demo. Please retry.');
      return response.json();
    }).catch(error=>{openingDemo=null;throw error;});
    openingDemo.then(result=>{if(active){setDemoLanguage(result?.language || "English");setReady(true);}}).catch(error=>{if(active)setOpenError(error.message);});
    return()=>{active=false;};
  },[]);
  const [view, setView] = useState<View>(fromHash);
  const [visited,setVisited] = useState<View[]>([fromHash()]);
  const [frameState,setFrameState] = useState<Partial<Record<View,"loading"|"ready"|"error">>>({});
  const { who, badges } = useDockStatus(ready);
  const orgs = new Set(Object.values(who).map((w) => w.orgId).filter(Boolean));
  const org = Object.values(who).find((w) => w.org)?.org;
  const frames = useRef<Record<string, HTMLIFrameElement | null>>({});
  useEffect(()=>{
    const hash=()=>{const next=fromHash();setView(next);setVisited(old=>old.includes(next)?old:[...old,next]);};
    const restored=(event:PageTransitionEvent)=>{
      if(event.persisted) {
        setFrameState(old=>({...old,[view]:"loading"}));
        frames.current[view]?.contentWindow?.location.reload();
      }
    };
    window.addEventListener('hashchange',hash);
    window.addEventListener('pageshow',restored);
    return()=>{window.removeEventListener('hashchange',hash);window.removeEventListener('pageshow',restored);};
  },[view]);
  useEffect(()=>{
    if(!ready || frameState[view]==="ready" || frameState[view]==="error")return;
    const timer=setTimeout(()=>setFrameState(old=>({...old,[view]:"error"})),15000);
    return()=>clearTimeout(timer);
  },[ready,view,frameState[view]]);

  // Only the phone on screen listens and speaks; the others are told to stay muted until you switch to them.
  const tellFrames = (current: View) => {
    PANELS.forEach((p) => {
      try { frames.current[p.id]?.contentWindow?.postMessage({ type: "bolo-demo-visible", visible: p.id === current && !mobileOptions }, window.location.origin); }
      catch { /* frame not ready */ }
    });
  };
  useEffect(() => {
    tellFrames(view);
    const onHello = (e: MessageEvent) => {
      if(e.origin!==window.location.origin)return;
      const panel=PANELS.find(p=>frames.current[p.id]?.contentWindow===e.source);
      if(!panel)return;
      if(e.data?.type==='bolo-screen-error')setFrameState(old=>({...old,[panel.id]:"error"}));
      if(e.data?.type==='bolo-demo-hello') {setFrameState(old=>({...old,[panel.id]:"ready"}));tellFrames(view);}
    };
    window.addEventListener("message", onHello);
    return () => window.removeEventListener("message", onHello);
  }, [view,mobileOptions]);

  const freshDemoBusy=useRef(false);
  const demoLanguageRef=useRef(demoLanguage);
  demoLanguageRef.current=demoLanguage;
  async function startFreshDemo() {
    if(freshDemoBusy.current)return;
    freshDemoBusy.current=true;
    setOpenError("");
    // Stop every phone before changing the workspace's shared cookies.
    PANELS.forEach(panel=>frames.current[panel.id]?.contentWindow?.postMessage({type:"bolo-demo-visible",visible:false},location.origin));
    try {
      const response=await fetch(`/api/demo-sandbox?fresh=1&language=${encodeURIComponent(demoLanguageRef.current)}`,{method:"POST",signal:AbortSignal.timeout(15000)});
      if(!response.ok)throw Error("Could not start a fresh demo. Please try again.");
      history.replaceState(null,"","/demo#driver");
      location.reload();
    } catch(error) {
      freshDemoBusy.current=false;
      setOpenError((error as Error).message);
      PANELS.forEach(panel=>frames.current[panel.id]?.contentWindow?.postMessage({type:"bolo-demo-reset-error"},location.origin));
      tellFrames(view);
    }
  }
  useEffect(()=>{
    const reset=(event:MessageEvent)=>{
      if(event.origin!==location.origin || event.data?.type!=="bolo-demo-new-delivery")return;
      if(!PANELS.some(panel=>frames.current[panel.id]?.contentWindow===event.source))return;
      void startFreshDemo();
    };
    window.addEventListener("message",reset);
    return()=>window.removeEventListener("message",reset);
  },[view]);

  const choose = (v: View) => {
    if (v === "erp") {
      // The ERP is a separate system: reload so it shows the receipts Bolo entered since it was last opened.
      try { frames.current.erp?.contentWindow?.location.reload(); } catch { /* not loaded yet */ }
    }
    setMobileOptions(false);
    setView(v);
    setVisited(old=>old.includes(v)?old:[...old,v]);
    history.replaceState(null, "", `#${v}`);
  };

  // Alt+1..5 works wherever focus is, including inside a screen (all screens are same-origin).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || !/^[1-4]$/.test(e.key)) return;
      e.preventDefault();
      choose(VIEWS[Number(e.key) - 1]);
    };
    window.addEventListener("keydown", onKey);
    const attached: Window[] = [];
    const attach = () => {
      Object.values(frames.current).forEach((f) => {
        const w = f?.contentWindow;
        if (w && !attached.includes(w)) {
          try { w.addEventListener("keydown", onKey); attached.push(w); } catch { /* not loaded yet */ }
        }
      });
    };
    const timer = window.setInterval(attach, 1000);
    attach();
    return () => {
      window.removeEventListener("keydown", onKey);
      window.clearInterval(timer);
      attached.forEach((w) => { try { w.removeEventListener("keydown", onKey); } catch { /* gone */ } });
    };
  }, []);

  if (!ready) return <main className="demo-opening"><h1>{openError || "Opening your demo workspace…"}</h1><p>Separate roles, one workflow. Your workspace starts with no delivery records.</p>{openError && <button className="btn-outline" onClick={()=>location.reload()}>Try again</button>}</main>;

  return (
    <div className="demo-shell">
      <header className="demo-mobile-header"><button aria-label="Open navigation" aria-expanded={mobileOptions} aria-controls="demo-navigation" onClick={()=>setMobileOptions(true)}><span aria-hidden="true">☰</span></button><a href="/">Bolo</a><span>{PANELS.find(panel=>panel.id===view)?.name}</span></header>
      <MobileDrawer id="demo-navigation" open={mobileOptions} onClose={()=>setMobileOptions(false)} desktop>
      <nav className={`demo-nav ${mobileOptions ? "mobile-options-open" : ""}`} aria-label="Demo screens">
        <a className="demo-brand" href="/" aria-label="Bolo home"><span className="logo-mark"><IconBolo /></span><span className="demo-brand-copy"><strong>Bolo</strong><small>{org || "Demo workspace"}</small></span></a>
        {orgs.size > 1 && <div className="demo-warn">Screens are signed in to different organizations.</div>}
        {PANELS.map((p, i) => {
          const w = who[p.id];
          const sub = w?.state === "wrong_role" ? "Different role signed in" : w?.state === "error" ? "Connection unavailable" : p.id === "erp" && w?.state === "signed_in" ? "Read-only · " + p.job : w?.state === "signed_in" ? `${w.name ?? "Signed in"}${w.role ? ` · ${w.role}` : ""}` : w?.state === "signed_out" ? "Sign in needed" : p.job;
          return (
            <Fragment key={p.id}>
              {i === 0 && <div className="demo-group">At the dock</div>}
              {i === 2 && <div className="demo-group">Operations</div>}
              {i === 3 && <div className="demo-group">Connected system</div>}
              <button className={`demo-pick ${view === p.id ? "on" : ""}`} onClick={() => choose(p.id)} aria-pressed={view === p.id} aria-label={p.name} aria-describedby={`demo-status-${p.id}`} title={p.job}>
                <span className="demo-pick-key">{i + 1}</span>
                <span className="demo-pick-text"><b>{p.name}</b><small id={`demo-status-${p.id}`}><i className={`demo-dot ${w?.state ?? "loading"}`} />{sub}</small></span>
                {badges[p.id] ? <span className="demo-badge" aria-label={`${badges[p.id]} waiting`}>{badges[p.id]}</span> : null}
              </button>
            </Fragment>
          );
        })}
        <label className="demo-language">Conversation language<select value={demoLanguage} disabled={languageBusy} onChange={async event=>{
          const language=event.target.value;setLanguageBusy(true);setOpenError("");
          try {
            await Promise.all(PANELS.filter(p=>p.phone).map(async p=>{
              const response=await fetch('/api/identity/profile',{method:'PATCH',headers:{'Content-Type':'application/json','X-Bolo-Demo':'1','X-Bolo-Slot':p.slot},body:JSON.stringify({name:who[p.id]?.name || p.name,language})});
              if(!response.ok) throw Error('Could not change the conversation language.');
              frames.current[p.id]?.contentWindow?.postMessage({type:'bolo-demo-language',language},location.origin);
            }));
            setDemoLanguage(language);
          } catch(error) {setOpenError((error as Error).message);} finally {setLanguageBusy(false);}
        }}>{['English','Hinglish','हिंदी','తెలుగు','தமிழ்'].map(language=><option key={language}>{language}</option>)}</select></label>
        <a className="demo-sample" href="/demo/sample-challan.png" download="sample-challan-sharma-traders.png" title="Fictional invoice + lorry receipt to upload on the Driver phone">
          <img src="/demo/sample-challan.png" alt="" aria-hidden="true"/><span><strong>Sample challan</strong><small>Download to upload as Driver</small></span>
        </a>
        <button className="demo-fresh" onClick={()=>void startFreshDemo()}>Start a fresh demo</button>
        {openError && <p role="alert">{openError}</p>}
        <p className="demo-hint">Fictional team. Real document processing. No sign-in required.</p>
        <details className="demo-guide"><summary>How this demo works</summary><p>Ramesh is the Driver, Suresh the Supervisor, and Priya the Manager. Upload a challan and follow the roles to its ERP receipt. Only the selected phone can listen and speak. Refresh continues this demo; Start fresh opens an empty workspace. Alt+1–4 switches screens.</p></details>
      </nav>
      </MobileDrawer>
      <main className="demo-stage demo-single">
        {PANELS.map((p) => {
          if(!visited.includes(p.id))return null;
          const shown = view === p.id;
          return (
            <section key={p.id} className={`demo-col ${p.phone ? "demo-phone" : "demo-wide"}`} hidden={!shown}>
              {shown && frameState[p.id]==="error" && <div className="demo-screen-status" role="alert">
                <p>This screen could not open. Your saved demo is still available.</p>
                <button className="btn-outline" onClick={()=>{setFrameState(old=>({...old,[p.id]:"loading"}));frames.current[p.id]?.contentWindow?.location.reload();}}>Reload screen</button>
              </div>}
              {(() => {
                const frame = (
                  <iframe
                    ref={(el) => { frames.current[p.id] = el; }}
                    className="demo-frame"
                    src={p.src + (p.src.includes("?") ? "&" : "?") + "demo=1"}
                    name={p.slot ? `bolo-demo-slot-${p.slot}` : undefined}
                    title={`${p.name}: ${p.job}`}
                    allow="microphone; camera; autoplay; clipboard-write"
                    onLoad={() => {tellFrames(view);if(p.id==="erp")setFrameState(old=>({...old,[p.id]:"ready"}));}}
                  />
                );
                return p.phone ? <PhoneFrame>{frame}</PhoneFrame> : frame;
              })()}
            </section>
          );
        })}
      </main>
    </div>
  );
}
