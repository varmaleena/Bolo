import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from threading import Thread
class FrontendHandler(SimpleHTTPRequestHandler):
 def do_GET(self):
  if not (Path('web/dist')/self.path.split('?')[0].lstrip('/')).is_file():self.path='/index.html'
  super().do_GET()
 def log_message(self,*args):pass
server=ThreadingHTTPServer(('127.0.0.1',18085),partial(FrontendHandler,directory='web/dist'))
Thread(target=server.serve_forever,daemon=True).start()
BASE='http://127.0.0.1:18085' 
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch();root=Path('artifacts/mobile-layout');root.mkdir(parents=True,exist_ok=True)
  for width,height in [(320,740),(390,844),(430,932),(1440,1000)]:
   context=await browser.new_context(viewport={'width':width,'height':height},is_mobile=width<761,device_scale_factor=1)
   active_role='employee'
   async def api(route):
    path=route.request.url.split('?')[0];slot=route.request.headers.get('x-bolo-slot','1')
    profile={'user':{'uid':'qa','name':'Ramesh'},'tenant_id':'qa','organization':{'id':'qa','name':'Bolo Logistics'},'memberships':[{'uid':'qa','tenant_id':'qa','name':'Ramesh','access_role':'manager' if slot=='3' or active_role=='manager' else 'employee','job_role':'Driver' if slot=='1' else 'Warehouse Supervisor','language':'English','status':'active'}]}
    data={'/api/demo-sandbox':{'tenant_id':'qa','language':'English'},'/api/identity/me':profile,'/api/identity/config':{'enabled':True,'configured':True},'/api/runtime':{'demo_data_allowed':False},'/api/role-config':{'ask_doc':'Upload document','ask_work':'Report actual delivery','ask_photo_damaged':'Photo','ask_photo_ok':'Photo','unit_label':'Cartons'}}.get(path.removeprefix(BASE),[])
    await route.fulfill(content_type='application/json',body=json.dumps(data))
   await context.route('**/api/**',api)
   async def ws(socket):await socket.close()
   await context.route_web_socket('**/ws/**',ws)
   page=await context.new_page();errors=[];page.on('pageerror',lambda e:(errors.append(str(e)),print('ERROR',e,flush=True)))
   for name,path in [('home','/'),('demo','/demo#driver'),('worker','/worker'),('manager','/manager')]:
    print('CHECK',width,name,flush=True)
    active_role='manager' if name=='manager' else 'employee'
    await page.goto(BASE+path);await page.wait_for_timeout(500)
    overflow=await page.evaluate('document.documentElement.scrollWidth>innerWidth')
    assert not overflow,(width,name,'horizontal overflow')
    if name in ['demo','worker']:
     phone=page.locator('.phone').first;await phone.wait_for()
     if width<761:
      box=await phone.bounding_box();assert box['width']>=width-2,(width,name,box)
      assert await page.locator('.phone-status').first.is_hidden()
      assert await page.locator('.phone-home').first.is_hidden()
     else:assert await page.locator('.phone-status').first.is_visible()
    if name=='worker' and width<761:
     await page.locator('.screen-menu').click();assert await page.locator('.screen-sidebar').is_visible()
     await page.keyboard.press('Escape');assert await page.locator('.screen-sidebar').is_hidden()
    if name=='demo' and width<761:
     assert await page.locator('.demo-nav').is_hidden()
     await page.get_by_role('button',name='Open navigation',exact=True).click()
     assert await page.locator('.demo-language').is_visible()
     assert await page.locator('.demo-mobile-header').evaluate('(el)=>el.offsetHeight') == 52
     await page.keyboard.press('Escape')
     assert await page.locator('.demo-nav').is_hidden()
    if name=='home' and width<761:
     await page.get_by_role('button',name='Open navigation',exact=True).click()
     assert await page.get_by_role('link',name='Try the demo',exact=True).is_visible()
     await page.keyboard.press('Escape')
     assert await page.locator('#home-navigation').is_hidden()
    if width==390:await page.screenshot(path=str(root/f'{name}.png'))
   assert not errors,errors
   print('PASS',width,'homepage, demo, worker, navigation and hardware visibility')
   await context.close()
  await browser.close()
asyncio.run(main())
