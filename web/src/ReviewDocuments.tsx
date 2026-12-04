import DocumentPreview from "./DocumentPreview";
import InvoiceBilling from "./InvoiceBilling";
import DocumentDelivery from "./DocumentDelivery";
import ErpPostStatus from "./ErpPostStatus";
import { useEffect, useState } from "react";
import { getIdentity } from "./identity";

export default function ReviewDocuments() {
  const [rows, setRows] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [query,setQuery]=useState("");
  const [page,setPage]=useState(0);
  const [expanded,setExpanded]=useState<string|null>(null);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    let stopped = false;
    const refresh = async () => {
      try {
        const response = await fetch(`/api/review-documents?tenant_id=${encodeURIComponent(getIdentity()?.tenant_id || "workspace")}`);
        if (!response.ok) throw new Error("Unable to load delivery documents.");
        const result = await response.json();
        if (!stopped) { setRows(result); setError(""); setLoaded(true); }
      } catch (e) { if (!stopped) { setError((e as Error).message); setLoaded(true); } }
    };
    void refresh(); const timer = setInterval(refresh, 10000);
    return () => { stopped = true; clearInterval(timer); };
  }, []);
  const filtered=rows.filter(row=>[row.supplier,row.id,row.task_id,row.source_document?.invoice_no,row.source_document?.po_ref].some(value=>String(value||"").toLowerCase().includes(query.trim().toLowerCase())));
  const safePage=Math.min(page,Math.max(0,Math.ceil(filtered.length/10)-1));
  return <section className="clean-card review-documents"><h2>Delivery documents</h2><p>Employee-confirmed delivery reports and damage claim drafts, prepared from the uploaded challan and actual delivery details.</p>
    <label className="document-search">Find a delivery document<input type="search" value={query} placeholder="Supplier, document number or task ID" onChange={event=>{setQuery(event.target.value);setPage(0);}}/></label>
    {error && <p role="alert" className="queue-error">{error}</p>}
    {!rows.length && !error && <p>{loaded ? "No confirmed deliveries yet. Documents appear here after an employee confirms a delivery." : "Loading delivery documents…"}</p>}
    {filtered.slice(safePage*10,safePage*10+10).map(row => <article key={row.id} className="review-document"><div><strong>{row.supplier}</strong><p>{row.kind === "damage_claim_draft" ? "Damage claim draft" : "Delivery reconciliation"} · {row.status.replaceAll("_", " ")}</p>{row.received != null && <p>Received {row.received} · Damaged {row.damaged} · Claim {row.currency || ""} {row.claim_amount}</p>}<small>{row.id}</small></div><div><a className="btn-outline" href={row.pdf_url}>Download PDF</a>{row.source_document?.image_url && <p><a href={row.source_document.image_url}>View original challan</a></p>}</div><details open={expanded===row.id} onToggle={event=>{if(event.currentTarget.open)setExpanded(row.id);else if(expanded===row.id)setExpanded(null);}}><summary>Review source and delivery details</summary><dl>{Object.entries({"Challan":row.source_document?.challan_no,"Invoice":row.source_document?.invoice_no,"Purchase order":row.source_document?.po_ref,"Document quantity":row.source_document?.invoice_qty,"Unit value":row.source_document?.unit_price,"Currency":row.source_document?.currency,"Original total":row.source_document?.total_amount}).filter(([,v])=>v!==null&&v!==undefined).map(([label,value])=><div key={label}><dt>{label}</dt><dd>{String(value)}</dd></div>)}</dl>{row.source_document?.items?.map((item:any,index:number)=><p key={index}>{item.description} · {item.qty ?? item.quantity ?? "—"} {item.unit || ""}</p>)}<DocumentPreview url={row.source_document?.image_url} label="Original document" openLabel="Open full document"/></details>{expanded===row.id&&<><ErpPostStatus taskId={row.task_id}/><DocumentDelivery taskId={row.task_id}/><InvoiceBilling taskId={row.task_id} status={row.status}/></>}</article>)}
    {!!rows.length&&!filtered.length&&<p>No documents match your search.</p>}
    {filtered.length>10&&<nav className="queue-pagination" aria-label="Document pages"><button className="btn-outline" disabled={safePage===0} onClick={()=>setPage(safePage-1)}>Previous</button><span>{safePage+1} / {Math.ceil(filtered.length/10)}</span><button className="btn-outline" disabled={(safePage+1)*10>=filtered.length} onClick={()=>setPage(safePage+1)}>Next</button></nav>}
  </section>;
}
