"""Browser navigation fixtures only; no customer records or cloud model calls."""
import asyncio,json,os
BASE=os.environ.get("BOLO_UI_URL","http://127.0.0.1:5173")
from playwright.async_api import async_playwright
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch()
  context=await browser.new_context()
  async def api(route):
   path=route.request.url.removeprefix(BASE).split('?')[0]
   slot=route.request.headers.get('x-bolo-slot','')
   job='Driver' if slot=='1' else 'Lorry Unloading'
   access='manager' if slot=='3' else 'employee'
   profile={'user':{'uid':'qa'+slot,'name':'Ramesh'},'tenant_id':'qa','organization':{'id':'qa','name':'QA'},'memberships':[{'uid':'qa'+slot,'tenant_id':'qa','name':'Ramesh','access_role':access,'job_role':job,'language':'English','status':'active'}]}
   data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/demo-sandbox':{'language':'English'},'/api/runtime':{'demo_data_allowed':False}}.get(path,[])
   await route.fulfill(content_type='application/json',body=json.dumps(data))
  await context.route('**/api/**',api)
  await context.route_web_socket('**/ws/**',lambda ws:ws.close())
  page=await context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto(BASE+'/demo#driver')
  await page.frame_locator('iframe[title="Driver: Gate entry and POD"]').get_by_text('Gate entry',exact=True).wait_for()
  assert await page.get_by_text('Opening driver…',exact=True).count()==0
  assert await page.locator('iframe').count()==1,'Unused roles should not initialize on first load'
  await page.get_by_role('link',name='Bolo home').click()
  await page.get_by_role('link',name='Set up your assistant',exact=False).click()
  await page.wait_for_url('**/worker')
  await page.locator('.worker-progress').wait_for()
  await page.go_back()
  await page.wait_for_url(BASE+'/')
  await page.get_by_text('Set up your assistant',exact=True).wait_for()
  await page.get_by_role('link',name='Manager Approvals',exact=True).click()
  await page.wait_for_url('**/manager')
  await page.go_back();await page.wait_for_url(BASE+'/')
  await page.get_by_text('Set up your assistant',exact=True).wait_for()
  assert await page.locator('.voice-setup').count()==0
  assert await page.locator('.voice-setup').count()==0
  await page.go_back()
  await page.wait_for_url('**/demo#driver')
  await page.frame_locator('iframe[title="Driver: Gate entry and POD"]').get_by_text('Gate entry',exact=True).wait_for()
  await page.get_by_role('button',name='Supervisor',exact=True).click()
  await page.frame_locator('iframe[title="Supervisor: Count and confirm"]').get_by_test_id('dock-panel').wait_for()
  assert await page.locator('.demo-col:visible').count()==1
  assert not errors,errors
  print('PASS: demo > home > setup > worker > Back returns home > Back restores populated demo; roles initialize on demand')
  await browser.close()
asyncio.run(main())

