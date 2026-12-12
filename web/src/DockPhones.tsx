import { useEffect, useRef, useState } from "react";
import {dockCopy,dockRequestError} from "./dockCopy";
import type {VoiceLanguage} from "./voiceCopy";
import {withSlot} from "./sessionSlot";

// Driver and supervisor phones at the dock: gate entry, vehicles waiting, and the proof of delivery the driver signs.

type Pod = { id: string; status: string; remarks: string; received: number; damaged: number; short: number; seal_status: string; gr_number: string; debit_note_qty?: number; transporter_claim?: boolean; acknowledged_at?: string };
type Arrival = { id: string; status: string; vehicle_no: string; supplier: string; lr_no: string; packages: number; seal_no?: string; flags: string[]; arrived_at: string; arrived_ts?: number; detention_minutes?: number; refused_reason?: string; pod?: Pod | null };

function usePoll<T>(url: string, connectionError: string, ms = 5000): [T | null, () => Promise<void>, string] {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const active = useRef(false);
  const loading = useRef(false);
  const load = async () => {
    if (loading.current) return;
    loading.current = true;
    try {
      const response = await fetch(url);
      if (!response.ok) throw Error("Delivery updates are unavailable. Please try again.");
      const next = await response.json();
      if (active.current) { setData(next); setError(""); }
    } catch { if (active.current) setError(connectionError); }
    finally { loading.current = false; }
  };
  useEffect(() => {
    active.current = true;
    void load();
    const timer = setInterval(load, ms);
    return () => { active.current = false; clearInterval(timer); };
  }, [url, connectionError]);
  return [data, load, error];
}

export function DriverPanel({ documentId, source, entryStartedAt = 0, language = "English" }: { entryStartedAt?: number; documentId?: string; source?: Record<string,unknown>; language?: VoiceLanguage }) {
  const t = dockCopy(language);
  const [disputing,setDisputing] = useState(false);
  const [disputeNote,setDisputeNote] = useState("");
  const [rows, reload, pollError] = usePoll<Arrival[]>("/api/arrivals?scope=mine",t.connection);
  const [form, setForm] = useState({ vehicle_no: "", supplier: "", lr_no: "", packages: "", seal_no: "", transporter: "" });
  useEffect(()=>{
    if(!documentId || !source)return;
    setForm(previous=>Object.fromEntries(Object.entries(previous).map(([key,value])=>[key,source[key] == null ? value : String(source[key])])) as typeof previous);
  },[documentId]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const entryRows=(rows || []).filter(row=>!entryStartedAt || (row.arrived_ts || Date.parse(row.arrived_at)/1000)>=entryStartedAt);
  const current = entryRows.find((r) => ["at_dock","unloaded","disputed"].includes(r.status)) || entryRows[0];

  const report = async () => {
    setBusy(true); setError("");
    try {
      const response = await fetch("/api/arrivals", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, packages: form.packages ? Number(form.packages) : undefined, document_id: documentId }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(dockRequestError(language,response,data.detail));
      await reload(); setDisputing(false); setDisputeNote("");
    } catch (e) { setError(e instanceof TypeError ? t.connection : (e as Error).message); } finally { setBusy(false); }
  };
  const sign = async (decision: "accepted" | "disputed") => {
    if (!current?.pod) return;
    const note = decision === "disputed" ? disputeNote : "";
    if (decision === "disputed" && !note.trim()) return;
    setBusy(true); setError("");
    try {
      const response = await fetch(`/api/pods/${current.pod.id}/acknowledge`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ decision, note }) });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(dockRequestError(language,response,data.detail));
      await reload(); setDisputing(false); setDisputeNote("");
    } catch (e) { setError(e instanceof TypeError ? t.connection : (e as Error).message); } finally { setBusy(false); }
  };

  return (
    <section className="chat-confirm-card dock-panel" data-testid="driver-panel">
      <strong>{t.gate}</strong>
      {pollError && <p role="alert">{pollError}</p>}
      {current && current.status !== "gated_out" && current.status !== "refused" ? (
        <>
          <p>{current.vehicle_no} · LR {current.lr_no} · {current.packages} {t.packages} · {current.supplier}</p>
          <p className="dock-status">{t[current.status as keyof typeof t] || current.status}</p>
          {current.flags?.map((f) => <p key={f} className="dock-flag">{t[f as keyof typeof t] || f}</p>)}
          {current.pod && (
            <div className="dock-pod" data-testid="driver-pod">
              <strong>{t.pod} {current.pod.id}</strong>
              <p>{current.pod.remarks}</p>
              {!!current.pod.debit_note_qty && <p>{t.shortage}</p>}
              {current.pod.transporter_claim && <p>{t.claim}</p>}
              <p><a href={withSlot(`/api/pods/${current.pod.id}/pdf`)} target="_blank" rel="noreferrer">{t.openPdf}</a></p>
              {current.pod.status === "awaiting_driver" ? (
                <div style={{ display: "flex", gap: 8 }}>
                  <button className="btn-primary" disabled={busy} onClick={() => sign("accepted")}>{t.accept}</button>
                  <button className="btn-outline" disabled={busy} onClick={() => setDisputing(true)}>{t.dispute}</button>
                </div>
              ) : <p>{t.signed}: {current.pod.status === "accepted" ? t.accept : t.dispute}</p>}
            </div>
          )}
        </>
      ) : (
        <>
          {current?.status === "gated_out" && <p className="dock-status">{t.lastTrip}: {t.gated_out}{current.detention_minutes != null ? ` · ${current.detention_minutes} ${t.minutes}` : ""}</p>}
          {current?.status === "refused" && <p className="dock-flag">{t.refused}: {current.refused_reason}</p>}
          <p>{t.speak}</p>
          <div className="dock-form">
            {(["vehicle_no", "supplier", "lr_no", "packages", "seal_no", "transporter"] as const).map((key) => (
              <input key={key} aria-label={t[({vehicle_no:"vehicle",supplier:"supplier",lr_no:"lr",packages:"packages",seal_no:"seal",transporter:"transporter"} as const)[key]]} placeholder={t[({vehicle_no:"vehicle",supplier:"supplier",lr_no:"lr",packages:"packages",seal_no:"seal",transporter:"transporter"} as const)[key]]}
                inputMode={key === "packages" ? "numeric" : undefined} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
            ))}
          </div>
          <button className="btn-primary" disabled={busy} onClick={report}>{busy ? t.saving : t.report}</button>
        </>
      )}
      {disputing && <form className="dock-reason" onSubmit={event=>{event.preventDefault();void sign("disputed");}}><label>{t.disputeReason}<textarea required value={disputeNote} onChange={event=>setDisputeNote(event.target.value)}/></label><button className="btn-primary" disabled={busy || !disputeNote.trim()}>{t.submit}</button><button type="button" className="btn-outline" onClick={()=>setDisputing(false)}>{t.cancel}</button></form>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

export function DockPanel({language = "English", source}: {language?:VoiceLanguage; source?:Record<string, unknown>}) {
  const t = dockCopy(language);
  const [refusing,setRefusing] = useState<Arrival|null>(null);
  const [reason,setReason] = useState("");
  const [busy,setBusy] = useState(false);
  const [rows, reload, pollError] = usePoll<Arrival[]>("/api/arrivals?scope=open",t.connection);
  const [error, setError] = useState("");
  if (!rows?.length) return <section className="chat-confirm-card dock-panel" data-testid="dock-panel">
    <strong>{t.gate}</strong>
    {pollError ? <p role="alert">{pollError}</p> : <p>{({English:"No vehicle arrival recorded yet. The driver reports arrival in Gate entry; the receiving count will then link to that vehicle.",Hinglish:"Abhi gaadi ka aagman darj nahi hai. Driver Gate entry mein aagman darj kare; phir ginti us gaadi se judegi.","हिंदी":"अभी वाहन का आगमन दर्ज नहीं है। ड्राइवर वाहन प्रवेश में आगमन दर्ज करे; फिर गिनती उसी वाहन से जुड़ेगी।","తెలుగు":"వాహనం రాక ఇంకా నమోదు కాలేదు. డ్రైవర్ వాహన ప్రవేశంలో రాకను నమోదు చేస్తే, సరుకు లెక్క ఆ వాహనానికి జత అవుతుంది.","தமிழ்":"வாகன வருகை இன்னும் பதிவாகவில்லை. ஓட்டுநர் வாகன நுழைவில் வருகையைப் பதிவு செய்ததும், சரக்கு எண்ணிக்கை அந்த வாகனத்துடன் இணைக்கப்படும்."})[language]}</p>}
    {source?.vehicle_no != null && <p>{t.vehicle}: {String(source.vehicle_no)}</p>}
    {source?.lr_no != null && <p>{t.lr}: {String(source.lr_no)}</p>}
  </section>;
  const refuse = async (arrival: Arrival) => {
    if (!reason.trim() || busy) return;
    setBusy(true);setError("");
    try {
      const response = await fetch(`/api/arrivals/${arrival.id}/refuse`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reason }) });
      if (!response.ok) throw Error(dockRequestError(language,response,(await response.json().catch(() => ({}))).detail));
      setRefusing(null);setReason("");await reload();
    } catch(error) {setError(error instanceof TypeError ? t.connection : (error as Error).message);} finally {setBusy(false);}
  };
  return (
    <section className="chat-confirm-card dock-panel" data-testid="dock-panel">
      {pollError && <p role="alert">{pollError}</p>}
      <strong>{t.dock}</strong>
      {rows.map((a) => (
        <div key={a.id} className="dock-arrival">
          <p><b>{a.vehicle_no}</b> · {a.supplier}</p>
          <p>LR {a.lr_no} · {a.packages} {t.packages} · {t.seal} {a.seal_no || "—"}</p>
          {a.flags?.map((f) => <p key={f} className="dock-flag">{t[f as keyof typeof t] || f}</p>)}
          <p className="dock-hint">{t.count}</p>
          <button className="btn-outline" onClick={() => setRefusing(a)}>{t.refuse}</button>
        </div>
      ))}
      {refusing && <form className="dock-reason" onSubmit={event=>{event.preventDefault();void refuse(refusing);}}><label>{t.reason}: {refusing.vehicle_no}<textarea required value={reason} onChange={event=>setReason(event.target.value)}/></label><button className="btn-primary" disabled={busy || !reason.trim()}>{t.submit}</button><button type="button" className="btn-outline" onClick={()=>setRefusing(null)}>{t.cancel}</button></form>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
