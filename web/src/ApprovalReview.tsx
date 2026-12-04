import { useMembership } from "./useIdentity";
import { managerCopy } from "./managerCopy";
import { jobLabel } from "./uiLanguage";
import { useEffect,useState } from 'react';
import DocumentPreview from './DocumentPreview';
export default function ApprovalReview({approval,expanded,onOpen,onDecision,busy}:{approval:any;expanded:boolean;onOpen:()=>void;onDecision:(id:string,decision:'approved'|'rejected',reason?:string)=>void;busy:boolean}){
 const member=useMembership();const text=managerCopy(member?.language);
 const [context,setContext]=useState<any>(null);const [error,setError]=useState('');const [attempt,setAttempt]=useState(0);const [rejecting,setRejecting]=useState(false);const [reason,setReason]=useState('');
 useEffect(()=>{if(!expanded)return;let active=true;setContext(null);setError('');(async()=>{try{const response=await fetch(`/api/tasks/${approval.task_id}/review-context`);const data=await response.json();if(!response.ok)throw Error(text.error);if(active)setContext(data);}catch(e){if(active)setError((e as Error).message);}})();return()=>{active=false;};},[expanded,approval.task_id,approval.status,attempt,member?.language]);
 const stale=context && (context.plan_version!==approval.plan_version || context.status!=='awaiting_approval');
 const actual=context?.actual||{};const source=context?.source_document||{};
 return <article className={`approval-review clean-card ${expanded?'expanded':''}`}>
 <button className="approval-review-summary" onClick={onOpen} aria-expanded={expanded}><span><strong>{approval.payload?.supplier||text.reviewTitle}</strong><small>{approval.payload?.po_ref || approval.task_id}</small>{!expanded&&<small className="review-open-action">{text.reviewTitle} →</small>}</span><span><strong>₹{Number(approval.payload?.claim_value_inr||0).toLocaleString('en-IN')}</strong><span className="status-pill">{approval.status==='pending'?text.needsReview:approval.status==='approved'?text.approved:text.rejected}</span></span></button>
 {expanded&&<div className="approval-review-body">{error&&<p role="alert">{error} <button className="btn-outline" onClick={()=>setAttempt(attempt+1)}>{text.retry}</button></p>}{!context&&!error&&<p role="status">{text.loadingContext}</p>}
 {context&&<><header className="review-context-heading"><div><h3>{text.reviewTitle}</h3><p>{context.worker_name||text.employee} · {jobLabel(context.job_role,member?.language)}</p></div><a href={context.review_pdf_url} className="btn-outline">{text.download}</a></header>
 <div className="review-facts-grid"><div><small>{text.documentQuantity}</small><strong>{source.invoice_qty??text.unreadable}</strong></div><div><small>{text.received}</small><strong>{actual.cartons_received}</strong></div><div><small>{text.damaged}</small><strong>{actual.cartons_damaged}</strong></div><div><small>{text.claim}</small><strong>{context.currency} {Number(context.claim_amount).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2})}</strong></div></div>
 <section className="review-reasons"><strong>{text.reasons}</strong><ul>{context.reasons.map((reason:string)=><li key={reason}>{reason}</li>)}</ul></section>
 <div className="review-evidence-grid"><DocumentPreview url={source.image_url} label={text.source} openLabel={text.openSource} firstPageLabel={text.firstPage} expanded/><DocumentPreview url={context.damage_photo_url} label={text.evidence} openLabel={text.openEvidence} expanded/>{!context.damage_photo_url&&<p className="review-evidence-missing">{text.noEvidence}</p>}</div>
 {actual.items?.length>0&&<div className="review-items"><h4>{text.items}</h4>{actual.items.map((item:any,index:number)=><p key={index}><strong>{item.description}</strong> · {text.received}: {item.received} · {text.damaged}: {item.damaged} · {item.unit} · {text.claim}: {context.currency} {item.claim_amount}</p>)}</div>}
 {actual.operational_details&&Object.keys(actual.operational_details).length>0&&<details><summary>{text.operations}</summary>{Object.entries(actual.operational_details).map(([key,value])=><p key={key}>{key.replaceAll('_',' ')}: {typeof value==='object'?JSON.stringify(value):String(value)}</p>)}</details>}
 {stale&&<p role="alert">{text.changed}</p>}
 {rejecting&&<form className="review-rejection" onSubmit={event=>{event.preventDefault();if(reason.trim().length>=3)onDecision(approval.id,'rejected',reason.trim());}}><label>{text.reason}<textarea required minLength={3} maxLength={500} value={reason} onChange={event=>setReason(event.target.value)} placeholder={text.reasonHint}/></label><button className="btn-primary" disabled={busy||stale||reason.trim().length<3}>{text.confirmRejection}</button></form>}
 {approval.status==='pending'&&<footer className="review-decision-bar"><p>{text.version.replace('{version}',String(context.plan_version))}</p><div><button className="btn-outline" disabled={busy||stale} onClick={()=>setRejecting(!rejecting)}>{rejecting?text.cancelRejection:text.reject}</button><button className="btn-primary" disabled={busy||stale||rejecting} onClick={()=>onDecision(approval.id,'approved')}>{busy?text.saving:text.approve}</button></div></footer>}
 </>}
 </div>}
 </article>;
}
