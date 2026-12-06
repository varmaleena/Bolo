"""Shared boxed A4 structure modelled on the supplied invoice/challan and lorry receipt."""
from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, KeepTogether
from gateway.delivery_documents import document_styles


def money_text(value,currency='INR'):
    from decimal import Decimal,InvalidOperation
    if value is None: return 'Not provided'
    try:
        number=Decimal(str(value))
        if not number.is_finite(): return 'Not provided'
        if currency!='INR': return f'{number:,.2f}'
        whole,fraction=f'{number:.2f}'.split('.')
        if len(whole)>3:
            prefix=whole[:-3];groups=[]
            while prefix: groups.insert(0,prefix[-2:]);prefix=prefix[:-2]
            whole=','.join([*groups,whole[-3:]])
        return whole+'.'+fraction
    except (ValueError,InvalidOperation): return 'Not provided'


def render_packet_document(snapshot,kind):
    from gateway.delivery_case import KINDS
    task=snapshot['task'];state=snapshot['case'];pod=snapshot.get('pod') or {};org=snapshot.get('organization') or {}
    source=task.get('source_document') or {};ent=task['entities'];route=ent.get('arrival') or {};stock=state['stock']
    p,_,_=document_styles(font_size=8.5,leading=11,space_after=0);output=BytesIO()
    document=SimpleDocTemplate(output,pagesize=A4,leftMargin=30,rightMargin=30,topMargin=28,bottomMargin=34)
    width=A4[0]-60
    title=ParagraphStyle('receiving-title',fontName='Helvetica-Bold',fontSize=18,leading=23,alignment=1,spaceAfter=9)
    subtitle=ParagraphStyle('receiving-subtitle',fontName='Helvetica',fontSize=9,leading=13,alignment=1,spaceAfter=12)
    padding=4 if kind in {'claim','discrepancy'} else 5
    def table(rows,widths=None,header=False):
        rows=[[p(v) for v in row] for row in rows]
        t=Table(rows,colWidths=widths,repeatRows=1 if header else 0,hAlign='LEFT')
        rules=[('GRID',(0,0),(-1,-1),.7,colors.black),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),padding),('BOTTOMPADDING',(0,0),(-1,-1),padding)]
        if header: rules.append(('BACKGROUND',(0,0),(-1,0),colors.HexColor('#ededed')))
        t.setStyle(TableStyle(rules));return t
    def block(label): return Paragraph(label,ParagraphStyle('block',fontName='Helvetica-Bold',fontSize=12,leading=16,spaceBefore=7 if kind in {'claim','discrepancy'} else 11,spaceAfter=4 if kind in {'claim','discrepancy'} else 6))
    final=task['status']=='done'
    draft=kind=='claim' and any(c['status']=='draft' for c in state['claims'])
    caption='CLAIM / RECOVERY RECORD - CLOSED' if kind=='claim' and state['claims'] and all(c['status'] in {'settled','waived'} for c in state['claims']) else KINDS[kind]+(' — DRAFT' if draft or not final else '')
    story=[Paragraph(caption,title),
        Paragraph('Receiving record derived from the uploaded source. Original supplier tax invoice is retained separately.',subtitle)]
    story.append(table([
        [f"Receiving organization: {org.get('name') or source.get('buyer') or 'Not provided'}",f"Document: {kind.upper()}-{task['task_id'].removeprefix('task-').upper()}"],
        [f"Supplier: {ent.get('supplier')}",f"Revision: {state.get('revision',0)} | Date: {snapshot['generated_at'][:10]}"],
        [f"Supplier address: {source.get('supplier_address') or 'Not provided'}",f"Original invoice: {source.get('invoice_no') or 'Not provided'}"],
        [f"Supplier GSTIN: {source.get('supplier_gstin') or 'Not provided'}",f"PO: {ent.get('po_ref') or source.get('po_ref') or 'Not provided'} | Challan: {source.get('challan_no') or 'Not provided'}"],
    ],[width*.59,width*.41]))
    story += [Spacer(1,7),table([[f"Receive / ship to: {source.get('buyer') or org.get('name') or 'Not provided'}"],
        [f"Address: {source.get('buyer_address') or source.get('location') or 'Not provided'} | GSTIN: {source.get('buyer_gstin') or 'Not provided'}"]],[width])]
    story.append(block('GOODS AND RECEIVING DETAILS'))
    items=source.get('items') or [{'description':'Source goods','qty':source.get('invoice_qty'),'unit':'Cartons','unit_price':task.get('unit_price')}]
    actual_items=ent.get('items') or []
    rows=[['#','Description','Source qty','Received','Damaged','Unit value']]
    for index,item in enumerate(items):
        actual=next((row for row in actual_items if row.get('line_index')==index),None)
        received=actual.get('received') if actual else ent['cartons_received'] if len(items)==1 else 'See confirmed lines'
        damaged=actual.get('damaged') if actual else ent['cartons_damaged'] if len(items)==1 else 'See confirmed lines'
        rows.append([index+1,item.get('description'),str(item.get('qty',item.get('quantity','—')))+' '+str(item.get('unit') or ''),received,damaged,money_text(item.get('unit_price'),source.get('currency'))])
    story.append(table(rows,[25,width-270,65,55,55,70],True))
    expected=route.get('lr_packages',source.get('invoice_qty'))
    short=max(0,expected-ent['cartons_received']) if isinstance(expected,(int,float)) else 'Not established'
    story += [Spacer(1,7),table([
        ['Expected',expected,'Received',ent['cartons_received'],'Short',short],
        ['Accepted',stock['accepted'],'Inspection hold',stock['held'],'Rejected',stock['rejected']],
    ],[65,width/3-65,76,width/3-76,65,width/3-65]),p('Disposition: '+('Confirmed by manager' if stock.get('confirmed') else 'Proposed — manager confirmation required'))]
    story += [Spacer(1,6),table([['Original source currency',source.get('currency') or task.get('currency'),'Original taxable value',money_text(source.get('subtotal'),source.get('currency'))],['Original tax',money_text(source.get('tax_amount'),source.get('currency')),'Original invoice total',money_text(source.get('total_amount'),source.get('currency'))]],[95,width/2-95,110,width/2-110])]
    if kind in {'claim','discrepancy'}:
        rows=[['Exception','Qty','Responsible party','Claim amount','State']]
        for claim in state['claims']:
            value=money_text(claim.get('amount') if claim.get('amount') is not None else claim.get('proposed_amount'),claim.get('currency'))
            if claim.get('amount') is None: value+=' (proposed)'
            rows.append([claim['kind'],claim['quantity'],f"{claim.get('party') or 'Not assigned'} ({claim.get('against','unassigned')})",f"{claim.get('currency') or ''} {value}",claim['status'].replace('_',' ')])
        if len(rows)==1: rows.append(['No discrepancy recorded','—','—','—','—'])
        story += [block('DISCREPANCIES / COMMERCIAL RECOVERY'),table(rows,[70,35,width-265,90,70],True),p('Proposed values do not establish liability, tax adjustment, payment or claim submission. The manager records the responsible party and basis separately.')]
    story += [block('LORRY RECEIPT / TRANSPORT REFERENCES'),table([
        ['Transporter',route.get('transporter') or source.get('transporter'),'LR / Bilty',route.get('lr_no') or source.get('lr_no')],
        ['Vehicle',route.get('vehicle_no') or source.get('vehicle_no'),'Seal',source.get('seal_no')],
        ['From / To',str(source.get('origin') or 'Not provided')+' to '+str(source.get('destination') or 'Not provided'),'Freight',source.get('freight_terms')],
        ['E-way bill',source.get('eway_bill_no'),'Valid until',source.get('eway_bill_valid_until')],
    ],[75,width/2-75,75,width/2-75])]
    story += [block('RECEIVER’S REMARKS'),p(pod.get('remarks') or route.get('remarks') or 'Actual received quantities and condition shown above.'),p(stock.get('reason') or 'No final stock-disposition decision recorded.')]
    if pod.get('driver_note'): story.append(p('Driver objection: '+pod['driver_note']))
    if pod.get('resolution'): story.append(p('Manager dispute resolution: '+pod['resolution']['reason']))
    approval=get_store_approval(task)
    erp=task.get('erp_post') or {}
    erp_reference=(str(erp['external_gr'])+(' (verified)' if erp.get('status')=='posted' else ' (verification pending)')) if erp.get('external_gr') else 'Pending verification'
    signature=[['Receiving / manager record','Driver acknowledgment'],
        [f"{approval.get('approver') or 'Approval recorded in delivery audit' if final else 'Pending approval'}",f"{pod.get('driver_name') or 'Not recorded'} | {pod.get('status','Not linked').replace('_',' ')}"],
        [f"Company ERP receipt: {erp_reference}",f"Acknowledged: {pod.get('acknowledged_at') or 'Pending'}"]]
    story += [Spacer(1,14),KeepTogether([table(signature,[width/2,width/2]),Spacer(1,5),p('Electronic actions are audit records; handwritten signatures are not fabricated. This document does not reissue the supplier invoice.')])]
    def footer(canvas,doc):
        canvas.setFont('Helvetica',7)
        canvas.drawString(30,18,f"{task['task_id']} | revision {state.get('revision',0)} | {kind.upper()} | page {doc.page}")
    document.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()


def get_store_approval(task):
    # Approval identity is a snapshot field when available, not a handwritten signature.
    return task.get('approval_record') or {}


def render_billing_document(record):
    """Issued billing remains immutable and uses the same boxed document grammar."""
    from gateway.delivery_documents import document_styles
    p,heading,section=document_styles();output=BytesIO();width=A4[0]-60
    doc=SimpleDocTemplate(output,pagesize=A4,leftMargin=30,rightMargin=30,topMargin=30,bottomMargin=35)
    def box(rows,widths):
        t=Table([[p(v) for v in row] for row in rows],colWidths=widths,repeatRows=1)
        t.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.7,colors.black),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9)]));return t
    seller=record['seller'];buyer=record['buyer']
    title=('CREDIT NOTE' if record['kind']=='credit_note' else 'SERVICE INVOICE')+(' — DRAFT' if record['status']=='draft' else '')
    story=[Paragraph(title,heading),p('Sandbox demonstration document - not a tax filing') if record.get('demo_sandbox') else Spacer(1,1),box([[seller['legal_name'],f"Number: {record.get('number') or 'Unissued draft'}"],[seller['address'],f"Date: {record.get('issued_at',record['created_at'])[:10]}"],[f"GSTIN / Tax ID: {seller.get('tax_id') or 'Not provided'}",f"Delivery: {record['task_id']}"]],[width*.6,width*.4]),Spacer(1,10),box([[f"Bill to: {buyer['name']}"],[buyer['address']],[f"GSTIN / Tax ID: {buyer.get('tax_id') or 'Not provided'}"]],[width]),Spacer(1,12)]
    rows=[['#','Description','Qty','Unit','Rate','Amount']]
    for i,line in enumerate(record['lines']): rows.append([i+1,line['description'],line['quantity'],line['unit'],line['unit_price'],line.get('amount',line.get('subtotal'))])
    story += [box(rows,[25,width-265,50,55,65,70]),Spacer(1,10),box([['Subtotal',record['subtotal']],[seller.get('tax_label','Tax'),record['tax_amount']],['Total '+record['currency'],record['total']]],[width*.7,width*.3])]
    reference=record.get('transport_reference') or {}
    if reference:
        story += [Paragraph('LORRY RECEIPT / SERVICE REFERENCES',section),box([['Original goods invoice',reference.get('invoice_no'),'PO / challan',str(reference.get('po_ref') or 'Not provided')+' / '+str(reference.get('challan_no') or 'Not provided')],['LR / Bilty',reference.get('lr_no'),'Vehicle',reference.get('vehicle_no')],['Packages',reference.get('packages'),'Seal',reference.get('seal_no')],['From / To',str(reference.get('origin') or 'Not provided')+' to '+str(reference.get('destination') or 'Not provided'),'Freight',reference.get('freight_terms')]],[90,width/2-90,90,width/2-90])]
    if record.get('original_invoice'): story.append(p('Original invoice: '+record['original_invoice']))
    if record.get('credit_reason'): story.append(p('Credit reason: '+record['credit_reason']))
    story += [Spacer(1,18),p('Payment details: '+(seller.get('payment_details') or 'Not provided')),p('For '+seller['legal_name']),Spacer(1,20),p('Authorized signatory: ________________________')]
    doc.build(story);return output.getvalue()
