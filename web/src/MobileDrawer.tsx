import {useEffect,useRef,type ReactNode} from 'react';
export default function MobileDrawer({open,onClose,children,desktop=false,id}:{open:boolean;onClose:()=>void;children:ReactNode;desktop?:boolean;id:string}) {
 const panel=useRef<HTMLDivElement>(null);
 const close=useRef(onClose);close.current=onClose;
 useEffect(()=>{
  if(!open || !matchMedia('(max-width:760px)').matches)return;
  const previous=document.activeElement as HTMLElement|null;
  const old=document.body.style.overflow;document.body.style.overflow='hidden';
  const controls=()=>Array.from(panel.current?.querySelectorAll<HTMLElement>('button:not([disabled]),a[href],select,input')||[]).filter(el=>el.getClientRects().length>0);
  controls()[0]?.focus();
  const key=(event:KeyboardEvent)=>{
   if(event.key==='Escape'){event.preventDefault();close.current();}
   if(event.key==='Tab'){
    const list=controls(),first=list[0],last=list.at(-1);
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus();}
    else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus();}
   }
  };
  document.addEventListener('keydown',key);
  return()=>{document.body.style.overflow=old;document.removeEventListener('keydown',key);previous?.focus();};
 },[open]);
 return <>
  {open&&<button className="mobile-drawer-backdrop" aria-label="Close navigation" onClick={onClose}/>}
  <div id={id} ref={panel} role={open?"dialog":undefined} aria-modal={open?true:undefined} aria-label={open?"Navigation":undefined} className={`mobile-drawer ${desktop?'desktop-sidebar':''} ${open?'is-open':''}`}>
   <button className="mobile-drawer-close" onClick={onClose}>Close menu <span aria-hidden="true">×</span></button>
   {children}
  </div>
 </>;
}
