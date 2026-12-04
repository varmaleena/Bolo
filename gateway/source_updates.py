"""Atomically attach uploads and invalidate consent for changed source/evidence."""
import copy
import time
from fastapi import HTTPException
from agents.firestore_schema import get_store
from agents.transactions import put,check
from gateway.real_workflow import audit


def attach_upload(payload,session_id):
    store=get_store();writes=[put('documents',payload['analysis_id'],payload)];checks=[];invalidated=None
    if not session_id:
        store.atomic_commit(writes);return None
    entry=store.get_doc('voice_drafts',session_id);saved=copy.deepcopy(entry or {})
    if saved.get('closed'): raise HTTPException(409,'This entry was closed. Upload into the new entry.')
    checks.append(check('voice_drafts',session_id,{'closed':None,'task_id':saved.get('task_id'),'challan.analysis_id':(saved.get('challan') or {}).get('analysis_id')} if entry else None))
    task=store.get_doc('tasks',saved['task_id']) if saved.get('task_id') else None
    relevant=payload['is_valid_document'] or payload['document_type']=='goods'
    if task and relevant:
        if task['status'] not in {'awaiting_confirm','awaiting_approval'}:
            raise HTTPException(409,'This delivery was already confirmed. Start a new entry for another upload.')
        checks.append(check('tasks',task['task_id'],{'status':task['status'],'plan.version':task['plan']['version']}))
        invalidated=task['task_id']
        if payload['is_valid_document']:
            changed={**task,'status':'cancelled','cancellation_reason':'Source document replaced; new confirmation required.'}
            saved.update(task_id=None,preview_version=None,current={},damage_photo_url=None)
        else:
            changed=copy.deepcopy(task);changed.update(status='awaiting_confirm',damage_photo_uri=payload['image_url'])
            changed['entities']['damage_photo_url']=payload['image_url'];changed['plan']['version']+=1
            changed.pop('consent',None);saved.update(preview_version=changed['plan']['version'],damage_photo_url=payload['image_url'])
        writes.extend([put('tasks',task['task_id'],changed),audit(task,'task.upload_invalidated_consent',{'analysis_id':payload['analysis_id']})])
        for approval in store.query_docs('approvals',{'task_id':task['task_id'],'status':'pending'}):
            checks.append(check('approvals',approval['id'],{'status':'pending'}))
            writes.append(put('approvals',approval['id'],{**approval,'status':'cancelled','reason':'Source or evidence changed.'}))
        for doc in store.query_docs('review_documents',{'task_id':task['task_id']}): writes.append({'collection':'review_documents','id':doc['id'],'delete':True})
    if payload['is_valid_document']: saved['challan']=payload
    elif payload['document_type']=='goods': saved['damage_photo_url']=payload['image_url']
    saved.update(tenant_id=payload['tenant_id'],updated_at=time.time())
    writes.append(put('voice_drafts',session_id,saved))
    if not store.atomic_commit(writes,checks): raise HTTPException(409,'The delivery changed during upload. Review it and retry.')
    return invalidated
