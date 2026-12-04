"""Browser-only fixtures: no authentication bypass or records in the real server."""
import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright

ROOT=Path(__file__).resolve().parents[1]/'artifacts'/'ui-flow-qa'


async def scenario(browser,language,width):
    context=await browser.new_context(viewport={'width':width,'height':1000})
    name={'हिंदी':'Hindi','తెలుగు':'Telugu'}[language]
    profile={'user':{'uid':'ui-fixture','name':'Ramesh'},'tenant_id':'fixture-org','organization':{'id':'fixture-org','name':'Receiving Company'},'remember_device':False,'memberships':[{'uid':'ui-fixture','tenant_id':'fixture-org','name':'Ramesh','access_role':'employee','job_role':'Lorry Unloading','language':language,'status':'active'}]}
    async def route(request):
        path=request.request.url.split('5173')[-1].split('?')[0]
        data={
         '/api/identity/config':{'enabled':True,'configured':True},
         '/api/identity/me':profile,
         '/api/orgs/lookup':[profile['organization']],
         '/api/runtime':{'demo_data_allowed':False},
         '/api/role-config':{'ask_doc':'','ask_work':'','ask_photo_damaged':'','ask_photo_ok':'','unit_label':''},
        }.get(path,[])
        await request.fulfill(status=200,content_type='application/json',body=json.dumps(data))
    await context.route('**/api/**',route)
    await context.route_web_socket('**/ws/**',lambda socket:socket.close())
    await context.add_init_script("navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('Denied for isolated UI check','NotAllowedError'));")
    await context.add_init_script("""() => {}""")
    await context.add_init_script("""sessionStorage.setItem('bolo.live.v1.ui-fixture.fixture-org.workerView',JSON.stringify({at:Date.now(),value:'onboard'}));sessionStorage.setItem('bolo.live.v1.ui-fixture.fixture-org.language',JSON.stringify({at:Date.now(),value:'English'}));sessionStorage.setItem('bolo.live.v1.ui-fixture.fixture-org.workerName',JSON.stringify({at:Date.now(),value:'Old name'}));""")
    page=await context.new_page();errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    await page.goto('http://127.0.0.1:5173/worker')
    await page.locator('.worker-progress').wait_for()
    assert await page.locator('.voice-setup').count()==0,'An onboarded worker was sent through setup'
    assert 'Old name' not in await page.locator('body').inner_text()
    await page.locator('.iphone-subheader').get_by_text('Ramesh',exact=False).wait_for()
    expected='कर्मचारी' if language=='हिंदी' else 'ఉద్యోగి'
    if width<761: await page.locator('.screen-menu').click()
    await page.locator('.screen-sidebar .screen-link',has_text=expected).wait_for(state='visible')
    assert not await page.locator('.screen-sidebar').get_by_text('Sign out',exact=True).count()
    assert not await page.locator('.screen-sidebar').get_by_text('Lorry Unloading',exact=True).count()
    assert await page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Page overflows horizontally'
    box=await page.locator('.screen-sidebar').bounding_box()
    assert box and 220<=box['width']<=320,box
    ROOT.mkdir(parents=True,exist_ok=True)
    await page.screenshot(path=str(ROOT/f'{name}-{width}.png'),full_page=True)
    if width<761:
        await page.locator('.screen-close').click()
        await page.screenshot(path=str(ROOT/f'{name}-{width}-workspace.png'),full_page=True)
        if language=='हिंदी':
            await page.locator('.worker-empty button').click()
            await page.locator('.microphone-help').wait_for()
            assert 'ब्राउज़र' in await page.locator('.microphone-help').inner_text()
    if width==1440 and language=='हिंदी':
        await page.locator('.account-language select').select_option('తెలుగు')
        await page.locator('.screen-sidebar .screen-link',has_text='ఉద్యోగి').wait_for()
        await page.get_by_role('heading',name='మీ తదుపరి డెలివరీ ప్రారంభించండి').wait_for()
        assert await page.locator('.voice-setup').count()==0
        await page.evaluate("""() => {
          const save=(key,value)=>sessionStorage.setItem('bolo.live.v1.ui-fixture.fixture-org.'+key,JSON.stringify({at:Date.now(),value}));
          save('activeTaskId','fixture-task');
          save('pendingConfirm',{plan_version:1,supplier:'Fixture supplier',po_ref:'Reference',received:10,damaged:0,claim_inr:0,sentence:'Confirmed fixture details'});
        }""")
        await page.reload()
        await page.locator('.worker-empty').wait_for()
        assert 'Confirmed fixture details' not in await page.locator('body').inner_text()
        assert await page.locator('.worker-phone-stage').count()==1
        assert await page.locator('.onboard-wrap').count()==0
        await page.screenshot(path=str(ROOT/'Hindi-fresh-delivery.png'),full_page=True)
        await page.evaluate("""() => {
          const save=(key,value)=>sessionStorage.setItem('bolo.live.v1.ui-fixture.fixture-org.'+key,JSON.stringify({at:Date.now(),value}));
          save('pendingConfirm',null);
          save('generatedReceipt',{gr_number:'FIXTURE-GR',supplier:'Fixture supplier',received:10,damaged:0,claim_inr:0,status:'Completed',sent_via:''});
        }""")
        await page.reload()
        await page.locator('.worker-empty').wait_for()
        assert 'FIXTURE-GR' not in await page.locator('body').inner_text()
        assert await page.locator('.worker-phone-stage').count()==1
        assert await page.locator('.onboard-wrap').count()==0
    assert not errors,errors
    print(f'PASS {name}: {width}px; profile restored; sidebar {box["width"]}px; no mixed account labels',flush=True)
    await context.close()


async def main():
    async with async_playwright() as playwright:
        browser=await playwright.chromium.launch(headless=True)
        try:
            for language in ('हिंदी','తెలుగు'):
                for width in (1440,390): await scenario(browser,language,width)
            for role in ('manager','owner'): await management_scenario(browser,role)
            for width in (1440,390): await review_scenario(browser,width)
            await voice_state_scenario(browser)
        finally: await browser.close()


async def management_scenario(browser,role):
    context=await browser.new_context(viewport={'width':1440,'height':1000})
    profile={'user':{'uid':'manager-fixture','name':'Manager'},'tenant_id':'fixture-org','organization':{'id':'fixture-org','name':'Receiving Company'},'remember_device':False,'memberships':[{'uid':'manager-fixture','tenant_id':'fixture-org','name':'Manager','access_role':role,'job_role':'Warehouse Supervisor','language':'English','status':'active'}]}
    async def route(request):
        path=request.request.url.split('5173')[-1].split('?')[0]
        data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/identity/employees':{'employees':[],'invitations':[]},'/api/identity/job-roles':['Warehouse Supervisor'],'/api/orgs/lookup':[profile['organization']],'/api/settings/billing':None,'/api/settings/delivery':{'settings':{'email_enabled':False,'sheets_enabled':False,'whatsapp_enabled':False,'spreadsheet_id':''},'providers':{'email':False,'sheets':True,'whatsapp':False}}}.get(path,[])
        await request.fulfill(status=200,content_type='application/json',body=json.dumps(data))
    await context.route('**/api/**',route)
    await context.route_web_socket('**/ws/**',lambda socket:socket.close())
    page=await context.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
    await page.goto('http://127.0.0.1:5173/'+('manager' if role=='manager' else 'organization'))
    if role=='manager':
        await page.get_by_role('button',name='Approvals (0)',exact=True).wait_for()
        assert await page.get_by_role('heading',name='Delivery documents').count()==0
        await page.get_by_role('button',name='Documents & billing',exact=True).click()
        await page.get_by_role('heading',name='Delivery documents').wait_for()
    else:
        await page.get_by_role('button',name='People & access',exact=True).wait_for()
        await page.get_by_role('button',name='Business & billing',exact=True).click()
        await page.get_by_role('heading',name='Issuing business',exact=True).wait_for()
        assert await page.get_by_role('heading',name='Employees · 0').count()==0
        await page.get_by_role('button',name='Integrations',exact=True).click()
        await page.get_by_role('heading',name='Document delivery integrations',exact=True).wait_for()
    assert await page.locator('.screen-sidebar').get_by_role('link',name='Worker',exact=True).count()==0
    assert not errors,errors
    await page.screenshot(path=str(ROOT/f'{role}-1440.png'),full_page=True)
    print(f'PASS {role}: dedicated role navigation and separate task/settings sections',flush=True)
    await context.close()


async def review_scenario(browser,width):
    context=await browser.new_context(viewport={'width':width,'height':1000})
    profile={'user':{'uid':'review-manager','name':'Priya'},'tenant_id':'fixture-org','organization':{'id':'fixture-org','name':'Receiving Company'},'remember_device':False,'memberships':[{'uid':'review-manager','tenant_id':'fixture-org','name':'Priya','access_role':'manager','job_role':'Warehouse Supervisor','language':'English','status':'active'}]}
    approval={'id':'fixture-approval','task_id':'fixture-task','tenant_id':'fixture-org','plan_version':1,'status':'pending','payload':{'supplier':'Supplier delivery','po_ref':'PO-123','cartons_received':20,'cartons_damaged':3,'claim_value_inr':1500}}
    detail={'task_id':'fixture-task','status':'awaiting_approval','plan_version':1,'worker_name':'Ramesh','job_role':'Lorry Unloading','source_document':{'supplier':'Supplier delivery','invoice_qty':20,'image_url':'/api/uploads/fixture.pdf'},'actual':{'cartons_received':20,'cartons_damaged':3,'items':[{'description':'Stationery cartons','received':20,'damaged':3,'unit':'cartons','claim_amount':'1500.00'}]},'claim_amount':1500,'currency':'INR','damage_photo_url':'/api/uploads/fixture.png','reasons':['Damaged goods require manager review.'],'review_pdf_url':'/api/tasks/fixture-task/document.pdf'}
    decisions=[]
    async def route(request):
        path=request.request.url.split('5173')[-1].split('?')[0]
        if path=='/api/uploads/fixture.pdf/preview':
            await request.fulfill(content_type='image/png',body=(ROOT.parents[1]/'output/pdf/Bolo-Delivery-Challan.png').read_bytes());return
        if path=='/api/uploads/fixture.pdf':
            await request.fulfill(content_type='application/pdf',body=(ROOT.parents[1]/'output/pdf/Bolo-Delivery-Challan.pdf').read_bytes());return
        if path=='/api/uploads/fixture.png':
            await request.fulfill(content_type='image/png',body=(ROOT.parents[1]/'output/images/Bolo-Damaged-Cartons.png').read_bytes());return
        if path=='/api/approvals/fixture-approval/decision':
            decisions.append(request.request.post_data_json);approval['status']=decisions[-1]['decision'];await request.fulfill(content_type='application/json',body=json.dumps({'status':'done'}));return
        data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/orgs/lookup':[profile['organization']],'/api/approvals':[approval],'/api/tasks/fixture-task/review-context':detail,'/api/notifications/summary':{'total':0,'unread':0}}.get(path,[])
        await request.fulfill(content_type='application/json',body=json.dumps(data))
    await context.route('**/api/**',route);await context.route_web_socket('**/ws/**',lambda socket:socket.close())
    page=await context.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
    await page.goto('http://127.0.0.1:5173/manager')
    await page.locator('.approval-review-summary').click()
    await page.get_by_role('heading',name='Review this delivery').wait_for()
    await page.locator('.review-evidence-grid img').first.wait_for()
    await page.wait_for_function('Array.from(document.querySelectorAll(".review-evidence-grid img")).every(image=>image.complete && image.naturalWidth>0)')
    assert await page.locator('.review-reasons').get_by_text('Damaged goods require manager review.',exact=True).count()==1
    assert await page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    await page.screenshot(path=str(ROOT/f'manager-review-{width}.png'),full_page=True)
    if width==1440:
        await page.locator('.account-language select').select_option('हिंदी')
        await page.wait_for_function('document.querySelector(".review-context-heading h3") && /[\\u0900-\\u097f]/.test(document.querySelector(".review-context-heading h3").innerText)')
        assert await page.get_by_role('button',name='Approve delivery',exact=True).count()==0
        await page.locator('.account-language select').select_option('English')
        await page.get_by_role('button',name='Approve delivery',exact=True).wait_for()
    if width==390:
        await page.get_by_role('button',name='Reject',exact=True).click()
        await page.get_by_label('Reason for rejection').fill('Please verify damaged quantity against evidence')
        await page.get_by_role('button',name='Confirm rejection',exact=True).click()
    else: await page.get_by_role('button',name='Approve delivery',exact=True).click()
    await page.wait_for_function('document.querySelectorAll(".approval-review").length===0')
    assert decisions and decisions[0]['decision']==('rejected' if width==390 else 'approved')
    if width==390: assert decisions[0]['reason']=='Please verify damaged quantity against evidence'
    assert not errors,errors
    print(f'PASS manager review {width}px: source, evidence, actual facts and explicit decision',flush=True)
    await context.close()


async def voice_state_scenario(browser):
    context=await browser.new_context(viewport={'width':1440,'height':1000})
    profile={'user':{'uid':'voice-ui-fixture','name':'Ramesh'},'tenant_id':'fixture-org','organization':{'id':'fixture-org','name':'Receiving Company'},'remember_device':False,'memberships':[{'uid':'voice-ui-fixture','tenant_id':'fixture-org','name':'Ramesh','access_role':'employee','job_role':'Lorry Unloading','language':'हिंदी','status':'active'}]}
    async def route(request):
        path=request.request.url.split('5173')[-1].split('?')[0]
        data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/orgs/lookup':[profile['organization']],'/api/notifications/summary':{'unread':0,'total':0}}.get(path,[])
        await request.fulfill(content_type='application/json',body=json.dumps(data))
    connections=[];sent=[]
    def socket_route(socket):
        if '/ws/agent?' not in socket.url: return
        connections.append(socket)
        socket.on_message(lambda message:sent.append(json.loads(message)))
        socket.send(json.dumps({'type':'agent_ready'}))
    await context.route('**/api/**',route);await context.route_web_socket('**/ws/**',socket_route)
    page=await context.new_page();await page.goto('http://127.0.0.1:5173/worker')
    await page.locator('.voice-status-line[data-voice-state="paused"]').wait_for()
    field=page.locator('.wispr-input')
    await field.fill('Which document should I upload?');await field.press('Enter')
    await page.locator('.voice-status-line[data-voice-state="thinking"]').wait_for()
    socket=connections[-1]
    socket.send(json.dumps({'type':'output_transcript','text':'चालान अपलोड करें।'}));socket.send(json.dumps({'type':'turn_complete'}))
    await page.locator('.voice-status-line[data-voice-state="paused"]').wait_for()
    socket.send(json.dumps({'type':'reconnecting'}))
    await page.locator('.voice-status-line[data-voice-state="disconnected"]').wait_for()
    await field.fill('Keep this unsent draft');await field.press('Enter')
    assert await field.input_value()=='Keep this unsent draft'
    assert not any(message.get('text')=='Keep this unsent draft' for message in sent)
    assert 'चालान अपलोड करें।' in await page.locator('.iphone-chat').inner_text()
    socket.send(json.dumps({'type':'agent_ready','resumed':True}))
    await page.locator('.voice-status-line[data-voice-state="paused"]').wait_for()
    assert await field.input_value()=='Keep this unsent draft'
    print('PASS voice states: thinking/paused/reconnecting, conversation retained, unsent draft preserved',flush=True)
    await context.close()


if __name__=='__main__': asyncio.run(main())
