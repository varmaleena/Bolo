import { useEffect, useState } from "react";

// Driver and supervisor phones at the dock: gate entry, vehicles waiting, and the proof of delivery the driver signs.

type Pod = { id: string; status: string; remarks: string; received: number; damaged: number; short: number; seal_status: string; gr_number: string; debit_note_qty?: number; transporter_claim?: boolean; acknowledged_at?: string };
type Arrival = { id: string; status: string; vehicle_no: string; supplier: string; lr_no: string; packages: number; seal_no?: string; flags: string[]; arrived_at: string; detention_minutes?: number; refused_reason?: string; pod?: Pod | null };

const FLAG_TEXT: Record<string, string> = {
  eway_bill_missing: "E-way bill missing",
  packages_differ_from_document: "Packages differ from the document",
  vehicle_differs_from_document: "Vehicle differs from the document",
};

function usePoll<T>(url: string, ms = 5000): [T | null, () => Promise<void>] {
  const [data, setData] = useState<T | null>(null);
  const load = async () => {
    try {
      const response = await fetch(url);
      if (response.ok) setData(await response.json());
    } catch { /* offline: keep the last state */ }
  };
  useEffect(() => {
    void load();
    const timer = setInterval(load, ms);
    return () => clearInterval(timer);
  }, [url]);
  return [data, load];
}

const STATUS_TEXT: Record<string, string> = { at_dock: "At the dock · waiting for unloading", unloaded: "Unloaded · proof of delivery ready", gated_out: "Gate out done", refused: "Refused at the dock" };

export function DriverPanel({ documentId }: { documentId?: string }) {
  const [rows, reload] = usePoll<Arrival[]>("/api/arrivals?scope=mine");
  const [form, setForm] = useState({ vehicle_no: "", supplier: "", lr_no: "", packages: "", seal_no: "", transporter: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const current = (rows || []).find((r) => r.status === "at_dock" || r.status === "unloaded") || (rows || [])[0];

  const report = async () => {
    setBusy(true); setError("");
    try {
      const response = await fetch("/api/arrivals", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, packages: form.packages ? Number(form.packages) : undefined, document_id: documentId }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(data.detail || "Gate entry failed");
      await reload();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  const sign = async (decision: "accepted" | "disputed") => {
    if (!current?.pod) return;
    const note = decision === "disputed" ? window.prompt("What is wrong in the remarks?") || "" : "";
    if (decision === "disputed" && !note.trim()) return;
    setBusy(true); setError("");
    try {
      const response = await fetch(`/api/pods/${current.pod.id}/acknowledge`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ decision, note }) });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(data.detail || "Could not sign");
      await reload();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <section className="chat-confirm-card dock-panel" data-testid="driver-panel">
      <strong>Gate entry</strong>
      {current && current.status !== "gated_out" && current.status !== "refused" ? (
        <>
          <p>{current.vehicle_no} · LR {current.lr_no} · {current.packages} packages · {current.supplier}</p>
          <p className="dock-status">{STATUS_TEXT[current.status] || current.status}</p>
          {current.flags?.map((f) => <p key={f} className="dock-flag">{FLAG_TEXT[f] || f}</p>)}
          {current.pod && (
            <div className="dock-pod" data-testid="driver-pod">
              <strong>Proof of delivery {current.pod.id}</strong>
              <p>{current.pod.remarks}</p>
              {!!current.pod.debit_note_qty && <p>Shortage goes to the supplier as a debit note.</p>}
              {current.pod.transporter_claim && <p>Damage / seal exception: claim to the transporter.</p>}
              <p><a href={`/api/pods/${current.pod.id}/pdf`} target="_blank" rel="noreferrer">Open POD (PDF)</a></p>
              {current.pod.status === "awaiting_driver" ? (
                <div style={{ display: "flex", gap: 8 }}>
                  <button className="btn-primary" disabled={busy} onClick={() => sign("accepted")}>Accept · theek hai</button>
                  <button className="btn-outline" disabled={busy} onClick={() => sign("disputed")}>Dispute</button>
                </div>
              ) : <p>Signed: {current.pod.status}</p>}
            </div>
          )}
        </>
      ) : (
        <>
          {current?.status === "gated_out" && <p className="dock-status">Last trip: gate out done{current.detention_minutes != null ? ` · ${current.detention_minutes} min at the dock` : ""}</p>}
          {current?.status === "refused" && <p className="dock-flag">Refused: {current.refused_reason}</p>}
          <p>Speak to Bolo, or type the LR details:</p>
          <div className="dock-form">
            {(["vehicle_no", "supplier", "lr_no", "packages", "seal_no", "transporter"] as const).map((key) => (
              <input key={key} aria-label={key} placeholder={{ vehicle_no: "Vehicle number", supplier: "Supplier", lr_no: "LR / bilty number", packages: "Packages on LR", seal_no: "Seal number", transporter: "Transporter" }[key]}
                inputMode={key === "packages" ? "numeric" : undefined} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
            ))}
          </div>
          <button className="btn-primary" disabled={busy} onClick={report}>{busy ? "Saving…" : "Report arrival"}</button>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

export function DockPanel() {
  const [rows, reload] = usePoll<Arrival[]>("/api/arrivals?scope=open");
  const [error, setError] = useState("");
  if (!rows?.length) return null;
  const refuse = async (arrival: Arrival) => {
    const reason = window.prompt(`Reason for refusing ${arrival.vehicle_no}?`);
    if (!reason?.trim()) return;
    const response = await fetch(`/api/arrivals/${arrival.id}/refuse`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reason }) });
    if (!response.ok) setError((await response.json().catch(() => ({}))).detail || "Could not refuse");
    await reload();
  };
  return (
    <section className="chat-confirm-card dock-panel" data-testid="dock-panel">
      <strong>At the dock</strong>
      {rows.map((a) => (
        <div key={a.id} className="dock-arrival">
          <p><b>{a.vehicle_no}</b> · {a.supplier}</p>
          <p>LR {a.lr_no} · {a.packages} packages · seal {a.seal_no || "—"}</p>
          {a.flags?.map((f) => <p key={f} className="dock-flag">{FLAG_TEXT[f] || f}</p>)}
          <p className="dock-hint">Count it and tell Bolo whether the seal is intact.</p>
          <button className="btn-outline" onClick={() => refuse(a)}>Refuse vehicle</button>
        </div>
      ))}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
