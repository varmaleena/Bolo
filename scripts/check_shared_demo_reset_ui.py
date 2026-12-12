import asyncio,json
from playwright.async_api import async_playwright
BASE='http://127.0.0.1:8010'
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch();context=await browser.new_context();generation=0
  async def api(route):
   nonlocal generation
   url=route.request.url
   if 'demo-sandbox' in url:print('SANDBOX',url)
   if '/api/demo-sandbox' in url:
    if 'fresh=1' in url:generation+=1
    data={'tenant_id':f'demo-{generation}','language':'Hinglish'}
   elif '/api/identity/me' in url:
    slot=route.request.headers.get('x-bolo-slot','1');job='Driver' if slot=='1' else 'Warehouse Supervisor'
    data={'tenant_id':f'demo-{generation}','memberships':[{'access_role':'manager' if slot=='3' else 'employee','job_role':job,'name':'Tester'}]}
   else:data=[]
   await route.fulfill(content_type='application/json',body=json.dumps(data))
  await context.route('**/api/**',api)
  async def frame(route):
   if route.request.is_navigation_request() and any(path in route.request.url for path in ('/worker?','/manager?','/connected-erp?')):
    await route.fulfill(content_type='text/html',body=f'<p>{"OLD" if generation==0 else "EMPTY"}</p><button onclick="parent.postMessage({{type:\'bolo-demo-new-delivery\'}},location.origin)">Nayi delivery</button>')
   else:await route.fallback()
  await context.route('**/*',frame)
  page=await context.new_page();page.on('pageerror',lambda e:print('ERROR',e));page.on('console',lambda e:print('CONSOLE',e.text));await page.goto(BASE+'/demo#driver')
  for role in ('Supervisor','Manager','Company ERP','Driver'):
   await page.get_by_role('button',name=role,exact=True).click()
  driver=page.frame_locator('iframe[title^="Driver:"]')
  await page.evaluate("window.addEventListener('message',e=>console.log('MESSAGE',e.data.type,e.origin))")
  await driver.get_by_role('button',name='Nayi delivery').click()
  for _ in range(100):
   if generation==1:break
   await asyncio.sleep(.1)
  assert generation==1, f'workspace generation: {generation}'
  await page.wait_for_load_state()
  for role in ('Driver','Supervisor','Manager','Company ERP'):
   await page.get_by_role('button',name=role,exact=True).click()
   await page.frame_locator(f'iframe[title^="{role}:"]').get_by_text('EMPTY',exact=True).wait_for()
  print('PASS: driver reset reloads all four demo panels into the new workspace')
  await browser.close()
asyncio.run(main())
