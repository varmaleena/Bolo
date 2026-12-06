"""Durable inbox, reminders and explicitly configured external document delivery."""
import asyncio
import copy
import hashlib
import hmac
import json
import logging
import os
import smtplib
import ssl
import time
import uuid
from email.message import EmailMessage
from fastapi import APIRouter,HTTPException,Request,Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel,Field
from agents.firestore_schema import get_store
from agents.transactions import put,check
from gateway.identity import current_identity,can_access_record

router=APIRouter();log=logging.getLogger(__name__)


@router.get('/api/webhooks/whatsapp')
def verify_webhook(request:Request):
    configured=os.getenv('WHATSAPP_WEBHOOK_VERIFY_TOKEN','')
    if not configured or not hmac.compare_digest(request.query_params.get('hub.verify_token',''),configured) or request.query_params.get('hub.mode')!='subscribe': raise HTTPException(403,'Webhook verification failed')
    return PlainTextResponse(request.query_params.get('hub.challenge',''))


@router.post('/api/webhooks/whatsapp')
async def whatsapp_receipt(request:Request):
    secret=os.getenv('WHATSAPP_APP_SECRET','')
    if not secret: raise HTTPException(503,'Webhook verification is not configured')
    body=bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body)>128*1024: raise HTTPException(413,'Webhook too large')
    expected='sha256='+hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(request.headers.get('x-hub-signature-256',''),expected): raise HTTPException(403,'Invalid webhook signature')
    try: data=json.loads(body)
    except ValueError: raise HTTPException(400,'Invalid webhook payload')
    store=get_store()
    for entry in data.get('entry',[]):
        for change in entry.get('changes',[]):
            for status in change.get('value',{}).get('statuses',[]):
                identifier=status.get('id');state=status.get('status')
                if not isinstance(identifier,str) or len(identifier)>500 or state not in {'sent','delivered','read','failed'}: continue
                key=hashlib.sha256((identifier+':'+state).encode()).hexdigest()
                await asyncio.to_thread(store.set_doc,'delivery_receipts',key,{'provider_id':identifier,'status':state,'received_at':time.time(),'expires_at':time.time()+30*86400})
    return {'received':True}


def reconcile_receipts():
    store=get_store();rank={'sent':1,'delivered':2,'read':3,'failed':1}
    for row in store.query_docs('notification_outbox',{'channel':'whatsapp'}):
        if not row.get('provider_id'): continue
        receipts=store.query_docs('delivery_receipts',{'provider_id':row['provider_id']})
        if not receipts: continue
        latest=max(receipts,key=lambda value:(rank[value['status']],value['received_at']))
        current=row.get('provider_status','accepted')
        if rank.get(current,0)>rank[latest['status']]: continue
        if latest['status']==current: continue
        store.conditional_update('notification_outbox',row['id'],{'provider_id':row['provider_id'],'provider_status':current},{'provider_status':latest['status'],'status':'failed' if latest['status']=='failed' else latest['status'],'receipt_at':latest['received_at']})


def settings():
    return {'email':bool(os.getenv('BOLO_SMTP_HOST') and os.getenv('BOLO_EMAIL_FROM') and os.getenv('BOLO_SMTP_USER') and os.getenv('BOLO_SMTP_PASSWORD')),
            'sheets':True,'whatsapp':bool(os.getenv('WHATSAPP_TOKEN') and os.getenv('WHATSAPP_PHONE_NUMBER_ID') and os.getenv('BOLO_WHATSAPP_TEMPLATE'))}


def require_admin():
    identity=current_identity.get()
    if not identity or identity['access_role'] not in {'owner','admin'}: raise HTTPException(403,'Organization administrator required')
    return identity


class DeliverySettings(BaseModel):
    email_enabled:bool=False
    sheets_enabled:bool=False
    spreadsheet_id:str=Field(default='',pattern=r'^[A-Za-z0-9_-]{0,200}$')
    whatsapp_enabled:bool=False


@router.get('/api/settings/delivery')
def get_settings():
    identity=require_admin()
    return {'settings':get_store().get_doc('delivery_settings',identity['tenant_id']) or DeliverySettings().model_dump(),'providers':settings()}


@router.put('/api/settings/delivery')
def save_settings(data:DeliverySettings):
    identity=require_admin()
    if data.sheets_enabled and not data.spreadsheet_id: raise HTTPException(422,'Choose a spreadsheet shared with the runtime service account')
    if data.email_enabled and not settings()['email']: raise HTTPException(409,'Configure the organization mail provider in the server environment first')
    if data.whatsapp_enabled and not settings()['whatsapp']: raise HTTPException(409,'Configure WhatsApp credentials and an approved document template first')
    get_store().set_doc('delivery_settings',identity['tenant_id'],{**data.model_dump(),'updated_by':identity['uid']})
    return {'saved':True}


def manager_uids(task):
    store=get_store();member=store.get_doc('memberships',task['tenant_id']+':'+str(task.get('created_by'))) or {}
    assigned=member.get('manager_uid')
    if assigned:
        row=store.get_doc('memberships',task['tenant_id']+':'+assigned) or {}
        if row.get('status')=='active' and row.get('access_role') in {'manager','admin','owner'}: return [assigned]
    return [row['uid'] for row in store.query_docs('memberships',{'tenant_id':task['tenant_id'],'status':'active'}) if row.get('access_role') in {'owner','admin'}]


def event_writes(task,event,*,manager=False,delay=0,invoice_id=None):
    recipients=manager_uids(task) if manager else [task.get('created_by')]
    result=[];store=get_store();config=store.get_doc('delivery_settings',task['tenant_id']) or {}
    if event=='approval_escalation':
        recipients=[row['uid'] for row in store.query_docs('memberships',{'tenant_id':task['tenant_id'],'status':'active'}) if row.get('access_role') in {'owner','admin'}]
    for uid in filter(None,recipients):
        channels=['in_app']
        if manager and event in {'approval_requested','completed','invoice_issued','credit_issued'}:
            channels += [channel for channel in ('email','sheets','whatsapp') if config.get(channel+'_enabled')]
        for channel in channels:
            key='ntf-'+hashlib.sha256(f"{task['task_id']}:{task['plan']['version']}:{event}:{invoice_id}:{uid}:{channel}".encode()).hexdigest()[:32]
            if store.get_doc('notification_outbox',key): continue
            row={'id':key,'tenant_id':task['tenant_id'],'task_id':task['task_id'],'plan_version':task['plan']['version'],'created_by':task.get('created_by'),'recipient_uid':uid,'event':event,'channel':channel,'status':'pending','attempts':0,'retry_at':time.time()+delay,'created_at':time.time(),'lease_until':0,'read_at':None}
            if invoice_id: row['invoice_id']=invoice_id
            result.append(put('notification_outbox',key,row))
    return result


@router.get('/api/notifications')
def inbox(offset:int=Query(default=0,ge=0),limit:int=Query(default=20,ge=1,le=100)):
    identity=current_identity.get();store=get_store()
    rows=store.query_docs('notification_outbox',{'tenant_id':identity['tenant_id'],'recipient_uid':identity['uid']})
    # Scheduled reminders are not shown before their due time. Transport diagnostics are separate.
    # Direct voice-tool calls use the same defaults without FastAPI parameter injection.
    offset=offset if isinstance(offset,int) else 0;limit=limit if isinstance(limit,int) else 20
    available=[row for row in rows if row['channel']=='in_app' and row['status']=='available']
    return sorted(available,key=lambda row:(bool(row.get('read_at')),-row['created_at']))[offset:offset+limit]


@router.get('/api/notifications/summary')
def inbox_summary():
    identity=current_identity.get()
    rows=get_store().query_docs('notification_outbox',{'tenant_id':identity['tenant_id'],'recipient_uid':identity['uid']})
    available=[row for row in rows if row['channel']=='in_app' and row['status']=='available']
    return {'total':len(available),'unread':sum(not row.get('read_at') for row in available)}


@router.post('/api/notifications/{notification_id}/read')
def read_notification(notification_id:str):
    identity=current_identity.get();store=get_store();row=store.get_doc('notification_outbox',notification_id)
    if not row or row['tenant_id']!=identity['tenant_id'] or row['recipient_uid']!=identity['uid']: raise HTTPException(404,'Notification not found')
    store.update_doc('notification_outbox',notification_id,{'read_at':time.time()})
    return {'read':True}


@router.get('/api/tasks/{task_id}/deliveries')
def delivery_status(task_id:str):
    return get_store().query_docs('notification_outbox',{'task_id':task_id})


@router.post('/api/tasks/{task_id}/deliveries/{notification_id}/retry')
def retry_delivery(task_id:str,notification_id:str):
    identity=current_identity.get()
    if identity['access_role'] not in {'owner','admin','manager'}: raise HTTPException(403,'Manager access required')
    store=get_store();row=store.get_doc('notification_outbox',notification_id)
    reconcile=bool(row and row.get('channel')=='sheets' and row.get('invoice_id') and row.get('provider_status')=='recorded' and row.get('status')=='accepted')
    if not row or row['task_id']!=task_id or not (row['status'] in {'failed','blocked','uncertain'} or reconcile): raise HTTPException(409,'Delivery cannot be retried')
    # An uncertain send may already have reached the provider. This explicit retry is audited in the record.
    if not store.conditional_update('notification_outbox',notification_id,{'status':row['status']},{'status':'pending','attempts':0,'retry_at':0,'retry_requested_by':identity['uid']}): raise HTTPException(409,'Delivery changed')
    return {'queued':True}


def send_external(row,task):
    """Provider acceptance is recorded separately from recipient delivery; no simulated sends."""
    store=get_store();member=store.get_doc('memberships',row['tenant_id']+':'+row['recipient_uid']) or {}
    if member.get('status')!='active': raise ValueError('Recipient no longer has active access')
    if not can_access_record({**member,'uid':row['recipient_uid'],'tenant_id':row['tenant_id']},task): raise ValueError('Recipient no longer has access to this delivery')
    config=store.get_doc('delivery_settings',row['tenant_id']) or {}
    channel=row['channel']
    if not config.get(channel+'_enabled'): raise ValueError('Organization delivery channel is disabled')
    if row.get('claim_id'):
        from gateway.delivery_case import send_claim_external
        return send_claim_external(row,task,member)
    billing=None
    if row.get('invoice_id'):
        billing=store.get_doc('invoices',row['invoice_id'])
        if not billing or billing['task_id']!=task['task_id'] or billing['tenant_id']!=row['tenant_id'] or billing['status'] not in {'issued','credited'}: raise ValueError('Billing document is unavailable')
    if channel=='sheets':
        import google.auth
        from google.auth.transport.requests import AuthorizedSession
        sheet=config.get('spreadsheet_id')
        if not sheet: raise ValueError('No organization spreadsheet configured')
        credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/spreadsheets'])
        with AuthorizedSession(credentials) as session:
            base=f'https://sheets.googleapis.com/v4/spreadsheets/{sheet}/values/'
            # RAW input prevents supplier text beginning with '=' from becoming a formula.
            response=session.get(base+'A:M',timeout=15);response.raise_for_status()
            existing=response.json().get('values',[])
            ent=task['entities']
            # Preserve legacy receiving columns; billing events use their own amount and explicit metadata.
            amount=billing['total'] if billing else task['claim_inr']
            state=billing['status'] if billing else task['status']
            metadata=[billing['currency'],billing['kind'],billing.get('number',''),billing['id'],billing.get('original_invoice','')] if billing else [task.get('currency'),'delivery','','','']
            values=[row['id'],task['task_id'],row['event'],ent['supplier'],ent['cartons_received'],ent['cartons_damaged'],amount,state,*metadata]
            index=next((index for index,cells in enumerate(existing) if cells and cells[0]==row['id']),None)
            if index is None:
                response=session.post(base+'A:M:append',params={'valueInputOption':'RAW'},json={'values':[values]},timeout=20)
                response.raise_for_status()
            elif billing and [str(value) for value in existing[index][6:13]]!=[str(value) for value in values[6:13]]:
                response=session.put(base+f'A{index+1}:M{index+1}',params={'valueInputOption':'RAW'},json={'values':[values]},timeout=20)
                response.raise_for_status()
        return {'provider_status':'recorded','provider_id':row['id']}
    from gateway.delivery_documents import ensure_review_document,render_review_pdf
    if row.get('invoice_id'):
        from gateway.invoices import render_invoice
        document=billing
        pdf=render_invoice(document)
    else:
        document=ensure_review_document(task,persist=False);pdf=render_review_pdf(document,task)
    if channel=='email':
        if not settings()['email'] or not member.get('email'): raise ValueError('Mail provider or recipient email is not configured')
        message=EmailMessage();message['From']=os.environ['BOLO_EMAIL_FROM'];message['To']=member['email']
        message['Subject']='Bolo: '+row['event'].replace('_',' ')+' — '+task['task_id']
        message['Message-ID']='<'+row['id']+'@bolo.local>'
        message.set_content(f"Delivery {task['task_id']}: {task['status']}. Supplier: {task['entities']['supplier']}. Attached: {'billing document' if row.get('invoice_id') else 'manager review report'}.")
        message.add_attachment(pdf,maintype='application',subtype='pdf',filename=document['id']+'.pdf')
        with smtplib.SMTP(os.environ['BOLO_SMTP_HOST'],int(os.getenv('BOLO_SMTP_PORT','587')),timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context());smtp.login(os.environ['BOLO_SMTP_USER'],os.environ['BOLO_SMTP_PASSWORD'])
            refused=smtp.send_message(message)
            if refused: raise ValueError('Mail provider rejected the recipient')
        return {'provider_status':'accepted','provider_id':message['Message-ID']}
    if channel=='whatsapp':
        import httpx
        if not settings()['whatsapp'] or not member.get('phone'): raise ValueError('WhatsApp provider or recipient phone is not configured')
        base='https://graph.facebook.com/'+os.getenv('WHATSAPP_GRAPH_VERSION','v23.0')+'/'+os.environ['WHATSAPP_PHONE_NUMBER_ID']
        headers={'Authorization':'Bearer '+os.environ['WHATSAPP_TOKEN']}
        with httpx.Client(timeout=20) as client:
            response=client.post(base+'/media',headers=headers,data={'messaging_product':'whatsapp'},files={'file':(document['id']+'.pdf',pdf,'application/pdf')});response.raise_for_status();media_id=response.json()['id']
            response=client.post(base+'/messages',headers=headers,json={'messaging_product':'whatsapp','to':member['phone'].lstrip('+'),'type':'template','template':{'name':os.environ['BOLO_WHATSAPP_TEMPLATE'],'language':{'code':os.getenv('BOLO_WHATSAPP_TEMPLATE_LANGUAGE','en')},'components':[{'type':'header','parameters':[{'type':'document','document':{'id':media_id,'filename':document['id']+'.pdf'}}]}]}})
            response.raise_for_status()
            return {'provider_status':'accepted','provider_id':response.json()['messages'][0]['id']}
    raise ValueError('Unsupported delivery channel')


def process_one(row):
    store=get_store();task=store.get_doc('tasks',row['task_id']) or {}
    relevant=task.get('plan',{}).get('version')==row['plan_version'] and task.get('status') not in {'cancelled','undone'}
    # Issued financial records survive operational undo and retain their own delivery lifecycle.
    if row.get('invoice_id'):
        billing=store.get_doc('invoices',row['invoice_id']) or {}
        relevant=billing.get('tenant_id')==row['tenant_id'] and billing.get('task_id')==row['task_id'] and billing.get('status') in {'issued','credited'}
    if task.get('status')=='rejected': relevant=relevant and row['event']=='approval_rejected'
    if row['event'] in {'approval_requested','approval_reminder','approval_escalation'}: relevant=relevant and task.get('status')=='awaiting_approval'
    if not relevant:
        store.conditional_update('notification_outbox',row['id'],{'status':row['status']},{'status':'cancelled'});return
    if row['channel']=='in_app':
        store.conditional_update('notification_outbox',row['id'],{'status':'pending'},{'status':'available','available_at':time.time()});return
    if row['status']=='sending':
        # SMTP/WhatsApp have no universal idempotency guarantee: do not blindly send twice after a crash.
        if row.get('lease_until',0)<time.time(): store.conditional_update('notification_outbox',row['id'],{'status':'sending','lease_token':row.get('lease_token')},{'status':'uncertain','error':'Provider outcome unknown after interruption. Check the provider before retrying.'})
        return
    token=uuid.uuid4().hex
    leased=store.conditional_update('notification_outbox',row['id'],{'status':'pending','attempts':row['attempts'],'retry_at':row.get('retry_at')},{'status':'sending','lease_token':token,'lease_until':time.time()+120,'attempts':row['attempts']+1})
    if not leased: return
    try:
        response=send_external(leased,task)
        update={'status':'accepted',**response,'accepted_at':time.time(),'error':None}
    except (ValueError,smtplib.SMTPAuthenticationError,smtplib.SMTPRecipientsRefused) as exc: update={'status':'blocked','error':str(exc)}
    except Exception as exc:
        log.exception('External delivery failed: %s',row['id'])
        import httpx
        response_rejected=isinstance(exc,httpx.HTTPStatusError)
        transient=response_rejected and (exc.response.status_code==429 or exc.response.status_code>=500)
        safe_retry=transient or isinstance(exc,(httpx.ConnectError,smtplib.SMTPConnectError,ConnectionError)) or row['channel']=='sheets'
        if safe_retry:
            update={'status':'pending' if leased['attempts']<5 else 'failed','retry_at':time.time()+min(2**leased['attempts']*5,300),'error':'Provider unavailable. Retrying safely.' if leased['attempts']<5 else 'Delivery failed after five attempts. Check configuration and retry.'}
        elif response_rejected: update={'status':'blocked','error':'Provider rejected the request. Check the account, destination and template configuration.'}
        else:
            # A timeout can happen after provider acceptance; retain it for explicit reconciliation.
            update={'status':'uncertain','error':'Provider outcome could not be verified. Check the provider before retrying.'}
    saved=store.conditional_update('notification_outbox',row['id'],{'status':'sending','lease_token':token},update)
    if saved and row.get('claim_id'):
        from gateway.delivery_case import record_claim_dispatch
        record_claim_dispatch(row,update)


async def run_worker(stop):
    recovered=False
    while not stop.is_set():
        try:
            if not recovered:
                await asyncio.to_thread(recover_credit_notices);recovered=True
            await asyncio.to_thread(reconcile_receipts)
            rows=await asyncio.to_thread(get_store().query_docs,'notification_outbox',{'status':'pending'})
            rows+=await asyncio.to_thread(get_store().query_docs,'notification_outbox',{'status':'sending'})
            for row in rows:
                if stop.is_set(): break
                if row.get('retry_at',0)<=time.time(): await asyncio.to_thread(process_one,row)
        except asyncio.CancelledError: raise
        except Exception: log.exception('Notification queue failed')
        try: await asyncio.wait_for(stop.wait(),timeout=2)
        except asyncio.TimeoutError: pass


def recover_credit_notices():
    """Recover only notices cancelled before their first send by the old undo bug."""
    store=get_store()
    for row in store.query_docs('notification_outbox',{'status':'cancelled'}):
        if row.get('event')!='credit_issued' or row.get('attempts',0)!=0 or row.get('provider_id'): continue
        invoice=store.get_doc('invoices',row.get('invoice_id','')) or {}
        if invoice.get('kind')!='credit_note' or invoice.get('status')!='issued' or invoice.get('task_id')!=row.get('task_id') or invoice.get('tenant_id')!=row.get('tenant_id'): continue
        store.conditional_update('notification_outbox',row['id'],{'status':'cancelled','attempts':row.get('attempts')},{'status':'pending','retry_at':0,'recovered_at':time.time(),'recovery_reason':'Issued credit note survives operational undo'})
