"""Database-backed model request budgets and renewable live connection slots."""
import hashlib
import ipaddress
import os
import time
import uuid
from fastapi import HTTPException
from agents.firestore_schema import get_store
from agents.transactions import put,check


def client_address(scope) -> str:
    """The visitor's address for per-visitor limits.

    On Cloud Run every request reaches the app from Google's front end, so the socket address is the same for everyone.
    The front end appends the real client address to X-Forwarded-For; anything a client sends itself comes earlier in
    the header, so the right-most public address is the one that cannot be forged. Locally the socket address is used.
    """
    peer = str((scope.get('client') or ('unknown',))[0])
    if not os.getenv('K_SERVICE'):
        return peer
    forwarded = ''
    for name, value in scope.get('headers') or []:
        if name.lower() == b'x-forwarded-for':
            forwarded = value.decode('latin-1')
    for candidate in reversed([part.strip() for part in forwarded.split(',') if part.strip()]):
        try:
            if ipaddress.ip_address(candidate).is_global:
                return candidate
        except ValueError:
            continue
    return peer


def consume(subject,bucket,limit,window=60):
    store=get_store();period=int(time.time())//window
    identifier=hashlib.sha256(f'{subject}:{bucket}:{period}'.encode()).hexdigest()
    for attempt in range(8):
        row=store.get_doc('request_budgets',identifier)
        count=(row or {}).get('count',0)
        if count>=limit: raise HTTPException(429,'Request limit reached. Please wait and try again.',headers={'Retry-After':str(window)})
        updated={'id':identifier,'count':count+1,'expires_at':(period+2)*window}
        if store.atomic_commit([put('request_budgets',identifier,updated)],[check('request_budgets',identifier,{'count':count} if row else None)]): return
    raise HTTPException(429,'Too many simultaneous requests. Please retry shortly.')


def live_slot(uid,token=None,release=False):
    store=get_store();key=hashlib.sha256(('live:'+uid).encode()).hexdigest()
    for attempt in range(8):
        row=store.get_doc('live_slots',key)
        leases={k:v for k,v in (row or {}).get('leases',{}).items() if v>time.time()}
        identifier=token or uuid.uuid4().hex
        if release: leases.pop(identifier,None)
        elif token and token not in leases: raise HTTPException(429,'Your live connection expired. Please reconnect.')
        elif not token and len(leases)>=2: raise HTTPException(429,'Two live sessions are already open. Close another session first.')
        if not release: leases[identifier]=time.time()+60
        version=(row or {}).get('version',0)
        if store.atomic_commit([put('live_slots',key,{'leases':leases,'version':version+1})],[check('live_slots',key,{'version':version} if row else None)]): return identifier
    raise HTTPException(429,'Live connections are busy. Please retry.')
