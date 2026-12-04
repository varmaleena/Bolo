"""Unit tests for Firestore schema constants and local in-memory fallback."""

from agents.firestore_schema import Collections, InMemoryFirestoreStore, task_steps_collection


def test_collection_constants():
    expected = {
        "tenants",
        "sessions",
        "tasks",
        "steps",
        "approvals",
        "audit",
        "skills",
        "notifications",
        "digests",
        "supplier_stats",
    }
    assert set(Collections.ALL) == expected
    assert task_steps_collection("task-42") == "tasks/task-42/steps"


def test_in_memory_store_crud():
    store = InMemoryFirestoreStore()
    store.set_doc(
        Collections.TASKS,
        "task-1",
        {"tenant_id": "demo-warehouse", "status": "pending", "claim_inr": 12600},
    )
    doc = store.get_doc(Collections.TASKS, "task-1")
    assert doc is not None
    assert doc["status"] == "pending"

    updated = store.update_doc(Collections.TASKS, "task-1", {"status": "approved"})
    assert updated["status"] == "approved"

    matches = store.query_docs(Collections.TASKS, {"tenant_id": "demo-warehouse"})
    assert len(matches) == 1

    store.reset()
    assert store.get_doc(Collections.TASKS, "task-1") is None
