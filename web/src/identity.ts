export type Membership = { uid: string; tenant_id: string; name: string; access_role: "employee" | "manager" | "admin" | "owner"; job_role: string; language: string; status: string; location?: string; phone?: string; email?: string };
export type Identity = { user: { uid: string; name: string; phone?: string; email?: string }; tenant_id: string | null; memberships: Membership[]; organization: { id: string; name: string } | null; remember_device?: boolean };
let identity: Identity | null = null;
const listeners = new Set<() => void>();
export function subscribeIdentity(listener:()=>void) { listeners.add(listener);return ()=>{listeners.delete(listener);}; }
export function updateMemberProfile(update: Partial<Membership>) {
  if (!identity) return;
  setIdentity({...identity,memberships:identity.memberships.map(row=>row.tenant_id===identity!.tenant_id?{...row,...update}:row)});
}
export const getIdentity = () => identity;
export const getMembership = () => identity?.memberships.find(row => row.tenant_id === identity?.tenant_id);
export const roleHome = (role?: string) => role === "employee" ? "/worker" : "/manager";
export function clearPrivateDrafts() {
  if (typeof window === "undefined") return;
  for (const name of ["localStorage","sessionStorage"] as const) {
    try { const storage=window[name];for (const key of Object.keys(storage)) if (key.startsWith("bolo.live.v1.") || key.startsWith("bolo_worker_token") || key.startsWith("bolo_manager_token")) storage.removeItem(key); } catch { /* Unavailable storage is not used. */ }
  }
}
export function draftStorage(): Storage { return getIdentity()?.remember_device === true ? localStorage : sessionStorage; }
export function setIdentity(value: Identity | null) { if (!value || identity && value.user.uid !== identity.user.uid) clearPrivateDrafts(); identity = value;listeners.forEach(listener=>listener()); }
export async function identityAPI(path: string, body?: unknown, method = "POST") {
  const response = await fetch(`/api/identity/${path}`, body === undefined ? { credentials: "same-origin" } : { method, credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await response.json();
  if (response.ok && ["login","logout","organization","organizations"].includes(path)) clearPrivateDrafts();
  if (response.status === 401) clearPrivateDrafts();
  if (!response.ok) throw Object.assign(new Error(data.detail || "The request could not be completed."), { status: response.status });
  return data;
}
