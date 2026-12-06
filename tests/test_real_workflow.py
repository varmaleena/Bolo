"""Real-runtime safety contracts. Fixtures here never populate the application database."""
import asyncio
from pathlib import Path
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from agents.sqlite_store import SQLiteDocumentStore
from gateway import real_workflow
from voice.challan import ChallanReadResult, _prepare_image_part, read_challan, VisionAnalysisError

@pytest.fixture
def real_store(tmp_path,monkeypatch):
    monkeypatch.setenv('BOLO_ALLOW_DEMO_DATA','0')
    store=SQLiteDocumentStore(tmp_path/'erp.sqlite3')
    monkeypatch.setattr(real_workflow,'get_store',lambda:store)
    import agents.firestore_schema as module
    monkeypatch.setattr(module,'_DEFAULT_STORE',store)
    return store


def test_real_store_starts_empty_and_survives_reopen(real_store):
    assert real_store.query_docs('tasks')==[]
    real_store.set_doc('documents','owned',{'tenant_id':'owner','supplier':'Actual input'})
    reopened=SQLiteDocumentStore(real_store.path)
    assert reopened.query_docs('documents',{'tenant_id':'other'})==[]
    assert reopened.get_doc('documents','owned')['supplier']=='Actual input'


def test_no_fake_supplier_po_or_default_image(real_store):
    from mcp.data_server import lookup_supplier,lookup_po
    assert lookup_supplier(tenant_id='owner',task_id='t',query_name='Sharma Traders')['matched'] is None
    assert lookup_po(tenant_id='owner',task_id='t',po_ref='PO-2026-001') is None
    with pytest.raises(ValueError): read_challan('nonexistent_invoice.jpg')
    result=ChallanReadResult()
    assert result.invoice_qty is None and result.supplier is None and not result.is_valid_document


def test_missing_price_and_currency_do_not_create_claims(real_store):
    data={'tenant_id':'owner','supplier':'User supplier','cartons_received':10,'cartons_damaged':2,'language':'English'}
    assert real_workflow.create_task(data)['needs_clarification']
    assert real_workflow.create_task({**data,'unit_price':120})['needs_clarification']
    assert real_store.query_docs('tasks')==[]
    assert real_workflow.amount('100 - 200') is None


def test_partial_counts_are_unknown_not_zero(real_store):
    result=real_workflow.create_task({'tenant_id':'owner','cartons_damaged':3})
    assert result['missing_field']=='cartons_received'
    assert 'greater' not in result['question']
    assert real_store.query_docs('tasks')==[]
    result=real_workflow.create_task({'tenant_id':'owner','supplier':'Supplier','cartons_received':20})
    assert result['missing_field']=='cartons_damaged'
    result=real_workflow.create_task({'tenant_id':'owner','supplier':'Supplier','cartons_received':2,'cartons_damaged':3})
    assert 'greater' in result['question']


def test_live_tool_retains_partial_details_and_creates_only_after_complete(real_store):
    from gateway.main import _agent_submit_task
    from voice.live_agent import LiveAgentSession, _task_state_note
    class Socket:
        async def send_json(self,data): pass
    session=LiveAgentSession(websocket=Socket(),session_id='owner:worker:partial',tenant_id='owner',language='हिंदी',worker='Worker')
    async def check():
        first=await _agent_submit_task(session,{'cartons_damaged':3})
        assert first['missing_field']=='cartons_received'
        assert session.current['cartons_damaged']==3
        saved=real_store.get_doc('voice_drafts',session.session_id)
        assert saved['current']['cartons_damaged']==3
        assert '"cartons_damaged": 3' in _task_state_note(session)
        second=await _agent_submit_task(session,{'cartons_received':20})
        assert second['needs_clarification']
        assert session.current['cartons_damaged']==3
        assert real_store.query_docs('tasks')==[]
        third=await _agent_submit_task(session,{'supplier':'Bolo Supplies','unit_price':500,'currency':'INR'})
        assert third['claim_inr']==1500
        task=real_store.get_doc('tasks',third['task_id'])
        assert task['entities']['cartons_received']==20 and task['entities']['cartons_damaged']==3
        assert real_store.get_doc('voice_drafts',session.session_id)['task_id']==third['task_id']
    asyncio.run(check())


def test_challan_confirmation_generates_review_pdf_without_reissuing_invoice(real_store,tmp_path):
    from gateway.delivery_documents import render_review_pdf
    from pypdf import PdfReader
    from io import BytesIO
    source={'analysis_id':'real-upload','supplier':'Uploaded supplier','buyer':'Receiving company','invoice_qty':20,'unit_price':'500.00','currency':'INR','total_amount':'10000.00','challan_no':'DC-001','items':[{'description':'Stationery','qty':20,'unit':'Cartons','unit_price':'500.00','total_amount':'10000.00'}]}
    data={'tenant_id':'owner','cartons_received':20,'cartons_damaged':3,'language':'English','_request_key':'delivery-session'}
    preview=real_workflow.create_task(data,source)
    repeated=real_workflow.create_task(data,source)
    assert repeated['task_id']==preview['task_id']
    assert len(real_store.query_docs('tasks'))==1
    assert real_store.query_docs('review_documents')==[]
    async def emit(event): pass
    asyncio.run(real_workflow.confirm_task(real_store.get_doc('tasks',preview['task_id']),'yes',emit))
    record=real_store.query_docs('review_documents')[0]
    assert record['source_document']==source and record['delivery_status']=='not_sent'
    task=real_store.get_doc('tasks',preview['task_id'])
    pdf=render_review_pdf(record,task)
    reader=PdfReader(BytesIO(pdf));text=' '.join(page.extract_text() for page in reader.pages)
    assert 'DELIVERY DISCREPANCY REPORT' in text and 'DC-001' in text and 'Stationery' in text
    assert 'Original supplier tax invoice is retained separately' in text
    assert task['claim_inr']==1500 and len(real_store.query_docs('review_documents'))==1
    assert '10,000' not in str(task['claim_inr'])
    asyncio.run(real_workflow.confirm_task(task,'yes',emit))
    assert len(real_store.query_docs('review_documents'))==1


def test_explicit_all_arrived_confirmation_uses_document_fields(real_store):
    from gateway.main import _agent_submit_task
    from voice.live_agent import LiveAgentSession
    class Socket:
        async def send_json(self,data): pass
    session=LiveAgentSession(websocket=Socket(),session_id='owner:worker:all-arrived',tenant_id='owner',language='English',worker='Worker')
    session.challan={'supplier':'Document supplier','invoice_qty':20,'unit_price':'500','currency':'INR','po_ref':'PO-1'}
    async def check():
        first=await _agent_submit_task(session,{'cartons_damaged':3})
        assert first['missing_field']=='cartons_received'
        final=await _agent_submit_task(session,{'received_as_document':True})
        assert final['claim_inr']==1500
        ent=real_store.get_doc('tasks',final['task_id'])['entities']
        assert ent['supplier']=='Document supplier' and ent['cartons_received']==20 and ent['po_ref']=='PO-1'
    asyncio.run(check())


def test_rejected_and_undone_work_cannot_be_reconfirmed(real_store):
    data={'tenant_id':'owner','supplier':'Supplier','cartons_received':20,'cartons_damaged':3,'unit_price':6000,'currency':'INR','language':'English'}
    prepared=real_workflow.create_task(data); task=real_store.get_doc('tasks',prepared['task_id'])
    async def emit(event): pass
    async def check():
        pending=await real_workflow.confirm_task(task,'yes',emit)
        stale=pending['approval']
        await real_workflow.decide_approval(stale,'rejected','Manager','Incorrect delivery',emit)
        with pytest.raises(HTTPException): await real_workflow.decide_approval(stale,'approved','Manager','',emit)
        with pytest.raises(HTTPException): await real_workflow.confirm_task(task,'yes',emit)
        assert real_store.query_docs('erp_receipts')==[]
    asyncio.run(check())


def test_text_fallback_preserves_partial_counts_and_source_values(real_store):
    from gateway.main import api_submit_task, SubmitTaskRequest
    source={'supplier':'Uploaded supplier','invoice_qty':20,'unit_price':'500','currency':'INR','analysis_id':'source-1'}
    real_store.set_doc('voice_drafts','typed-session',{'tenant_id':'owner','challan':source,'current':{}})
    async def check():
        first=await api_submit_task(SubmitTaskRequest(tenant_id='owner',session_id='typed-session',utterance_summary='3 damaged',cartons_damaged=3,language='हिंदी'))
        assert first['missing_field']=='cartons_received' and 'कुल' in first['question']
        assert real_store.query_docs('tasks')==[]
        second=await api_submit_task(SubmitTaskRequest(tenant_id='owner',session_id='typed-session',utterance_summary='20 received',cartons_received=20,language='हिंदी'))
        assert second['read_back']['cartons_damaged']==3 and second['read_back']['claim_inr']==1500
        assert real_store.get_doc('tasks',second['task_id'])['source_document']==source
    asyncio.run(check())


def test_source_discrepancies_require_manager_and_price_corrections_are_preserved(real_store):
    source={'supplier':'Supplier','invoice_qty':20,'unit_price':'500','currency':'INR','analysis_id':'source-2'}
    task=real_workflow.create_task({'tenant_id':'owner','supplier':'Supplier','cartons_received':18,'cartons_damaged':3,'language':'English'},source)
    assert task['policy']['verdict']=='needs_approval'
    record=real_store.get_doc('tasks',task['task_id'])
    changed=real_workflow.correct_task(record,'unit_price','450.00')
    assert changed['read_back']['claim_inr']==1350
    record=real_store.get_doc('tasks',task['task_id'])
    assert record['source_document']['unit_price']=='500' and record['unit_price']=='450.00'
    with pytest.raises(HTTPException): real_workflow.correct_task(record,'cartons_received',1.5)


def test_approval_status_update_is_atomic_across_connections(real_store):
    from concurrent.futures import ThreadPoolExecutor
    real_store.set_doc('approvals','single-decision',{'status':'pending'})
    def decide(status):
        connection=SQLiteDocumentStore(real_store.path)
        return connection.conditional_update('approvals','single-decision',{'status':'pending'},{'status':status})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(decide,['approved','rejected']))
    assert sum(result is not None for result in results)==1


def test_real_receipt_draft_and_ledger_are_idempotent_and_undoable(real_store):
    async def check():
        events=[]
        async def emit(event): events.append(event)
        prepared=real_workflow.create_task({'tenant_id':'owner','supplier':'User supplier','cartons_received':10,'cartons_damaged':2,'unit_price':120,'currency':'INR','language':'English'},{'supplier':'User supplier','invoice_qty':10,'unit_price':'120','currency':'INR','items':[{'description':'Paper','qty':10,'unit':'Cartons','unit_price':'120'}]})
        tid=prepared['task_id']; task=real_store.get_doc('tasks',tid)
        assert prepared['read_back']['claim_inr']==240
        first=await real_workflow.confirm_task(task,'yes',emit)
        assert first['status']=='done'
        await real_workflow.confirm_task(real_store.get_doc('tasks',tid),'yes',emit)
        assert len(real_store.query_docs('erp_receipts'))==1
        assert real_store.query_docs('erp_claims')[0]['delivery_status']=='not_sent'
        assert len(real_store.query_docs('erp_ledger'))==1
        assert all(real_store.query_docs(name)[0]['source']=='user_confirmed' for name in ('erp_receipts','erp_claims','erp_ledger'))
        real_workflow.undo_task(real_store.get_doc('tasks',tid))
        assert real_store.query_docs('erp_receipts')[0]['status']=='voided'
    asyncio.run(check())


def test_approval_blocks_inventory_writes_and_correction_preserves_identity(real_store):
    async def check():
        async def emit(event): pass
        prepared=real_workflow.create_task({'tenant_id':'owner','supplier':'User supplier','cartons_received':20,'cartons_damaged':3,'unit_price':5000,'currency':'INR','language':'తెలుగు'})
        tid=prepared['task_id']
        out=await real_workflow.confirm_task(real_store.get_doc('tasks',tid),'yes',emit)
        assert out['status']=='awaiting_approval' and real_store.query_docs('erp_receipts')==[]
        corrected=real_workflow.correct_task(real_store.get_doc('tasks',tid),'cartons_received',21)
        assert corrected['task_id']==tid and corrected['plan']['version']==2
        assert real_store.query_docs('approvals')[0]['status']=='cancelled'
        pending=await real_workflow.confirm_task(real_store.get_doc('tasks',tid),'yes',emit)
        await real_workflow.decide_approval(pending['approval'],'approved','Owner','checked',emit)
        assert real_store.query_docs('erp_receipts')[0]['received']==21
        assert real_store.query_docs('erp_claims')[0]['delivery_status']=='not_sent'
    asyncio.run(check())


def test_corrupt_photo_cannot_be_verified(tmp_path,real_store):
    file=tmp_path/'broken.jpg';file.write_bytes(b'not an image')
    with pytest.raises(ValueError): _prepare_image_part(str(file))


def test_no_legacy_mock_execution_in_real_mode(real_store):
    from gateway.main import api_demo_reset,get_live_driver,_load_registered_orgs
    assert _load_registered_orgs()==[]
    with pytest.raises(HTTPException): asyncio.run(get_live_driver())
