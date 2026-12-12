import asyncio
from types import SimpleNamespace
from agents.firestore_schema import InMemoryFirestoreStore
from voice.driver_agent import session_driver_arrival,driver_tools


def test_new_conversation_does_not_resume_or_sign_previous_trip(monkeypatch):
    import agents.firestore_schema as schema
    store=InMemoryFirestoreStore()
    monkeypatch.setattr(schema,'get_store',lambda:store)
    identity={'tenant_id':'tenant','uid':'driver'}
    old={'id':'old','tenant_id':'tenant','driver_uid':'driver','status':'unloaded','arrived_ts':10,'pod_id':'old-pod'}
    store.set_doc('arrivals','old',old)
    session=SimpleNamespace(current={'new_delivery':True})
    assert session_driver_arrival(identity,session) is None
    async def broadcast(event): pass
    tools=driver_tools(identity,broadcast)
    assert asyncio.run(tools['get_my_delivery'](session,{}))['status']=='no_vehicle'
    assert 'error' in asyncio.run(tools['acknowledge_pod'](session,{'decision':'accepted'}))
    new={**old,'id':'new','arrived_ts':20}
    store.set_doc('arrivals','new',new)
    session.current['last_arrival_id']='new'
    assert session_driver_arrival(identity,session)['id']=='new'
    assert store.get_doc('arrivals','old')==old
