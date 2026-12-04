"""Evidence references are authorized records, never arbitrary filesystem URLs."""
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from fastapi import HTTPException
from agents.firestore_schema import get_store


def media_name(document):
    name=document.get('media_filename') or PurePosixPath(urlsplit(document.get('image_url','')).path).name
    if not name or PurePosixPath(name).name!=name or '\\' in name or name in {'.','..'}: raise HTTPException(404,'Attachment not found')
    return name


def public_document(document):
    if not document: return document
    result=dict(document)
    if result.get('image_url'): result['image_url']='/api/uploads/'+media_name(result)
    return result


def evidence_record(uri, tenant_id, owner_uid=None, identity=None):
    if not isinstance(uri,str) or not (uri.startswith('/api/uploads/') or uri.startswith('https://')):
        raise HTTPException(422,'Choose an image uploaded to this workspace')
    parsed=urlsplit(uri)
    name=PurePosixPath(parsed.path).name
    if uri.startswith('/api/') and (parsed.query or parsed.fragment or parsed.path != '/api/uploads/'+name or name in {'','.','..'}):
        raise HTTPException(422,'Invalid attachment reference')
    from gateway.identity import can_access_record
    for row in get_store().query_docs('documents',{'tenant_id':tenant_id}):
        original=row.get('image_url','')
        if not original and not row.get('media_filename'):
            continue
        if original != uri and not (uri.startswith('/api/uploads/') and media_name(row)==name):
            continue
        if owner_uid is not None and row.get('created_by') != owner_uid:
            continue
        if identity is not None and not can_access_record(identity,row):
            continue
        if owner_uid is None and identity is None:
            continue
        return row
    raise HTTPException(404,'Attachment not found in this delivery workspace')
