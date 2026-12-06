"""Actual local Gemini/ERP acceptance in a new isolated demo. Never sends external messages."""
import argparse
import json
import time
import uuid
from pathlib import Path
import httpx


def main(args):
    client=httpx.Client(base_url=args.base_url,timeout=180)
    output=Path('artifacts/receiving-e2e');output.mkdir(parents=True,exist_ok=True)
    def request(method,path,slot=3,**kwargs):
        response=client.request(method,path,headers={'X-Bolo-Demo':'1','X-Bolo-Slot':str(slot)},**kwargs)
        assert response.is_success,(path,response.status_code,response.text[:500])
        return response
    opened=request('POST','/api/demo-sandbox')
    assert request('GET','/api/deliveries').json()==[]
    with args.source.open('rb') as stream:
        source=request('POST','/api/challan/upload?session_id=receiving-qa&language=English',1,files={'file':(args.source.name,stream,'application/pdf' if args.source.suffix.lower()=='.pdf' else 'image/png')}).json()
    assert source.get('is_valid_document'),source
    print('PASS: actual Gemini source extraction',flush=True)
    arrival=request('POST','/api/arrivals',1,json={'document_id':source['analysis_id']}).json()
    preview=request('POST','/api/tasks',2,json={'session_id':'receiving-qa-'+uuid.uuid4().hex,'utterance_summary':'Isolated QA receiving scenario; no external messaging.','cartons_received':args.received,'cartons_damaged':args.damaged,'arrival_id':arrival['id'],'operational_details':{'seal_status':'intact'},'language':'English'}).json()
    tid=preview['task_id'];base='/api/deliveries/'+tid
    confirmed=request('POST',f'/api/tasks/{tid}/confirm',2,json={'decision':'yes','plan_version':preview['read_back']['plan_version']}).json()
    if confirmed.get('status')=='awaiting_approval':
        approval=next(a for a in request('GET','/api/approvals').json() if a['task_id']==tid)
        request('POST',f"/api/approvals/{approval['id']}/decision",json={'decision':'approved','reason':'Isolated acceptance scenario reviewed'})
    def detail(): return request('GET',base).json()
    def action(name,data=None):
        case=detail()
        return request('POST',base+'/actions',json={'revision':case['revision'],'action':name,'data':data or {}}).json()
    deadline=time.monotonic()+120
    while time.monotonic()<deadline:
        case=detail()
        if case['erp'].get('status') in {'posted','failed','posted_unverified'}: break
        time.sleep(1)
    assert case['erp'].get('status')=='posted',case['erp']
    print('PASS: approval -> real browser ERP receipt',flush=True)
    action('disposition',{'accepted':args.received-args.damaged,'held':args.damaged,'rejected':0,'reason':'QA inspection: damaged cartons held'})
    assert detail()['inventory_sync']['status']=='synced',detail()['inventory_sync']
    for kind in ('grn','pod','discrepancy','claim'):
        content=request('GET',base+f'/documents/{kind}.pdf').content
        assert content.startswith(b'%PDF')
        (output/(kind+'.pdf')).write_bytes(content)
    (output/'packet.zip').write_bytes(request('GET',base+'/packet.zip').content)
    print('PASS: stock disposition verified in actual ERP; standard document packet downloaded',flush=True)
    for claim in detail()['claims']:
        # Exercise follow-up without inventing a payment or sending outside this sandbox.
        action('review_claim',{'claim_id':claim['id'],'against':'other','party':'Isolated QA review','amount':claim['proposed_amount'],'reason':'QA workflow only; no real liability asserted'})
        action('claim_event',{'claim_id':claim['id'],'event':'waived','reason':'Isolated acceptance run; no recovery pursued'})
    pod=detail()['pod']
    request('POST',f"/api/pods/{pod['id']}/acknowledge",1,json={'decision':'disputed','note':'QA dispute: confirm condition remarks'})
    assert detail()['pod']['status']=='disputed'
    action('resolve_dispute',{'resolution':'request_reacknowledgment','reason':'QA dispute checked; driver requested to acknowledge again','remarks':f"{args.received} received, {args.damaged} damaged; source quantity {source.get('invoice_qty')}."})
    request('POST',f"/api/pods/{pod['id']}/acknowledge",1,json={'decision':'accepted'})
    assert detail()['pod']['status']=='accepted'
    action('disposition',{'accepted':args.received-args.damaged,'held':0,'rejected':args.damaged,'reason':'QA final inspection: damaged cartons rejected'})
    assert detail()['inventory_sync']['status']=='synced'
    closed=action('close')
    assert closed['closed_at'] and closed['progress']['operational']=='complete'
    erp=request('GET','/api/erp-view/inventory?bolo_demo=1&bolo_slot=3').text
    assert 'Inspection Hold' in erp and ':3001' not in erp
    (output/'case-summary.json').write_text(json.dumps({'task_id':tid,'invoice_no':source.get('invoice_no'),'received':args.received,'damaged':args.damaged,'closed_at':closed['closed_at'],'erp_receipt':closed['erp']['external_gr'],'external_messages_sent':0},indent=2),encoding='utf-8')
    # Private browser state permits UI QA of this same isolated case; never commit it.
    (output/'browser-state.json').write_text(json.dumps({'cookies':[{'name':c.name,'value':c.value,'domain':c.domain,'path':c.path,'expires':-1,'httpOnly':True,'secure':False,'sameSite':'Strict'} for c in client.cookies.jar],'origins':[]}),encoding='utf-8')
    print('PASS: driver dispute -> manager resolution -> reacknowledgment -> recovery waiver -> verified final stock -> closure',flush=True)
    print('No external messages sent. Evidence saved under artifacts/receiving-e2e.',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--received',type=int,required=True)
    parser.add_argument('--damaged',type=int,required=True)
    parser.add_argument('--base-url',default='http://127.0.0.1:8010')
    main(parser.parse_args())
