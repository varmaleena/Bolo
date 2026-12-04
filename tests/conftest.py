"""Legacy acceptance tests explicitly opt into isolated fixture data, never app runtime."""
import pytest

@pytest.fixture(autouse=True)
def explicit_test_fixtures(monkeypatch):
    monkeypatch.setenv('BOLO_ALLOW_DEMO_DATA', '1')
    from agents import firestore_schema
    monkeypatch.setattr(firestore_schema, '_DEFAULT_STORE', firestore_schema.InMemoryFirestoreStore())
    from gateway import firebase_accounts
    monkeypatch.setattr(firebase_accounts,'firebase_account_status',lambda uid,force=False:{'exists':True,'disabled':False,'valid_since':0})
