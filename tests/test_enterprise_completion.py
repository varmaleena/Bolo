"""Isolated regressions for source replacement, PDF intake, notifications and billing."""
import asyncio
from io import BytesIO
import time
import pytest
from fastapi import HTTPException
from agents.sqlite_store import SQLiteDocumentStore
from gateway import real_workflow as flow
from gateway.identity import current_identity


@pytest.fixture
def store(tmp_path,monkeypatch):
    from agents import firestore_schema
    monkeypatch.setenv('BOLO_ALLOW_DEMO_DATA','0')
    result=SQLiteDocumentStore(tmp_path/'isolated.sqlite3')
    monkeypatch.setattr(firestore_schema,'_DEFAULT_STORE',result)
    monkeypatch.setattr(flow,'get_store',lambda:result)
    token=current_identity.set({'uid':'worker','tenant_id':'org','access_role':'employee','job_role':'Warehouse Supervisor'})
    yield result
    current_identity.reset(token)


def task(store,**kwargs):
    source={'supplier':'Actual uploaded supplier','invoice_qty':10,'unit_price':'100','currency':'INR','analysis_id':'original','items':[{'description':'Paper','qty':10,'unit':'cartons','unit_price':'100'}]}
    result=flow.create_task({'tenant_id':'org','cartons_received':10,'cartons_damaged':2,'_request_key':'entry',**kwargs},source)
    return store.get_doc('tasks',result['task_id'])


async def emit(event): pass


def test_replacement_cancels_preview_and_old_consent(store):
    from gateway.source_updates import attach_upload
    original=task(store)
    payload={'analysis_id':'replacement','tenant_id':'org','is_valid_document':True,'document_type':'challan','supplier':'New supplier','unit_price':'200','image_url':'/api/uploads/new.pdf'}
    assert attach_upload(payload,'entry')==original['task_id']
    assert store.get_doc('tasks',original['task_id'])['status']=='cancelled'
    entry=store.get_doc('voice_drafts','entry')
    assert entry['task_id'] is None and entry['current']=={} and entry['challan']['supplier']=='New supplier'
    with pytest.raises(HTTPException): asyncio.run(flow.confirm_task(original,'yes',emit))
    assert store.query_docs('erp_receipts')==[]


def test_inflight_old_source_cannot_recreate_a_preview(store):
    store.set_doc('voice_drafts','entry',{'tenant_id':'org','challan':{'analysis_id':'new-source'}})
    with pytest.raises(HTTPException): task(store)
    assert store.query_docs('tasks')==[]


def test_replacement_after_execution_requires_new_entry(store):
    from gateway.source_updates import attach_upload
    original=task(store);asyncio.run(flow.confirm_task(original,'yes',emit))
    with pytest.raises(HTTPException): attach_upload({'analysis_id':'late','tenant_id':'org','is_valid_document':True,'document_type':'challan'},'entry')
    assert store.get_doc('documents','late') is None


def test_changed_evidence_invalidates_approval_and_pdf(store):
    from gateway.source_updates import attach_upload
    original=task(store,unit_price=200)
    result=asyncio.run(flow.confirm_task(original,'yes',emit))
    assert result['status']=='awaiting_approval'
    attach_upload({'analysis_id':'damage','tenant_id':'org','created_by':'worker','is_valid_document':False,'document_type':'goods','image_url':'/api/uploads/damage.png'},'entry')
    changed=store.get_doc('tasks',original['task_id'])
    assert changed['plan']['version']==2 and changed['status']=='awaiting_confirm'
    assert store.query_docs('review_documents')==[]
    assert store.get_doc('approvals',result['approval']['id'])['status']=='cancelled'
    with pytest.raises(HTTPException): asyncio.run(flow.confirm_task(original,'yes',emit))


def test_pdf_validation_reads_real_pages_and_rejects_encrypted_or_large_documents(tmp_path):
    from pypdf import PdfWriter
    from voice.challan import _prepare_document_part
    def pdf(name,pages,password=None):
        writer=PdfWriter()
        for _ in range(pages): writer.add_blank_page(width=300,height=400)
        if password: writer.encrypt(password)
        path=tmp_path/name
        with path.open('wb') as output: writer.write(output)
        return path
    raw,mime=_prepare_document_part(str(pdf('two.pdf',2)))
    assert raw.startswith(b'%PDF') and mime=='application/pdf'
    for path in (pdf('locked.pdf',1,'private'),pdf('long.pdf',21)):
        with pytest.raises(ValueError): _prepare_document_part(str(path))
    broken=tmp_path/'broken.pdf';broken.write_bytes(b'not a PDF')
    with pytest.raises(ValueError): _prepare_document_part(str(broken))


def test_gemini_numeric_money_is_accepted_without_accepting_boolean_or_nan():
    from voice.challan import ChallanReadResult
    from pydantic import ValidationError
    result=ChallanReadResult(unit_price=500.0,subtotal=10000,total_amount=10000.0)
    assert result.unit_price=='500.0' and result.total_amount=='10000.0'
    for value in (True,float('nan'),float('inf')):
        with pytest.raises(ValidationError): ChallanReadResult(unit_price=value)


def test_signed_whatsapp_receipt_updates_delivery_and_rejects_forgery(store,monkeypatch):
    import hashlib
    import hmac
    import json
    from fastapi.testclient import TestClient
    from gateway.main import app
    from gateway.notifications import reconcile_receipts
    client=TestClient(app);monkeypatch.setenv('WHATSAPP_APP_SECRET','isolated-test-secret')
    store.set_doc('notification_outbox','whatsapp',{'id':'whatsapp','channel':'whatsapp','provider_id':'message-123','provider_status':'accepted','status':'accepted'})
    payload=json.dumps({'entry':[{'changes':[{'value':{'statuses':[{'id':'message-123','status':'delivered'}]}}]}]}).encode()
    assert client.post('/api/webhooks/whatsapp',content=payload).status_code==403
    signature='sha256='+hmac.new(b'isolated-test-secret',payload,hashlib.sha256).hexdigest()
    assert client.post('/api/webhooks/whatsapp',content=payload,headers={'X-Hub-Signature-256':signature}).status_code==200
    reconcile_receipts()
    assert store.get_doc('notification_outbox','whatsapp')['status']=='delivered'


def test_role_specific_fields_and_directions(store):
    from gateway.role_workflows import validate,direction
    fields,missing=validate('Grain Weighbridge',{}, {},'తెలుగు')
    assert missing['missing_field']=='operational_details.gross_weight_kg'
    assert any('\u0c00'<=char<='\u0c7f' for char in missing['question'])
    fields,missing=validate('Grain Weighbridge',{'gross_weight_kg':15000,'tare_weight_kg':5000},{},'English')
    assert fields['net_weight_kg']==10000 and missing is None
    with pytest.raises(HTTPException): validate('Grain Weighbridge',{'gross_weight_kg':1,'tare_weight_kg':2},{},'English')
    with pytest.raises(HTTPException): validate('Cold-Chain Receiver',{'temperature_c':True,'temperature_condition':'measured'},{},'English')
    assert direction('Dispatch Lead')=='outbound' and direction('Returns Clerk')=='return_quarantine'


def test_outbox_and_inbox_survive_store_reopen(store,monkeypatch):
    from gateway import notifications as nt
    store.set_doc('memberships','org:worker',{'uid':'worker','tenant_id':'org','status':'active','manager_uid':'manager'})
    store.set_doc('memberships','org:manager',{'uid':'manager','tenant_id':'org','status':'active','access_role':'manager'})
    original=task(store);asyncio.run(flow.confirm_task(original,'yes',emit))
    reopened=SQLiteDocumentStore(store.path)
    rows=reopened.query_docs('notification_outbox')
    assert {row['recipient_uid'] for row in rows}=={'worker','manager'}
    for row in rows: nt.process_one(row)
    assert len(nt.inbox())==1
    assert nt.read_notification(nt.inbox()[0]['id'])['read']
    assert nt.inbox()[0]['read_at']


def test_approval_reminders_are_persistent_and_cancel_after_decision(store):
    from gateway import notifications as nt
    store.set_doc('memberships','org:admin',{'uid':'admin','tenant_id':'org','status':'active','access_role':'owner'})
    original=task(store,unit_price=200)
    pending=asyncio.run(flow.confirm_task(original,'yes',emit))
    rows=store.query_docs('notification_outbox')
    assert {row['event'] for row in rows}=={'approval_requested','approval_reminder','approval_escalation'}
    assert next(row for row in rows if row['event']=='approval_escalation')['retry_at']>time.time()+1700
    asyncio.run(flow.decide_approval(pending['approval'],'rejected','Admin','Wrong price',emit))
    for row in rows: nt.process_one(row)
    assert all(store.get_doc('notification_outbox',row['id'])['status']=='cancelled' for row in rows)
    rejected=next(row for row in store.query_docs('notification_outbox') if row['event']=='approval_rejected')
    nt.process_one(rejected)
    assert store.get_doc('notification_outbox',rejected['id'])['status']=='available'


def test_external_timeout_is_not_falsely_marked_delivered(store,monkeypatch):
    from gateway import notifications as nt
    original=task(store);asyncio.run(flow.confirm_task(original,'yes',emit))
    row={'id':'delivery','task_id':original['task_id'],'tenant_id':'org','plan_version':1,'event':'completed','channel':'email','status':'pending','attempts':0,'recipient_uid':'manager'}
    store.set_doc('notification_outbox','delivery',row)
    def timeout(*args): raise TimeoutError('Provider result unknown')
    monkeypatch.setattr(nt,'send_external',timeout)
    nt.process_one(row)
    assert store.get_doc('notification_outbox','delivery')['status']=='uncertain'


def test_invoice_lifecycle_and_numbering_are_separate_from_supplier_claim(store):
    from gateway import invoices as inv
    original=task(store);asyncio.run(flow.confirm_task(original,'yes',emit))
    token=current_identity.set({'uid':'admin','tenant_id':'org','access_role':'owner','job_role':'Warehouse Supervisor'})
    try:
        inv.save_billing(inv.BillingSettings(legal_name='Actual issuing business',address='Actual business address',tax_percent='18'))
        request=inv.InvoiceDraft(request_id='request-123',buyer_name='Actual customer',buyer_address='Customer billing address',lines=[inv.InvoiceLine(description='Unloading services',quantity='2',unit='hours',unit_price='125')])
        draft=inv.create_invoice(original['task_id'],request)
        assert draft['total']=='295.00' and draft['total']!=str(original['claim_inr'])
        assert inv.create_invoice(original['task_id'],request)['id']==draft['id']
        issued=inv.transition_invoice(original['task_id'],draft['id'],inv.Transition(action='issue'))
        assert issued['number']=='INV-000001'
        with pytest.raises(HTTPException): flow.undo_task(original)
        credit=inv.transition_invoice(original['task_id'],draft['id'],inv.Transition(action='credit',reason='Full cancellation'))
        assert credit['number']=='CN-000001' and credit['original_invoice']=='INV-000001'
        assert store.get_doc('invoices',draft['id'])['status']=='credited'
        from pypdf import PdfReader
        text=' '.join(page.extract_text() for page in PdfReader(BytesIO(inv.render_invoice(issued))).pages)
        assert 'INV-000001' in text and '295.00' in text and 'Unloading services' in text
    finally: current_identity.reset(token)


def test_settings_and_pdf_upload_work_through_authenticated_http(store,monkeypatch):
    from fastapi.testclient import TestClient
    from gateway import main
    from gateway.storage import MediaStorage
    from voice.challan import ChallanReadResult
    from test_identity import account
    from reportlab.pdfgen.canvas import Canvas
    client=TestClient(main.app);account(client)
    response=client.put('/api/settings/billing',json={'legal_name':'Actual business','address':'Actual business address'})
    assert response.status_code==200,response.text
    assert client.get('/api/settings/billing').json()['legal_name']=='Actual business'
    assert client.get('/api/settings/delivery').status_code==200
    account(client,'worker',role='employee')
    assert client.put('/api/settings/billing',json={'legal_name':'Wrong business','address':'Wrong address'}).status_code==403
    buffer=BytesIO();canvas=Canvas(buffer);canvas.drawString(50,700,'Delivery challan DC-123');canvas.save()
    from pathlib import Path
    root=Path(store.path).parent/'media';monkeypatch.setattr(main,'UPLOAD_DIR',root);monkeypatch.setattr(main,'media_storage',MediaStorage(root))
    monkeypatch.setattr(main,'read_challan',lambda *args:ChallanReadResult(is_valid_document=True,document_type='challan',supplier='Actual supplier',invoice_qty=10,unit_price='100',currency='INR'))
    response=client.post('/api/challan/upload?session_id=pdf-entry',files={'file':('source.pdf',buffer.getvalue(),'application/pdf')})
    assert response.status_code==200,response.text
    assert response.json()['image_url'].endswith('.pdf')
    preview=client.get(response.json()['image_url']+'/preview')
    assert preview.status_code==200,preview.text[:100] if preview.status_code!=200 else ''
    assert preview.content.startswith(b'\x89PNG')
    account(client,'other',tenant='org-b',role='owner')
    assert client.get(response.json()['image_url']+'/preview').status_code==404
    client.cookies.set('bolo_session','worker-session')
    entry=store.get_doc('voice_drafts','org-a:worker:pdf-entry')
    assert entry['challan']['analysis_id']==response.json()['analysis_id']
    response=client.post('/api/tasks',json={'session_id':'pdf-entry','utterance_summary':'10 arrived, 2 damaged','cartons_received':10,'cartons_damaged':2})
    assert response.status_code==200,response.text
    assert store.get_doc('tasks',response.json()['task_id'])['source_document']['image_url'].endswith('.pdf')


def test_invoice_issue_and_undo_are_serialized(store,monkeypatch):
    from gateway import invoices as inv
    original=task(store);asyncio.run(flow.confirm_task(original,'yes',emit))
    token=current_identity.set({'uid':'admin','tenant_id':'org','access_role':'owner','job_role':'Warehouse Supervisor'})
    try:
        inv.save_billing(inv.BillingSettings(legal_name='Actual business',address='Actual business address'))
        draft=inv.create_invoice(original['task_id'],inv.InvoiceDraft(request_id='concurrent-123',buyer_name='Actual customer',buyer_address='Actual buyer address',lines=[inv.InvoiceLine(description='Services',quantity=1,unit_price=100)]))
        query=store.query_docs;inject=[True]
        def racing(collection,filters=None):
            rows=query(collection,filters)
            if collection=='invoices' and inject[0]:
                inject[0]=False
                inv.transition_invoice(original['task_id'],draft['id'],inv.Transition(action='issue'))
            return rows
        monkeypatch.setattr(store,'query_docs',racing)
        with pytest.raises(HTTPException): flow.undo_task(original)
        assert store.get_doc('tasks',original['task_id'])['status']=='done'
        assert store.get_doc('invoices',draft['id'])['status']=='issued'
    finally: current_identity.reset(token)


def test_unread_notices_survive_read_history_and_support_paging(store):
    from gateway.notifications import inbox,inbox_summary
    for index in range(121):
        store.set_doc('notification_outbox',str(index),{'id':str(index),'tenant_id':'org','recipient_uid':'worker','channel':'in_app','status':'available','created_at':index,'read_at':None if index==0 else 1})
    assert inbox()[0]['id']=='0'
    assert inbox_summary()=={'total':121,'unread':1}
    rows=inbox(0,100)+inbox(100,100)
    assert len({row['id'] for row in rows})==121


def test_billing_exports_correct_amount_and_credit_notice_survives_undo(store,monkeypatch):
    from gateway import invoices as inv,notifications as nt
    from types import SimpleNamespace
    from unittest.mock import patch
    original=task(store);asyncio.run(flow.confirm_task(original,'yes',emit))
    token=current_identity.set({'uid':'admin','tenant_id':'org','access_role':'owner','job_role':'Warehouse Supervisor'})
    try:
        store.set_doc('memberships','org:admin',{'uid':'admin','tenant_id':'org','status':'active','access_role':'owner'})
        store.set_doc('delivery_settings','org',{'sheets_enabled':True,'spreadsheet_id':'isolated-sheet'})
        inv.save_billing(inv.BillingSettings(legal_name='Actual business',address='Actual business address',tax_percent='18'))
        draft=inv.create_invoice(original['task_id'],inv.InvoiceDraft(request_id='export-123',buyer_name='Actual customer',buyer_address='Actual buyer address',lines=[inv.InvoiceLine(description='Services',quantity=2,unit_price=125)]))
        invoice=inv.transition_invoice(original['task_id'],draft['id'],inv.Transition(action='issue'))
        captured=[];existing_rows=[];updated=[]
        class Transport:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def get(self,*args,**kwargs): return SimpleNamespace(raise_for_status=lambda:None,json=lambda:{'values':existing_rows})
            def post(self,*args,**kwargs):
                captured.append(kwargs['json']['values'][0]);return SimpleNamespace(raise_for_status=lambda:None)
            def put(self,*args,**kwargs):
                updated.append(kwargs['json']['values'][0]);return SimpleNamespace(raise_for_status=lambda:None)
        row=next(row for row in store.query_docs('notification_outbox') if row.get('invoice_id')==invoice['id'] and row['channel']=='sheets')
        with patch('google.auth.default',return_value=(None,None)),patch('google.auth.transport.requests.AuthorizedSession',return_value=Transport()): nt.send_external(row,original)
        assert captured[0][6]=='295.00' and captured[0][8:11]==['INR','invoice','INV-000001']
        existing_rows.append([row['id'],original['task_id'],'invoice_issued','Supplier',10,2,200,'done'])
        with patch('google.auth.default',return_value=(None,None)),patch('google.auth.transport.requests.AuthorizedSession',return_value=Transport()): nt.send_external(row,original)
        assert len(captured)==1 and updated[0][6]=='295.00'
        existing_rows.clear()
        credit=inv.transition_invoice(original['task_id'],draft['id'],inv.Transition(action='credit',reason='Full cancellation'))
        flow.undo_task(original)
        for row in store.query_docs('notification_outbox'):
            if row.get('invoice_id')==credit['id'] and row['channel']=='in_app':
                store.update_doc('notification_outbox',row['id'],{'status':'cancelled'})
                nt.recover_credit_notices()
                row=store.get_doc('notification_outbox',row['id'])
                nt.process_one(row)
                assert store.get_doc('notification_outbox',row['id'])['status']=='available'
            if row.get('invoice_id')==credit['id'] and row['channel']=='sheets':
                with patch('google.auth.default',return_value=(None,None)),patch('google.auth.transport.requests.AuthorizedSession',return_value=Transport()): nt.process_one(row)
                assert store.get_doc('notification_outbox',row['id'])['status']=='accepted'
        assert captured[-1][6]=='295.00' and captured[-1][9:11]==['credit_note','CN-000001']
        assert captured[-1][12]=='INV-000001'
    finally: current_identity.reset(token)


def test_manager_review_context_exposes_actual_facts_only_to_authorized_roles(store):
    from gateway.delivery_documents import review_context
    original=task(store)
    with pytest.raises(HTTPException) as denied: review_context(original['task_id'])
    assert denied.value.status_code==403
    token=current_identity.set({'uid':'admin','tenant_id':'org','access_role':'owner'})
    try:
        context=review_context(original['task_id'])
        assert context['source_document']['invoice_qty']==10
        assert context['actual']['cartons_damaged']==2 and context['plan_version']==1
        assert context['claim_amount']==200
        assert context['damage_photo_url'] is None
    finally: current_identity.reset(token)
