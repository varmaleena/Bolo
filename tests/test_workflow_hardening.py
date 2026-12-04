"""Adversarial regressions; every record exists only in an isolated test database."""
import asyncio
import time
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from agents.sqlite_store import SQLiteDocumentStore
from gateway import real_workflow as flow


@pytest.fixture
def store(tmp_path,monkeypatch):
    from agents import firestore_schema
    monkeypatch.setenv('BOLO_ALLOW_DEMO_DATA','0')
    result=SQLiteDocumentStore(tmp_path/'isolated.sqlite3')
    monkeypatch.setattr(firestore_schema,'_DEFAULT_STORE',result)
    monkeypatch.setattr(flow,'get_store',lambda:result)
    return result


def preview(store,**changes):
    data={'tenant_id':'org','supplier':'Supplier','cartons_received':10,'cartons_damaged':2,'unit_price':100,'currency':'INR',**changes}
    source={'supplier':'Supplier','invoice_qty':10,'currency':'INR','items':[{'description':'Paper','qty':10,'unit':'cartons','unit_price':100}]}
    result=flow.create_task(data,source)
    return store.get_doc('tasks',result['task_id'])


async def emit(event): pass


def test_old_confirmation_cannot_authorize_new_amount(store):
    original=preview(store)
    changed=flow.correct_task(original,'unit_price','250')
    assert changed['read_back']['claim_inr']==500
    with pytest.raises(HTTPException) as error:
        asyncio.run(flow.confirm_task(original,'yes',emit))
    assert error.value.status_code==409
    assert store.query_docs('erp_receipts')==[]


def test_concurrent_previews_cannot_create_two_tasks_for_one_entry(store):
    from concurrent.futures import ThreadPoolExecutor
    def create(damaged):
        try: return preview(store,_request_key='one-entry',cartons_damaged=damaged)
        except HTTPException as error: return error.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(create,[1,2]))
    assert len(store.query_docs('tasks'))==1
    assert sum(isinstance(row,dict) for row in results)==1
    assert store.get_doc('voice_drafts','one-entry')['task_id']==store.query_docs('tasks')[0]['task_id']


def test_undo_during_execution_cannot_be_overwritten(store):
    task=preview(store)
    async def interrupt(event):
        if event.get('status')=='running': flow.undo_task(task)
    result=asyncio.run(flow.confirm_task(task,'yes',interrupt))
    assert result['status']=='undone'
    assert store.query_docs('erp_receipts')==[]
    assert store.get_doc('workflow_jobs',task['task_id'])['status']=='cancelled'


def test_failed_commit_has_no_partial_records_and_recovers(store,monkeypatch):
    task=preview(store);commit=store.atomic_commit;fail=[True]
    def injected(writes,checks=()):
        if fail[0] and any(w['collection']=='erp_claims' for w in writes):
            fail[0]=False
            raise OSError('Injected storage outage')
        return commit(writes,checks)
    monkeypatch.setattr(store,'atomic_commit',injected)
    assert asyncio.run(flow.confirm_task(task,'yes',emit))['status']=='queued'
    for collection in ('erp_receipts','erp_claims','erp_ledger'): assert store.query_docs(collection)==[]
    assert asyncio.run(flow.execute_task(store.get_doc('tasks',task['task_id']),emit))['status']=='done'
    for collection in ('erp_receipts','erp_claims','erp_ledger'): assert len(store.query_docs(collection))==1


def test_sqlite_rolls_back_a_failure_after_first_write(store):
    from agents.transactions import put
    with pytest.raises(ValueError): store.atomic_commit([put('records','first',{'ok':True}),put('records','bad',{'value':float('nan')})])
    assert store.query_docs('records')==[]


def test_currency_is_not_relabelled_and_numbers_are_strict(store):
    data={'tenant_id':'org','supplier':'Supplier','cartons_received':10,'cartons_damaged':2,'currency':'INR'}
    source={'currency':'USD','unit_price':10}
    assert flow.create_task(data,source)['missing_field']=='currency'
    assert flow.create_task({**data,'unit_price':100},source)['policy']['verdict']=='needs_approval'
    assert flow.amount('9'*1000) is None
    assert flow.create_task({**data,'cartons_received':True})['needs_clarification']
    from gateway.main import SubmitTaskRequest
    for count in (True,1.5):
        with pytest.raises(ValidationError): SubmitTaskRequest(utterance_summary="count",cartons_received=count)


def test_multiple_products_require_allocation_and_use_each_price(store):
    data={'tenant_id':'org','supplier':'Supplier','cartons_received':10,'cartons_damaged':3,'currency':'INR'}
    source={'invoice_qty':10,'currency':'INR','items':[{'description':'Paper','unit':'cartons','unit_price':100},{'description':'Pens','unit':'boxes','unit_price':50}]}
    assert flow.create_task(data,source)['missing_field']=='items'
    result=flow.create_task({**data,'items':[{'line_index':0,'received':6,'damaged':1},{'line_index':1,'received':4,'damaged':2}]},source)
    task=store.get_doc('tasks',result['task_id'])
    assert task['claim_inr']==200
    assert asyncio.run(flow.confirm_task(task,'yes',emit))['status']=='done'
    inventory=flow.erp_data('org')['inventory']
    assert len(inventory)==2 and {r['unit'] for r in inventory}=={'cartons','boxes'}


def test_foreign_evidence_is_rejected_even_if_filename_is_known(store):
    from gateway.evidence import evidence_record
    store.set_doc('documents','empty',{'tenant_id':'org'})
    store.set_doc('documents','private',{'tenant_id':'other','created_by':'victim','image_url':'/api/uploads/private.png'})
    with pytest.raises(HTTPException): evidence_record('/api/uploads/private.png','org','attacker')
    store.set_doc('documents','own',{'tenant_id':'org','created_by':'worker','image_url':'/api/uploads/own.png'})
    assert evidence_record('/api/uploads/own.png','org','worker')['created_by']=='worker'


def test_revoked_firebase_account_fails_closed(monkeypatch):
    from gateway import firebase_accounts as accounts
    for status in ({'exists':False,'disabled':False,'valid_since':0},{'exists':True,'disabled':True,'valid_since':0},{'exists':True,'disabled':False,'valid_since':200}):
        monkeypatch.setattr(accounts,'firebase_account_status',lambda *a,**k:status)
        with pytest.raises(HTTPException): accounts.verify_account('worker',100)


def test_rate_budget_and_cloud_integrity(store,tmp_path):
    from gateway.limits import consume
    consume('worker','test',2);consume('worker','test',2)
    with pytest.raises(HTTPException) as error: consume('worker','test',2)
    assert error.value.status_code==429
    from gateway.storage import MediaStorage,MediaStorageError
    media=MediaStorage(tmp_path)
    assert media.save_bytes('evidence.png',b'original')=='/api/uploads/evidence.png'
    with pytest.raises(MediaStorageError): media.local_path('evidence.png','invalid-hash')


def test_deployment_preflight_requires_identity_and_durable_media():
    from infra.runtime_config import configuration
    with pytest.raises(ValueError): configuration({})
    config=configuration({'FIREBASE_WEB_API_KEY':'public','FIREBASE_AUTH_DOMAIN':'example','FIREBASE_PROJECT_ID':'work-511514','FIREBASE_WEB_APP_ID':'public-app','GCS_BUCKET':'private-bucket'})
    assert config['BOLO_COOKIE_SECURE']=='1' and config['USE_FIRESTORE']=='1'
