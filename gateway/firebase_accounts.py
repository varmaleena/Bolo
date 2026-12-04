"""Read-only Firebase account revocation checks, with a bounded 30-second cache."""
import threading
import time
from fastapi import HTTPException

_cache={}
_lock=threading.RLock()


def firebase_account_status(uid, force=False):
    from gateway.identity import public_config
    config=public_config()
    if not config['configured']:
        raise HTTPException(503,'Sign-in verification is not configured')
    project=config['firebase']['projectId']
    key=(project,uid)
    with _lock:
        cached=_cache.get(key)
        if cached and cached[0]>time.monotonic() and not force:
            return cached[1]
        import google.auth
        from google.auth.transport.requests import AuthorizedSession
        try:
            credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
            with AuthorizedSession(credentials) as session:
                response=session.post(f'https://identitytoolkit.googleapis.com/v1/projects/{project}/accounts:lookup',json={'localId':[uid]},timeout=8)
                response.raise_for_status()
                users=response.json().get('users',[])
        except Exception as exc:
            raise HTTPException(503,'Account verification is temporarily unavailable. Please retry.') from exc
        status={'exists':bool(users),'disabled':bool(users and users[0].get('disabled')),'valid_since':float(users[0].get('validSince') or 0) if users else 0}
        _cache[key]=(time.monotonic()+30,status)
        if len(_cache)>4096:
            for old in list(_cache)[:1024]: _cache.pop(old,None)
        return status


def verify_account(uid, auth_time, force=False):
    if auth_time is None:
        raise HTTPException(401,'Please sign in again to refresh your session')
    status=firebase_account_status(uid,force=force)
    if not status['exists'] or status['disabled'] or status['valid_since']>auth_time:
        raise HTTPException(401,'Your account session was revoked. Please sign in again.')
