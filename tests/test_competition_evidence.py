import pytest
from gateway.competition_evidence import record_voice_sample
from test_identity import secure, account


def test_evidence_excludes_other_organizations_and_unverified_posts(secure):
    store=account(secure)
    assert secure.get('/api/competition-evidence').json()['voice_response_ms']['sample_count']==0
    store.set_doc('tasks','a',{'task_id':'a','tenant_id':'org-a','created_by':'owner','status':'done','erp_post':{'status':'needs_verification'},'created_at':'2026-12-04T10:00:00+00:00','completed_at':'2026-12-04T10:02:00+00:00'})
    store.set_doc('tasks','b',{'task_id':'b','tenant_id':'org-b','created_by':'owner','status':'done','erp_post':{'status':'posted'}})
    record_voice_sample('org-a','owner','test','తెలుగు',700)
    record_voice_sample('org-b','owner','test','English',999)
    data=secure.get('/api/competition-evidence').json()
    assert data['completed_transactions']==1 and data['verified_erp_posts']==0
    assert data['workflow_wall_seconds']['p50']==120
    assert data['voice_response_ms']['p50']==700 and data['observed_voice_languages']==['తెలుగు']
    assert data['roi']['status']=='unmeasured'
    account(secure,uid='employee',role='employee')
    assert secure.get('/api/competition-evidence').status_code==403


def test_impact_pairs_do_not_invent_savings_or_discard_failure_rates():
    from eval.impact_report import summarize
    base={'pair_id':'one','language':'Telugu','environment':'warehouse','success':'true','cost_inr':'1'}
    rows=[{**base,'mode':'manual','active_seconds':'120'},{**base,'mode':'bolo','active_seconds':'60'}]
    report=summarize(rows,360)
    assert report['mean_active_seconds_saved']==60 and report['mean_net_saving_inr']==6
    rows[1]['success']='false'
    report=summarize(rows,360)
    assert report['mean_net_saving_inr'] is None and report['attempts']['bolo']['successful']==0
    rows[1]['success']='true';rows[1]['cost_inr']=''
    assert summarize(rows,360)['mean_net_saving_inr'] is None
    with pytest.raises(ValueError): summarize(rows,-1)


def test_noise_mix_has_requested_snr_without_clipping():
    from eval.field_voice import mix_snr
    import math
    speech=[1000,-1000]*160
    noise=[100,100,-100,-100]*80
    mixed=mix_snr(speech,noise,10)
    residual=[m-s for m,s in zip(mixed,speech)]
    snr=10*math.log10(sum(v*v for v in speech)/sum(v*v for v in residual))
    assert abs(snr-10)<.1 and max(abs(v) for v in mixed)<=32767
    with pytest.raises(ValueError): mix_snr(speech,[0]*320,10)
