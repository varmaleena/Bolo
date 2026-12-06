"""Manager review documents derived from actual source documents and confirmed work."""
from __future__ import annotations
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from agents.firestore_schema import get_store

router = APIRouter()


@router.get('/api/tasks/{task_id}/review-context')
def review_context(task_id:str):
    from gateway.identity import current_identity,can_access_record
    from gateway.evidence import public_document,evidence_record
    identity=current_identity.get();store=get_store();task=store.get_doc('tasks',task_id)
    if not identity or identity['access_role'] not in {'manager','admin','owner'}: raise HTTPException(403,'Manager access required')
    if not task or task['tenant_id']!=identity['tenant_id'] or not can_access_record(identity,task): raise HTTPException(404,'Delivery not found')
    member=store.get_doc('memberships',task['tenant_id']+':'+str(task.get('created_by'))) or {}
    evidence=None
    if task.get('damage_photo_uri'):
        try:
            row=evidence_record(task['damage_photo_uri'],task['tenant_id'],task.get('created_by'),identity)
            evidence=public_document(row).get('image_url')
        except HTTPException: pass
    return {'task_id':task_id,'status':task['status'],'plan_version':task['plan']['version'],'worker_name':member.get('name'),'job_role':task.get('job_role'),'source_document':public_document(task.get('source_document') or {}),'actual':task['entities'],'claim_amount':task['claim_inr'],'currency':task.get('currency'),'damage_photo_url':evidence,'reasons':task.get('policy',{}).get('reasons',[]),'review_pdf_url':f'/api/tasks/{task_id}/document.pdf'}


def ensure_review_document(task, persist=True):
    store = get_store()
    identifier = "DOC-" + task["task_id"].removeprefix("task-").upper()
    existing = store.get_doc("review_documents", identifier)
    if existing:
        return existing
    source = task.get("source_document") or store.get_doc("documents", task.get("document_id") or "") or {}
    org = store.get_doc("tenants", task["tenant_id"]) or {}
    record = {
        "id": identifier, "tenant_id": task["tenant_id"], "task_id": task["task_id"],
        "created_by": task.get("created_by"), "organization": org.get("name"),
        "supplier": task["entities"]["supplier"], "created_at": task["created_at"],
        "kind": "damage_claim_draft" if task["entities"]["cartons_damaged"] else "delivery_reconciliation",
        "source_document": source, "delivery_status": "not_sent",
        "pdf_url": f"/api/tasks/{task['task_id']}/document.pdf",
    }
    if persist: store.set_doc("review_documents", identifier, record)
    return record


@router.get("/api/review-documents")
def list_review_documents(tenant_id: str):
    from gateway.identity import scoped_rows
    from gateway.evidence import public_document
    store = get_store()
    rows = scoped_rows(store.query_docs("review_documents", {"tenant_id": tenant_id}))
    result=[]
    for row in sorted(rows,key=lambda item:item.get('created_at',''),reverse=True):
        task=store.get_doc('tasks',row['task_id']) or {}
        ent=task.get('entities',{})
        result.append({**row,'source_document':public_document(row.get('source_document',{})),'status':task.get('status','unknown'),'received':ent.get('cartons_received'),'damaged':ent.get('cartons_damaged'),'claim_amount':task.get('claim_inr'),'currency':task.get('currency')})
    return result


def document_styles(font_size=9, leading=14, space_after=5):
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph
    font = "Helvetica"
    for candidate in ("C:/Windows/Fonts/Nirmala.ttc", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"):
        if Path(candidate).exists():
            if "BoloDocument" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("BoloDocument", candidate, subfontIndex=0))
            font = "BoloDocument"
            break
    body = ParagraphStyle("body", fontName=font, fontSize=font_size, leading=leading, spaceAfter=space_after, shaping=True)
    heading = ParagraphStyle("heading", parent=body, fontName="Helvetica-Bold", fontSize=19, leading=25, spaceAfter=12)
    section = ParagraphStyle("section", parent=body, fontName="Helvetica-Bold", fontSize=11, spaceBefore=14, spaceAfter=8)
    scripts = {}
    for script, low, high in [('Devanagari',0x0900,0x097f),('Telugu',0x0c00,0x0c7f),('Tamil',0x0b80,0x0bff)]:
        candidate=Path(f'/usr/share/fonts/truetype/noto/NotoSans{script}-Regular.ttf')
        if candidate.exists():
            name='Bolo'+script
            if name not in pdfmetrics.getRegisteredFontNames(): pdfmetrics.registerFont(TTFont(name,str(candidate)))
            scripts[(low,high)]=name
    def p(value):
        value=str(value if value is not None else 'Not provided')
        if not scripts: return Paragraph(escape(value),body)
        runs=[];current=font;run=''
        for char in value:
            target=next((name for (low,high),name in scripts.items() if low<=ord(char)<=high),current if char.isspace() else font)
            if target!=current and run:
                runs.append(f'<font name="{current}">{escape(run)}</font>');run=''
            current=target;run+=char
        if run: runs.append(f'<font name="{current}">{escape(run)}</font>')
        return Paragraph(''.join(runs),body)
    return p,heading,section


def render_review_pdf(record, task):
    from gateway.delivery_case import ensure_case,default_case,packet
    from gateway.receiving_pdf import render_packet_document
    state=ensure_case(task) if task['status']=='done' else default_case(task)
    snapshot=packet(task,state)
    return render_packet_document(snapshot,'discrepancy')


@router.get("/api/tasks/{task_id}/document.pdf")
def download_review_document(task_id: str, tenant_id: str):
    store = get_store()
    task = store.get_doc("tasks", task_id)
    if not task or task["tenant_id"] != tenant_id:
        raise HTTPException(404,"Document not found")
    identifier = "DOC-" + task_id.removeprefix("task-").upper()
    record = store.get_doc("review_documents", identifier)
    if not record:
        raise HTTPException(409,"The employee must confirm the delivery before a review document is generated")
    pdf = render_review_pdf(record,task)
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition":f'attachment; filename="{identifier}.pdf"',"Cache-Control":"private, no-store"})
