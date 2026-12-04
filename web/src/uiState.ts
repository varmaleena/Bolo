import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { getIdentity, draftStorage } from "./identity.ts";
function draftKey(key: string) { const user = getIdentity(); return user ? `bolo.live.v1.${user.user.uid}.${user.tenant_id}.${key}` : `bolo.live.v1.${key}`; }

// Versioned browser drafts contain UI state only. Credentials stay in the HttpOnly session cookie.
export function readDraft<T>(key: string, initial: T, storage?: Pick<Storage, "getItem">, now = Date.now()): T {
  try {
    const saved = JSON.parse((storage || draftStorage()).getItem(draftKey(key)) || "null");
    if (!saved || typeof saved.at !== "number" || saved.at > now || now - saved.at >= 86400000 || !("value" in saved)) return initial;
    if (initial !== null && (Array.isArray(initial) ? !Array.isArray(saved.value) : typeof saved.value !== typeof initial)) return initial;
    return saved.value;
  } catch { return initial; }
}
export function useDraft<T>(key: string, initial: T): [T, Dispatch<SetStateAction<T>>] {
  const [value, setValue] = useState<T>(() => readDraft(key, initial));
  useEffect(() => {
    try { draftStorage().setItem(draftKey(key), JSON.stringify({ at: Date.now(), value })); }
    catch { /* Storage may be unavailable or full; the current session remains usable. */ }
  }, [key, value]);
  return [value, setValue];
}
export type WorkspaceContext = {
  worker: string; organization: string; managerSignedIn: boolean;
  pending: number; taskId: string | null; taskStatus: string; connected: boolean;
};
export function filterApprovals(rows: any[], query: string, status: string) {
  const term = query.trim().toLowerCase();
  return rows.filter(row => (status === "all" || row.status === status) &&
    [row.id, row.task_id, row.payload?.supplier, row.payload?.po_ref].some(value => String(value || "").toLowerCase().includes(term)))
    .sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending"));
}
export function statusLabel(status: string) {
  return ({ done: "Completed", failed: "Needs attention", blocked: "Blocked by policy", planning: "Preparing task", confirmed: "In progress", approved: "Approved", awaiting_confirm: "Review required", awaiting_approval: "Awaiting approval", awaiting_confirmation: "Review required", running: "In progress", cancelled: "Cancelled", rejected: "Rejected" } as Record<string, string>)[status] || status.replaceAll("_", " ");
}
