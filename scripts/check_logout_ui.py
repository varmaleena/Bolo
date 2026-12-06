"""Sign-out, history restoration and integration UI fixtures. No real accounts are changed."""
import asyncio,json,os
from pathlib import Path
from playwright.async_api import async_playwright
BASE=os.environ.get('BOLO_UI_URL','http://127.0.0.1:5173')
async def scenario(browser,path,role):
 context=await browser.new_context(viewport={'width':1440,'height':1000})
 signed=True
 member={'uid':'logout-qa','tenant_id':'qa','name':'QA user','access_role':role,'job_role':'Lorry Unloading','language':'English','status':'active'}
 profile={'user':{'uid':member['uid'],'name':member['name']},'tenant_id':'qa','organization':{'id':'qa','name':'Private QA Organization'},'memberships':[member]}
 async def api(route):
  nonlocal signed
  uri=route.request.url.removeprefix(BASE).split('?')[0]
  if uri=='/api/identity/logout':signed=False
  if uri=='/api/identity/me' and not signed:
   await route.fulfill(status=401,content_type='application/json',body='{"detail":"Sign in required"}');return
  data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/identity/employees':{'employees':[member],'invitations':[]},'/api/identity/job-roles':['Lorry Unloading'],'/api/erp-connection':{'enabled':False},'/api/settings/billing':None,'/api/settings/delivery':{'settings':{'email_enabled':False,'sheets_enabled':False,'whatsapp_enabled':False,'spreadsheet_id':''},'providers':{'email':False,'sheets':True,'whatsapp':False}}}.get(uri,[])
  await route.fulfill(content_type='application/json',body=json.dumps(data))
 await context.route('**/api/**',api)
 await context.route_web_socket('**/ws/**',lambda ws:ws.close())
 page=await context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 await page.goto(BASE+'/')
 # Leave a protected page behind the page on which sign-out occurs.
 await page.goto(BASE+path)
 await page.locator('.identity-account').first.wait_for()
 if path=='/organization':
  await page.get_by_role('button',name='Integrations',exact=True).click()
  checkbox=page.locator('.delivery-channel input').first
  box=await checkbox.bounding_box();assert box and box['width']==18 and box['height']==18,box
  assert await page.get_by_role('button',name='Save delivery preferences').is_enabled()
  Path('artifacts/logout-ui').mkdir(parents=True,exist_ok=True)
  await page.screenshot(path='artifacts/logout-ui/integrations-desktop.png',full_page=True)
  await page.set_viewport_size({'width':390,'height':844})
  assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  await page.screenshot(path='artifacts/logout-ui/integrations-mobile.png',full_page=True)
  await page.set_viewport_size({'width':1440,'height':1000})
 other=await context.new_page();await other.goto(BASE+path);await other.locator('.identity-account').first.wait_for()
 await page.get_by_role('button',name='Sign out',exact=True).first.click()
 await page.wait_for_url(BASE+'/');await other.wait_for_url(BASE+'/')
 assert await page.get_by_role('heading',name='Welcome to Bolo.').count()==0
 await page.go_back();await page.wait_for_url(BASE+'/')
 assert 'Private QA Organization' not in await page.locator('body').inner_text()
 # A deliberate new visit still offers authentication, rather than blocking sign-in.
 await page.goto(BASE+path)
 await page.get_by_role('heading',name='Welcome to Bolo.').wait_for()
 assert not errors,errors
 print('PASS sign-out to Home, cross-tab sign-out, Back protection and deliberate sign-in:',path)
 await context.close()
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch()
  for path,role in [('/organization','owner'),('/manager','manager'),('/connected-erp','manager'),('/worker','employee')]: await scenario(browser,path,role)
  await browser.close()
asyncio.run(main())
