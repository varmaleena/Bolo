import { useEffect, useState } from "react";
import { readDraft } from "./uiState";
import { getIdentity } from "./identity";

export default function ERPView({tenantId}: {tenantId?:string}) {
  const organization=readDraft<any>("selectedOrg",null);
  const tenant=getIdentity()?.tenant_id || tenantId || organization?.id || "workspace";
  const language=readDraft("language","English");
  const [tab,setTab]=useState<"documents"|"receipts"|"claims"|"ledger"|"inventory">("documents");
  const [data,setData]=useState<any>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [analysis,setAnalysis]=useState<any>(null);
  async function refresh() {
    try {
      const response=await fetch(`/api/erp?tenant_id=${encodeURIComponent(tenant)}`);
      if (!response.ok) throw Error("Unable to load ERP records.");
      setData(await response.json());setError("");
    } catch (failure) {setError(failure instanceof Error ? failure.message : "Unable to connect.");}
  }
  useEffect(()=>{refresh();const timer=setInterval(refresh,10000);return()=>clearInterval(timer);},[tenant]);
  async function upload(file:File) {
    setBusy(true);setError("");
    try {
      const form=new FormData();form.append("file",file);
      const response=await fetch(`/api/images/analyze?tenant_id=${encodeURIComponent(tenant)}&language=${encodeURIComponent(language)}`,{method:"POST",body:form});
      const result=await response.json();
      if (!response.ok) throw Error(result.detail || "Image analysis failed. No invoice was created.");
      setAnalysis(result);await refresh();
    } catch(failure) {setError(failure instanceof Error ? failure.message : "Analysis unavailable. Please retry.");}
    finally {setBusy(false);}
  }
  const rows=data?.[tab] || [];
  return <main className="erp-page">
    <header className="erp-heading"><div><span className="erp-eyebrow">YOUR OPERATIONS</span><h1>Bolo ERP</h1><p>Documents, receipts, claim drafts and shortage records from your actual work.</p></div><a className="btn-outline" href="/manager">Review deliveries</a></header>
    <section className="erp-upload clean-card"><div><h2>Understand a photo or invoice</h2><p>Upload your own image or PDF. Gemini extracts readable details and summarizes what it can see. Missing values stay empty.</p></div><label className={`btn-primary ${busy?"is-busy":""}`}>{busy?"Analyzing your image…":"Upload image"}<input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" disabled={busy} aria-label="Upload image for analysis" onChange={event=>{const file=event.target.files?.[0];if(file) upload(file);event.target.value="";}} /></label></section>
    {error && <p className="queue-error" role="alert">{error} <button className="btn-outline" onClick={refresh}>Retry loading</button></p>}
    {analysis && <section className="clean-card erp-analysis"><h2>Document analysis</h2><p>{analysis.summary}</p><dl>{Object.entries({Supplier:analysis.supplier,Invoice:analysis.invoice_no,Date:analysis.invoice_date,"Purchase order":analysis.po_ref,Quantity:analysis.invoice_qty,Currency:analysis.currency,Subtotal:analysis.subtotal,Tax:analysis.tax_amount,Total:analysis.total_amount}).filter(([,value])=>value!==null&&value!==undefined&&value!=="").map(([label,value])=><div key={label}><dt>{label}</dt><dd>{String(value)}</dd></div>)}</dl>{analysis.observations?.map((value:string,index:number)=><p key={index}>{value}</p>)}<p className="erp-caption">Analysis does not create a receipt. Confirm the actual delivery through the voice assistant.</p></section>}
    <nav className="erp-tabs" aria-label="ERP records">{(["documents","receipts","inventory","claims","ledger"] as const).map(key=><button className={tab===key?"btn-primary":"btn-outline"} aria-pressed={tab===key} key={key} onClick={()=>setTab(key)}>{({documents:"Invoices & photos",receipts:"Goods receipts",inventory:"Item receipts",claims:"Claim drafts",ledger:"Shortage ledger"})[key]} <span>{data?.[key]?.length ?? "—"}</span></button>)}</nav>
    <div className="erp-table-wrap clean-card"><table><thead><tr><th>Record</th><th>Supplier / description</th><th>Details</th><th>Status</th></tr></thead><tbody>{rows.map((row:any)=><tr key={row.analysis_id||row.id}><td>{row.invoice_no||row.challan_no||row.id||row.analysis_id}</td><td>{row.description || row.supplier || row.summary}{row.description && <small> · {row.supplier}</small>}</td><td>{tab==="documents"?row.summary:tab==="inventory"?`Received ${row.received} ${row.unit || ""} · Damaged ${row.damaged} · Undamaged ${row.usable} · Available ${row.available ?? 0} · Held ${row.held ?? row.received} · Rejected ${row.rejected ?? 0}`:`Received ${row.received} · Damaged ${row.damaged} · Claim ${row.currency || ""} ${row.claim_inr}`}</td><td>{row.delivery_status||row.status||row.document_type}</td></tr>)}</tbody></table>{!rows.length&&<p className="erp-empty">{data?"No records yet. Upload a real document or confirm a delivery to begin.":"Loading your records…"}</p>}</div>
    <p className="erp-caption">Item totals reflect recorded receiving, not outbound movements. Claims are stored drafts. No email is sent and no Google Sheet is updated without a connected account.</p>
  </main>;
}
