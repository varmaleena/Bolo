import asyncio
from io import BytesIO
import zipfile
import pytest
from pypdf import PdfReader
from fastapi.testclient import TestClient
from gateway.main import app
from gateway import delivery_case,arrivals
from test_identity import account
from test_arrivals import store,gate_entry,count,commit,DRIVER,TENANT


@pytest.fixture
def case(store,monkeypatch):
    monkeypatch.setenv('BOLO_COOKIE_SECURE','0')
    arrival=gate_entry(store)
    preview=count({'cartons_received':28,'cartons_damaged':3,'operational_details':{'seal_status':'intact'}})
    commit(store,preview['task_id'])
    client=TestClient(app)
    account(client,uid='case-owner',tenant=TENANT,role='owner')
    async def sync(task_id):
        row=store.get_doc('delivery_cases',task_id)
        store.update_doc('delivery_cases',task_id,{'inventory_sync':{'status':'synced'}})
    monkeypatch.setattr(delivery_case,'sync_inventory',sync)
    return client,preview['task_id'],store,arrival


def detail(client,tid):
    response=client.get('/api/deliveries/'+tid);assert response.status_code==200,response.text
    return response.json()


def action(client,tid,name,data=None,status=200,revision=None):
    rev=detail(client,tid)['revision'] if revision is None else revision
    response=client.post('/api/deliveries/'+tid+'/actions',json={'revision':rev,'action':name,'data':data or {}})
    assert response.status_code==status,response.text
    return response.json()


def test_receiving_through_dispute_recovery_and_closure(case):
    client,tid,db,arrival=case
    first=detail(client,tid)
    assert first['documents_ready'] and first['stock']['held']==3 and not first['stock']['confirmed']
    assert client.get('/api/erp').json()['receiving_totals'][0]['available']==0
    assert {c['kind'] for c in first['claims']}=={'damage','shortage'}
    pdf=client.get(f'/api/deliveries/{tid}/documents/grn.pdf?revision=1')
    assert pdf.status_code==200
    original_text=''.join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert 'GOODS RECEIPT NOTE' in original_text and 'LORRY RECEIPT' in original_text
    archive=zipfile.ZipFile(BytesIO(client.get(f'/api/deliveries/{tid}/packet.zip').content))
    assert {'grn.pdf','pod.pdf','discrepancy.pdf','claim.pdf'}.issubset(archive.namelist())
    action(client,tid,'disposition',{'accepted':28,'held':3,'rejected':0,'reason':'Bad sum'},422)
    action(client,tid,'close',status=409)
    action(client,tid,'disposition',{'accepted':25,'held':3,'rejected':0,'reason':'Three cartons quarantined pending inspection'})
    receiving=client.get('/api/erp').json()['receiving_totals'][0]
    assert receiving['available']==25 and receiving['held']==3 and receiving['rejected']==0
    action(client,tid,'close',status=409)
    action(client,tid,'disposition',{'accepted':25,'held':3,'rejected':0,'reason':'Stale'},409,revision=1)
    for claim in detail(client,tid)['claims']:
        if claim['id']=='shortage':
            action(client,tid,'claim_event',{'claim_id':claim['id'],'event':'waived','reason':'Supplier replacement agreed; recovery waived by manager'})
        else:
            action(client,tid,'review_claim',{'claim_id':claim['id'],'against':'transporter','party':'Carrier reviewed','amount':claim['proposed_amount'],'reason':'Carrier damage photographs checked'})
            action(client,tid,'claim_event',{'claim_id':claim['id'],'event':'settled','settled_amount':claim['proposed_amount'],'reference':'PAY-1','reason':'Cannot settle before submission'},409)
            action(client,tid,'claim_event',{'claim_id':claim['id'],'event':'sent','reference':'MAIL-1','reason':'Sent externally by accounts'})
            action(client,tid,'claim_event',{'claim_id':claim['id'],'event':'acknowledged','reference':'ACK-1','reason':'Carrier acknowledged claim'})
            action(client,tid,'claim_event',{'claim_id':claim['id'],'event':'settled','settled_amount':'100','reference':'PAY-1','reason':'Part payment received'})
            action(client,tid,'claim_event',{'claim_id':claim['id'],'event':'settled','settled_amount':str(float(claim['proposed_amount'])-100),'reference':'PAY-2','reason':'Final payment received'})
    task=db.get_doc('tasks',tid)
    arrivals.acknowledge_pod(task['pod_id'],DRIVER,'disputed','Condition remarks require correction')
    assert detail(client,tid)['pod']['status']=='disputed'
    action(client,tid,'resolve_dispute',{'resolution':'request_reacknowledgment','reason':'Driver objection reviewed','remarks':'28 received; three damaged and held; two short.'})
    arrivals.acknowledge_pod(task['pod_id'],DRIVER,'accepted')
    action(client,tid,'disposition',{'accepted':25,'held':0,'rejected':3,'reason':'Inspection completed: damaged cartons rejected'})
    db.update_doc('tasks',tid,{'erp_post':{'status':'posted','external_gr':'GR-TEST'}})
    closed=action(client,tid,'close')
    assert closed['closed_at'] and closed['progress']['financial']=='resolved'
    action(client,tid,'disposition',{'accepted':28,'held':0,'rejected':0,'reason':'Cannot rewrite closed case'},409)
    old=client.get(f'/api/deliveries/{tid}/documents/grn.pdf?revision=1')
    assert ''.join(p.extract_text() for p in PdfReader(BytesIO(old.content)).pages)==original_text


def test_case_permissions_and_driver_document_scope(case):
    client,tid,db,_=case
    account(client,uid='other-owner',tenant='another-organization',role='owner')
    assert client.get('/api/deliveries/'+tid).status_code==404
    assert client.get('/api/deliveries').json()==[]
    account(client,uid=DRIVER['uid'],tenant=TENANT,role='employee')
    assert client.get('/api/deliveries/'+tid).status_code==403
    assert client.get(f'/api/deliveries/{tid}/documents/pod.pdf').status_code==200
    assert client.get(f'/api/deliveries/{tid}/documents/grn.pdf').status_code==403
    assert client.post(f'/api/deliveries/{tid}/actions',json={'revision':1,'action':'close'}).status_code==403


def test_reviewed_claim_dispatch_uses_the_outbox_without_fake_success(case,monkeypatch):
    client,tid,db,_=case
    for key in ('BOLO_SMTP_HOST','BOLO_EMAIL_FROM','BOLO_SMTP_USER','BOLO_SMTP_PASSWORD'): monkeypatch.setenv(key,'isolated-test-value')
    db.set_doc('delivery_settings',TENANT,{'email_enabled':True})
    action(client,tid,'review_claim',{'claim_id':'damage','against':'supplier','party':'Actual supplier','amount':'100','email':'claims@example.test','reason':'Manager confirmed responsibility'})
    result=action(client,tid,'send_claim',{'claim_id':'damage'})
    claim=next(c for c in result['claims'] if c['id']=='damage')
    assert claim['status']=='queued' and claim['delivery']['status']=='pending'
    sent=[]
    class FakeSMTP:
        def __init__(self,*args,**kwargs): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def starttls(self,**kwargs): pass
        def login(self,*args): pass
        def send_message(self,message): sent.append(message);return {}
    monkeypatch.setattr('smtplib.SMTP',FakeSMTP)
    from gateway.notifications import process_one
    row=db.get_doc('notification_outbox',claim['outbox_id'])
    process_one(row);process_one(row)
    assert len(sent)==1 and sent[0]['To']=='claims@example.test'
    assert db.get_doc('notification_outbox',claim['outbox_id'])['status']=='accepted'
    action(client,tid,'claim_event',{'claim_id':'damage','event':'acknowledged','reference':'ACK-actual','reason':'Recipient acknowledged by email'})


def test_explicit_service_billing_uses_actual_charges_not_supplier_goods(case):
    client,tid,db,_=case
    configured=client.post(f'/api/tasks/{tid}/billing-profile',json={'legal_name':'Receiving Services','address':'Dock billing address','currency':'INR','tax_percent':'0'})
    assert configured.status_code==200,configured.text
    response=client.post(f'/api/tasks/{tid}/invoices',json={'request_id':'explicit-service-acceptance','buyer_name':'Service Customer','buyer_address':'Customer billing address','lines':[{'description':'Unloading service','quantity':'2','unit':'hours','unit_price':'250'}]})
    assert response.status_code==200,response.text
    record=response.json();assert record['total']=='500.00'
    issued=client.post(f"/api/tasks/{tid}/invoices/{record['id']}",json={'action':'issue'})
    assert issued.status_code==200
    pdf=client.get(record['pdf_url'])
    text=''.join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
    assert 'SERVICE INVOICE' in text and 'Unloading service' in text
    account(client,uid='case-manager',tenant=TENANT,role='manager')
    member=db.get_doc('memberships',TENANT+':'+db.get_doc('tasks',tid)['created_by']) or {}
    db.set_doc('memberships',TENANT+':'+db.get_doc('tasks',tid)['created_by'],{**member,'manager_uid':'case-manager'})
    assert client.post(f'/api/tasks/{tid}/billing-profile',json={'legal_name':'Unauthorized change','address':'Must be an administrator'}).status_code==403


def test_delivery_closes_when_erp_entry_was_made_outside_bolo(case,monkeypatch):
    client,tid,db,_=case
    async def unsupported(task_id):
        db.update_doc('delivery_cases',task_id,{'inventory_sync':{'status':'unsupported'}})
    monkeypatch.setattr(delivery_case,'sync_inventory',unsupported)
    action(client,tid,'record_erp_outside',{'reference':'GRN-77','note':'Entered in SAP'},409)
    action(client,tid,'disposition',{'accepted':25,'held':0,'rejected':3,'reason':'Damaged cartons rejected'})
    assert 'outside Bolo' in detail(client,tid)['progress']['next_step']
    action(client,tid,'record_erp_outside',{'reference':'x','note':'Entered in SAP'},422)
    action(client,tid,'record_erp_outside',{'reference':'GRN-77','note':'Stores clerk entered receipt and stock in SAP'})
    for claim in detail(client,tid)['claims']:
        action(client,tid,'claim_event',{'claim_id':claim['id'],'event':'waived','reason':'No recovery required'})
    task=db.get_doc('tasks',tid)
    arrivals.acknowledge_pod(task['pod_id'],DRIVER,'accepted')
    closed=action(client,tid,'close')
    assert closed['closed_at'] and closed['erp_recorded_outside']['reference']=='GRN-77'
