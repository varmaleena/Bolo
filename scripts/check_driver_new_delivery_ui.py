"""Browser correction fixtures, no live model or customer records."""
import asyncio,json
from playwright.async_api import async_playwright
BASE='http://127.0.0.1:8010'
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch();context=await browser.new_context()
  profile={'user':{'uid':'qa','name':'Worker'},'tenant_id':'qa','organization':{'id':'qa','name':'QA'},'memberships':[{'uid':'qa','tenant_id':'qa','name':'Worker','access_role':'employee','job_role':'Driver','language':'Hinglish','status':'active'}]}
  confirmed=[]
  async def api(route):
   path=route.request.url.removeprefix(BASE).split('?')[0]
   if path.endswith('/confirm'):confirmed.append(json.loads(route.request.post_data))
   data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/runtime':{'demo_data_allowed':False},'/api/role-config':{'ask_doc':'Upload document','ask_work':'Report actual delivery','ask_photo_damaged':'Photo','ask_photo_ok':'Photo','unit_label':'Cartons'}}.get(path,[{'id':'old-trip','status':'at_dock','vehicle_no':'OLD VEHICLE','supplier':'OLD SUPPLIER','lr_no':'OLD LR','packages':30,'flags':[],'arrived_at':'2026-01-01T00:00:00Z','arrived_ts':1}] if path=='/api/arrivals' else [])
   await route.fulfill(content_type='application/json',body=json.dumps(data))
  await context.route('**/api/**',api)
  sockets=[]
  async def socket(ws):
   if '/ws/agent?' in ws.url:sockets.append(ws);ws.send(json.dumps({'type':'agent_ready'}))
   else:await ws.close()
  await context.route_web_socket('**/ws/**',socket)
  page=await context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto(BASE+'/worker');await page.locator('.worker-progress').wait_for()
  for _ in range(50):
   if sockets:break
   await asyncio.sleep(.1)
  live=sockets[0]
  await page.get_by_text('OLD VEHICLE · LR OLD LR · 30 Cartons · OLD SUPPLIER',exact=False).count()
  assert 'OLD VEHICLE' in await page.locator('body').inner_text()
  await page.get_by_test_id('new-delivery').click()
  await asyncio.sleep(.5)
  assert 'OLD VEHICLE' not in await page.locator('body').inner_text()
  assert await page.locator('[data-testid="driver-panel"] input').count() >= 4
  assert len(sockets)>=2 and sockets[-1].url!=live.url
  assert not errors,errors
  print('PASS: old driver trip hidden, empty gate form visible, new voice session connected')
  await browser.close()
asyncio.run(main())
