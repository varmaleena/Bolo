import asyncio
from types import SimpleNamespace
import pytest
from gateway.receiving_counts import normalize_counts
from test_arrivals import store


def test_good_and_damaged_are_disjoint():
    assert normalize_counts({'cartons_good':27,'cartons_damaged':3,'cartons_received':27})['cartons_received']==30


@pytest.mark.parametrize('text',['3 damaged','3 boxes damaged','3 cartons are damaged'])
def test_damage_only_does_not_invent_total(text):
    result=normalize_counts({'cartons_received':0,'cartons_damaged':3},text)
    assert result['cartons_received'] is None and result['cartons_damaged']==3


def test_explicit_zero_is_preserved():
    assert normalize_counts({'cartons_received':0,'cartons_damaged':0})['cartons_received']==0


def test_typed_parser_uses_saved_source_and_actual_counts(store,monkeypatch):
    from gateway import main
    import agents.model_config as models
    store.set_doc('voice_drafts','typed-session',{'challan':{'invoice_qty':30},'current':{'cartons_damaged':3}})
    prompts=[]
    def generate(**kwargs):
        prompts.append(kwargs['contents'])
        return SimpleNamespace(text='{"cartons_good":27,"cartons_damaged":3,"cartons_received":27}')
    monkeypatch.setenv('BOLO_LIVE_MODELS','1')
    monkeypatch.setattr(models,'get_vertex_genai_client',lambda kind:SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    result=main.api_parse_utterance(main.ParseUtteranceRequest(text='27 good and 3 damaged',session_id='typed-session'))
    assert result['cartons_received']==30 and result['cartons_damaged']==3
    assert 'Document quantity: 30' in prompts[0] and 'Previously reported details: {"cartons_damaged": 3}' in prompts[0]


def test_voice_damage_only_retains_previous_confirmed_total(store,monkeypatch):
    from gateway import main
    captured={}
    def create(data,document):
        captured.update(data)
        return {'needs_clarification':True,'question':'Check details'}
    monkeypatch.setattr(main.real_workflow,'create_task',create)
    sess=SimpleNamespace(session_id='count-session',current={'cartons_received':30},challan={'invoice_qty':30},tenant_id='dock-1',language='English',damage_photo_url=None)
    monkeypatch.setattr(main,'save_delivery_state',lambda session:None)
    asyncio.run(main._agent_submit_task(sess,{'cartons_received':0,'cartons_damaged':3,'utterance_summary':'3 damaged'}))
    assert captured['cartons_received']==30 and captured['cartons_damaged']==3
