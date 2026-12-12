import asyncio
from types import SimpleNamespace
from agents.contracts import Step
from agents.firestore_schema import InMemoryFirestoreStore,Collections
from executor.computer_use_loop import _save_learned_skill,learned_skill_key,promote_verified_skill,replay_learned_skill
from agents.verifier import Verifier

def step(origin='http://erp.example.test'):
    return Step(id='receipt',app='erp',action='create_goods_receipt',params={'erp_base_url':origin,'cartons_received':28,'cartons_damaged':3,'ui_version':'v2'},expected_state='Saved receipt matches the confirmed count')

def replay(store,tenant,source):
    return asyncio.run(replay_learned_skill(page=None,step=source,task_id='task',tenant_id=tenant,allowed_domains=['erp.example.test'],store=store))

def test_unverified_candidates_and_foreign_erp_skills_are_never_replayed():
    store=InMemoryFirestoreStore();source=step()
    candidate=_save_learned_skill(store=store,tenant_id='one',task_id='task',step=source,ui_version='v2',script=[{'op':'click','selector':'#submit'}],engine='controlled-test')
    assert replay(store,'one',source) is None
    assert store.get_doc(Collections.SKILLS,learned_skill_key('one',source,'v2')) is None
    verified=promote_verified_skill(store,'one','task',source,candidate)
    assert store.get_doc(Collections.SKILLS,verified)['status']=='verified'
    assert replay(store,'two',source) is None
    assert replay(store,'one',step('http://another-erp.example.test')) is None

def test_verifier_rejects_visible_receipt_with_wrong_persisted_quantity(monkeypatch):
    import agents.verifier as module
    monkeypatch.setattr(module,'_http_get_json',lambda url:{'cartons_received':27,'cartons_damaged':3})
    async def body(selector):return 'Goods Receipt GR-1 submitted'
    verdict=asyncio.run(Verifier().verify_step(SimpleNamespace(inner_text=body),step(),{'gr_number':'GR-1'},path_used='computer_use'))
    assert verdict.verdict=='undo' and not verdict.cross_check_passed
    assert 'mismatch' in verdict.reason.lower()
