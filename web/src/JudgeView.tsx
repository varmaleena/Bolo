import DeliveryHub from "./DeliveryHub";
import { withSlot } from "./sessionSlot";
import { AccountMenu } from "./IdentityGate";
import { statusLabel } from "./uiState";
import { getIdentity, getMembership } from "./identity";
import { useEffect, useMemo, useRef, useState } from "react";

/**
 * Judge view (SPEC section 15, screen B): live workspace + agent panel on one screen.
 * Driven entirely by gateway WebSocket events, so it shows what the agents are really doing.
 */

type StepState = {
  id: string;
  app: string;
  action: string;
  status: "pending" | "running" | "done" | "failed" | "waiting";
  path?: string;
  duration_ms?: number;
  error?: string;
};

type Shot = { url: string; app: string; step_id: string };

const STEP_LABELS: Record<string, string> = {
  create_goods_receipt: "ERP · Create goods receipt",
  attach_photo: "ERP · Attach damage photo",
  draft_claim: "Claims · Prepare claim draft",
  record_shortage: "Ledger · Record shortage",
  send_claim: "Gmail · Send claim",
  append_shortage_row: "Sheets · Log shortage row",
  amend_goods_receipt: "ERP · Amend goods receipt",
  draft_debit_note: "Debit note · Draft to the supplier",
  post_to_company_erp: "Company ERP · Enter receipt via browser",
};

const APPS = ["erp", "claims", "ledger", "company_erp"] as const;
const APP_LABEL: Record<string, string> = { erp: "Bolo ERP", claims: "Claim drafts", ledger: "Shortage ledger", company_erp: "Company ERP (browser)" };

function fmtMs(ms?: number) {
  if (ms === undefined || ms === null) return "";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

function fmtClock(ms: number) {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export default function JudgeView({ compact = false, onStartTask, technicalOnly = false }: { compact?: boolean; technicalOnly?: boolean; onStartTask?: () => void }) {
  const managerView = !!getMembership() && getMembership()?.access_role !== "employee";
  const [refreshError, setRefreshError] = useState("");
  const [connected, setConnected] = useState(false);
  const [reconnectKey, setReconnectKey] = useState(0);
  const [selectedApp, setSelectedApp] = useState<string | null>(null);
  const [shots, setShots] = useState<Record<string, Shot>>({});
  const [taskId, setTaskId] = useState<string | null>(null);
  const [steps, setSteps] = useState<StepState[]>([]);
  const [planVersion, setPlanVersion] = useState<number>(1);
  const [policy, setPolicy] = useState<{ verdict: string; reasons: string[]; claim_value_inr?: number } | null>(null);
  const [correction, setCorrection] = useState<string | null>(null);
  const [correctionAt, setCorrectionAt] = useState(0);
  const [shot, setShot] = useState<Shot | null>(null);
  const [cursor, setCursor] = useState<{ x: number; y: number; intent?: string; op?: string } | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [approval, setApproval] = useState<{ status: string; approver?: string } | null>(null);
  const [voice, setVoice] = useState<{ last?: number; p50?: number; p95?: number }>({});
  const [taskStart, setTaskStart] = useState<number | null>(null);
  const [taskEnd, setTaskEnd] = useState<number | null>(null);
  const [taskStatus, setTaskStatus] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());
  const [lastTool, setLastTool] = useState<string | null>(null);
  const stepsRef = useRef<StepState[]>([]);
  stepsRef.current = steps;

  useEffect(() => {
    if (!managerView) return;
    let closed = false;
    let loading = false;
    const sync = async () => {
      if (loading) return;
      loading = true;
      try {
        const response = await fetch(`/api/tasks?tenant_id=${encodeURIComponent(getIdentity()?.tenant_id || "workspace")}`);
        if (!response.ok) throw new Error(response.status === 403 ? "Manager access is required to view activity." : "Activity could not be refreshed.");
        const tasks = await response.json();
        const task = tasks.sort((a:any,b:any)=>String(b.created_at).localeCompare(String(a.created_at)))[0];
        if (closed) return;
        setRefreshError("");
        if (!task) { setTaskId(null); setSteps([]); setTaskStatus(null); setApproval(null); setPolicy(null); setShot(null); setShots({}); return; }
        if (task.task_id !== taskId) { setShot(null); setShots({}); setCursor(null); setSelectedApp(null); setApproval(null); }
        taskIdRef.current = task.task_id;
        const frame = task.erp_browser_frame;
        if (frame?.url) {
          const image = {url: `${frame.url}?t=${frame.captured_at}`, app: "company_erp", step_id: frame.step_id};
          setShot(image);
          setShots(previous => ({...previous, company_erp: image}));
        }
        setPlanVersion(task.plan?.version || 1);
        setPolicy(task.policy || null);
        const rows = (task.plan?.steps || []).map((step:any) => ({...step, status: task.results?.find((result:any)=>result.step_id===step.id)?.status || (task.status === "done" ? "done" : "pending")}));
        const posting = task.erp_post;
        if (posting?.status) rows.push({id:"erp_post",app:"company_erp",action:"post_to_company_erp",status:posting.status === "posted" ? "done" : ["failed","posted_unverified"].includes(posting.status) ? "failed" : posting.status === "running" ? "running" : "waiting",error:posting.status === "posted_unverified" ? "ERP receipt needs verification" : posting.error,path:posting.path});
        setSteps(rows);
        if (task.task_id !== taskId) setTaskId(task.task_id);
        setTaskStatus(task.status);
        if (["done", "failed", "cancelled", "rejected", "blocked"].includes(task.status)) setTaskEnd(previous => previous ?? Date.now());
        if (task.status === "awaiting_approval") setApproval(previous => previous?.status === "pending" ? previous : { status: "pending" });
        else setApproval(previous => previous?.status === "pending" ? null : previous);
      } catch (error) { if (!closed) setRefreshError((error as Error).message || "Activity could not be refreshed."); } finally { loading = false; }
    };
    sync();
    const timer = window.setInterval(sync, 2000);
    return () => { closed = true; window.clearInterval(timer); };
  }, [taskId, managerView]);

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    if (!managerView) return;
    let ws: WebSocket | null = null;
    let closed = false;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    const connect = () => {
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${window.location.host}/ws/voice?session_id=judge-${Math.random().toString(36).slice(2, 7)}`);
      ws.onopen = () => setConnected(true);
      ws.onerror = () => setConnected(false);
      ws.onmessage = (ev) => {
        let e: any;
        try {
          e = JSON.parse(ev.data);
        } catch {
          return;
        }
        handleRef.current(e);
      };
      ws.onclose = () => {
        setConnected(false);
        if (!closed) retryTimer = setTimeout(connect, 2000);
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retryTimer);
      ws?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reconnectKey, managerView]);

  const handleRef = useRef<(event: any) => void>(() => undefined);
  function handle(e: any) {
    switch (e.type) {
      case "plan": {
        const plan = e.plan || {};
        const isNewTask = e.task_id !== taskIdRef.current;
        taskIdRef.current = e.task_id;
        setTaskId(e.task_id);
        setPlanVersion(plan.version || 1);
        setPolicy(e.policy || null);
        setSteps((prev) => {
          const prevById = isNewTask ? {} : Object.fromEntries(prev.map((s) => [s.id, s]));
          return (plan.steps || []).map((s: any) => ({
            id: s.id,
            app: s.app,
            action: s.action,
            status: (prevById as any)[s.id]?.status || "pending",
            path: (prevById as any)[s.id]?.path,
            duration_ms: (prevById as any)[s.id]?.duration_ms,
          }));
        });
        if (e.correction) {
          const c = e.correction;
          const label = c.field === "cartons_received" ? "Cartons" : c.field === "cartons_damaged" ? "Damaged" : c.field;
          setCorrection(`heard: “${c.heard_as}” → ${label} ${c.old_value ?? ""}${c.old_value !== undefined ? " → " : ""}${c.new_value}`);
          setCorrectionAt(Date.now());
        } else if (isNewTask) {
          setCorrection(null);
          setApproval(null);
          setToast(null);
          setShot(null);
          setShots({});
          setSelectedApp(null);
          setCursor(null);
          setTaskStart(null);
          setTaskEnd(null);
          setTaskStatus(null);
        }
        break;
      }
      case "erp_post": {
        if (e.task_id && e.task_id !== taskIdRef.current) return;
        if (e.status === "posted_unverified") {
          setToast(`ERP receipt ${e.external_gr} needs verification. Ask the manager to check the connected ERP.`);
        } else if (e.status === "posted") {
          const how = e.path === "computer_use" ? " · Gemini computer use completed a changed screen" : e.path === "learned_skill" ? " · learned skill, no model calls" : "";
          setToast(`Entered in company ERP as ${e.external_gr}${how}`);
          setTimeout(() => setToast(null), 7000);
        } else if (e.status === "failed") {
          setToast(`Company ERP entry failed — Bolo record saved; manager can retry`);
          setTimeout(() => setToast(null), 7000);
        }
        break;
      }
      case "step_update": {
        if (e.task_id && e.task_id !== taskIdRef.current) return;
        if (e.status === "running") setTaskStart((t) => t ?? Date.now());
        setSteps((prev) => {
          // The company-ERP posting runs after Bolo's own commit, so it is not in the plan: add it when it starts.
          const known = prev.some((s) => s.id === e.step_id);
          const rows = known
            ? prev
            : [...prev, { id: e.step_id, app: e.step_id === "erp_post" ? "company_erp" : e.app, action: e.step_id === "erp_post" ? "post_to_company_erp" : e.action, status: "pending" } as StepState];
          return rows.map((s) =>
            s.id === e.step_id
              ? { ...s, status: e.status, path: e.path ?? s.path, duration_ms: e.duration_ms ?? s.duration_ms, error: e.error }
              : s
          );
        });

        break;
      }
      case "screenshot":
        if (e.task_id && e.task_id !== taskIdRef.current) return;
        if (e.url) {
          const app = String(e.step_id).startsWith("erp_post") ? "company_erp" : stepsRef.current.find((s) => s.id === e.step_id || s.id === String(e.step_id).split("_")[0])?.app || shot?.app || "erp";
          const image = { url: `${e.url}?t=${Date.now()}`, app, step_id: e.step_id };
          setShot(image);
          setShots(previous => ({ ...previous, [app]: image }));
        }
        break;
      case "cursor":
        if (e.x !== null && e.x !== undefined) setCursor({ x: e.x, y: e.y, intent: e.intent, op: e.op });
        break;
      case "toast":
        setToast(e.message);
        setTimeout(() => setToast(null), 6000);
        break;
      case "approval": {
        const a = e.approval || {};
        if ((a.task_id || e.task_id) !== taskIdRef.current) return;
        setApproval({ status: a.status, approver: a.approver });
        if (a.status === "pending") {
          setSteps((prev) =>
            prev.map((s) => (s.status === "pending" && (s.action === "send_claim" || s.app === "sheets") ? { ...s, status: "waiting" } : s))
          );
        }
        break;
      }
      case "tool_call": {
        const args = Object.entries(e.args || {})
          .filter(([k]) => !["utterance_summary", "supplier_confidence"].includes(k))
          .map(([k, v]) => `${k}=${v}`)
          .join(", ");
        setLastTool(`${e.name}(${args})`);
        break;
      }
      case "latency":
        setVoice({ last: e.voice_ms ?? e.last_ms ?? e.last, p50: e.p50_ms ?? e.p50, p95: e.p95_ms ?? e.p95 });
        break;
      case "task_status":
        if (e.task_id !== taskIdRef.current) return;
        setTaskStatus(e.status);
        if (["done","failed","cancelled","rejected","blocked","undone"].includes(e.status)) setTaskEnd(Date.now());
        break;
    }
  }
  handleRef.current = handle;
  const taskIdRef = useRef<string | null>(taskId);
  taskIdRef.current = taskId;

  const taskMs = taskStart ? (taskEnd ?? now) - taskStart : 0;
  const awaitingApproval = approval?.status === "pending";
  const activeApp = useMemo(() => {
    const running = steps.find((s) => s.status === "running");
    return running?.app || shot?.app || "erp";
  }, [steps, shot]);
  const displayedApp = selectedApp || activeApp;
  const displayedShot = selectedApp ? shots[selectedApp] : shot;
  const flashCorrection = now - correctionAt < 2500;

  if (!managerView) return <main className="identity-page"><section className="identity-card"><h1>Manager sign-in required</h1><p>Live workspace shows your team’s delivery activity. The current account is an employee account.</p><p>{compact ? "Choose Manager in the demo sidebar and sign in with a manager or organization account, then return here." : "Sign in with your manager or organization account to view team activity."}</p><AccountMenu /></section></main>;

  const automation = (
    <div className={`judge-root ${compact ? "compact" : ""}`}>
      <div className="judge-top">
        <div className="judge-title">
          <span className="judge-dot" /> Bolo · live workspace
          {taskId && <span className="judge-task">Latest delivery</span>}
        </div>
        <div className="workspace-summary" aria-label="Delivery progress">
          <div><span>Delivery status</span><strong>{taskStatus ? statusLabel(taskStatus) : "Ready for a delivery"}</strong></div>
          <div><span>Next step</span><strong>{awaitingApproval ? "Manager review" : taskStatus === "done" ? (steps.some(step=>step.id==="erp_post" && step.status==="failed") ? "Verify connected ERP" : steps.some(step=>step.id==="erp_post" && ["running","waiting"].includes(step.status)) ? "Posting to connected ERP" : "Review saved records") : taskStatus === "failed" || taskStatus === "blocked" ? "Review the issue" : taskStatus === "awaiting_confirm" ? "Supervisor confirmation" : taskStatus === "running" || taskStatus === "queued" ? "Bolo is processing" : "Submit a delivery"}</strong></div>
        </div>
      </div>

      <div className="workspace-connection" role="status">{connected ? "Activity feed connected" : "Activity feed disconnected. Reconnecting…"}{!connected && <button className="btn-outline" onClick={() => setReconnectKey(key => key + 1)}>Reconnect</button>}</div>
      {refreshError && <p className="queue-error" role="alert">{refreshError} The last successful view may be out of date.</p>}
      {awaitingApproval && <div className="judge-banner">Human approval required · {policy?.reasons?.[0] || "manager decision pending"}</div>}
      {approval?.status === "approved" && <div className="judge-banner ok">Approved by {approval.approver || "manager"} · resuming</div>}
      {taskStatus === "failed" && <div className="judge-banner">Delivery needs attention. Review the failed step before retrying.</div>}

      <div className="judge-body">
        <div className="judge-workspace">
          <div className="ws-tabs" aria-label="Application snapshots">
            {APPS.map((a) => (
              <button key={a} className={`ws-tab ${displayedApp === a ? "active" : ""}`} aria-pressed={displayedApp === a} onClick={() => setSelectedApp(a)}>{APP_LABEL[a]}</button>
            ))}
            <button className={`ws-tab ${selectedApp === null ? "active" : ""}`} aria-pressed={selectedApp === null} onClick={() => setSelectedApp(null)}>Follow activity</button>
          </div>
          {selectedApp && <div className="snapshot-note">Latest captured view of {APP_LABEL[selectedApp]}. Select Follow activity to track Bolo automatically.</div>}
          <div className="ws-screen">
            {displayedShot ? (
              <div className="ws-shot-wrap">
                <img className="ws-shot" src={withSlot(displayedShot.url)} alt="Live cloud browser" />
                {cursor && !selectedApp && (
                  <div
                    className="ws-cursor"
                    style={{ left: `${(cursor.x / 1280) * 100}%`, top: `${(cursor.y / 800) * 100}%` }}
                    title={cursor.intent || cursor.op}
                  />
                )}
              </div>
            ) : (
              <div className="ws-empty"><strong>{selectedApp ? `No ${APP_LABEL[selectedApp]} snapshot yet` : "Your task will appear here"}</strong><p>{managerView ? "Employee delivery activity appears here. Review confirmed documents and approval requests in your manager workspace." : "Confirm a delivery to follow its progress here."}</p>{compact ? <p>Choose Supervisor in the demo sidebar to submit a delivery, or Manager to review approvals. This screen shows live execution activity.</p> : managerView ? <a className="btn-primary" href="/manager">Review deliveries</a> : onStartTask ? <button className="btn-primary" onClick={onStartTask}>Open worker assistant</button> : <a className="btn-primary" href="/worker">Open worker assistant</a>}</div>
            )}
            {cursor?.intent && !selectedApp && <div className="ws-intent">Gemini computer use: {cursor.intent}</div>}
            {toast && <div className="ws-toast">{toast}</div>}
          </div>
        </div>

        <div className="judge-panel">
          <div className="panel-head">Agent steps</div>
          {steps.length === 0 && <div className="panel-empty">Waiting for a spoken task…</div>}
          <ol className="step-list">
            {steps.map((s) => (
              <li key={s.id} className={`step ${s.status}`}>
                <span className="step-icon">
                  {s.status === "done" ? "✓" : s.status === "running" ? "●" : s.status === "failed" ? "✕" : s.status === "waiting" ? "⏸" : "○"}
                </span>
                <span className="step-name">{STEP_LABELS[s.action] || `${s.app} · ${s.action}`}</span>
                <span className="step-meta">
                  {s.path === "computer_use" && <span className="cu-badge">Gemini computer use</span>}
                  {s.path === "learned_skill" && <span className="cu-badge learned">learned skill</span>}
                  {fmtMs(s.duration_ms)}
                </span>
              </li>
            ))}
          </ol>
          {correction && <div className={`panel-line correction ${flashCorrection ? "flash" : ""}`}>{correction}</div>}
          {policy && (
            <div className="panel-line policy">
              Policy trigger: {policy.verdict === "needs_approval" ? (taskStatus === "done" ? "exception reviewed before execution" : "manager review required") : policy.verdict}
              {policy.claim_value_inr ? ` · claim ₹${Math.round(policy.claim_value_inr).toLocaleString("en-IN")}` : ""}
              {policy.reasons?.[0] ? ` · ${policy.reasons[0]}` : ""}
            </div>
          )}
        </div>
      </div>
    </div>
  );
  return getIdentity() && !technicalOnly ? <DeliveryHub automation={automation}/> : automation;
}
