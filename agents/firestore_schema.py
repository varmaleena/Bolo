"""Firestore collection constants and local in-memory fallback (SPEC.md sections 8 & 14.4)."""

from __future__ import annotations

import copy
import os
import threading
from dataclasses import dataclass, field
from typing import Any


class Collections:
    """Canonical Firestore collection names for Bolo."""

    TENANTS = "tenants"
    SESSIONS = "sessions"
    TASKS = "tasks"
    STEPS = "steps"  # Subcollection: tasks/{task_id}/steps/{step_id}
    APPROVALS = "approvals"
    AUDIT = "audit"
    SKILLS = "skills"
    NOTIFICATIONS = "notifications"
    DIGESTS = "digests"
    SUPPLIER_STATS = "supplier_stats"

    ALL = (
        TENANTS,
        SESSIONS,
        TASKS,
        STEPS,
        APPROVALS,
        AUDIT,
        SKILLS,
        NOTIFICATIONS,
        DIGESTS,
        SUPPLIER_STATS,
    )


def task_steps_collection(task_id: str) -> str:
    """Return the subcollection path for steps of a given task."""
    return f"{Collections.TASKS}/{task_id}/{Collections.STEPS}"


@dataclass
class InMemoryFirestoreStore:
    """Thread-safe-enough local in-memory Firestore fallback for tests and local dev."""

    _collections: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    _cas_lock: Any = field(default_factory=threading.RLock, repr=False, compare=False)

    def set_doc(self, collection_path: str, doc_id: str, data: dict[str, Any]) -> None:
        bucket = self._collections.setdefault(collection_path, {})
        bucket[doc_id] = copy.deepcopy(data)

    def get_doc(self, collection_path: str, doc_id: str) -> dict[str, Any] | None:
        doc = self._collections.get(collection_path, {}).get(doc_id)
        return copy.deepcopy(doc) if doc is not None else None

    def update_doc(self, collection_path: str, doc_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        bucket = self._collections.setdefault(collection_path, {})
        if doc_id not in bucket:
            raise KeyError(f"Document {collection_path}/{doc_id} does not exist")
        bucket[doc_id].update(copy.deepcopy(updates))
        return copy.deepcopy(bucket[doc_id])

    def query_docs(
        self,
        collection_path: str,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        docs = list(self._collections.get(collection_path, {}).values())
        if not filters:
            return [copy.deepcopy(d) for d in docs]
        matched = []
        for doc in docs:
            if all(doc.get(k) == v for k, v in filters.items()):
                matched.append(copy.deepcopy(doc))
        return matched

    def delete_doc(self, collection_path: str, doc_id: str) -> None:
        self._collections.get(collection_path, {}).pop(doc_id, None)

    def reset(self) -> None:
        """Clear all stored documents (used by demo-reset and tests)."""
        self._collections.clear()

    def conditional_update(self, collection_path, doc_id, expected, updates):
        with self._cas_lock:
            row=self.get_doc(collection_path,doc_id)
            if row is None or any(row.get(k)!=v for k,v in expected.items()): return None
            return self.update_doc(collection_path,doc_id,updates)

    def atomic_commit(self, writes, checks=()):
        from agents.transactions import matches
        with self._cas_lock:
            if any(not matches(self.get_doc(c['collection'],c['id']),c['expected']) for c in checks): return False
            snapshot=copy.deepcopy(self._collections)
            try:
                for write in writes:
                    if write.get('delete'): self.delete_doc(write['collection'],write['id'])
                    else: self.set_doc(write['collection'],write['id'],write['data'])
            except Exception:
                self._collections=snapshot
                raise
            return True

    def prune_expired(self,collection,cutoff):
        for identifier,row in list(self._collections.get(collection,{}).items()):
            if row.get('expires_at',float('inf'))<cutoff: self.delete_doc(collection,identifier)


class FirestoreNativeStore:
    """Live Google Cloud Firestore (Native) adapter when USE_FIRESTORE=1."""

    def __init__(self, project_id: str | None = None) -> None:
        from google.cloud import firestore  # type: ignore[import-untyped]

        proj = project_id or os.getenv("GOOGLE_CLOUD_PROJECT", "work-511514")
        self._client = firestore.Client(project=proj)

    def _doc_ref(self, collection_path: str, doc_id: str):
        parts = collection_path.split("/")
        ref: Any = self._client
        for idx, part in enumerate(parts):
            ref = ref.collection(part) if idx % 2 == 0 else ref.document(part)
        return ref.document(doc_id)

    def conditional_update(self, collection_path, doc_id, expected, updates):
        from google.cloud import firestore
        ref=self._doc_ref(collection_path,doc_id)
        @firestore.transactional
        def apply(transaction):
            snapshot=ref.get(transaction=transaction)
            row=snapshot.to_dict() if snapshot.exists else None
            if row is None or any(row.get(k)!=v for k,v in expected.items()): return None
            transaction.update(ref,copy.deepcopy(updates))
            return {**row,**copy.deepcopy(updates)}
        return apply(self._client.transaction())

    def atomic_commit(self, writes, checks=()):
        from google.cloud import firestore
        from agents.transactions import matches
        if len(writes)>450: raise ValueError('Transaction contains too many records')
        @firestore.transactional
        def apply(transaction):
            for condition in checks:
                snapshot=self._doc_ref(condition['collection'],condition['id']).get(transaction=transaction)
                if not matches(snapshot.to_dict() if snapshot.exists else None,condition['expected']): return False
            for write in writes:
                ref=self._doc_ref(write['collection'],write['id'])
                if write.get('delete'): transaction.delete(ref)
                else: transaction.set(ref,copy.deepcopy(write['data']))
            return True
        return apply(self._client.transaction())

    def prune_expired(self,collection,cutoff):
        from google.cloud.firestore_v1.base_query import FieldFilter
        documents=list(self._client.collection(collection).where(filter=FieldFilter('expires_at','<',cutoff)).limit(400).stream())
        if documents:
            batch=self._client.batch()
            for document in documents: batch.delete(document.reference)
            batch.commit()

    def set_doc(self, collection_path: str, doc_id: str, data: dict[str, Any]) -> None:
        self._doc_ref(collection_path, doc_id).set(copy.deepcopy(data))

    def get_doc(self, collection_path: str, doc_id: str) -> dict[str, Any] | None:
        snap = self._doc_ref(collection_path, doc_id).get()
        return snap.to_dict() if snap.exists else None

    def update_doc(self, collection_path: str, doc_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        ref = self._doc_ref(collection_path, doc_id)
        ref.update(copy.deepcopy(updates))
        return ref.get().to_dict() or {}

    def query_docs(self, collection_path: str, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        parts = collection_path.split("/")
        ref: Any = self._client
        for idx, part in enumerate(parts):
            ref = ref.collection(part) if idx % 2 == 0 else ref.document(part)
        for k, v in (filters or {}).items():
            ref = ref.where(k, "==", v)
        return [snap.to_dict() for snap in ref.stream()]

    def delete_doc(self, collection_path: str, doc_id: str) -> None:
        self._doc_ref(collection_path, doc_id).delete()

    def list_with_ids(self, collection_path: str) -> list[tuple[str, dict[str, Any]]]:
        parts = collection_path.split("/")
        ref: Any = self._client
        for idx, part in enumerate(parts):
            ref = ref.collection(part) if idx % 2 == 0 else ref.document(part)
        return [(snap.id, snap.to_dict() or {}) for snap in ref.stream()]

    def reset(self) -> None:
        pass


class WriteBehindFirestoreStore(InMemoryFirestoreStore):
    """In-memory state with durable, asynchronous replication to Firestore.

    Reads and writes hit memory, so the gateway's event loop (live audio, WebSockets) never waits on a database
    round trip. Every write is queued and applied to Firestore by a background thread. On first access to a
    collection, existing documents are loaded from Firestore, so history (audit, skills, claims) survives restarts.
    Valid because the gateway runs as a single instance (Cloud Run max-instances 1), which is the only writer.
    """

    def __init__(self, project_id: str | None = None) -> None:
        super().__init__()
        import queue
        import threading

        self._remote = FirestoreNativeStore(project_id)
        self._loaded: set[str] = set()
        self._lock = threading.RLock()
        self._queue: "queue.Queue[tuple[str, str, str, dict[str, Any] | None]]" = queue.Queue()
        self._worker = threading.Thread(target=self._drain, name="firestore-writer", daemon=True)
        self._worker.start()

    # -- replication -------------------------------------------------------------------------------------------
    def _drain(self) -> None:
        import logging

        log = logging.getLogger("bolo.firestore")
        while True:
            op, path, doc_id, data = self._queue.get()
            for attempt in range(3):
                try:
                    if op == "set":
                        self._remote.set_doc(path, doc_id, data or {})
                    elif op == "delete":
                        self._remote.delete_doc(path, doc_id)
                    break
                except Exception as exc:  # retry, then log; memory stays authoritative
                    if attempt == 2:
                        log.warning("Firestore write failed for %s/%s: %s", path, doc_id, exc)
            self._queue.task_done()

    def flush(self, timeout_s: float = 10.0) -> None:
        """Wait until queued writes reach Firestore (used at shutdown and in tests)."""
        import time

        deadline = time.time() + timeout_s
        while self._queue.unfinished_tasks and time.time() < deadline:
            time.sleep(0.05)

    def _ensure_loaded(self, collection_path: str) -> None:
        if collection_path in self._loaded:
            return
        with self._lock:
            if collection_path in self._loaded:
                return
            try:
                bucket = self._collections.setdefault(collection_path, {})
                for doc_id, doc in self._remote.list_with_ids(collection_path):
                    bucket.setdefault(doc_id, doc)  # in-memory writes made before loading are newer
            except Exception:
                pass
            self._loaded.add(collection_path)

    # -- store API ---------------------------------------------------------------------------------------------
    def set_doc(self, collection_path: str, doc_id: str, data: dict[str, Any]) -> None:
        with self._lock:
            super().set_doc(collection_path, doc_id, data)
            snapshot = copy.deepcopy(self._collections[collection_path][doc_id])
        self._queue.put(("set", collection_path, doc_id, snapshot))

    def get_doc(self, collection_path: str, doc_id: str) -> dict[str, Any] | None:
        with self._lock:
            doc = super().get_doc(collection_path, doc_id)
        if doc is not None:
            return doc
        self._ensure_loaded(collection_path)
        with self._lock:
            return super().get_doc(collection_path, doc_id)

    def update_doc(self, collection_path: str, doc_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        if super().get_doc(collection_path, doc_id) is None:
            self._ensure_loaded(collection_path)
        with self._lock:
            merged = super().update_doc(collection_path, doc_id, updates)
        self._queue.put(("set", collection_path, doc_id, copy.deepcopy(merged)))
        return merged

    def query_docs(self, collection_path: str, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        self._ensure_loaded(collection_path)
        with self._lock:
            return super().query_docs(collection_path, filters)

    def delete_doc(self, collection_path: str, doc_id: str) -> None:
        with self._lock:
            super().delete_doc(collection_path, doc_id)
        self._queue.put(("delete", collection_path, doc_id, None))

    def reset(self) -> None:
        """Demo reset clears the working set in memory only; Firestore keeps the history."""
        with self._lock:
            self._collections.clear()
            self._loaded = set(Collections.ALL)


_DEFAULT_STORE: InMemoryFirestoreStore | FirestoreNativeStore | None = None


def get_store() -> InMemoryFirestoreStore | FirestoreNativeStore:
    """Return the active state store.

    USE_FIRESTORE=1 → in-memory working set with write-behind replication to Firestore (non-blocking).
    USE_FIRESTORE=direct → every call goes straight to Firestore (blocking; for scripts and debugging).
    Otherwise → in-memory only (tests, offline dev).
    """
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        mode = os.getenv("USE_FIRESTORE", "").lower()
        if mode == "direct":
            _DEFAULT_STORE = FirestoreNativeStore()
        elif mode in ("1", "true", "yes"):
            from agents.runtime import demo_data_allowed
            _DEFAULT_STORE = WriteBehindFirestoreStore() if demo_data_allowed() else FirestoreNativeStore()
        else:
            from agents.runtime import demo_data_allowed
            from agents.sqlite_store import SQLiteDocumentStore
            _DEFAULT_STORE = InMemoryFirestoreStore() if demo_data_allowed() else SQLiteDocumentStore()
    return _DEFAULT_STORE
