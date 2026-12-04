"""Explicit customer billing, immutable issued invoices and full credit notes."""
import hashlib
import json
import re
import uuid
from decimal import Decimal,ROUND_HALF_UP
from io import BytesIO
from fastapi import APIRouter,HTTPException
from fastapi.responses import Response
from pydantic import BaseModel,Field,field_validator
from agents.firestore_schema import get_store
from agents.transactions import put,check
from gateway.identity import current_identity,can_access_record
from gateway.real_workflow import now,audit
from gateway.notifications import require_admin

router=APIRouter()


class BillingSettings(BaseModel):
    legal_name:str=Field(min_length=2,max_length=200)
    address:str=Field(min_length=5,max_length=1000)
    tax_id:str=Field(default='',max_length=100)
    currency:str=Field(default='INR',pattern=r'^[A-Z]{3}$')
    invoice_prefix:str=Field(default='INV',pattern=r'^[A-Z0-9-]{1,12}$')
    tax_label:str=Field(default='Tax',min_length=1,max_length=30)
    tax_percent:Decimal=Field(default=Decimal(0),ge=0,le=100,max_digits=7,decimal_places=4)
    payment_details:str=Field(default='',max_length=1000)


@router.get('/api/settings/billing')
def billing_settings():
    identity=require_admin()
    return get_store().get_doc('billing_settings',identity['tenant_id'])


@router.put('/api/settings/billing')
def save_billing(data:BillingSettings):
    identity=require_admin();store=get_store();old=store.get_doc('billing_settings',identity['tenant_id'])
    if data.invoice_prefix=='CN': raise HTTPException(422,'CN is reserved for credit notes')
    if old and old.get('invoice_prefix')!=data.invoice_prefix and store.query_docs('invoices',{'tenant_id':identity['tenant_id'],'status':'issued'}): raise HTTPException(409,'The invoice series cannot change after issuance')
    store.set_doc('billing_settings',identity['tenant_id'],{**data.model_dump(mode='json'),'updated_by':identity['uid']})
    return {'saved':True}


class InvoiceLine(BaseModel):
    description:str=Field(min_length=1,max_length=500)
    quantity:Decimal=Field(gt=0,le=Decimal('1000000000'),max_digits=15,decimal_places=4)
    unit:str=Field(default='service',min_length=1,max_length=40)
    unit_price:Decimal=Field(ge=0,le=Decimal('1000000000000'),max_digits=17,decimal_places=4)
    @field_validator('quantity','unit_price',mode='before')
    @classmethod
    def no_boolean(cls,value):
        if isinstance(value,bool): raise ValueError('A numeric amount is required')
        return value


class InvoiceDraft(BaseModel):
    request_id:str=Field(min_length=8,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
    buyer_name:str=Field(min_length=2,max_length=200)
    buyer_address:str=Field(min_length=5,max_length=1000)
    buyer_tax_id:str=Field(default='',max_length=100)
    lines:list[InvoiceLine]=Field(min_length=1,max_length=100)


def authorized_task(task_id):
    identity=current_identity.get();store=get_store();task=store.get_doc('tasks',task_id)
    if not identity or identity['access_role'] not in {'owner','admin','manager'}: raise HTTPException(403,'Manager access required')
    if not task or task['tenant_id']!=identity['tenant_id'] or not can_access_record(identity,task): raise HTTPException(404,'Delivery not found')
    return task


@router.get('/api/tasks/{task_id}/invoices')
def list_invoices(task_id:str):
    authorized_task(task_id)
    return get_store().query_docs('invoices',{'task_id':task_id})


@router.post('/api/tasks/{task_id}/invoices')
def create_invoice(task_id:str,data:InvoiceDraft):
    task=authorized_task(task_id);store=get_store()
    if task['status']!='done': raise HTTPException(409,'Complete the delivery and manager approval before billing')
    seller=store.get_doc('billing_settings',task['tenant_id'])
    if not seller: raise HTTPException(409,'An administrator must configure the issuing business first')
    digest=hashlib.sha256(json.dumps(data.model_dump(mode='json'),sort_keys=True).encode()).hexdigest()
    identifier='inv-'+hashlib.sha256((task['tenant_id']+':'+task_id+':'+data.request_id).encode()).hexdigest()[:32]
    existing=store.get_doc('invoices',identifier)
    if existing:
        if existing['request_digest']!=digest: raise HTTPException(409,'This request ID was already used for different invoice details')
        return existing
    lines=[];subtotal=Decimal(0)
    for line in data.lines:
        total=(line.quantity*line.unit_price).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
        subtotal+=total;lines.append({**line.model_dump(mode='json'),'amount':str(total)})
    tax=(subtotal*Decimal(seller['tax_percent'])/100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
    if subtotal+tax>Decimal('1000000000000'): raise HTTPException(422,'Invoice total exceeds the supported limit')
    record={'id':identifier,'tenant_id':task['tenant_id'],'task_id':task_id,'created_by':task.get('created_by'),'prepared_by':current_identity.get()['uid'],'source_plan_version':task['plan']['version'],'status':'draft','kind':'invoice','request_digest':digest,'seller':seller,'buyer':{'name':data.buyer_name,'address':data.buyer_address,'tax_id':data.buyer_tax_id},'lines':lines,'subtotal':str(subtotal),'tax_amount':str(tax),'total':str(subtotal+tax),'currency':seller['currency'],'created_at':now(),'pdf_url':f'/api/tasks/{task_id}/invoices/{identifier}.pdf'}
    if not store.atomic_commit([put('invoices',identifier,record),audit(task,'invoice.drafted',{'invoice_id':identifier})],[check('invoices',identifier,None),check('tasks',task_id,{'status':'done','plan.version':task['plan']['version']})]): raise HTTPException(409,'Delivery or invoice changed; refresh before continuing')
    return record


class Transition(BaseModel):
    action:str=Field(pattern=r'^(issue|cancel|credit)$')
    reason:str=Field(default='',max_length=500)


@router.post('/api/tasks/{task_id}/invoices/{invoice_id}')
def transition_invoice(task_id:str,invoice_id:str,data:Transition):
    task=authorized_task(task_id);store=get_store();record=store.get_doc('invoices',invoice_id)
    if not record or record['task_id']!=task_id: raise HTTPException(404,'Invoice not found')
    if data.action=='cancel':
        if record['status']!='draft': raise HTTPException(409,'Issued invoices require a credit note')
        updated={**record,'status':'cancelled'};writes=[put('invoices',invoice_id,updated)];checks=[check('invoices',invoice_id,{'status':'draft'})]
    else:
        if data.action=='issue' and (record['status']!='draft' or task['status']!='done'): raise HTTPException(409,'Only an unissued draft for a completed delivery can be issued')
        if data.action=='credit' and (record['status']!='issued' or record['kind']!='invoice' or not data.reason.strip()): raise HTTPException(409,'Supply a reason to credit an issued invoice')
        kind='credit_note' if data.action=='credit' else 'invoice'
        counter_id=task['tenant_id']+':'+kind;counter=store.get_doc('invoice_counters',counter_id)
        serial=(counter or {}).get('value',0)+1
        prefix='CN' if kind=='credit_note' else record['seller']['invoice_prefix']
        number=f'{prefix}-{serial:06d}'
        identifier='credit-'+invoice_id if kind=='credit_note' else invoice_id
        updated={**record,'id':identifier,'kind':kind,'status':'issued','number':number,'issued_at':now(),'issued_by':current_identity.get()['uid'],'pdf_url':f'/api/tasks/{task_id}/invoices/{identifier}.pdf'}
        writes=[put('invoice_counters',counter_id,{'value':serial}),put('invoices',identifier,updated)]
        writes.append(put('tasks',task_id,{**task,'billing_revision':task.get('billing_revision',0)+1}))
        checks=[check('invoices',invoice_id,{'status':record['status']}),check('invoice_counters',counter_id,{'value':serial-1} if counter else None)]
        checks.append(check('tasks',task_id,{'status':task['status'],'billing_revision':task.get('billing_revision')}))
        if kind=='credit_note':
            updated.update(original_invoice=record['number'],credit_reason=data.reason)
            writes[1]=put('invoices',identifier,updated)
            writes.append(put('invoices',invoice_id,{**record,'status':'credited','credit_note_id':identifier}))
            checks.append(check('invoices',identifier,None))
        else: checks.append(check('tasks',task_id,{'status':'done','plan.version':record['source_plan_version']}))
    writes.append(audit(task,'invoice.'+data.action,{'invoice_id':invoice_id,'reason':data.reason,'actor':current_identity.get()['uid']}))
    if data.action in {'issue','credit'}:
        from gateway.notifications import event_writes
        writes.extend(event_writes(task,'credit_issued' if data.action=='credit' else 'invoice_issued',manager=True,invoice_id=updated['id']))
    if not store.atomic_commit(writes,checks): raise HTTPException(409,'Invoice changed concurrently. Refresh and retry.')
    return updated


def render_invoice(record):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
    from xml.sax.saxutils import escape
    styles=getSampleStyleSheet()
    from gateway.delivery_documents import document_styles
    p,heading,section=document_styles()
    output=BytesIO();doc=SimpleDocTemplate(output,pagesize=A4,leftMargin=40,rightMargin=40,topMargin=40,bottomMargin=40)
    seller=record['seller'];buyer=record['buyer']
    title=('CREDIT NOTE' if record['kind']=='credit_note' else 'INVOICE')+(' - DRAFT' if record['status']=='draft' else '')
    story=[Paragraph(title,styles['Title']),p(seller['legal_name']),p(seller['address']),p('Tax ID: '+(seller.get('tax_id') or 'Not provided')),Spacer(1,16),p('Number: '+record.get('number','Not issued')),p('Date: '+record.get('issued_at',record['created_at'])[:10]),p('Delivery: '+record['task_id']),Spacer(1,16),p('Bill to: '+buyer['name']),p(buyer['address']),p('Buyer tax ID: '+(buyer.get('tax_id') or 'Not provided')),Spacer(1,18)]
    rows=[[p(value) for value in ['Description','Qty / unit','Unit price','Amount']]]
    rows.extend([[p(line['description']),p(line['quantity']+' '+line['unit']),p(line['unit_price']),p(line['amount'])] for line in record['lines']])
    table=Table(rows,colWidths=[245,90,80,100],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eeeeee')),('GRID',(0,0),(-1,-1),.4,colors.HexColor('#cccccc')),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9)]))
    story.extend([table,Spacer(1,18),p('Subtotal: '+record['currency']+' '+record['subtotal']),p(seller['tax_label']+' ('+seller['tax_percent']+'%): '+record['tax_amount']),p('Total: '+record['currency']+' '+record['total']),Spacer(1,18),p(seller.get('payment_details') or '')])
    if record.get('original_invoice'): story.extend([p('Full credit against: '+record['original_invoice']),p(record['credit_reason'])])
    story.append(p('Status: '+record['status']+'. Charges entered and authorized by the issuing organization.'))
    doc.build(story);return output.getvalue()


@router.get('/api/tasks/{task_id}/invoices/{invoice_id}.pdf')
def invoice_pdf(task_id:str,invoice_id:str):
    authorized_task(task_id);record=get_store().get_doc('invoices',invoice_id)
    if not record or record['task_id']!=task_id: raise HTTPException(404,'Invoice not found')
    return Response(render_invoice(record),media_type='application/pdf',headers={'Cache-Control':'private, no-store','Content-Disposition':f'attachment; filename="{record.get("number",record["id"])}.pdf"'})
