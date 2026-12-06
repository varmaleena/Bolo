import { withSlot } from "./sessionSlot";
import { useState } from 'react';
export default function DocumentPreview({url,label,openLabel=label,expanded=false,firstPageLabel='PDF · first page preview'}:{url?:string|null;label:string;openLabel?:string;expanded?:boolean;firstPageLabel?:string}){
 const [open,setOpen]=useState(expanded);const [failed,setFailed]=useState(false);
 if(!url)return null;
 url=withSlot(url);
 const pdf=/\.pdf(?:[?#]|$)/i.test(url);
 return <section className="document-preview"><div className="document-preview-heading"><strong>{label}</strong><a href={url} target="_blank" rel="noreferrer">{openLabel} ↗</a></div>
 {!expanded&&<button type="button" className="btn-outline" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?'−':'+'} {label}</button>}
 {open&&<div className="document-preview-canvas">{pdf&&<p className="pdf-preview-label">{firstPageLabel}</p>}{!failed?<a href={url} target="_blank" rel="noreferrer"><img src={pdf?withSlot(url.split(/[?#]/)[0]+'/preview'):url} alt={label} loading="lazy" onError={()=>setFailed(true)}/></a>:<a className="document-preview-fallback" href={url} target="_blank" rel="noreferrer">{openLabel} ↗</a>}</div>}
 </section>;
}
