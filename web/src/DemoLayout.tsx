import { Fragment, useEffect, useRef, useState } from "react";

/**
 * Demo screen: a sidebar with the four people at the dock; picking one shows that person's real screen.
 * All four stay loaded in the background, so sign-ins, live voice and live updates keep running while you switch.
 * The phones use their own sign-in slot, so three people can be signed in on one browser; each screen signs in
 * once with its own phone number (Firebase test numbers for judges). Alt+1..5 switches.
 */
const PANELS = [
  { id: "driver", name: "Driver", job: "Gate entry and POD", src: "/worker?embed=1", slot: "1", phone: true },
  { id: "supervisor", name: "Supervisor", job: "Count and confirm", src: "/worker?embed=1", slot: "2", phone: true },
  { id: "workspace", name: "Live workspace", job: "What Bolo is doing", src: "/workspace?panel=1", slot: "", phone: false },
  { id: "manager", name: "Manager", job: "Approvals", src: "/manager?embed=1", slot: "", phone: false },
  { id: "erp", name: "Company ERP", job: "Where Bolo enters receipts", src: "/api/erp-view/goods-receipt", slot: "", phone: false },
] as const;

type View = (typeof PANELS)[number]["id"];
const VIEWS: View[] = PANELS.map((p) => p.id);

function fromHash(): View {
  const h = window.location.hash.slice(1) as View;
  return VIEWS.includes(h) ? h : "driver";
}

function useClock() {
  const fmt = () => new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit", hour12: false });
  const [now, setNow] = useState(fmt);
  useEffect(() => { const t = window.setInterval(() => setNow(fmt()), 15000); return () => window.clearInterval(t); }, []);
  return now;
}

/** A phone body around a real screen: bezel, Dynamic Island, status bar, home indicator. */
// A real phone's viewport (iPhone 15: 393 × 852 CSS px) plus an 11 px bezel. The app inside lays out at true phone
// width; the whole device is scaled down to fit the window instead of squeezing the screen.
const PHONE_W = 393 + 22;
const PHONE_H = 852 + 22;

function PhoneFrame({ children }: { children: React.ReactNode }) {
  const time = useClock();
  const box = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const fit = () => setScale(Math.min(1, (el.clientHeight - 8) / PHONE_H, (el.clientWidth - 8) / PHONE_W));
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return (
    <div className="phone-fit" ref={box}>
    <div className="phone" style={{ ["--phone-scale" as string]: Math.max(scale, 0.3) }}>
      <span className="phone-btn phone-btn-action" /><span className="phone-btn phone-btn-vol1" /><span className="phone-btn phone-btn-vol2" /><span className="phone-btn phone-btn-power" />
      <div className="phone-screen">
        <div className="phone-status" aria-hidden="true">
          <span className="phone-time">{time}</span>
          <span className="phone-island" />
          <span className="phone-icons">
            <svg width="17" height="11" viewBox="0 0 17 11"><rect x="0" y="7" width="3" height="4" rx="1" /><rect x="4.5" y="5" width="3" height="6" rx="1" /><rect x="9" y="2.5" width="3" height="8.5" rx="1" /><rect x="13.5" y="0" width="3" height="11" rx="1" /></svg>
            <svg width="15" height="11" viewBox="0 0 15 11"><path d="M7.5 2.2c2.2 0 4.2.8 5.7 2.2l1.1-1.1A9.6 9.6 0 0 0 7.5.6 9.6 9.6 0 0 0 .7 3.3l1.1 1.1a8 8 0 0 1 5.7-2.2Zm0 3.2c1.3 0 2.5.5 3.4 1.3l1.1-1.1a6.4 6.4 0 0 0-9 0l1.1 1.1c.9-.8 2.1-1.3 3.4-1.3Zm0 3.2c-.5 0-1 .2-1.3.5L7.5 10.4l1.3-1.3a1.8 1.8 0 0 0-1.3-.5Z" /></svg>
            <svg width="26" height="12" viewBox="0 0 26 12"><rect x=".5" y=".5" width="22" height="11" rx="3.5" fill="none" stroke="currentColor" opacity=".4" /><rect x="2" y="2" width="17" height="8" rx="2" /><path d="M24 4v4a2 2 0 0 0 0-4Z" opacity=".5" /></svg>
          </span>
        </div>
        <div className="phone-app">{children}</div>
        <div className="phone-home" aria-hidden="true"><span /></div>
      </div>
    </div>
    </div>
  );
}

type Who = { state: "loading" | "signed_in" | "signed_out"; name?: string; role?: string; org?: string; orgId?: string };

async function slotGet(path: string, slot: string) {
  const r = await fetch(path, { headers: slot ? { "X-Bolo-Slot": slot } : {}, credentials: "same-origin" });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}

/** Who is signed in on each screen, and what is waiting for them; refreshed every 8 s. */
function useDockStatus() {
  const [who, setWho] = useState<Record<string, Who>>({});
  const [badges, setBadges] = useState<Record<string, number>>({});
  useEffect(() => {
    let live = true;
    const load = async () => {
      const next: Record<string, Who> = {};
      await Promise.all(PANELS.map(async (p) => {
        try {
          const me = await slotGet("/api/identity/me", p.slot);
          const m = (me.memberships || []).find((x: { tenant_id: string }) => x.tenant_id === me.tenant_id) || {};
          next[p.id] = { state: "signed_in", name: m.name || me.user?.name, role: m.job_role || m.access_role, org: me.organization?.name, orgId: me.tenant_id };
        } catch {
          next[p.id] = { state: "signed_out" };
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
    };
    load();
    const t = window.setInterval(load, 8000);
    return () => { live = false; window.clearInterval(t); };
  }, []);
  return { who, badges };
}

export default function DemoLayout() {
  const [view, setView] = useState<View>(fromHash);
  const { who, badges } = useDockStatus();
  const orgs = new Set(Object.values(who).map((w) => w.orgId).filter(Boolean));
  const org = Object.values(who).find((w) => w.org)?.org;
  const frames = useRef<Record<string, HTMLIFrameElement | null>>({});

  // Only the phone on screen listens and speaks; the others are told to stay muted until you switch to them.
  const tellFrames = (current: View) => {
    PANELS.forEach((p) => {
      try { frames.current[p.id]?.contentWindow?.postMessage({ type: "bolo-demo-visible", visible: p.id === current }, window.location.origin); }
      catch { /* frame not ready */ }
    });
  };
  useEffect(() => {
    tellFrames(view);
    const onHello = (e: MessageEvent) => { if (e.origin === window.location.origin && e.data?.type === "bolo-demo-hello") tellFrames(view); };
    window.addEventListener("message", onHello);
    return () => window.removeEventListener("message", onHello);
  }, [view]);

  const choose = (v: View) => {
    if (v === "erp") {
      // The ERP is a separate system: reload so it shows the receipts Bolo entered since it was last opened.
      try { frames.current.erp?.contentWindow?.location.reload(); } catch { /* not loaded yet */ }
    }
    setView(v);
    history.replaceState(null, "", `#${v}`);
  };

  // Alt+1..5 works wherever focus is, including inside a screen (all screens are same-origin).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || !/^[1-5]$/.test(e.key)) return;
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

  return (
    <div className="demo-shell">
      <nav className="demo-nav" aria-label="Demo screens">
        <div className="demo-brand">Bolo<span>{org || "Receiving console"}</span></div>
        {orgs.size > 1 && <div className="demo-warn">Screens are signed in to different organizations.</div>}
        {PANELS.map((p, i) => {
          const w = who[p.id];
          const sub = p.id === "erp" ? "Read-only · " + p.job : w?.state === "signed_in" ? `${w.name ?? "Signed in"}${w.role ? ` · ${w.role}` : ""}` : w?.state === "signed_out" ? "Sign in needed" : p.job;
          return (
            <Fragment key={p.id}>
              {i === 0 && <div className="demo-group">At the dock</div>}
              {i === 2 && <div className="demo-group">Operations</div>}
              {i === 4 && <div className="demo-group">Connected system</div>}
              <button className={`demo-pick ${view === p.id ? "on" : ""}`} onClick={() => choose(p.id)} aria-pressed={view === p.id} title={p.job}>
                <span className="demo-pick-key">{i + 1}</span>
                <span className="demo-pick-text"><b>{p.name}</b><small><i className={`demo-dot ${w?.state ?? "loading"}`} />{sub}</small></span>
                {badges[p.id] ? <span className="demo-badge" aria-label={`${badges[p.id]} waiting`}>{badges[p.id]}</span> : null}
              </button>
            </Fragment>
          );
        })}
        <p className="demo-hint">Alt+1–5 switches screens. Screens keep running in the background: keep only the phone you're speaking to unmuted.</p>
      </nav>
      <main className="demo-stage demo-single">
        {PANELS.map((p) => {
          const shown = view === p.id;
          return (
            <section key={p.id} className={`demo-col ${p.phone ? "demo-phone" : "demo-wide"}`} hidden={!shown}>
              {(() => {
                const frame = (
                  <iframe
                    ref={(el) => { frames.current[p.id] = el; }}
                    className="demo-frame"
                    src={p.src}
                    name={p.slot ? `bolo-slot-${p.slot}` : undefined}
                    title={`${p.name}: ${p.job}`}
                    allow="microphone; camera; autoplay; clipboard-write"
                    onLoad={() => tellFrames(view)}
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
