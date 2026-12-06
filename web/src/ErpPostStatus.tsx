import { useEffect, useState } from "react";

// The same receipt entered in the organization's existing web ERP by operating its screens (no API integration).
export default function ErpPostStatus({ taskId }: { taskId: string }) {
  const [state, setState] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = async () => {
    const response = await fetch(`/api/tasks/${taskId}/erp-post`);
    if (response.ok) setState(await response.json());
  };
  useEffect(() => {
    let active = true;
    let loading = false;
    setState(null);
    setError("");
    const refresh = async () => {
      if (loading) return;
      loading = true;
      try {
        const response = await fetch(`/api/tasks/${taskId}/erp-post`);
        if (!response.ok) throw Error("ERP status is unavailable. Please try again.");
        const next = await response.json();
        if (active) { setState(next); setError(""); }
      } catch (e) { if (active) setError((e as Error).message); }
      finally { loading = false; }
    };
    void refresh();
    const timer = setInterval(refresh, 5000);
    return () => { active = false; clearInterval(timer); };
  }, [taskId]);
  if (!state?.configured) return error ? <p role="alert">{error}</p> : null;
  const retry = async () => {
    setBusy(true); setError("");
    try {
      const response = await fetch(`/api/tasks/${taskId}/erp-post/retry`, { method: "POST" });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(data.detail || "Retry failed");
      await load();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  const how = state.path === "computer_use" ? "Gemini computer use (screen had changed)" : state.path === "learned_skill" ? "learned skill" : state.path === "skill" ? "recorded skill" : "";
  return (
    <section className="erp-post-status" data-testid="erp-post-status">
      <h4>{state.target}</h4>
      {state.status === "voided" ? <p>ERP receipt <strong>{state.external_gr}</strong> was voided.</p> : state.status === "void_pending" ? <p>ERP reversal is pending. Bolo records are voided.</p> : state.status === "cancel_requested" || state.status === "cancelled" ? <p>ERP posting cancelled.</p> : state.status === "posted_unverified" ? <p>Receipt <strong>{state.external_gr}</strong> needs verification in the connected ERP.</p> : state.external_gr ? <p>Entered as <strong>{state.external_gr}</strong>{how && ` · ${how}`}{state.duration_ms ? ` · ${(state.duration_ms / 1000).toFixed(1)} s` : ""}</p>
        : state.status === "running" ? <p>Entering through the ERP screens…</p>
        : state.status === "queued" ? <p>Queued: the ERP browser is entering another receipt first.</p>
        : state.status === "failed" ? <p>Not entered: {state.error}</p>
        : <p>Waiting for the receipt to be confirmed.</p>}
      {!state.external_gr && !["running", "queued"].includes(state.status ?? "") && state.status && <button className="btn-outline" onClick={retry} disabled={busy}>{busy ? "Entering…" : "Retry entry in ERP"}</button>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
