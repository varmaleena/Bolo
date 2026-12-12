"""Transactional receiving workflow, item-level claims and durable execution jobs."""
from __future__ import annotations
import asyncio
import copy
import hashlib
import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from fastapi import APIRouter, HTTPException
from agents.firestore_schema import get_store
from agents.transactions import put, check
from voice.languages import read_back_sentence, missing_detail_question

router=APIRouter()
log=logging.getLogger(__name__)
MAX_MONEY=Decimal('1000000000000')
MAX_QUANTITY=1000000000


def now(): return datetime.now(timezone.utc).isoformat()


def amount(value):
    if value is None or isinstance(value,bool) or len(str(value))>80: return None
    try:
        numbers=re.findall(r'[-+]?\d[\d,]*(?:\.\d+)?',str(value))
        result=Decimal(numbers[0].replace(',','')) if len(numbers)==1 else None
        return result if result is not None and result.is_finite() and abs(result)<=MAX_MONEY else None
    except (InvalidOperation,ValueError): return None


def currency(value):
    value=str(value or '').strip().upper()
    return 'INR' if value in {'₹','RS','RS.'} else value


def actor(task=None):
    from gateway.identity import current_identity
    identity=current_identity.get()
    return identity['uid'] if identity else (task or {}).get('consent',{}).get('uid') or (task or {}).get('created_by') or 'system:legacy-unattributed'


def audit(task,event,details=None):
    from executor.audit import redact_pii
    identifier='aud-'+uuid.uuid4().hex
    return put('audit',identifier,{'id':identifier,'tenant_id':task['tenant_id'],'task_id':task['task_id'],'actor':actor(task),'event':event,'after':redact_pii(details or {}),'before':None,'ts':now(),'trace_id':task['task_id']})


def prepared(task):
    ent=task['entities']
    rb={'supplier':ent['supplier'],'cartons_received':ent['cartons_received'],'cartons_damaged':ent['cartons_damaged'],'claim_inr':task['claim_inr'],'plan_version':task['plan']['version'],'sentence':read_back_sentence(ent.get('language','English'),ent['supplier'],ent['cartons_received'],ent['cartons_damaged'],task['claim_inr'])}
    if ent.get('operational_details'):
        from gateway.role_workflows import readback
        rb['operational_details']=ent['operational_details']
        spoken={k:v for k,v in ent['operational_details'].items() if not (ent.get('arrival') and k=='seal_status')}  # the dock remarks already say the seal
        if spoken: rb['sentence']=readback(spoken,ent.get('language','English'))+'. '+rb['sentence']
    rb['po_ref']=ent.get('po_ref')
    if ent.get('arrival'):
        from gateway.arrivals import routing_sentence
        rb['arrival']=ent['arrival']
        rb['sentence']=routing_sentence(ent['arrival'])+' '+rb['sentence']  # the closing 'confirm?' stays last
    return {'task_id':task['task_id'],'status':task['status'],'plan':task['plan'],'policy':task['policy'],'entities':ent,'read_back':rb}


def valid_count(value):
    return isinstance(value,int) and not isinstance(value,bool) and 0<=value<=MAX_QUANTITY


def create_task(data,document=None):
    from gateway.identity import current_identity
    store=get_store(); document=copy.deepcopy(document or {}); identity=current_identity.get()
    language=data.get('language','English')
    def clarify(field,question=None):
        return {'status':'needs_clarification','needs_clarification':True,'missing_field':field,'question':question or missing_detail_question(language,field)}
    arrival=None
    if (data.get('_job_role') or (identity or {}).get('job_role') or data.get('role'))!='Driver':
        from gateway.arrivals import resolve_arrival,arrival_document
        arrival=resolve_arrival(data.get('tenant_id') or 'workspace',data.get('arrival_id'))
        hint=str(data.get('supplier') or document.get('supplier') or '').strip().casefold()
        if arrival and not data.get('arrival_id') and hint and hint not in arrival['supplier'].casefold() and arrival['supplier'].casefold() not in hint:
            arrival=None  # the only waiting vehicle is from another supplier: do not link it silently
        if arrival and not document:
            document=copy.deepcopy(arrival_document(arrival) or {})
        if arrival and not (data.get('supplier') or document.get('supplier')):
            data={**data,'supplier':arrival['supplier']}
    received=data.get('cartons_received');damaged=data.get('cartons_damaged')
    for value in (received,damaged):
        if value is not None and not valid_count(value): return clarify('invalid')
    if received is None: return clarify('cartons_received')
    if damaged is None: return clarify('cartons_damaged')
    if damaged>received: return clarify('exceeds')
    supplier=data.get('supplier') or document.get('supplier') or ''
    if not isinstance(supplier,str) or not supplier.strip(): return clarify('supplier')
    supplier=supplier.strip()
    tenant=data.get('tenant_id') or 'workspace'
    owner=data.get('_owner_uid') or (identity or {}).get('uid')
    photo=data.get('damage_photo_url')
    if photo:
        from gateway.evidence import evidence_record
        evidence_record(photo,tenant,owner,identity)
    from gateway.role_workflows import validate,direction
    role=data.get('_job_role') or (identity or {}).get('job_role') or data.get('role') or 'Warehouse Supervisor'
    operational,missing=validate(role,data.get('operational_details'),document,language)
    if missing: return missing
    seal=None
    if arrival:
        from gateway.arrivals import normalize_seal
        seal=normalize_seal((operational or {}).get('seal_status') or data.get('seal_status'))
        if not seal:
            return clarify('seal_status',{'हिंदी':'गाड़ी की सील सही है या टूटी हुई?','తెలుగు':'వాహనం సీల్ బాగుందా లేదా విరిగిందా?','தமிழ்':'வாகன சீல் சரியாக உள்ளதா அல்லது உடைந்துள்ளதா?','Hinglish':'Gaadi ki seal theek hai ya tooti hui?','English':'Is the vehicle seal intact or broken?'}.get(language,'Is the vehicle seal intact or broken?'))
        operational={**(operational or {}),'seal_status':seal}
    source_currency=currency(document.get('currency'))
    requested_currency=currency(data.get('currency')) or source_currency
    if damaged and requested_currency!='INR': return clarify('currency')
    if damaged and source_currency and source_currency!=requested_currency and data.get('unit_price') is None and not (data.get('items') and all(line.get('unit_price') is not None for line in data['items'])):
        return clarify('currency',missing_detail_question(language,'currency')+' '+{'हिंदी':'दस्तावेज़ की कीमत की मुद्रा बदली नहीं जा सकती।','తెలుగు':'పత్రంలోని ధర కరెన్సీని మార్చి లెక్కించలేము.','தமிழ்':'ஆவண விலையின் நாணயத்தை மாற்றிக் கணக்கிட முடியாது.','Hinglish':'Document ki currency ko badal kar wahi daam nahi le sakte.','English':'The source price cannot be relabelled in another currency.'}.get(language,'The source currency differs.'))
    source_items=document.get('items') or []
    if len(source_items)>100: raise HTTPException(422,'A delivery may contain at most 100 line items')
    actual_items=data.get('items')
    lines=[]
    if len(source_items)>1 and not actual_items:
        return clarify('items')
    if actual_items:
        if not isinstance(actual_items,list) or len(actual_items)>100: raise HTTPException(422,'Invalid delivery line items')
        seen=set()
        for line in actual_items:
            index=line.get('line_index')
            if not isinstance(index,int) or isinstance(index,bool) or index in seen or not 0<=index<len(source_items): raise HTTPException(422,'Choose each source line exactly once')
            seen.add(index); source=source_items[index]
            count=line.get('received');bad=line.get('damaged')
            if not valid_count(count) or not valid_count(bad) or bad>count: return clarify('items')
            price=amount(line.get('unit_price') if line.get('unit_price') is not None else source.get('unit_price'))
            if bad and (price is None or price<0): return clarify('unit_price')
            lines.append({'line_index':index,'description':source.get('description') or '', 'sku':source.get('sku') or source.get('item_code'),'unit':source.get('unit') or 'Units','received':count,'damaged':bad,'unit_price':str(price) if price is not None else None})
        if len(seen)!=len(source_items) or sum(line['received'] for line in lines)!=received or sum(line['damaged'] for line in lines)!=damaged: return clarify('items')
    else:
        price=amount(data.get('unit_price') if data.get('unit_price') is not None else document.get('unit_price'))
        if price is None and source_items: price=amount(source_items[0].get('unit_price'))
        if damaged and (price is None or price<0): return clarify('unit_price')
        if source_items:
            source=source_items[0]
            lines=[{'line_index':0,'description':source.get('description') or '', 'sku':source.get('sku') or source.get('item_code'),'unit':source.get('unit') or 'Units','received':received,'damaged':damaged,'unit_price':str(price) if price is not None else None}]
    with localcontext() as context:
        context.prec=50
        for line in lines:
            line['claim_amount']=str((Decimal(line['unit_price'] or '0')*line['damaged']).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
        claim_decimal=sum((Decimal(line['claim_amount']) for line in lines),Decimal(0)) if lines else (price or Decimal(0))*damaged
        if claim_decimal>MAX_MONEY: return clarify('unit_price')
        claim_decimal=claim_decimal.quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
    claim=float(claim_decimal)
    price=amount(lines[0]['unit_price']) if len(lines)==1 else (None if len(lines)>1 else price)
    route=None
    if arrival:
        from gateway.arrivals import routing
        route=routing(arrival,document,received,damaged,seal,price if price is not None else amount(document.get('unit_price')))
    fingerprint=json.dumps({'supplier':supplier,'received':received,'damaged':damaged,'price':str(price),'items':lines,'currency':requested_currency,'po_ref':data.get('po_ref') or document.get('po_ref'),'operational_details':operational,'role':role,'arrival':(route or {}).get('arrival_id')},sort_keys=True)
    tid=data.get('_task_id') or ('task-'+hashlib.sha256((tenant+data['_request_key']+fingerprint+str(document.get('analysis_id'))).encode()).hexdigest()[:24] if data.get('_request_key') else 'task-'+uuid.uuid4().hex[:24])
    existing=store.get_doc('tasks',tid)
    if existing and not data.get('_build_only'):
        if existing['status']=='awaiting_confirm': return prepared(existing)
        raise HTTPException(409,'This delivery already exists. Open it instead of submitting it again.')
    if data.get('_request_key') and not data.get('_build_only'):
        active=(store.get_doc('voice_drafts',data['_request_key']) or {}).get('task_id')
        if active and active!=tid and store.get_doc('tasks',active): raise HTTPException(409,'This entry already has a preview. Correct it or start a new entry.')
    reasons=[]
    if role not in {'Warehouse Supervisor','Store Receiving'}: reasons.append('Role-specific operational details require manager review before posting.')
    limit=amount(__import__('agents.model_config',fromlist=['load_policies_config']).load_policies_config().get('claim_limit_inr',10000)) or Decimal(10000)
    if claim_decimal>limit: reasons.append('Claim exceeds the configured approval limit.')
    if document.get('invoice_qty') is not None and received!=document['invoice_qty']: reasons.append('Received quantity differs from the source document.')
    if document.get('supplier') and supplier.casefold()!=str(document['supplier']).strip().casefold(): reasons.append('Supplier differs from the source document.')
    if damaged and source_currency and source_currency!=requested_currency: reasons.append('Currency differs from the source; the explicitly supplied local price requires manager verification.')
    if lines:
        for line in lines:
            source_price=amount(source_items[line['line_index']].get('unit_price'))
            if line['damaged'] and source_price is not None and amount(line['unit_price'])!=source_price: reasons.append('A claim line price differs from the source document.')
    elif damaged and amount(document.get('unit_price')) is not None and price!=amount(document.get('unit_price')): reasons.append('Claim unit price differs from the source document.')
    if damaged and not source_items: reasons.append('The damaged product is not identified by a source line and requires manager verification.')
    if route:
        if route['short'] or route['excess']: reasons.append('Received packages differ from the LR.')
        if route['seal_status']=='broken': reasons.append('The vehicle seal was broken: a transit claim needs manager review.')
        if 'eway_bill_missing' in arrival.get('flags',[]): reasons.append('E-way bill missing for a consignment that needs one.')
    for row in store.query_docs('tasks',{'tenant_id':tenant}):
        ent=row.get('entities',{})
        if row.get('task_id')!=tid and row.get('status') not in {'cancelled','rejected','failed','undone'} and ent.get('supplier')==supplier and ent.get('po_ref')==(data.get('po_ref') or document.get('po_ref')) and ent.get('cartons_received')==received and row.get('created_at','')[:10]==now()[:10]:
            reasons.append('A potentially duplicate delivery requires manager review.');break
    policy={'verdict':'needs_approval' if reasons else 'allow','reasons':list(dict.fromkeys(reasons)),'claim_value_inr':claim}
    actions=[('receipt','erp','create_goods_receipt')]+([('claim','claims','draft_claim'),('ledger','ledger','record_shortage')] if damaged else [])
    if route and route['transporter_claim'] and not damaged: actions.append(('claim','claims','draft_claim'))
    if route and route['debit_note_qty']: actions.append(('debit_note','erp','draft_debit_note'))
    plan={'task_id':tid,'version':1,'steps':[{'id':key,'app':app,'action':action,'params':{'source':'first_party'},'expected_state':'Persistent ERP record exists'} for key,app,action in actions]}
    entities={**{k:v for k,v in data.items() if not k.startswith('_')},'supplier':supplier,'supplier_id':hashlib.sha256((tenant+':'+supplier.casefold()).encode()).hexdigest()[:24],'po_ref':data.get('po_ref') or document.get('po_ref'),'language':language,'items':lines,'operational_details':operational,'direction':direction(role)}
    if route: entities.update(arrival=route,arrival_id=route['arrival_id'])
    else: entities.pop('arrival',None)
    task={'task_id':tid,'tenant_id':tenant,'runtime':'first_party','entities':entities,'unit_price':str(price) if price is not None else None,'currency':requested_currency or None,'claim_inr':claim,'policy':policy,'plan':plan,'status':'awaiting_confirm','created_at':now(),'damage_photo_uri':photo,'document_id':document.get('analysis_id'),'source_document':document,'created_by':owner,'job_role':(identity or {}).get('job_role') or data.get('role') or 'Warehouse Supervisor'}
    if data.get('_build_only'): return {**prepared(task),'_task':task}
    fences=[check('tasks',tid,None)]
    writes=[put('tasks',tid,task),audit(task,'task.prepared',{'version':1,'claim_inr':claim})]
    if data.get('_request_key'):
        entry=store.get_doc('voice_drafts',data['_request_key'])
        if entry and entry.get('closed'): raise HTTPException(409,'This entry was closed. Start a new entry.')
        if entry and entry.get('task_id') and entry['task_id'] != tid and store.get_doc('tasks',entry['task_id']):
            raise HTTPException(409,'This entry already has a preview. Correct it or start a new entry.')
        active_source=(entry or {}).get('challan') or {}
        if active_source.get('analysis_id') and active_source['analysis_id']!=document.get('analysis_id'):
            raise HTTPException(409,'The source document changed. Read the new challan before preparing a preview.')
        fences.append(check('voice_drafts',data['_request_key'],{'closed':None,'task_id':entry.get('task_id'),'challan.analysis_id':active_source.get('analysis_id')} if entry else None))
        writes.append(put('voice_drafts',data['_request_key'],{**(entry or {}),'tenant_id':tenant,'task_id':tid,'preview_version':1}))
    if not store.atomic_commit(writes,fences):
        current=store.get_doc('tasks',tid)
        if current and current['status']=='awaiting_confirm': return prepared(current)
        raise HTTPException(409,'This delivery changed. Refresh and try again.')
    return prepared(task)


def outcome(task):
    return {'task_id':task['task_id'],'status':task['status'],'gr_number':task.get('gr_number'),'results':task.get('results',[]),'claim_delivery_status':'draft_not_sent' if task['entities']['cartons_damaged'] else 'not_applicable'}


async def confirm_task(task,decision,emit,expected_version=None,execute=True):
    store=get_store();tid=task['task_id'];version=expected_version if expected_version is not None else task['plan']['version']
    current=(await asyncio.to_thread(store.get_doc,'tasks',tid))
    if current is None: raise HTTPException(404,'Delivery not found')
    if current['plan']['version']!=version: raise HTTPException(409,'The preview changed. Review the latest details before confirming.')
    if current['status']=='done' and decision=='yes': return outcome(current)
    if current['status'] in {'cancelled','rejected','undone','failed'}: raise HTTPException(409,'This delivery is no longer awaiting confirmation.')
    if decision=='no':
        if current['status']!='awaiting_confirm': raise HTTPException(409,'Use undo to cancel confirmed work.')
        updated={**current,'status':'cancelled'}
        if not (await asyncio.to_thread(store.atomic_commit,[put('tasks',tid,updated),audit(current,'task.cancelled')],[check('tasks',tid,{'status':'awaiting_confirm','plan.version':version})])): raise HTTPException(409,'Delivery changed.')
        return outcome(updated)
    if current['status'] in {'queued','running'}:
        return await execute_task(current,emit) if execute else outcome(current)
    if current['status']=='awaiting_approval':
        approval=next(iter((await asyncio.to_thread(store.query_docs,'approvals',{'task_id':tid,'status':'pending'}))),None)
        return {**outcome(current),'approval':approval}
    if current['status']!='awaiting_confirm': raise HTTPException(409,'Invalid confirmation state')
    from gateway.delivery_documents import ensure_review_document
    review=ensure_review_document(current,persist=False)
    updated={**current,'consent':{'uid':actor(current),'version':version,'at':now(),'claim_inr':current['claim_inr'],'currency':current.get('currency')}}
    writes=[put('review_documents',review['id'],review),audit(current,'task.confirmed',{'version':version,'claim_inr':current['claim_inr']})]
    approval=None
    if current['policy']['verdict']=='needs_approval':
        aid=f'apr-{tid}-v{version}'
        approval={'id':aid,'tenant_id':current['tenant_id'],'task_id':tid,'plan_version':version,'requested_at':now(),'payload':{'supplier':current['entities']['supplier'],'po_ref':current['entities'].get('po_ref'),'cartons_received':current['entities']['cartons_received'],'cartons_damaged':current['entities']['cartons_damaged'],'claim_value_inr':current['claim_inr'],'reasons':current['policy']['reasons'],'photo_uri':current.get('damage_photo_uri'),'review_document_url':review['pdf_url']},'status':'pending','approver':None}
        updated['status']='awaiting_approval';writes.append(put('approvals',aid,approval))
        from gateway.notifications import event_writes
        writes.extend(event_writes(updated,'approval_requested',manager=True))
        writes.extend(event_writes(updated,'approval_reminder',manager=True,delay=600))
        writes.extend(event_writes(updated,'approval_escalation',manager=True,delay=1800))
    else:
        updated['status']='queued';writes.append(put('workflow_jobs',tid,new_job(updated)))
    writes.append(put('tasks',tid,updated))
    if not (await asyncio.to_thread(store.atomic_commit,writes,[check('tasks',tid,{'status':'awaiting_confirm','plan.version':version})])): raise HTTPException(409,'Delivery changed. Refresh and confirm again.')
    if approval:
        await emit({'type':'approval','task_id':tid,'tenant_id':current['tenant_id'],'approval':approval})
        return {**outcome(updated),'approval':approval}
    return await execute_task(updated,emit) if execute else outcome(updated)


def new_job(task):
    return {'id':task['task_id'],'tenant_id':task['tenant_id'],'plan_version':task['plan']['version'],'actor_uid':actor(task),'status':'pending','attempts':0,'retry_at':0,'lease_until':0,'created_at':now()}


async def execute_task(task,emit):
    store=get_store();tid=task['task_id'];current=(await asyncio.to_thread(store.get_doc,'tasks',tid))
    if current['status']=='done': return outcome(current)
    if current['status'] not in {'queued','running'} or current['plan']['version']!=task['plan']['version']: raise HTTPException(409,'Delivery is not queued for this confirmed version.')
    job=(await asyncio.to_thread(store.get_doc,'workflow_jobs',tid))
    if not job or job['plan_version']!=current['plan']['version']: raise HTTPException(409,'No confirmed durable job exists.')
    if job['status']=='running' and job.get('lease_until',0)>time.time(): return outcome(current)
    if job['status'] not in {'pending','running'}: return outcome(current)
    token=uuid.uuid4().hex
    leased={**job,'status':'running','lease_token':token,'lease_until':time.time()+120,'attempts':job.get('attempts',0)+1}
    running={**current,'status':'running'}
    conditions=[check('tasks',tid,{'status':current['status'],'plan.version':current['plan']['version']}),check('workflow_jobs',tid,{'status':job['status'],'lease_token':job.get('lease_token')})]
    if not (await asyncio.to_thread(store.atomic_commit,[put('workflow_jobs',tid,leased),put('tasks',tid,running)],conditions)): return outcome((await asyncio.to_thread(store.get_doc,'tasks',tid)))
    try:
        await emit({'type':'task_status','task_id':tid,'tenant_id':task['tenant_id'],'status':'running'})
        ent=running['entities'];writes=[];results=[]
        for step in running['plan']['steps']:
            collection={'receipt':'erp_receipts','claim':'erp_claims','ledger':'erp_ledger','debit_note':'erp_debit_notes'}[step['id']]
            identifier={'receipt':'GR','claim':'CL','ledger':'LE','debit_note':'DN'}[step['id']]+'-'+tid.removeprefix('task-').upper()
            row={'id':identifier,'task_id':tid,'tenant_id':running['tenant_id'],'created_by':running.get('created_by'),'supplier':ent['supplier'],'po_ref':ent.get('po_ref'),'received':ent['cartons_received'],'damaged':ent['cartons_damaged'],'items':ent.get('items',[]),'location':running.get('source_document',{}).get('location'),'claim_inr':running['claim_inr'],'currency':running.get('currency'),'created_at':now(),'document_id':running.get('document_id'),'source':'user_confirmed','operational_details':ent.get('operational_details',{}),'direction':ent.get('direction','inbound'),'plan_version':running['plan']['version'],'status':'draft' if step['id']=='claim' else 'recorded'}
            if step['id']=='claim': row.update(delivery_status='not_sent',photo_uri=running.get('damage_photo_uri'))
            route=ent.get('arrival')
            if route:
                row.update(arrival_id=route['arrival_id'],lr_no=route['lr_no'],vehicle_no=route['vehicle_no'],seal_status=route['seal_status'],short=route['short'],remarks=route['remarks'])
                if step['id']=='claim': row.update(against='transporter',transporter=route.get('transporter'))
                if step['id']=='debit_note': row.update(against='supplier',status='draft',delivery_status='not_sent',quantity=route['debit_note_qty'],value=route.get('debit_note_value'))
            writes.append(put(collection,identifier,row))
            output={'record_id':identifier,'collection':collection}
            if step['id']=='receipt': output['gr_number']=identifier
            result={'step_id':step['id'],'app':step['app'],'action':step['action'],'status':'done','output':output}
            writes.append(put(f'tasks/{tid}/steps',step['id'],result));results.append(result)
        complete={**running,'status':'done','results':results,'gr_number':results[0]['output']['gr_number'],'completed_at':now()}
        from gateway.arrivals import pod_writes
        pod=pod_writes(complete,complete['gr_number'])
        if pod: complete['pod_id']=pod[0]['id']
        writes.extend(pod)
        from gateway.delivery_case import initial_writes
        writes.extend(initial_writes(complete,pod[0]['data'] if pod else None))
        from gateway.notifications import event_writes
        writes.extend(event_writes(complete,'completed'))
        writes.extend(event_writes(complete,'completed',manager=True))
        writes.extend([put('tasks',tid,complete),put('workflow_jobs',tid,{**leased,'status':'done','lease_until':0,'completed_at':now()}),audit(running,'erp.delivery_recorded',{'version':running['plan']['version'],'gr_number':complete['gr_number'],'actor_uid':leased['actor_uid']})])
        fences=[check('tasks',tid,{'status':'running','plan.version':running['plan']['version']}),check('workflow_jobs',tid,{'status':'running','lease_token':token})]
        if not (await asyncio.to_thread(store.atomic_commit,writes,fences)): return outcome((await asyncio.to_thread(store.get_doc,'tasks',tid)))
    except Exception:
        log.exception('Delivery job failed: %s',tid)
        failed=leased['attempts']>=5
        retry={**leased,'status':'failed' if failed else 'pending','lease_until':0,'retry_at':time.time()+min(2**leased['attempts'],60),'error':'Processing failed; the transaction was not committed.'}
        status={**running,'status':'failed' if failed else 'queued','error':retry['error']}
        try: (await asyncio.to_thread(store.atomic_commit,[put('workflow_jobs',tid,retry),put('tasks',tid,status),audit(running,'task.processing_retry',{'attempt':leased['attempts']})],[check('tasks',tid,{'status':'running','plan.version':running['plan']['version']}),check('workflow_jobs',tid,{'status':'running','lease_token':token})]))
        except Exception: log.exception('Could not release job lease; recovery will retry after expiry: %s',tid)
        return outcome((await asyncio.to_thread(store.get_doc,'tasks',tid)) or status)
    await emit({'type':'task_status','task_id':tid,'tenant_id':complete['tenant_id'],'status':'done','gr_number':complete['gr_number']})
    if complete.get('pod_id'):
        await emit({'type':'pod','task_id':tid,'tenant_id':complete['tenant_id'],'pod_id':complete['pod_id'],'status':'awaiting_driver'})
        try:
            from gateway.arrivals import announce_pod_to_driver
            pod_row=await asyncio.to_thread(store.get_doc,'pods',complete['pod_id'])
            if pod_row: await announce_pod_to_driver(pod_row)
        except Exception: log.exception('Could not announce the POD to the driver: %s',tid)
    from gateway.erp_connector import schedule as schedule_erp_post
    schedule_erp_post(tid,emit)
    return outcome((await asyncio.to_thread(store.get_doc,'tasks',tid)))


async def decide_approval(approval,decision,approver,reason,emit):
    if decision not in {'approved','rejected'}: raise HTTPException(422,'Choose approved or rejected.')
    store=get_store();current=(await asyncio.to_thread(store.get_doc,'approvals',approval['id']));task=(await asyncio.to_thread(store.get_doc,'tasks',approval['task_id']))
    if not current or current['status']!='pending' or not task or task['status']!='awaiting_approval': raise HTTPException(409,'This request is no longer pending.')
    version=current.get('plan_version')
    if version!=task['plan']['version']: raise HTTPException(409,'Approval is for an older preview. Review the updated delivery.')
    updated={**current,'status':decision,'approver':approver,'approver_uid':actor(task),'reason':reason,'decided_at':now()}
    changed={**task,'status':'queued' if decision=='approved' else 'rejected'}
    writes=[put('approvals',updated['id'],updated),put('tasks',task['task_id'],changed),audit(task,'approval.decided',{'decision':decision,'version':version,'approver_uid':actor(task)})]
    from gateway.notifications import event_writes
    writes.extend(event_writes(changed,'approval_'+decision))
    if decision=='approved': writes.append(put('workflow_jobs',task['task_id'],new_job(changed)))
    checks=[check('approvals',updated['id'],{'status':'pending','plan_version':version}),check('tasks',task['task_id'],{'status':'awaiting_approval','plan.version':version})]
    if not (await asyncio.to_thread(store.atomic_commit,writes,checks)): raise HTTPException(409,'This delivery was changed or already decided.')
    await emit({'type':'approval','task_id':task['task_id'],'tenant_id':task['tenant_id'],'approval':updated})
    if decision=='rejected': return {**outcome(changed),'approval':updated}
    return {**(await execute_task(changed,emit)),'approval':updated}


def correct_task(task,field,value):
    store=get_store();tid=task['task_id'];current=store.get_doc('tasks',tid)
    if not current or current['status'] not in {'awaiting_confirm','awaiting_approval'} or current['plan']['version']!=task['plan']['version']: raise HTTPException(409,'Only the current pending preview can be corrected.')
    if field not in {'supplier','po_ref','cartons_received','cartons_damaged','unit_price','currency','items','operational_details'}: raise HTTPException(422,'Unsupported correction field.')
    if field in {'cartons_received','cartons_damaged'}:
        if isinstance(value,bool) or not isinstance(value,(int,str)) or not re.fullmatch(r'\d+',str(value)): raise HTTPException(422,'Quantity must be a whole number.')
        value=int(value)
    data={**current['entities'],'_task_id':tid,'_build_only':True,'_owner_uid':current.get('created_by'),'_job_role':current.get('job_role'),'damage_photo_url':current.get('damage_photo_uri'),'unit_price':current.get('unit_price'),'currency':current.get('currency'),field:value}
    if field in {'cartons_received','cartons_damaged'} and len(data.get('items') or [])==1:
        data['items']=copy.deepcopy(data['items'])
        data['items'][0]['received' if field=='cartons_received' else 'damaged']=value
    if field=='unit_price' and data.get('items'):
        if len(data['items'])>1: raise HTTPException(422,'Correct the individual item prices instead of one aggregate price.')
        data['items']=copy.deepcopy(data['items']);data['items'][0]['unit_price']=value
    result=create_task(data,current.get('source_document'))
    if result.get('needs_clarification'): raise HTTPException(422,result['question'])
    changed=result.pop('_task');changed.update(created_by=current.get('created_by'),created_at=current['created_at'],job_role=current.get('job_role'))
    changed['plan']['version']=current['plan']['version']+1
    writes=[put('tasks',tid,changed),audit(current,'task.corrected',{'field':field,'from_version':current['plan']['version'],'to_version':changed['plan']['version']})]
    fences=[check('tasks',tid,{'status':current['status'],'plan.version':current['plan']['version']})]
    for approval in store.query_docs('approvals',{'task_id':tid,'status':'pending'}):
        writes.append(put('approvals',approval['id'],{**approval,'status':'cancelled','reason':'Delivery corrected.'}));fences.append(check('approvals',approval['id'],{'status':'pending'}))
    for record in store.query_docs('review_documents',{'task_id':tid}): writes.append({'collection':'review_documents','id':record['id'],'delete':True})
    if not store.atomic_commit(writes,fences): raise HTTPException(409,'The delivery changed while it was being corrected.')
    return prepared(changed)


def undo_task(task):
    store=get_store();tid=task['task_id']
    for attempt in range(4):
        current=store.get_doc('tasks',tid)
        if any(row.get('status')=='issued' and row.get('kind')=='invoice' for row in store.query_docs('invoices',{'task_id':tid})):
            raise HTTPException(409,'Issue a credit note for the customer invoice before undoing this delivery.')
        if not current: raise HTTPException(404,'Delivery not found')
        if current['status']=='undone': return outcome(current)
        case=store.get_doc('delivery_cases',tid)
        pod=(store.get_doc('pods',current['pod_id']) or {}) if current.get('pod_id') else {}
        if case and (case.get('closed_at') or any(row.get('status') in {'queued','submitted','sent','acknowledged','part_settled','settled'} for row in case.get('claims',[]))) or pod.get('status') in {'accepted','manager_resolved'}:
            raise HTTPException(409,'This delivery has downstream acknowledgment or recovery decisions. Do not void it through quick undo; retain its audit record and arrange an authorized reversal.')
        posting=current.get('erp_post') or {}
        if posting.get('external_gr') or posting.get('status') in {'pending','running','queued'}:
            from gateway.erp_connector import connection
            if not connection(current['tenant_id']).get('internal'):
                raise HTTPException(409,'This delivery has an external ERP posting. Reverse it in the connected system before undoing Bolo records.')
        changed={**current,'status':'undone','voided_at':now()}
        if posting: changed['erp_post']={**posting,'status':'void_pending' if posting.get('external_gr') else 'cancel_requested'}
        writes=[put('tasks',tid,changed),audit(current,'erp.delivery_voided')]
        for collection in ('erp_receipts','erp_claims','erp_ledger','erp_debit_notes','pods'):
            for row in store.query_docs(collection,{'task_id':tid}): writes.append(put(collection,row['id'],{**row,'status':'voided','voided_at':now()}))
        for approval in store.query_docs('approvals',{'task_id':tid,'status':'pending'}): writes.append(put('approvals',approval['id'],{**approval,'status':'cancelled','reason':'Delivery undone.'}))
        job=store.get_doc('workflow_jobs',tid)
        if job: writes.append(put('workflow_jobs',tid,{**job,'status':'cancelled','lease_until':0}))
        fences=[check('tasks',tid,{'status':current['status'],'plan.version':current['plan']['version'],'billing_revision':current.get('billing_revision')})]
        if case: fences.append(check('delivery_cases',tid,{'revision':case['revision']}))
        if store.atomic_commit(writes,fences):
            return {'task_id':tid,'status':'undone','detail':'Delivery records were voided and queued work was cancelled.'}
    raise HTTPException(409,'Delivery is changing. Retry undo.')


async def run_job_worker(emit,on_result,stop):
    last_cleanup=0
    while not stop.is_set():
        try:
            if time.monotonic()-last_cleanup>60:
                await asyncio.to_thread(get_store().prune_expired,'request_budgets',time.time())
                last_cleanup=time.monotonic()
            jobs=await asyncio.to_thread(get_store().query_docs,'workflow_jobs',{'status':'pending'})
            jobs+=await asyncio.to_thread(get_store().query_docs,'workflow_jobs',{'status':'running'})
            for job in jobs:
                if stop.is_set(): break
                ready=job['status']=='pending' and job.get('retry_at',0)<=time.time() or job['status']=='running' and job.get('lease_until',0)<=time.time()
                if not ready: continue
                task=get_store().get_doc('tasks',job['id'])
                if not task: continue
                result=await execute_task(task,emit)
                if result['status'] in {'done','failed','undone'}: await on_result(job['id'],result)
        except asyncio.CancelledError: raise
        except Exception: log.exception('Durable workflow queue poll failed')
        try: await asyncio.wait_for(stop.wait(),timeout=1)
        except asyncio.TimeoutError: pass


@router.get('/api/erp')
def erp_data(tenant_id='workspace'):
    from gateway.identity import scoped_rows
    store=get_store();rows=lambda collection:scoped_rows(store.query_docs(collection,{'tenant_id':tenant_id}))
    inventory={};totals={}
    for receipt in rows('erp_receipts'):
        if receipt.get('status')=='voided' or receipt.get('direction','inbound')!='inbound': continue
        supplier=receipt['supplier'];total=totals.setdefault(supplier,{'id':supplier,'supplier':supplier,'received':0,'damaged':0,'usable':0,'available':0,'held':0,'rejected':0})
        case=store.get_doc('delivery_cases',receipt.get('task_id','')) or {}
        disposition=case.get('stock') or {}
        confirmed=disposition.get('confirmed',False) and case.get('inventory_sync',{}).get('status')=='synced'
        available=disposition.get('accepted',0) if confirmed else 0
        held=disposition.get('held',0) if confirmed else receipt['received']
        rejected=disposition.get('rejected',0) if confirmed else 0
        total['available']+=available;total['held']+=held;total['rejected']+=rejected
        for key,value in [('received',receipt['received']),('damaged',receipt['damaged']),('usable',receipt['received']-receipt['damaged'])]: total[key]+=value
        for item in receipt.get('items',[]):
            description=item.get('description') or ''
            if not description and not item.get('sku'): continue
            product=str(item.get('sku') or description).strip().casefold();unit=item.get('unit') or 'Units'
            location=receipt.get('location') or ''
            identifier=hashlib.sha256((supplier+'|'+product+'|'+unit+'|'+location).encode()).hexdigest()[:24]
            row=inventory.setdefault(identifier,{'id':identifier,'supplier':supplier,'sku':item.get('sku'),'description':description,'unit':unit,'location':location,'received':0,'damaged':0,'usable':0,'available':0,'held':0,'rejected':0,'status':'recorded'})
            row['received']+=item['received'];row['damaged']+=item['damaged'];row['usable']+=item['received']-item['damaged']
            if len(receipt.get('items',[]))==1:
                row['available']+=available;row['held']+=held;row['rejected']+=rejected
            else:
                row['held']+=item['received'];row['status']='item_disposition_required'
    from gateway.evidence import public_document
    return {'inventory':list(inventory.values()),'receiving_totals':list(totals.values()),'documents':[public_document(row) for row in rows('documents')],'receipts':rows('erp_receipts'),'claims':rows('erp_claims'),'ledger':rows('erp_ledger'),'email_connected':False,'sheets_connected':False,'source':'first_party_erp'}
