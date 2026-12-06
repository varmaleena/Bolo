import { withSlot } from "./sessionSlot";
import { useEffect, useState } from 'react';
import { AccountMenu } from './IdentityGate';
import { getMembership } from './identity';

export default function ConnectedERP() {
  const privileged = ['manager', 'admin', 'owner'].includes(getMembership()?.access_role || '');
  const [state, setState] = useState<'loading' | 'ready' | 'missing' | 'failed'>('loading');
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!privileged) return;
    let active = true;
    setState('loading');
    (async () => {
      try {
        const response = await fetch('/api/erp-connection');
        if (!response.ok) throw Error('Connection unavailable');
        const connection = await response.json();
        if (!connection.enabled) { if (active) setState('missing'); return; }
        const preview = await fetch('/api/erp-view/goods-receipt');
        if (!preview.ok) throw Error('ERP unavailable');
        if (active) setState('ready');
      } catch { if (active) setState('failed'); }
    })();
    return () => { active = false; };
  }, [privileged, retry]);
  if (!privileged) return <main className="identity-page"><section className="identity-card"><h1>Manager sign-in required</h1><p>Use your manager or organization account to view the connected ERP.</p><AccountMenu /></section></main>;
  if (state === 'ready') return <iframe className="demo-frame" title="Connected ERP records" src={withSlot("/api/erp-view/goods-receipt")} style={{height:'100vh'}} />;
  return <main className="identity-page"><section className="identity-card"><h1>{state === 'loading' ? 'Opening company ERP…' : state === 'missing' ? 'No company ERP connected' : 'Company ERP is unavailable'}</h1><p>{state === 'missing' ? 'An organization administrator needs to configure the ERP connection before its records can appear here.' : state === 'failed' ? 'Check that the ERP service is running and the connection is configured. Bolo’s saved delivery records remain available in its own workspace.' : 'Checking the organization’s connection.'}</p>{state !== 'loading' && <button className="btn-outline" onClick={()=>setRetry(value=>value+1)}>Check connection</button>}</section></main>;
}
