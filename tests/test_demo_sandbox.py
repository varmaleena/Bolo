"""Public demo sessions never reuse customer identity or business records."""
import time
from fastapi.testclient import TestClient
from gateway.main import app
from gateway.identity import digest, COOKIE
from agents.firestore_schema import get_store
from test_identity import secure, account

DEMO={'X-Bolo-Demo':'1','X-Bolo-Slot':'3'}

def test_demo_is_opt_in(secure,monkeypatch):
    monkeypatch.delenv('BOLO_PUBLIC_DEMO',raising=False)
    assert secure.post('/api/demo-sandbox').status_code==404

def test_demo_roles_start_empty_without_changing_customer_login(secure,monkeypatch):
    monkeypatch.setenv('BOLO_PUBLIC_DEMO','1')
    store=account(secure)
    original=secure.cookies.get(COOKIE)
    result=secure.post('/api/demo-sandbox')
    assert result.status_code==200,result.text
    tenant=result.json()['tenant_id']
    assert tenant.startswith('demo-')
    assert secure.cookies.get(COOKIE)==original
    assert secure.get('/api/identity/me').json()['tenant_id']=='org-a'
    for slot,role,job in [('1','employee','Driver'),('2','employee','Warehouse Supervisor'),('3','manager','Warehouse Supervisor')]:
        me=secure.get('/api/identity/me',headers={**DEMO,'X-Bolo-Slot':slot}).json()
        assert me['tenant_id']==tenant
        assert me['memberships'][0]['access_role']==role
        assert me['memberships'][0]['job_role']==job
    assert secure.get('/api/tasks',headers=DEMO).json()==[]
    assert secure.get('/api/arrivals?scope=open',headers=DEMO).json()==[]
    assert secure.get('/api/approvals',headers=DEMO).json()==[]
    assert secure.post('/api/demo-sandbox').json()['tenant_id']==tenant
    assert secure.get('/api/tasks?tenant_id=org-a',headers=DEMO).status_code==403
    assert secure.post('/api/identity/organizations',headers=DEMO,json={'name':'Forbidden','display_name':'No'}).status_code==403
    assert secure.put('/api/settings/delivery',headers=DEMO,json={}).status_code==403
    assert secure.put('/api/erp-connection',headers=DEMO,json={'base_url':'http://example.com'}).status_code==403
    assert store.query_docs('tasks',{'tenant_id':tenant})==[]

def test_demo_sessions_are_separate_and_expire(secure,monkeypatch):
    monkeypatch.setenv('BOLO_PUBLIC_DEMO','1')
    one=secure.post('/api/demo-sandbox').json()['tenant_id']
    other=TestClient(app)
    two=other.post('/api/demo-sandbox').json()['tenant_id']
    assert one!=two
    assert other.get('/api/tasks?tenant_id='+one,headers=DEMO).status_code==403
    token=secure.cookies.get('bolo_demo_session_3')
    get_store().update_doc('identity_sessions',digest(token),{'expires_at':time.time()-1})
    assert secure.get('/api/identity/me',headers=DEMO).status_code==401


def test_demo_employee_can_receive_only_read_only_events(secure,monkeypatch):
    monkeypatch.setenv('BOLO_PUBLIC_DEMO','1')
    secure.post('/api/demo-sandbox')
    with secure.websocket_connect('/ws/events?bolo_demo=1&bolo_slot=2') as socket:
        socket.send_json({'type':'ping'})
        assert socket.receive_json()=={'type':'pong'}
        assert get_store().query_docs('live_slots')==[]

def test_fresh_demo_switches_every_role_to_empty_workspace(secure,monkeypatch):
    monkeypatch.setenv('BOLO_PUBLIC_DEMO','1')
    old=secure.post('/api/demo-sandbox').json()['tenant_id']
    store=get_store()
    store.set_doc('arrivals','previous-trip',{'tenant_id':old,'driver_uid':old+'-driver','status':'at_dock','arrived_ts':1})
    fresh=secure.post('/api/demo-sandbox?fresh=1&language=Hinglish')
    assert fresh.status_code==200
    new=fresh.json()['tenant_id']
    assert old!=new
    for slot in ('1','2','3'):
        me=secure.get('/api/identity/me',headers={**DEMO,'X-Bolo-Slot':slot}).json()
        assert me['tenant_id']==new
        assert me['memberships'][0]['language']=='Hinglish'
    for endpoint in ('/api/tasks','/api/arrivals?scope=open','/api/approvals'):
        assert secure.get(endpoint,headers=DEMO).json()==[]
    assert store.get_doc('arrivals','previous-trip')['tenant_id']==old
