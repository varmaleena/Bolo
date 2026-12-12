"""Observed competition evidence. Browser timings are explicitly client-reported."""
import hashlib
import uuid
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from agents.firestore_schema import get_store
from agents.transactions import check, put
from gateway.identity import current_identity, can_access_record, scoped_rows

router=APIRouter()

def member(manager=False):
    identity=current_identity.get()
    if not identity: raise HTTPException(401,'Sign in required')
    if manager and identity['access_role'] not in {'manager','owner','admin'}: raise HTTPException(403,'Manager access required')
    return identity

def task_for(identity,task_id):
    task=get_store().get_doc('tasks',task_id)
    if not task or task.get('tenant_id')!=identity['tenant_id']: raise HTTPException(404,'Delivery not found')
    if not can_access_record(identity,task): raise HTTPException(403,'Delivery is outside your team')
    return task

def stamp(): return datetime.now(timezone.utc).isoformat()

def save_once(collection,identity,key,values,tenant_unique=False):
    store=get_store();identifier=hashlib.sha256(f"{identity['tenant_id']}:{'' if tenant_unique else identity['uid']}:{key}".encode()).hexdigest()
    row={**values,'id':identifier,'tenant_id':identity['tenant_id'],'created_by':identity['uid'],'recorded_at':stamp()}
    if not store.atomic_commit([put(collection,identifier,row)],[check(collection,identifier,None)]):
        old=store.get_doc(collection,identifier) or {}
        if any(old.get(k)!=v for k,v in values.items()): raise HTTPException(409,'This measurement was already recorded with different values')
    return {'saved':True,'id':identifier}

class DeviceVoice(BaseModel):
    model_config=ConfigDict(extra='forbid')
    tenant_id:str|None=Field(default=None,exclude=True)
    turn_id:str=Field(pattern=r'^[A-Za-z0-9_-]{1,100}$')
    session_id:str=Field(min_length=1,max_length=400)
    milliseconds:StrictInt=Field(ge=150,le=120000)
    language:Literal['English','Hinglish','हिंदी','తెలుగు','தமிழ்']

@router.post('/api/competition-evidence/device-voice')
def device_voice(data:DeviceVoice):
    identity=member()
    from gateway.limits import consume
    consume(identity['uid'],'device-voice-proof',120)
    return save_once('device_voice_proofs',identity,data.session_id+':'+data.turn_id,{**data.model_dump(),'method':'browser_energy_vad_to_scheduled_audio_start','trust':'client_reported_not_hardware_loopback'})

class ClientProof(BaseModel):
    model_config=ConfigDict(extra='forbid')
    tenant_id:str|None=Field(default=None,exclude=True)
    session_id:str|None=Field(default=None,exclude=True)
    turn_id:str=Field(pattern=r'^[A-Za-z0-9_-]{1,100}$')
    plan_version:StrictInt=Field(ge=1)
    milliseconds:StrictInt=Field(ge=150,le=86400000)
    report_milliseconds:StrictInt|None=Field(default=None,ge=150,le=86400000)

@router.post('/api/tasks/{task_id}/client-proof')
def client_proof(task_id:str,data:ClientProof):
    identity=member();task=task_for(identity,task_id)
    if task.get('status')!='done' or task.get('erp_post',{}).get('status')!='posted': raise HTTPException(409,'An ERP receipt must pass verification before timing can be recorded')
    if task.get('plan',{}).get('version')!=data.plan_version: raise HTTPException(409,'The delivery version changed')
    if data.report_milliseconds is not None and data.report_milliseconds<data.milliseconds: raise HTTPException(422,'The report interval cannot be shorter than the final confirmation interval')
    from gateway.limits import consume
    consume(identity['uid'],'client-proof',30)
    return save_once('client_proofs',identity,task_id+':'+data.turn_id,{**data.model_dump(),'task_id':task_id,'method':'spoken_confirmation_end_to_verified_erp_notification','trust':'client_reported_same_device_clock'})

class ObservedTrial(BaseModel):
    model_config=ConfigDict(extra='forbid')
    tenant_id:str|None=Field(default=None,exclude=True)
    session_id:str|None=Field(default=None,exclude=True)
    trial_id:uuid.UUID
    task_id:str|None=Field(default=None,max_length=100)
    scenario:str=Field(min_length=1,max_length=120)
    language:Literal['English','Hinglish','हिंदी','తెలుగు','தமிழ்']
    environment:Literal['quiet','fan','warehouse','recorded_noise']
    mode:Literal['manual','bolo']
    pair_id:str=Field(min_length=1,max_length=100)
    active_seconds:float=Field(ge=0,le=86400,allow_inf_nan=False)
    cost_inr:float|None=Field(default=None,ge=0,le=1000000,allow_inf_nan=False)
    success:bool
    quantities_correct:bool
    clarifications:StrictInt=Field(ge=0,le=100)
    notes:str=Field(default='',max_length=500)

class DemoLayout(BaseModel):
    ui_version:Literal['v1','v2']

@router.put('/api/competition-evidence/erp-layout')
def demo_layout(data:DemoLayout):
    identity=member(True);store=get_store()
    tenant=store.get_doc('tenants',identity['tenant_id']) or {}
    if not tenant.get('demo_sandbox'): raise HTTPException(403,'Layout experiments are restricted to the isolated demo')
    import os
    if os.getenv('BOLO_INTERNAL_ERP')!='1': raise HTTPException(409,'The isolated ERP is not enabled')
    store.update_doc('tenants',identity['tenant_id'],{'demo_erp_ui':data.ui_version})
    return {'saved':True,'ui_version':data.ui_version,'applies_to':'next browser execution; existing receipts are unchanged'}

@router.post('/api/competition-evidence/trials')
def observed_trial(data:ObservedTrial):
    identity=member(True)
    if data.task_id: task_for(identity,data.task_id)
    from gateway.limits import consume
    consume(identity['uid'],'observed-trial',30)
    values=data.model_dump(mode='json')
    values['evidence_type']='human_observed_not_automatically_certified'
    key=f'{data.pair_id}:{data.language}:{data.environment}:{data.mode}'
    return save_once('observed_trials',identity,key,values,tenant_unique=True)

@router.get('/api/competition-evidence/trials.csv')
def export_trials():
    import csv
    import io
    from fastapi.responses import Response
    identity=member(True)
    rows=scoped_rows(get_store().query_docs('observed_trials',{'tenant_id':identity['tenant_id']}))
    stream=io.StringIO();fields=['pair_id','mode','active_seconds','success','cost_inr','language','environment']
    writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
    for row in rows:
        values={key:row.get(key,'') for key in fields}
        values['cost_inr']='' if row.get('cost_inr') is None else row['cost_inr']
        values['success']=str(row['success'] and row['quantities_correct']).lower()
        for key,value in values.items():
            if isinstance(value,str) and value.startswith(('=','+','-','@')):values[key]="'"+value
        writer.writerow(values)
    return Response(stream.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="bolo-observed-trials.csv"','Cache-Control':'private, no-store'})

def delta_ms(start,end):
    try:
        result=(datetime.fromisoformat(end.replace('Z','+00:00'))-datetime.fromisoformat(start.replace('Z','+00:00'))).total_seconds()*1000
        return round(result) if result>=0 else None
    except (ValueError,TypeError,AttributeError): return None

def measurement_summary(tasks,tenant):
    store=get_store();task_map={task['task_id']:task for task in tasks}
    device=scoped_rows(store.query_docs('device_voice_proofs',{'tenant_id':tenant}))
    proofs=[row for row in scoped_rows(store.query_docs('client_proofs',{'tenant_id':tenant})) if row.get('task_id') in task_map and task_map[row['task_id']].get('status')=='done' and task_map[row['task_id']].get('erp_post',{}).get('status')=='posted' and row.get('plan_version')==task_map[row['task_id']].get('plan',{}).get('version')]
    trials=scoped_rows(store.query_docs('observed_trials',{'tenant_id':tenant}))
    timelines=[]
    for task in sorted(tasks,key=lambda row:row.get('created_at',''),reverse=True)[:10]:
        erp=task.get('erp_post') or {};consent=task.get('consent') or {}
        approvals=[a for a in store.query_docs('approvals',{'task_id':task['task_id']}) if a.get('tenant_id')==tenant and a.get('plan_version')==task.get('plan',{}).get('version')]
        wait=sum(delta_ms(a.get('created_at'),a.get('decided_at')) or 0 for a in approvals) if approvals and all(a.get('decided_at') for a in approvals) else (None if approvals else 0)
        total=delta_ms(consent.get('at'),erp.get('finished_at')) if erp.get('status')=='posted' else None
        timelines.append({'task_id':task['task_id'],'status':task.get('status'),'erp_status':erp.get('status'),'path':erp.get('path'),'verifier_verdict':erp.get('verifier_verdict'),'verification':erp.get('verification') or {},'erp_duration_ms':erp.get('duration_ms'),'approval_wait_ms':wait,'confirmation_to_verified_erp_ms':total,'processing_and_queue_ms':max(0,total-wait) if total is not None and wait is not None and total>=wait else None,'stages':{'preview_created':task.get('created_at'),'worker_confirmed':consent.get('at'),'erp_started':erp.get('started_at'),'erp_verified':erp.get('finished_at') if erp.get('status')=='posted' else None},'client_proofs':[p for p in proofs if p['task_id']==task['task_id']]})
    pairs={}
    for trial in trials:
        key=(trial['pair_id'],trial['language'],trial['environment'])
        pairs.setdefault(key,{})[trial['mode']]=trial
    matched=[pair for pair in pairs.values() if set(pair)=={'manual','bolo'} and all(t['success'] and t['quantities_correct'] for t in pair.values())]
    priced=[pair for pair in matched if all(t.get('cost_inr') is not None for t in pair.values())]
    comparison={'matched_successful_pairs':len(matched),'mean_active_seconds_saved':sum(p['manual']['active_seconds']-p['bolo']['active_seconds'] for p in matched)/len(matched) if matched else None,'fully_priced_pairs':len(priced),'mean_processing_cost_difference_inr':sum(p['manual']['cost_inr']-p['bolo']['cost_inr'] for p in priced)/len(priced) if priced else None,'method':'Same pair, language and environment. Includes only successful quantity-correct pairs. Cost difference excludes labor unless the observer included it in both costs.'}
    tenant_config=store.get_doc('tenants',tenant) or {}
    return {'demo_layout':{'enabled':bool(tenant_config.get('demo_sandbox')),'ui_version':tenant_config.get('demo_erp_ui','v1')},'device_voice':{'samples_ms':[r['milliseconds'] for r in device],'method':'browser speech energy end to scheduled audio start; includes network and playback queue, not hardware speaker measurement'},'client_confirm_to_erp':proofs,'recent_timelines':timelines,'observed_trials':sorted(trials,key=lambda row:row['recorded_at'],reverse=True)[:100],'trial_totals':{'attempts':len(trials),'successful':sum(t['success'] for t in trials),'quantity_correct':sum(t['quantities_correct'] for t in trials),'noisy_attempts':sum(t['environment']!='quiet' for t in trials)},'paired_comparison':comparison,'limitations':'Browser timing is client-reported. No physical speaker calibration or field certification. Human trial entries are observations, not inferred performance.'}
