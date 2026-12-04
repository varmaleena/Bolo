import EnterpriseSettings from "./EnterpriseSettings";
import { useEffect, useState } from "react";
import { getIdentity, getMembership, identityAPI, type Membership } from "./identity";

export default function OrganizationAdmin() {
  const [data, setData] = useState<{ employees: Membership[]; invitations: any[] }>({ employees: [], invitations: [] });
  const [section,setSection]=useState<"people"|"billing"|"delivery">("people");
  const [roles, setRoles] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [invite, setInvite] = useState("");
  const [form, setForm] = useState({ name: "", contact: "", access_role: "employee", job_role: "Warehouse Supervisor", location: "", manager_uid: "" });
  const load = async () => { setData(await identityAPI("employees")); };
  useEffect(() => { void Promise.all([load(), identityAPI("job-roles").then(setRoles)]).catch(e => setError(e.message)); }, []);
  const member = getMembership();
  if (!member || !["owner", "admin"].includes(member.access_role)) return <main className="organization-admin"><h1>Organization access required</h1><p>Ask your administrator to manage employee access.</p></main>;
  return <main className="organization-admin"><header><span className="identity-eyebrow">ORGANIZATION</span><h1>{getIdentity()?.organization?.name}</h1><p>Manage your people, job assignments, and workspace access.</p></header>
    {error && <p role="alert" className="identity-error">{error}</p>}
    <nav className="admin-sections" aria-label="Organization sections">{([['people','People & access'],['billing','Business & billing'],['delivery','Integrations']] as const).map(([id,label])=><button key={id} className={section===id?'btn-primary':'btn-outline'} aria-pressed={section===id} onClick={()=>setSection(id)}>{label}</button>)}</nav>
    {section!=='people'&&<EnterpriseSettings mode={section}/>}
    {section==='people'&&<section aria-label="People and access">
    <form onSubmit={async event => { event.preventDefault(); setBusy(true); setError(""); setInvite(""); try { const result = await identityAPI("invitations", { ...form, manager_uid: form.manager_uid || null }); setInvite(new URL(result.invite_path, location.origin).href); await load(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); } }}>
      <label>Employee name<input required maxLength={120} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></label>
      <label>Phone with country code or Google email<input required placeholder="+91 … or name@company.com" value={form.contact} onChange={e => setForm({ ...form, contact: e.target.value })} /></label>
      <label>Workspace access<select value={form.access_role} onChange={e => setForm({ ...form, access_role: e.target.value })}><option value="employee">Employee</option><option value="manager">Manager</option>{member.access_role === "owner" && <option value="admin">Administrator</option>}</select></label>
      <label>Job role<select value={form.job_role} onChange={e => setForm({ ...form, job_role: e.target.value })}>{roles.map(role => <option key={role}>{role}</option>)}</select></label>
      <label>Location<input maxLength={160} value={form.location} onChange={e => setForm({ ...form, location: e.target.value })} /></label>
      <label>Reporting manager<select value={form.manager_uid} onChange={e => setForm({ ...form, manager_uid: e.target.value })}><option value="">Unassigned</option>{data.employees.filter(row => row.status === "active" && row.access_role !== "employee").map(row => <option key={row.uid} value={row.uid}>{row.name}</option>)}</select></label>
      <button className="btn-primary" disabled={busy}>{busy ? "Creating invitation…" : "Create invitation"}</button>
    </form>
    {invite && <div className="invite-result" role="status"><strong>Invitation ready</strong><p>Share this link with the employee. Only the invited phone or Google email can accept it. No message has been sent.</p><a href={invite}>{invite}</a><p>Expires in 7 days.</p></div>}
    <h2>Employees · {data.employees.length}</h2><div className="organization-table"><table><thead><tr><th>Employee</th><th>Job and location</th><th>Access</th><th>Status</th><th>Actions</th></tr></thead><tbody>{data.employees.map(row => <tr key={row.uid}><td>{row.name}<small>{row.phone || row.email}</small></td><td>{row.job_role}<small>{row.location || "Location unassigned"}</small></td><td>{row.access_role}</td><td>{row.status}</td><td>{!["owner", "admin"].includes(row.access_role) && <button className="btn-outline" disabled={busy} onClick={async () => { setBusy(true); setError(""); try { await identityAPI(`employees/${encodeURIComponent(row.uid)}`, { status: row.status === "active" ? "suspended" : "active" }, "PATCH"); await load(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); } }}>{row.status === "active" ? "Suspend access" : "Restore access"}</button>}</td></tr>)}</tbody></table></div>
    <h2>Pending invitations · {data.invitations.length}</h2>{data.invitations.length === 0 ? <p>No pending invitations.</p> : <div className="organization-table"><table><thead><tr><th>Name</th><th>Contact</th><th>Job role</th><th>Expires</th></tr></thead><tbody>{data.invitations.map(row => <tr key={row.id}><td>{row.name}</td><td>{row.contact}</td><td>{row.job_role}</td><td>{new Date(row.expires_at * 1000).toLocaleDateString()}</td></tr>)}</tbody></table></div>}
    </section>}
  </main>;
}
