"""Durable local JSON document store for the first-party ERP; no seeded records."""
import json
import os
import sqlite3
from pathlib import Path

class SQLiteDocumentStore:
    def __init__(self, path=None):
        self.path = str(path or os.getenv('BOLO_DATABASE_PATH') or Path(__file__).resolve().parents[1] / 'artifacts' / 'bolo-live.sqlite3')
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS documents (collection TEXT, id TEXT, body TEXT NOT NULL, PRIMARY KEY(collection,id))')
            db.execute("CREATE INDEX IF NOT EXISTS document_status ON documents(collection,json_extract(body,'$.status'))")
            db.execute("CREATE INDEX IF NOT EXISTS document_tenant ON documents(collection,json_extract(body,'$.tenant_id'))")
    def _connect(self):
        return sqlite3.connect(self.path, timeout=20)
    def get_doc(self, collection, doc_id):
        with self._connect() as db:
            row=db.execute('SELECT body FROM documents WHERE collection=? AND id=?',(collection,doc_id)).fetchone()
        return json.loads(row[0]) if row else None
    def set_doc(self, collection, doc_id, data):
        with self._connect() as db:
            db.execute('INSERT INTO documents VALUES (?,?,?) ON CONFLICT(collection,id) DO UPDATE SET body=excluded.body',(collection,doc_id,json.dumps(data)))
        return data
    def update_doc(self, collection, doc_id, updates):
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT body FROM documents WHERE collection=? AND id=?',(collection,doc_id)).fetchone()
            if not row: raise KeyError(doc_id)
            data={**json.loads(row[0]),**updates}
            db.execute('UPDATE documents SET body=? WHERE collection=? AND id=?',(json.dumps(data),collection,doc_id))
        return data
    def query_docs(self, collection, filters=None):
        with self._connect() as db:
            sql='SELECT body FROM documents WHERE collection=?';params=[collection]
            for key,value in (filters or {}).items():
                if key in {'status','tenant_id','uid','task_id','created_by'} and isinstance(value,(str,int,float,bool,type(None))):
                    sql+=" AND json_extract(body,'$."+key+"') IS ?";params.append(value)
            rows=[json.loads(row[0]) for row in db.execute(sql,params)]
        return [row for row in rows if all(row.get(k)==v for k,v in (filters or {}).items())]

    def prune_expired(self,collection,cutoff):
        with self._connect() as db:
            db.execute("DELETE FROM documents WHERE collection=? AND CAST(json_extract(body,'$.expires_at') AS REAL) < ?",(collection,cutoff))
    def conditional_update(self, collection, doc_id, expected, updates):
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT body FROM documents WHERE collection=? AND id=?',(collection,doc_id)).fetchone()
            data=json.loads(row[0]) if row else None
            if data is None or any(data.get(k)!=v for k,v in expected.items()): return None
            data.update(updates)
            db.execute('UPDATE documents SET body=? WHERE collection=? AND id=?',(json.dumps(data),collection,doc_id))
        return data
    def list_with_ids(self, collection):
        with self._connect() as db:
            return [(row[0],json.loads(row[1])) for row in db.execute('SELECT id,body FROM documents WHERE collection=?',(collection,))]
    def delete_doc(self, collection, doc_id):
        with self._connect() as db: db.execute('DELETE FROM documents WHERE collection=? AND id=?',(collection,doc_id))

    def atomic_commit(self, writes, checks=()):
        from agents.transactions import matches
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for condition in checks:
                row=db.execute('SELECT body FROM documents WHERE collection=? AND id=?',(condition['collection'],condition['id'])).fetchone()
                if not matches(json.loads(row[0]) if row else None,condition['expected']): return False
            for write in writes:
                if write.get('delete'):
                    db.execute('DELETE FROM documents WHERE collection=? AND id=?',(write['collection'],write['id']))
                else:
                    db.execute('INSERT INTO documents VALUES (?,?,?) ON CONFLICT(collection,id) DO UPDATE SET body=excluded.body',(write['collection'],write['id'],json.dumps(write['data'],allow_nan=False)))
        return True
