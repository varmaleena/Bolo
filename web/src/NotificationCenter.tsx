import { useMembership } from "./useIdentity";
import { uiText } from "./uiLanguage";
import { useEffect, useState } from 'react';
import { getMembership } from './identity';

const labels: Record<string, string[]> = {
  English:['Notifications','Delivery completed','Approval requested','Approval reminder','Approval overdue','Approval accepted','Approval rejected','Mark read','Invoice issued','Credit note issued'],
  Hinglish:['Notifications','Delivery poori hui','Approval chahiye','Approval yaad dilana','Approval pending hai','Approval mil gaya','Approval reject hua','Padh liya','Invoice issue hua','Credit note issue hua'],
  'हिंदी':['सूचनाएं','डिलीवरी पूरी हुई','मंजूरी चाहिए','मंजूरी की याद','मंजूरी लंबित है','मंजूरी मिली','मंजूरी नहीं मिली','पढ़ लिया','बिल जारी हुआ','क्रेडिट नोट जारी हुआ'],
  'తెలుగు':['సూచనలు','డెలివరీ పూర్తయింది','ఆమోదం అవసరం','ఆమోదం గుర్తుచేయడం','ఆమోదం ఆలస్యమైంది','ఆమోదించబడింది','తిరస్కరించబడింది','చదివాను','బిల్లు జారీ అయింది','క్రెడిట్ నోట్ జారీ అయింది'],
  'தமிழ்':['அறிவிப்புகள்','விநியோகம் முடிந்தது','ஒப்புதல் தேவை','ஒப்புதல் நினைவூட்டல்','ஒப்புதல் நிலுவையில் உள்ளது','ஒப்புதல் கிடைத்தது','நிராகரிக்கப்பட்டது','படித்தேன்','விலைப்பட்டியல் வழங்கப்பட்டது','வரவு குறிப்பு வழங்கப்பட்டது'],
};
const events=['completed','approval_requested','approval_reminder','approval_escalation','approval_approved','approval_rejected'];
const navigation:Record<string,string[]>={English:['Previous','Next','Loading…'],Hinglish:['Pichhla','Agla','Load ho raha hai…'],'हिंदी':['पिछला','अगला','लोड हो रहा है…'],'తెలుగు':['మునుపటి','తదుపరి','లోడ్ అవుతోంది…'],'தமிழ்':['முந்தைய','அடுத்து','ஏற்றுகிறது…']};
export default function NotificationCenter() {
  const [rows,setRows]=useState<any[]>([]);const [error,setError]=useState('');const [page,setPage]=useState(0);const [counts,setCounts]=useState({total:0,unread:0});const [loading,setLoading]=useState(false);
  const member=useMembership();const language=member?.language||'English';
  const text=labels[language]||labels.English;const nav=navigation[language]||navigation.English;const ui=uiText(language);
  useEffect(()=>{let stopped=false;const refresh=async()=>{setLoading(true);try {
    const [response,summary]=await Promise.all([fetch(`/api/notifications?offset=${page*20}&limit=20`),fetch('/api/notifications/summary')]);
    if(!response.ok||!summary.ok)throw Error(ui.notificationsError);
    const [result,count]=await Promise.all([response.json(),summary.json()]);
    if(!stopped){setRows(result);setCounts({total:count.total??result.length,unread:count.unread??result.filter((row:any)=>!row.read_at).length});setError('');}
  }catch(e){if(!stopped)setError((e as Error).message);}finally{if(!stopped)setLoading(false);}};void refresh();const timer=setInterval(refresh,10000);return()=>{stopped=true;clearInterval(timer);};},[language,page]);
  return <details className="sidebar-notifications"><summary><span>{text[0]}</span><span className="notification-count">{counts.unread}</span></summary>
  {error&&<p role="alert">{error}</p>}{!rows.length&&!error&&<p className="notification-empty">{loading?nav[2]:ui.noNotifications}</p>}
  {rows.map(row=><article key={row.id} className="notification-row"><strong>{row.event==='invoice_issued'?text[8]:row.event==='credit_issued'?text[9]:(events.includes(row.event)?text[events.indexOf(row.event)+1]:row.event.replaceAll('_',' '))}</strong><p>{row.task_id}</p>{!row.read_at&&<button className="btn-outline" onClick={async()=>{try {const response=await fetch(`/api/notifications/${row.id}/read`,{method:'POST'});if(!response.ok)throw Error(ui.readError);setRows(rows=>rows.map(item=>item.id===row.id?{...item,read_at:Date.now()}:item));setCounts(value=>({...value,unread:Math.max(0,value.unread-1)}));setPage(0);}catch(e){setError((e as Error).message);}}}>{text[7]}</button>}</article>)}
  {(page>0||counts.total>20)&&<nav className="notification-pagination"><button className="btn-outline" disabled={!page||loading} onClick={()=>setPage(page-1)}>{nav[0]}</button><button className="btn-outline" disabled={(page+1)*20>=counts.total||loading} onClick={()=>setPage(page+1)}>{nav[1]}</button></nav>}
  </details>;
}
