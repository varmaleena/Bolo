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


def document_styles():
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
    body = ParagraphStyle("body", fontName=font, fontSize=9, leading=14, spaceAfter=5, shaping=True)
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
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
    p,heading,section=document_styles()
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=40, rightMargin=40, topMargin=38, bottomMargin=42)
    ent = task["entities"]
    source = record.get("source_document") or {}
    expected = source.get("invoice_qty")
    received, damaged = ent["cartons_received"], ent["cartons_damaged"]
    shortage = max(float(expected) - received, 0) if expected is not None else None
    title = "DAMAGE CLAIM DRAFT" if damaged else "DELIVERY RECONCILIATION"
    story = [Paragraph(title, heading), p(record.get("organization") or source.get("buyer") or "Bolo"),
             p(f"Reference: {record['id']} | Status: {task['status'].replace('_', ' ')}"),
             p(f"Prepared: {record['created_at']}"),
             p("Manager review document. This is not a newly issued supplier tax invoice. External delivery status is tracked separately in Bolo.")]
    def table(rows, widths=None, header=False):
        result = Table([[p(cell) for cell in row] for row in rows], colWidths=widths, repeatRows=1 if header else 0, splitInRow=1, hAlign="LEFT")
        result.setStyle(TableStyle([("VALIGN", (0,0),(-1,-1),"TOP"), ("BOTTOMPADDING",(0,0),(-1,-1),8), ("TOPPADDING",(0,0),(-1,-1),7), ("LINEBELOW",(0,0),(-1,-1),.4,colors.HexColor("#dddddf")), *(([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#f2f2f4"))]) if header else [])]))
        return result
    if ent.get('operational_details'):
        from gateway.role_workflows import LABELS
        rows=[[LABELS[key][0],str(value)] for key,value in ent['operational_details'].items()]
        story += [Paragraph(task.get('job_role') or 'Operational details',section),table(rows,[200,315])]
    story += [Paragraph("Source document", section), table([
        ["Supplier", ent["supplier"], "Customer", source.get("buyer") or record.get("organization")],
        ["Challan", source.get("challan_no"), "Invoice", source.get("invoice_no")],
        ["Purchase order", ent.get("po_ref"), "Document date", source.get("invoice_date")],
        ["Location", source.get("location"), "Vehicle / transport", " / ".join(str(v) for v in (source.get("vehicle_no"), source.get("transport_mode")) if v) or None],
        ["Supplier email",source.get('supplier_email'),"Job role",task.get('job_role')],
    ], [75,181,75,184])]
    if source.get("items"):
        rows = [["Source item", "Quantity", "Unit", "Unit price", "Line value"]]
        for item in source["items"]:
            attributes='; '.join(f'{key.replace("_"," ")}: {value}' for key,value in item.items() if key not in {'description','qty','quantity','unit','unit_price','total_amount'} and value is not None)
            description=str(item.get('description') or '')+(' | '+attributes if attributes else '')
            rows.append([description, item.get("qty", item.get("quantity")), item.get("unit"), item.get("unit_price"), item.get("total_amount")])
        story += [Paragraph("Items as printed on the uploaded document", section), table(rows,[225,60,65,80,85],True)]
    if ent.get('items'):
        rows=[['Confirmed item','Received','Damaged','Unit','Unit value','Claim value']]
        for item in ent['items']: rows.append([item.get('description'),item['received'],item['damaged'],item.get('unit'),item.get('unit_price'),item.get('claim_amount')])
        story += [Paragraph('Confirmed item-level calculation',section),table(rows,[175,55,60,65,80,80],True)]
    story += [Paragraph("Confirmed delivery scenario", section), table([
        ["Document quantity", expected, "Actually received", received],
        ["Damaged", damaged, "Usable", received-damaged],
        ["Shortage against document", shortage, "Claim unit value", task.get("unit_price")],
        ["Damage claim", f"{task.get('currency') or ''} {task['claim_inr']:,.2f}", "Receipt", task.get("gr_number")],
    ],[125,131,125,134])]
    if shortage:
        story.append(p("Shortage is shown separately and is not added to the damage claim. Manager verification is required before any additional financial charge."))
    source_money = [[key.replace("_", " ").title(), source[key]] for key in ("currency","subtotal","tax_amount","total_amount") if source.get(key) is not None]
    if source_money:
        story += [Paragraph("Original document values",section),table(source_money,[200,315])]
    if task.get("damage_photo_uri"):
        uri = task["damage_photo_uri"]
        from gateway.evidence import evidence_record,media_name
        from gateway.identity import current_identity
        evidence=evidence_record(uri,task['tenant_id'],task.get('created_by'),current_identity.get())
        if evidence:
            upload_root = Path(__file__).resolve().parents[1] / "artifacts/uploads"
            from gateway.storage import MediaStorage,MediaStorageError
            try: image_path=MediaStorage(upload_root).local_path(media_name(evidence),evidence.get('sha256')).resolve()
            except (MediaStorageError,FileNotFoundError) as exc: raise HTTPException(503,'Damage evidence could not be retrieved. Please retry.') from exc
            if image_path.is_relative_to(upload_root.resolve()) and image_path.exists():
                image = Image(str(image_path))
                scale = min(515/image.imageWidth,210/image.imageHeight)
                image.drawWidth, image.drawHeight = image.imageWidth*scale,image.imageHeight*scale
                story += [Paragraph("Uploaded damage evidence",section),image]
    story += [Spacer(1,18), p("Reviewed by: ________________________     Date: ________________________")]
    def footer(canvas, document):
        canvas.setFont("Helvetica",8)
        canvas.drawString(40,25,record["id"])
        canvas.drawRightString(A4[0]-40,25,f"Page {document.page}")
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()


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
