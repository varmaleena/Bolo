import { useEffect,useState } from 'react';
import { useMembership } from './useIdentity';
import { managerCopy } from './managerCopy';
export default function DocumentDelivery({taskId}:{taskId:string}){
 const [rows,setRows]=useState<any[]>([]);const [error,setError]=useState('');const member=useMembership();const text=managerCopy(member?.language);
 const load=async()=>{const response=await fetch(`/api/tasks/${taskId}/deliveries`);const data=await response.json();if(!response.ok)throw Error(text.loadError);setRows(data.filter((row:any)=>row.channel!=='in_app'));};
 useEffect(()=>{let active=true;const refresh=()=>{if(active)void load().catch(()=>setError(text.loadError));};refresh();const timer=setInterval(refresh,10000);return()=>{active=false;clearInterval(timer);};},[taskId,member?.language]);
 const label=(row:any)=>row.provider_status==='recorded'?text.recorded:row.status==='accepted'?text.accepted:({pending:text.queued,sending:text.queued,sent:text.sent,delivered:text.delivered,read:text.read,failed:text.failed,blocked:text.blocked,uncertain:text.uncertain,cancelled:text.cancelled} as Record<string,string>)[row.status]||text.status;
 return <details><summary>{text.external}</summary>{error&&<p role="alert">{error}</p>}{!rows.length&&<p>{text.noDelivery}</p>}{rows.map(row=>{
 const reconcile=row.channel==='sheets'&&row.invoice_id&&row.provider_status==='recorded'&&row.status==='accepted';
 return <div key={row.id}><p>{row.channel==='sheets'?'Google Sheets':row.channel==='whatsapp'?'WhatsApp':'Email'} · {label(row)}</p>
 {row.error&&<p>{row.status==='uncertain'?text.uncertain:row.status==='blocked'?text.blocked:text.failed}</p>}
 {(['failed','blocked','uncertain'].includes(row.status)||reconcile)&&<button className="btn-outline" onClick={async()=>{
 if(row.status==='uncertain'&&!window.confirm(text.uncertainConfirm))return;
 try{const response=await fetch(`/api/tasks/${taskId}/deliveries/${row.id}/retry`,{method:'POST'});if(!response.ok)throw Error(text.loadError);await load();setError('');}catch{setError(text.loadError);}
 }}>{reconcile?text.reconcile:text.retryDelivery}</button>}</div>;
 })}</details>;
}
