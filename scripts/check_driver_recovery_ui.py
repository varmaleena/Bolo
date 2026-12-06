import asyncio,json
from playwright.async_api import async_playwright
async def check(browser,status,expected):
 context=await browser.new_context()
 profile={'user':{'uid':'driver','name':'Ramesh'},'tenant_id':'ui-driver','organization':{'id':'ui-driver','name':'QA organization'},'memberships':[{'uid':'driver','tenant_id':'ui-driver','name':'Ramesh','access_role':'employee','job_role':'Driver','language':'English','status':'active'}]}
 async def api(route):
  path=route.request.url.split('5173')[-1].split('?')[0]
  values={'/api/identity/me':profile,'/api/identity/config':{'enabled':True,'configured':True},'/api/runtime':{'demo_data_allowed':False},'/api/arrivals':[] if status=='none' else [{'id':'arrival-qa','status':status,'vehicle_no':'TS09 UB 4521','lr_no':'4521','supplier':'QA supplier','packages':30,'flags':[],'document_id':'existing-document'}],'/api/role-config':{'role':'Driver','language':'English','ask_doc':'Please upload the document.','ask_work':'Provide gate details.','ask_photo_damaged':'Photograph damage.','ask_photo_ok':'Photograph goods.','unit_label':'Packages'}}
  await route.fulfill(status=200,content_type='application/json',body=json.dumps(values.get(path,[])))
 await context.route('**/api/**',api)
 received=[];ready=asyncio.Event()
 async def socket(ws):
  if '/ws/agent' not in ws.url: await ws.close();return
  def message(raw):
   data=json.loads(raw)
   if data.get('type')=='context':received.append(data.get('text',''));ready.set()
  ws.on_message(message);ws.send(json.dumps({'type':'agent_ready'}))
 await context.route_web_socket('**/ws/**',socket)
 page=await context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 await page.goto('http://127.0.0.1:5173/worker?embed=1&demo_role=driver&demo=1')
 try: await asyncio.wait_for(ready.wait(),10)
 except Exception:
  print('BROWSER_ERRORS',errors);print((await page.locator('body').inner_text())[:1500]);raise
 assert any(expected in text for text in received),(status,received,errors)
 assert all('please upload' not in text.lower() for text in received),(status,received)
 assert not errors,errors
 print('PASS: actual UI sends saved '+status+' greeting, not another upload request')
 await context.close()
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch()
  for status,text in [('none','How can I help you?'),('at_dock','Your gate entry is saved'),('disputed','awaiting manager review'),('gated_out','previous trip is complete')]: await check(browser,status,text)
  await browser.close()
asyncio.run(main())
