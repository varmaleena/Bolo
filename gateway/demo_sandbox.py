"""Opt-in anonymous workspaces. Business records start empty and remain tenant-isolated."""
import os
import secrets
import time
from fastapi import APIRouter, HTTPException, Request, Response
from agents.firestore_schema import get_store
from agents.transactions import put, check
from gateway.identity import digest

router = APIRouter()


@router.post('/api/demo-sandbox')
def open_sandbox(request: Request, response: Response):
    if os.getenv('BOLO_PUBLIC_DEMO', '0') != '1':
        raise HTTPException(404, 'The public demo is not enabled on this deployment')
    language=request.query_params.get('language','English')
    if language not in {'English','Hinglish','हिंदी','తెలుగు','தமிழ்'}:
        raise HTTPException(400,'Unsupported conversation language')
    store = get_store()
    marker = request.cookies.get('bolo_demo_workspace', '')
    existing = store.get_doc('demo_workspaces', digest(marker)) if marker else None
    if request.query_params.get('fresh') != '1' and existing and existing['expires_at'] > time.time():
        sessions = [store.get_doc('identity_sessions', digest(request.cookies.get(f'bolo_demo_session_{slot}', ''))) for slot in ('1','2','3')]
        if all(row and not row.get('revoked') and row.get('tenant_id') == existing['tenant_id'] and row['expires_at'] > time.time() for row in sessions):
            # Upgrade only generic sandbox display names; customer memberships are never touched.
            for role, name in [('driver','Ramesh'),('supervisor','Suresh'),('manager','Priya')]:
                uid = existing['tenant_id'] + '-' + role
                key = existing['tenant_id'] + ':' + uid
                member = store.get_doc('memberships',key) or {}
                if member.get('name') == role.title():
                    store.update_doc('memberships',key,{'name':name})
                    store.update_doc('identity_users',uid,{'name':name})
            if (store.get_doc('tenants',existing['tenant_id']) or {}).get('name') == 'Your demo workspace':
                store.update_doc('tenants',existing['tenant_id'],{'name':'Bolo Demo Logistics'})
            return {'tenant_id': existing['tenant_id'], 'expires_at': existing['expires_at'], 'language': (store.get_doc('memberships',existing['tenant_id']+':'+existing['tenant_id']+'-supervisor') or {}).get('language','English')}
    from gateway.limits import client_address, consume
    consume(client_address(request.scope), 'anonymous-demo', max(1,min(int(os.getenv('BOLO_DEMO_WORKSPACES_PER_HOUR','12')),50)), 3600)
    marker = secrets.token_urlsafe(32)
    tenant = 'demo-' + secrets.token_hex(16)
    now = time.time()
    expiry = now + 7200
    manager = tenant + '-manager'
    workspace = {'id': tenant, 'name': 'Bolo Demo Logistics', 'demo_sandbox': True, 'expires_at': expiry}
    writes = [put('tenants', tenant, workspace), put('demo_workspaces', digest(marker), {'tenant_id': tenant, 'expires_at': expiry})]
    cookies = {}
    for slot, role, name, access, job in [('1','driver','Ramesh','employee','Driver'), ('2','supervisor','Suresh','employee','Warehouse Supervisor'), ('3','manager','Priya','manager','Warehouse Supervisor')]:
        uid = tenant + '-' + role
        token = secrets.token_urlsafe(40)
        cookies[slot] = token
        writes += [put('identity_users', uid, {'uid':uid, 'name':name, 'demo_sandbox':True}),
                   put('memberships',f'{tenant}:{uid}',{'id':f'{tenant}:{uid}','tenant_id':tenant,'uid':uid,'name':name,'access_role':access,'job_role':job,'language':language,'status':'active','manager_uid':manager}),
                   put('identity_sessions',digest(token),{'uid':uid,'tenant_id':tenant,'expires_at':expiry,'auth_time':now,'created_at':now,'context_version':0,'demo_sandbox':True,'remember_device':False})]
    if not store.atomic_commit(writes, [check('tenants', tenant, None)]):
        raise HTTPException(409, 'Could not open the demo. Please retry.')
    secure = os.getenv('BOLO_COOKIE_SECURE','1') == '1'
    for slot, token in cookies.items():
        response.set_cookie(f'bolo_demo_session_{slot}',token,max_age=7200,httponly=True,secure=secure,samesite='strict',path='/')
    response.set_cookie('bolo_demo_workspace',marker,max_age=7200,httponly=True,secure=secure,samesite='strict',path='/')
    return {'tenant_id':tenant,'expires_at':expiry,'language':language}
