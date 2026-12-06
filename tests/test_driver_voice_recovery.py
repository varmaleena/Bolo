import asyncio
from types import SimpleNamespace
import pytest
from voice.driver_agent import driver_tools,latest_driver_arrival,driver_state_note
from voice.live_agent import LiveAgentSession,resume_context
from gateway import arrivals
from fastapi import HTTPException
from test_arrivals import store,DRIVER,TENANT,gate_entry


def session():
    async def send(event): pass
    return LiveAgentSession(websocket=SimpleNamespace(scope={'state':{'identity':DRIVER}},send_json=send),session_id='driver-recovery',tenant_id=TENANT,language='English',worker='Driver',session_kind='driver')


async def broadcast(event): pass


def test_gate_answers_are_retained_one_field_at_a_time(store):
    async def run():
        sess=session();tools=driver_tools(DRIVER,broadcast)
        result=await tools['report_arrival'](sess,{'vehicle_no':'TS09 UB 4521'})
        assert result['missing_field']=='supplier'
        result=await tools['report_arrival'](sess,{'supplier':'Real supplier'})
        assert result['missing_field']=='lr_no'
        result=await tools['report_arrival'](sess,{'lr_no':'LR-1'})
        assert result['missing_field']=='packages'
        result=await tools['report_arrival'](sess,{'packages':30})
        assert result['status']=='at_dock' and result['vehicle_no']=='TS09 UB 4521'
        assert len(store.query_docs('arrivals'))==1
        saved=store.get_doc('voice_drafts',sess.session_id)
        # The recorded trip's answers are cleared, so the next trip cannot silently reuse them.
        assert 'supplier' not in saved['current'] and saved['current']['last_arrival_id']==result['arrival_id']
        result=await tools['report_arrival'](sess,{'vehicle_no':'TS09 UB 7788','lr_no':'LR-2'})
        assert result.get('needs_clarification') and result['missing_field']=='supplier'
        assert len(store.query_docs('arrivals'))==1
    asyncio.run(run())


def test_driver_reconnect_and_dispute_do_not_restart_onboarding(store):
    row=gate_entry(store);store.update_doc('arrivals',row['id'],{'status':'disputed'})
    sess=session();sess.current={'lr_no':row['lr_no']}
    note=resume_context(sess)
    assert 'Do not restart profile setup' in note and '"status": "disputed"' in note and '"lr_no"' in note
    assert latest_driver_arrival(DRIVER)['id']==row['id']
    result=asyncio.run(driver_tools(DRIVER,broadcast)['get_my_delivery'](sess,{}))
    assert result['status']=='disputed' and result['packages']==30
    store.update_doc('arrivals',row['id'],{'status':'gated_out'})
    assert asyncio.run(driver_tools(DRIVER,broadcast)['get_my_delivery'](sess,{}))['status']=='gated_out'
    sess.session_kind='onboarding'
    assert 'Continue profile setup' in resume_context(sess)


def test_retries_do_not_duplicate_unloaded_or_disputed_arrivals(store):
    row=gate_entry(store)
    for status in ('unloaded','disputed'):
        store.update_doc('arrivals',row['id'],{'status':status})
        assert gate_entry(store)['id']==row['id']
        assert len(store.query_docs('arrivals'))==1
    with pytest.raises(HTTPException) as error:
        arrivals.create_arrival({**DRIVER,'uid':'another-driver'},{'vehicle_no':row['vehicle_no'],'supplier':row['supplier'],'lr_no':row['lr_no'],'packages':30})
    assert error.value.status_code==409


def test_replaced_driver_session_cannot_submit_old_gate_entry(store):
    sess=session();store.set_doc('voice_drafts',sess.session_id,{'closed':True,'tenant_id':TENANT})
    result=asyncio.run(driver_tools(DRIVER,broadcast)['report_arrival'](sess,{'vehicle_no':'TS09 UB 4521','supplier':'Supplier','lr_no':'LR-1','packages':30}))
    assert 'error' in result and store.query_docs('arrivals')==[]
