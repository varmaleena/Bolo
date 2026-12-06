import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch()
  context=await browser.new_context(viewport={'width':1440,'height':1000})
  profile={'user':{'uid':'qa','name':'Ramesh'},'tenant_id':'qa','organization':{'id':'qa','name':'QA'},'memberships':[{'uid':'qa','tenant_id':'qa','name':'Ramesh','access_role':'employee','job_role':'Lorry Unloading','language':'English','status':'active'}]}
  async def api(route):
   path=route.request.url.split('5173')[-1].split('?')[0]
   data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/runtime':{'demo_data_allowed':False},'/api/role-config':{'unit_label':'Boxes','ask_work':'Did all 30 cartons arrive, and is there any damage?','ask_doc':'Upload document','ask_photo_damaged':'Upload damage','ask_photo_ok':'Upload photo'},'/api/challan/upload':{'is_valid_document':True,'analysis_id':'qa-doc','supplier':'Sharma Traders','invoice_qty':30,'vehicle_no':'TS09 UB 4521','lr_no':'4521','items':[{'description':'Corrugated Boxes','qty':30}]}}.get(path,[])
   await route.fulfill(content_type='application/json',body=json.dumps(data))
  await context.route('**/api/**',api)
  await context.route_web_socket('**/ws/**',lambda ws:ws.close())
  page=await context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto('http://127.0.0.1:5173/worker')
  await page.locator('.worker-progress').wait_for()
  await page.locator('input[type=file]').first.set_input_files({'name':'challan.png','mimeType':'image/png','buffer':b'qa-image-fixture'})
  try: await page.get_by_role('button',name='Report Damage',exact=False).click(timeout=10000)
  except Exception:
   print('ERRORS',errors);print((await page.locator('body').inner_text())[:2500]);raise
  received=page.get_by_role('spinbutton',name='Received',exact=True)
  assert await received.input_value()==''
  save=page.get_by_role('button',name='Save Count',exact=False)
  assert await save.is_disabled()
  for _ in range(3): await page.get_by_role('button',name='+ Damaged',exact=True).click()
  assert await save.is_disabled()
  await received.fill('2');assert await save.is_disabled()
  await received.fill('30');assert await save.is_enabled()
  await page.get_by_test_id('dock-panel').get_by_text('TS09 UB 4521',exact=False).wait_for()
  assert 'No vehicle arrival recorded' in await page.get_by_test_id('dock-panel').inner_text()
  assert not errors,errors
  Path('artifacts/count-ui').mkdir(parents=True,exist_ok=True)
  await page.screenshot(path='artifacts/count-ui/unknown-total.png',full_page=True)
  print('PASS: regular Lorry Unloading count is unknown, save requires a valid count, gate state and source LR visible')
  await browser.close()
asyncio.run(main())
