import uuid
from test_identity import secure,account

def delivery(store,tenant='org-a',owner='owner',status='posted'):
    task={'task_id':'proof-task','tenant_id':tenant,'created_by':owner,'status':'done','plan':{'version':1},'consent':{'at':'2026-12-12T10:00:00+00:00'},'created_at':'2026-12-12T09:59:00+00:00','erp_post':{'status':status,'started_at':'2026-12-12T10:01:02+00:00','finished_at':'2026-12-12T10:01:05+00:00','duration_ms':3000,'path':'computer_use','verifier_verdict':'pass','verification':{'cross_check_passed':True,'reason':'Receipt quantities match'}}}
    store.set_doc('tasks','proof-task',task)
    store.set_doc('approvals','proof-approval',{'id':'proof-approval','tenant_id':tenant,'task_id':'proof-task','created_by':owner,'plan_version':1,'created_at':'2026-12-12T10:00:00+00:00','decided_at':'2026-12-12T10:01:00+00:00','status':'approved'})
    return task

def test_timeline_separates_manager_wait_and_cannot_fabricate_historical_timing(secure):
    store=account(secure);delivery(store)
    row=secure.get('/api/competition-evidence').json()['proof']['recent_timelines'][0]
    assert row['confirmation_to_verified_erp_ms']==65000
    assert row['approval_wait_ms']==60000 and row['processing_and_queue_ms']==5000
    assert row['verifier_verdict']=='pass' and row['verification']['cross_check_passed']
    task=store.get_doc('tasks','proof-task');task['erp_post'].pop('finished_at');store.set_doc('tasks','proof-task',task)
    assert secure.get('/api/competition-evidence').json()['proof']['recent_timelines'][0]['confirmation_to_verified_erp_ms'] is None

def test_client_proof_requires_verified_current_owned_delivery_and_is_idempotent(secure):
    store=account(secure);delivery(store,status='posted_unverified')
    body={'turn_id':'turn-1','plan_version':1,'milliseconds':66000}
    url='/api/tasks/proof-task/client-proof'
    assert secure.post(url,json=body).status_code==409
    task=store.get_doc('tasks','proof-task');task['erp_post']['status']='posted';store.set_doc('tasks','proof-task',task)
    assert secure.post(url,json=body).status_code==200
    assert secure.post(url,json=body).status_code==200
    assert len(store.query_docs('client_proofs'))==1
    assert secure.post(url,json={**body,'milliseconds':67000}).status_code==409
    assert secure.post(url,json={**body,'turn_id':'other','plan_version':2}).status_code==409
    assert secure.post(url,json={**body,'turn_id':'report','report_milliseconds':500}).status_code==422
    assert secure.post(url,json={**body,'turn_id':'report','report_milliseconds':120000}).status_code==200
    account(secure,uid='employee',role='employee')
    assert secure.post(url,json=body).status_code==403
    account(secure,tenant='org-b')
    assert secure.post(url,json=body).status_code==404

def test_device_samples_are_separate_from_server_measurements(secure):
    store=account(secure)
    body={'turn_id':'one','session_id':'voice','milliseconds':700,'language':'English'}
    assert secure.post('/api/competition-evidence/device-voice',json=body).status_code==200
    assert secure.post('/api/competition-evidence/device-voice',json=body).status_code==200
    data=secure.get('/api/competition-evidence').json()
    assert data['voice_response_ms']['sample_count']==0 and data['proof']['device_voice']['samples_ms']==[700]
    assert secure.post('/api/competition-evidence/device-voice',json={**body,'milliseconds':-1}).status_code==422

def trial(mode,**overrides):
    return {'trial_id':str(uuid.uuid4()),'scenario':'Unloading count correction','pair_id':'pair-one','language':'English','environment':'fan','mode':mode,'active_seconds':120 if mode=='manual' else 60,'success':True,'quantities_correct':True,'clarifications':1,**overrides}

def test_observed_pairs_keep_failures_and_unknown_costs_honest(secure):
    store=account(secure)
    assert secure.post('/api/competition-evidence/trials',json=trial('manual')).status_code==200
    assert secure.post('/api/competition-evidence/trials',json=trial('bolo')).status_code==200
    assert secure.post('/api/competition-evidence/trials',json=trial('bolo')).status_code==409
    assert secure.post('/api/competition-evidence/trials',json=trial('bolo',pair_id='failed',success=False,quantities_correct=False)).status_code==200
    proof=secure.get('/api/competition-evidence').json()['proof']
    assert proof['trial_totals']=={'attempts':3,'successful':2,'quantity_correct':2,'noisy_attempts':3}
    assert proof['paired_comparison']['mean_active_seconds_saved']==60
    assert proof['paired_comparison']['mean_processing_cost_difference_inr'] is None
    account(secure,uid='employee',role='employee')
    assert secure.post('/api/competition-evidence/trials',json=trial('manual')).status_code==403
    assert secure.get('/api/competition-evidence').status_code==403

def test_layout_experiment_never_changes_real_organization_connections(secure,monkeypatch):
    store=account(secure);monkeypatch.setenv('BOLO_INTERNAL_ERP','1')
    assert secure.put('/api/competition-evidence/erp-layout',json={'ui_version':'v2'}).status_code==403
    store.update_doc('tenants','org-a',{'demo_sandbox':True})
    assert secure.put('/api/competition-evidence/erp-layout',json={'ui_version':'v2'}).status_code==200
    from gateway.erp_connector import connection
    assert connection('org-a')['ui_version']=='v2'
    assert connection('org-b')['ui_version']=='v1'

def test_csv_exports_only_authorized_observations_and_preserves_unknown_costs(secure):
    import csv
    import io
    account(secure)
    assert secure.post('/api/competition-evidence/trials',json=trial('manual',pair_id='=danger')).status_code==200
    response=secure.get('/api/competition-evidence/trials.csv')
    rows=list(csv.DictReader(io.StringIO(response.text)))
    assert rows[0]['pair_id']=="'=danger" and rows[0]['cost_inr']==''
    assert response.headers['cache-control']=='private, no-store'
    account(secure,tenant='org-b')
    assert list(csv.DictReader(io.StringIO(secure.get('/api/competition-evidence/trials.csv').text)))==[]
