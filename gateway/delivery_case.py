"""One receiving case with versioned documents, stock decisions and financial follow-up."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from io import BytesIO
import re
import time
import uuid
import zipfile
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from agents.firestore_schema import get_store
from agents.transactions import put, check
from gateway.identity import current_identity, can_access_record

router=APIRouter()


def now():
    from gateway.real_workflow import now as timestamp
    return timestamp()


def authorized(task_id, write=False, allow_driver=False):
    identity=current_identity.get()
    task=get_store().get_doc('tasks',task_id)
    if not identity: raise HTTPException(401,'Sign in required')
    if not task or task['tenant_id']!=identity['tenant_id']: raise HTTPException(404,'Delivery not found')
    permitted=can_access_record(identity,task)
    if not permitted and not write and allow_driver:
        arrival=get_store().get_doc('arrivals',task.get('entities',{}).get('arrival',{}).get('arrival_id','')) or {}
        permitted=arrival.get('driver_uid')==identity['uid']
    if not permitted: raise HTTPException(403,'This delivery is outside your assigned team')
    if write and identity['access_role'] not in {'owner','admin','manager'}: raise HTTPException(403,'Manager access required')
    return task


def default_case(task):
    ent=task['entities'];route=ent.get('arrival') or {};source=task.get('source_document') or {}
    expected=route.get('lr_packages',source.get('invoice_qty'))
    short=max(0,expected-ent['cartons_received']) if isinstance(expected,(int,float)) else None
    claims=[]
    price=task.get('unit_price')
    for kind,quantity in [('damage',ent['cartons_damaged']),('shortage',short or 0)]:
        if quantity:
            claims.append({'id':kind,'kind':kind,'quantity':quantity,'status':'draft','against':'unassigned','party':'','email':'',
                'proposed_amount':str(Decimal(str(price))*Decimal(str(quantity))) if price is not None else None,
                'amount':None,'settled_amount':'0','currency':task.get('currency'),'history':[]})
    return {'id':task['task_id'],'tenant_id':task['tenant_id'],'created_by':task.get('created_by'),'revision':0,
        'stock':{'accepted':ent['cartons_received']-ent['cartons_damaged'],'held':ent['cartons_damaged'],'rejected':0,'confirmed':False},
        'inventory_sync':{'status':'awaiting_disposition'},'claims':claims,'history':[],'closed_at':None}


def pod_for(task):
    return (get_store().get_doc('pods',task['pod_id']) or {}) if task.get('pod_id') else {}


def packet(task,state):
    store=get_store()
    task=deepcopy(task)
    approvals=store.query_docs('approvals',{'task_id':task['task_id']})
    task['approval_record']=next((row for row in reversed(approvals) if row.get('status')=='approved'),{})
    return {'id':task['task_id']+':'+str(state['revision']),'task':task,'case':deepcopy(state),
        'pod':deepcopy(pod_for(task)),
        'organization':deepcopy(store.get_doc('tenants',task['tenant_id']) or {}),'generated_at':now()}


def initial_writes(task,pod=None):
    state=default_case(task);state['revision']=1
    state['history']=[{'at':now(),'event':'receiving_recorded','actor':task.get('created_by'),'note':'Receiving recorded; disposition, ERP verification and acknowledgment tracked independently.'}]
    snapshot=packet(task,state)
    if pod: snapshot['pod']=deepcopy(pod)
    return [put('delivery_cases',task['task_id'],state),put('delivery_packets',snapshot['id'],snapshot)]


def ensure_case(task):
    store=get_store();state=store.get_doc('delivery_cases',task['task_id'])
    if state is None and task['status']=='done':
        store.atomic_commit(initial_writes(task,pod_for(task)),[check('delivery_cases',task['task_id'],None),check('tasks',task['task_id'],{'status':'done','plan.version':task['plan']['version']})])
        state=store.get_doc('delivery_cases',task['task_id'])
    return state or default_case(task)


def statuses(task,state,pod):
    stock=state['stock'];claims=state['claims']
    # A manager may record that the receipt and stock were entered in an ERP Bolo cannot post to (no adapter, no PO/price).
    outside=bool(state.get('erp_recorded_outside'))
    erp_done=task.get('erp_post',{}).get('status')=='posted' or outside
    synced=state.get('inventory_sync',{}).get('status')=='synced' or outside
    operational=task.get('status')=='done' and erp_done and stock['confirmed'] and stock['held']==0 and synced and (not task.get('pod_id') or pod.get('status') in {'accepted','manager_resolved'})
    financial=all(c['status'] in {'settled','waived'} for c in claims)
    if task.get('status') in {'undone','cancelled','rejected'}: next_step='This receiving record is no longer active. Retain its history and start a new delivery if needed.'
    elif task.get('status')!='done': next_step='Complete supervisor confirmation and manager approval'
    elif not stock['confirmed']: next_step='Manager: confirm accepted, held and rejected quantities'
    elif not erp_done: next_step='Verify the company ERP receipt, or record the receipt reference entered outside Bolo'
    elif not synced: next_step='Synchronize the stock disposition to Company ERP, or record that it was updated outside Bolo'
    elif pod.get('status')=='disputed': next_step='Manager: resolve the driver dispute'
    elif task.get('pod_id') and pod.get('status') not in {'accepted','manager_resolved'}: next_step='Driver: acknowledge the POD'
    elif stock['held']: next_step='Manager: inspect held goods and record their final disposition'
    elif not financial: next_step='Manager: review and follow up outstanding claims'
    elif not state.get('closed_at'): next_step='Manager: close the delivery'
    else: next_step='Delivery closed; documents and audit history remain available'
    return {'operational':'complete' if operational else 'pending','financial':'resolved' if financial else 'pending','next_step':next_step}


def public_case(task,state=None):
    from gateway.evidence import public_document
    store=get_store();state=deepcopy(state or ensure_case(task))
    pod=pod_for(task)
    for claim in state['claims']:
        outbox=(store.get_doc('notification_outbox',claim['outbox_id']) or {}) if claim.get('outbox_id') else {}
        if outbox: claim['delivery']={k:outbox.get(k) for k in ('status','provider_status','provider_id','error')}
    approvals=store.query_docs('approvals',{'task_id':task['task_id']})
    invoices=store.query_docs('invoices',{'task_id':task['task_id']})
    return {**state,'supplier':task['entities']['supplier'],'task_status':task['status'],'plan_version':task['plan']['version'],
        'source':public_document(task.get('source_document') or {}),'actual':task['entities'],'erp':task.get('erp_post') or {},
        'approval':approvals[-1] if approvals else None,'pod':pod,'invoices':invoices,
        'progress':statuses(task,state,pod),'documents_ready':task['status']=='done' and state['revision']>0,
        'documents_base':f"/api/deliveries/{task['task_id']}/documents",'created_at':task.get('created_at')}


@router.get('/api/deliveries')
def list_deliveries():
    identity=current_identity.get()
    if not identity or identity['access_role'] not in {'owner','admin','manager'}: raise HTTPException(403,'Manager access required')
    tasks=[t for t in get_store().query_docs('tasks',{'tenant_id':identity['tenant_id']}) if can_access_record(identity,t)]
    return [public_case(t) for t in sorted(tasks,key=lambda t:t.get('created_at',''),reverse=True)]


@router.get('/api/deliveries/{task_id}')
def get_delivery(task_id:str): return public_case(authorized(task_id))


class CaseAction(BaseModel):
    revision:int=Field(ge=0)
    action:str
    data:dict=Field(default_factory=dict)


def money(value):
    try:
        if isinstance(value,bool): raise ValueError()
        amount=Decimal(str(value))
        if not amount.is_finite() or amount<0 or amount>Decimal('1000000000'): raise ValueError()
        return amount.quantize(Decimal('.01'))
    except (InvalidOperation,ValueError): raise HTTPException(422,'Enter a valid non-negative amount')


@router.post('/api/deliveries/{task_id}/actions')
async def act(task_id:str,request:CaseAction):
    task=authorized(task_id,True);store=get_store();identity=current_identity.get()
    ensure_case(task)
    previous=store.get_doc('delivery_cases',task_id)
    state=deepcopy(previous or default_case(task));data=request.data
    if state['revision']!=request.revision: raise HTTPException(409,'Delivery changed. Refresh and review the latest details.')
    if task['status']!='done' or state.get('closed_at'): raise HTTPException(409,'Only an open, completed receiving transaction can be updated')
    note=str(data.get('reason') or data.get('note') or '').strip()[:1000]
    event={'at':now(),'event':request.action,'actor':identity['uid'],'note':note}
    writes=[];fences=[]
    if request.action=='disposition':
        values={key:data.get(key) for key in ('accepted','held','rejected')}
        if any(isinstance(n,bool) or not isinstance(n,int) or n<0 for n in values.values()) or sum(values.values())!=task['entities']['cartons_received']:
            raise HTTPException(422,'Accepted + held + rejected must equal the actual received quantity')
        if len(note)<3: raise HTTPException(422,'Record the inspection or disposition reason')
        state['stock']={**values,'revision':state['revision']+1,'confirmed':True,'decided_by':identity['uid'],'decided_at':now(),'reason':note}
        state['inventory_sync']={'status':'pending'}
        event['quantities']=values
    elif request.action in {'review_claim','send_claim','claim_event'}:
        claim=next((c for c in state['claims'] if c['id']==data.get('claim_id')),None)
        if not claim: raise HTTPException(404,'Claim not found')
        if request.action=='review_claim':
            if claim['status'] not in {'draft','reviewed'}: raise HTTPException(409,'A submitted claim cannot be silently rewritten')
            if data.get('against') not in {'supplier','transporter','other'} or len(str(data.get('party','')).strip())<2 or len(note)<3: raise HTTPException(422,'Choose the responsible party and document the basis for the claim')
            amount=money(data.get('amount'))
            if amount<=0: raise HTTPException(422,'Claim amount must be positive; waive a claim if no recovery is required')
            if not re.fullmatch(r'[A-Z]{3}',claim.get('currency') or ''): raise HTTPException(422,'An established source currency is required before approving a financial claim')
            email=str(data.get('email') or '').strip()
            if email and not re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+',email): raise HTTPException(422,'Enter a valid recipient email')
            claim.update(against=data['against'],party=str(data['party']).strip()[:200],amount=str(amount),email=email,status='reviewed',reviewed_by=identity['uid'],reason=note)
        elif request.action=='send_claim':
            if identity.get('demo_sandbox'): raise HTTPException(403,'External sending is disabled in the public demo. Download the claim or record a real external reference.')
            if claim['status']!='reviewed' or not claim.get('email'): raise HTTPException(409,'Review the claim and its recipient before sending')
            from gateway.notifications import settings
            config=store.get_doc('delivery_settings',task['tenant_id']) or {}
            if not config.get('email_enabled') or not settings()['email']: raise HTTPException(409,'Configure organization email delivery before sending')
            outbox='claim-'+uuid.uuid4().hex
            claim.update(status='queued',outbox_id=outbox)
            writes.append(put('notification_outbox',outbox,{'id':outbox,'tenant_id':task['tenant_id'],'task_id':task_id,'plan_version':task['plan']['version'],
                'created_by':task.get('created_by'),'recipient_uid':identity['uid'],'event':'claim_submitted','channel':'email','status':'pending','attempts':0,'retry_at':0,'created_at':time.time(),'lease_until':0,
                'claim_id':claim['id'],'claim_snapshot':deepcopy(claim),'recipient_email':claim['email']}))
        else:
            transition=data.get('event')
            allowed={'sent':{'reviewed','queued'},'acknowledged':{'reviewed','queued','submitted','sent','acknowledged'},'settled':{'submitted','sent','acknowledged','part_settled'},'waived':{'draft','reviewed','queued','submitted','sent','acknowledged','part_settled'}}
            if transition not in allowed or claim['status'] not in allowed[transition] or len(note)<3: raise HTTPException(409,'Invalid claim transition or missing explanation')
            if claim.get('outbox_id'):
                dispatch=store.get_doc('notification_outbox',claim['outbox_id']) or {}
                if dispatch.get('status')=='sending': raise HTTPException(409,'Dispatch is in progress. Check its outcome before recording follow-up.')
                if dispatch.get('status') in {'pending','blocked','failed','uncertain'}:
                    writes.append(put('notification_outbox',dispatch['id'],{**dispatch,'status':'cancelled','cancel_reason':'Manager recorded external follow-up; prevent duplicate dispatch'}))
                    fences.append(check('notification_outbox',dispatch['id'],{'status':dispatch['status']}))
            if transition!='waived' and len(str(data.get('reference','')).strip())<3: raise HTTPException(422,'An external message, acknowledgment or payment reference is required')
            if transition=='settled':
                amount=money(data.get('settled_amount'))
                total=money(claim['settled_amount'])+amount
                if amount<=0 or total>money(claim['amount']): raise HTTPException(422,'Settlement must be positive and cannot exceed the remaining claim')
                claim['settled_amount']=str(total)
                claim['status']='settled' if total==money(claim['amount']) else 'part_settled'
            else: claim['status']=transition
            event.update(reference=str(data.get('reference',''))[:200],transition=transition)
        claim['history'].append(event)
        writes.extend(claim_mirror_writes(task,claim))
    elif request.action=='resolve_dispute':
        pod=pod_for(task)
        if not pod or pod['status']!='disputed' or len(note)<3: raise HTTPException(409,'A disputed POD and manager explanation are required')
        resolution=data.get('resolution')
        if resolution not in {'request_reacknowledgment','release_with_exception'}: raise HTTPException(422,'Choose a dispute resolution')
        arrival=store.get_doc('arrivals',pod['arrival_id']) or {}
        pod_new={**pod,'status':'awaiting_driver' if resolution=='request_reacknowledgment' else 'manager_resolved','resolution':{'decision':resolution,'reason':note,'actor':identity['uid'],'at':now()},'acknowledgment_history':[*pod.get('acknowledgment_history',[]),{k:pod.get(k) for k in ('status','driver_note','acknowledged_at')}]}
        if data.get('remarks'): pod_new['remarks']=str(data['remarks'])[:1000]
        for key in ('acknowledged_at','driver_note'): pod_new.pop(key,None)
        updated={**arrival,'status':'unloaded' if resolution=='request_reacknowledgment' else 'gated_out'}
        if resolution=='release_with_exception': updated['gate_out_at']=now()
        writes.extend([put('pods',pod['id'],pod_new),put('arrivals',arrival['id'],updated)])
        fences.extend([check('pods',pod['id'],{'status':'disputed'}),check('arrivals',arrival['id'],{'status':arrival['status']})])
    elif request.action=='close':
        progress=statuses(task,state,pod_for(task))
        if progress['operational']!='complete' or progress['financial']!='resolved': raise HTTPException(409,'Resolve stock holds, verify ERP, complete driver acknowledgment and resolve claims before closure')
        state['closed_at']=now();state['closed_by']=identity['uid']
    elif request.action=='record_erp_outside':
        reference=str(data.get('reference') or '').strip()[:200]
        if not state['stock']['confirmed']: raise HTTPException(409,'Confirm the disposition first')
        if len(reference)<3 or len(note)<3: raise HTTPException(422,'Enter the ERP receipt reference and how the receipt and stock were recorded')
        state['erp_recorded_outside']={'reference':reference,'note':note,'actor':identity['uid'],'at':now()}
        event['reference']=reference
    elif request.action=='retry_inventory':
        if not state['stock']['confirmed']: raise HTTPException(409,'Confirm the disposition first')
        state['inventory_sync']={'status':'pending'}
    else: raise HTTPException(422,'Unknown delivery action')
    state['revision']+=1;state['history'].append(event)
    snapshot=packet(task,state)
    for write in writes:
        if write['collection']=='pods': snapshot['pod']=deepcopy(write['data'])
    from gateway.real_workflow import audit
    writes.extend([put('delivery_cases',task_id,state),put('delivery_packets',snapshot['id'],snapshot),audit(task,'delivery.'+request.action,event)])
    fences.extend([check('delivery_cases',task_id,{'revision':request.revision} if previous else None),check('tasks',task_id,{'status':'done','plan.version':task['plan']['version']})])
    if not store.atomic_commit(writes,fences): raise HTTPException(409,'Delivery changed concurrently. Refresh and retry.')
    if request.action in {'disposition','retry_inventory'}: await sync_inventory(task_id)
    return public_case(store.get_doc('tasks',task_id))


async def sync_inventory(task_id):
    """Verified internal ERP disposition. Third-party stock adapters must not claim success."""
    import httpx
    import os
    from gateway.erp_connector import connection
    store=get_store();task=store.get_doc('tasks',task_id) or {};state=store.get_doc('delivery_cases',task_id)
    if not state or not state['stock']['confirmed'] or task.get('status')!='done': return
    result={'status':'pending','error':'Verify the ERP receipt before stock synchronization'}
    if task.get('erp_post',{}).get('status')=='posted':
        conn=connection(task['tenant_id'])
        if not conn.get('internal'): result={'status':'unsupported','error':'This ERP needs a stock-disposition adapter; no external stock change was claimed.'}
        else:
            try:
                async with httpx.AsyncClient(timeout=15) as client:
                    response=await client.post(conn['base_url'].rstrip('/')+'/internal/disposition',headers={'X-Bolo-Internal-Key':os.environ.get('BOLO_INTERNAL_ERP_KEY','')},json={'gr_number':task['erp_post']['external_gr'],'revision':state['stock'].get('revision',state['revision']),**{k:state['stock'][k] for k in ('accepted','held','rejected')}})
                    response.raise_for_status()
                    actual=response.json()
                    if any(actual.get(k)!=state['stock'][k] for k in ('accepted','held','rejected')): raise ValueError('ERP quantities did not verify')
                result={'status':'synced','at':now(),'external_gr':task['erp_post']['external_gr']}
            except Exception: result={'status':'failed','error':'ERP disposition could not be verified. Retry after checking the connection.'}
    store.conditional_update('delivery_cases',task_id,{'stock':state['stock']},{'inventory_sync':result})


def record_erp_milestone(task_id):
    store=get_store();task=store.get_doc('tasks',task_id)
    if not task or task['status']!='done': return
    for _ in range(3):
        state=ensure_case(task)
        status=task.get('erp_post',{}).get('status','pending')
        ref=task.get('erp_post',{}).get('external_gr')
        marker=f'{status}:{ref}'
        if any(event.get('erp_marker')==marker for event in state['history']): return
        updated={**state,'revision':state['revision']+1,'history':[*state['history'],{'event':'erp_'+status,'at':now(),'actor':'system','erp_marker':marker,'note':f'Company ERP result: {status}; receipt {ref or "not verified"}'}]}
        snapshot=packet(task,updated)
        if store.atomic_commit([put('delivery_cases',task_id,updated),put('delivery_packets',snapshot['id'],snapshot)],[check('delivery_cases',task_id,{'revision':state['revision']}),check('tasks',task_id,{'status':'done'})]): return


def send_claim_external(row,task,member):
    """Send only a manager-reviewed commercial claim; normal outbox leases guard retries."""
    import os
    import ssl
    import smtplib
    from email.message import EmailMessage
    store=get_store();tenant=store.get_doc('tenants',task['tenant_id']) or {}
    if tenant.get('demo_sandbox'): raise ValueError('External sending is disabled in the public demo')
    state=store.get_doc('delivery_cases',task['task_id']) or {}
    current=next((c for c in state.get('claims',[]) if c['id']==row['claim_id']),None)
    if not current or current.get('outbox_id')!=row['id'] or current['status']!='queued': raise ValueError('Claim authorization changed; do not send')
    approved=row['claim_snapshot']
    if approved.get('email')!=row.get('recipient_email') or not approved.get('amount'): raise ValueError('Reviewed recipient and amount are required')
    from gateway.receiving_pdf import render_packet_document
    snapshot=packet(task,state);snapshot['case']['claims']=[approved]
    pdf=render_packet_document(snapshot,'claim')
    message=EmailMessage();message['From']=os.environ['BOLO_EMAIL_FROM'];message['To']=row['recipient_email']
    message['Subject']=f"Delivery discrepancy claim — {task['task_id']}"
    message['Message-ID']='<'+row['id']+'@bolo.local>'
    message.set_content(f"Please review the attached commercial claim for {approved['kind']}: {approved['currency']} {approved['amount']}. This is a commercial recovery request, not a replacement supplier tax invoice. Delivery {task['task_id']}.")
    message.add_attachment(pdf,maintype='application',subtype='pdf',filename=f"claim-{task['task_id']}.pdf")
    with smtplib.SMTP(os.environ['BOLO_SMTP_HOST'],int(os.getenv('BOLO_SMTP_PORT','587')),timeout=20) as smtp:
        smtp.starttls(context=ssl.create_default_context());smtp.login(os.environ['BOLO_SMTP_USER'],os.environ['BOLO_SMTP_PASSWORD'])
        if smtp.send_message(message): raise ValueError('Mail provider rejected the recipient')
    return {'provider_status':'accepted','provider_id':message['Message-ID']}


def claim_mirror_writes(task,claim):
    """Keep legacy first-party views consistent without altering original receipt facts."""
    store=get_store();writes=[]
    collection='erp_claims' if claim['kind']=='damage' else 'erp_debit_notes'
    for row in store.query_docs(collection,{'task_id':task['task_id']}):
        writes.append(put(collection,row['id'],{**row,'status':claim['status'],'responsibility_status':'reviewed' if claim.get('party') else 'unassigned',
            'against':claim['against'],'approved_party':claim.get('party'),'approved_recovery_amount':claim.get('amount'),
            'settled_amount':claim['settled_amount'],'recovery_case':task['task_id'],'recovery_claim_id':claim['id']}))
    return writes


def record_claim_dispatch(row,update):
    """Provider acceptance is submission, never recipient acknowledgment or settlement."""
    if not row.get('claim_id') or update.get('status')!='accepted': return
    store=get_store();task=store.get_doc('tasks',row['task_id'])
    if not task or task['status']!='done': return
    for _ in range(3):
        state=store.get_doc('delivery_cases',task['task_id'])
        if not state: return
        updated=deepcopy(state);claim=next((c for c in updated['claims'] if c['id']==row['claim_id']),None)
        if not claim or claim.get('outbox_id')!=row['id'] or claim['status']!='queued': return
        event={'event':'claim_submitted','at':now(),'actor':'system','note':'Mail provider accepted the claim. Recipient acknowledgment and recovery remain pending.','reference':update.get('provider_id')}
        claim.update(status='submitted');claim['history'].append(event)
        updated['revision']+=1;updated['history'].append(event)
        snapshot=packet(task,updated)
        writes=[put('delivery_cases',task['task_id'],updated),put('delivery_packets',snapshot['id'],snapshot),*claim_mirror_writes(task,claim)]
        if store.atomic_commit(writes,[check('delivery_cases',task['task_id'],{'revision':state['revision']}),check('notification_outbox',row['id'],{'status':'accepted'})]): return


KINDS={'grn':'GOODS RECEIPT NOTE','pod':'PROOF OF DELIVERY','discrepancy':'DELIVERY DISCREPANCY REPORT','claim':'COMMERCIAL CLAIM'}


def get_packet(task,state,revision=None):
    revision=state['revision'] if revision is None else revision
    record=get_store().get_doc('delivery_packets',task['task_id']+':'+str(revision))
    if not record: raise HTTPException(409,'Receiving documents are available after approval and execution')
    return record


@router.get('/api/deliveries/{task_id}/documents/{kind}.pdf')
def document(task_id:str,kind:str,revision:int|None=None):
    task=authorized(task_id,allow_driver=kind=='pod');state=ensure_case(task)
    if task['status']!='done': raise HTTPException(409,'Final documents require completed receiving')
    if kind not in KINDS: raise HTTPException(404,'Document not found')
    from gateway.receiving_pdf import render_packet_document
    snapshot=get_packet(task,state,revision)
    return Response(render_packet_document(snapshot,kind),media_type='application/pdf',headers={'Cache-Control':'private, no-store','Content-Disposition':f'attachment; filename="{kind}-{task_id}-r{snapshot["case"]["revision"]}.pdf"'})


@router.get('/api/deliveries/{task_id}/packet.zip')
def download_packet(task_id:str):
    task=authorized(task_id);state=ensure_case(task)
    if task['status']!='done': raise HTTPException(409,'Final documents require completed receiving')
    from gateway.receiving_pdf import render_packet_document
    snapshot=get_packet(task,state);output=BytesIO()
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as archive:
        for kind in ('grn','pod','discrepancy'):
            archive.writestr(kind+'.pdf',render_packet_document(snapshot,kind))
        if state['claims']: archive.writestr('claim.pdf',render_packet_document(snapshot,'claim'))
        from gateway.invoices import render_invoice
        billing=get_store().query_docs('invoices',{'task_id':task_id})
        for record in billing:
            if record['status'] in {'issued','credited'}:
                archive.writestr('billing-'+record.get('number',record['id'])+'.pdf',render_invoice(record))
        from pathlib import Path
        from gateway.storage import MediaStorage
        from gateway.evidence import media_name
        source=get_store().get_doc('documents',task.get('document_id','')) if task.get('document_id') else None
        if source and source.get('sha256'):
            try:
                original=MediaStorage(Path(__file__).resolve().parents[1]/'artifacts/uploads').local_path(media_name(source),source['sha256'])
                archive.writestr('original-source'+original.suffix,original.read_bytes())
            except Exception: raise HTTPException(503,'The original source could not be retrieved; packet was not delivered incomplete. Retry after reconnecting storage.')
        archive.writestr('delivery-reference.txt',f"Delivery: {task_id}\nReceiving document revision: {state['revision']}\nDownloaded at: {now()}\nIssued billing documents are included as of this download and retain their own immutable invoice numbers.\nOriginal supplier invoice: {(task.get('source_document') or {}).get('invoice_no','Not provided')}\nOriginal document is retained in the protected delivery record. Generated receiving files are not replacement supplier invoices.\n")
    return Response(output.getvalue(),media_type='application/zip',headers={'Cache-Control':'private, no-store','Content-Disposition':f'attachment; filename="delivery-{task_id}-r{state["revision"]}.zip"'})
