import asyncio
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from test_real_workflow import real_store
from voice.corrections import explicit_count_correction,quantity,reconcile_spoken_count
from gateway import real_workflow

@pytest.mark.parametrize('words',[
 'रुको, दो नहीं, तीन damaged है',
 'रुको, २ नहीं, ३ damaged है',
 'Ruko do nahi teen damaged hai',
 'Actually three damaged, not two',
 'Wait, not two, three damaged',
 'तीन damaged हैं, दो नहीं',
])
def test_exact_spoken_correction_only_changes_damage(words):
    result=explicit_count_correction(words,{'cartons_received':30,'cartons_damaged':2})
    assert result['changes']==[{'field':'cartons_damaged','new_value':3}]
    assert explicit_count_correction(words,{'cartons_received':30,'cartons_damaged':3}) is None

def test_unclear_question_or_two_fields_is_not_automatically_applied():
    for text in ['What if two not three damaged?','Ruko 28 received, 3 damaged','haan confirm','रुको, दो नहीं']:
        assert explicit_count_correction(text,{'cartons_damaged':2}) is None
    assert quantity('तीन')==3 and quantity('३')==3
    assert quantity('-3') is None

def preview(store):
    source={'analysis_id':'count-correction-source','supplier':'Supplier','po_ref':'PO-1','invoice_qty':30,'unit_price':'4200','currency':'INR','items':[{'description':'Corrugated boxes','qty':30,'unit_price':'4200'}]}
    result=real_workflow.create_task({'tenant_id':'correction-qa','supplier':'Supplier','cartons_received':30,'cartons_damaged':2,'language':'Hinglish'},source)
    return store.get_doc('tasks',result['task_id']),source

def test_single_item_totals_claim_and_po_change_together(real_store):
    task,source=preview(real_store)
    result=real_workflow.correct_task(task,'cartons_damaged',3)
    assert result['read_back']['cartons_received']==30
    assert result['read_back']['cartons_damaged']==3
    assert result['read_back']['claim_inr']==12600
    assert result['read_back']['po_ref']=='PO-1'
    assert result['entities']['items'][0]['received']==30 and result['entities']['items'][0]['damaged']==3
    assert result['plan']['version']==2
    with pytest.raises(HTTPException):asyncio.run(real_workflow.confirm_task(task,'yes',lambda e:None,expected_version=1))

def test_native_transcript_reconciliation_updates_once_without_confirming(real_store):
    from gateway.main import _agent_apply_correction
    from voice.live_agent import LiveAgentSession
    task,source=preview(real_store);events=[]
    async def send(event):events.append(event)
    session=LiveAgentSession(websocket=SimpleNamespace(send_json=send),session_id='correction-session',tenant_id='correction-qa',language='Hinglish',worker='Worker',task_id=task['task_id'],current=dict(task['entities']),challan=source,preview_version=1)
    async def run():
        result=await reconcile_spoken_count(session,'रुको, दो नहीं, तीन damaged है',lambda args:_agent_apply_correction(session,args))
        assert result['claim_inr']==12600
        assert await reconcile_spoken_count(session,'रुको, दो नहीं, तीन damaged है',lambda args:_agent_apply_correction(session,args)) is None
    asyncio.run(run())
    assert session.current['items'][0]['damaged']==3 and session.preview_version==2
    assert real_store.get_doc('tasks',task['task_id'])['status']=='awaiting_confirm'
    assert real_store.query_docs('erp_receipts')==[]
    assert events[-1]['read_back']['po_ref']=='PO-1'

def test_typed_hindi_correction_does_not_need_a_model_call(real_store,monkeypatch):
    from gateway.main import api_interpret_followup,InterpretFollowupRequest
    monkeypatch.setenv('BOLO_LIVE_MODELS','1')
    result=api_interpret_followup(InterpretFollowupRequest(text='रुको, दो नहीं, तीन damaged है',language='Hinglish',current={'cartons_received':30,'cartons_damaged':2}))
    assert result['kind']=='correction' and result['changes']==[{'field':'cartons_damaged','new_value':3,'old_value':2}]
