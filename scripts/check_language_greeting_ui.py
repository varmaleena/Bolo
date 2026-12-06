"""Isolated voice transcript fixtures; no Gemini calls or business writes."""
import asyncio,json
from playwright.async_api import async_playwright
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch();context=await browser.new_context()
  member={'uid':'qa','tenant_id':'qa','name':'Ramesh','access_role':'employee','job_role':'Driver','language':'English','status':'active'}
  profile={'user':{'uid':'qa','name':'Ramesh'},'tenant_id':'qa','organization':{'id':'qa','name':'QA'},'memberships':[member]}
  async def api(route):
   path=route.request.url.split('8010')[-1].split('?')[0]
   data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/runtime':{'demo_data_allowed':False},'/api/role-config':{'ask_doc':'Upload document','ask_work':'Report actual delivery','ask_photo_damaged':'Photo','ask_photo_ok':'Photo','unit_label':'Cartons'}}.get(path,[])
   await route.fulfill(content_type='application/json',body=json.dumps(data))
  await context.route('**/api/**',api)
  async def socket(ws):
   if '/ws/agent?' not in ws.url:await ws.close();return
   def receive(raw):
    data=json.loads(raw)
    if data.get('type')=='context':
     text='नमस्ते Ramesh। मैं आपकी कैसे मदद कर सकता हूँ?' if 'नमस्ते Ramesh' in data.get('text','') else 'Hello Ramesh. How can I help you?'
     ws.send(json.dumps({'type':'output_transcript','text':text}));ws.send(json.dumps({'type':'turn_complete'}))
   ws.on_message(receive);ws.send(json.dumps({'type':'agent_ready'}))
  await context.route_web_socket('**/ws/**',socket)
  page=await context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto('http://127.0.0.1:8010/worker')
  await page.get_by_text('Hello Ramesh. How can I help you?',exact=True).wait_for()
  await page.locator('.account-language select').select_option('हिंदी')
  await page.get_by_text('नमस्ते Ramesh। मैं आपकी कैसे मदद कर सकता हूँ?',exact=True).wait_for()
  assert await page.get_by_text('Hello Ramesh. How can I help you?',exact=True).count()==0
  assert not errors,errors
  print('PASS: English welcome replaced by Hindi welcome; no stale English bubble or browser errors')
  await browser.close()
asyncio.run(main())
