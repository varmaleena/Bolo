"""Visual consistency checks using signed-out fixtures; no authentication changes."""
import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright
OUT=Path('artifacts/product-style-qa')
async def main():
 OUT.mkdir(parents=True,exist_ok=True)
 async with async_playwright() as p:
  browser=await p.chromium.launch()
  context=await browser.new_context(viewport={'width':1440,'height':1000})
  async def api(route):
   if '/api/identity/me' in route.request.url:
    await route.fulfill(status=401,content_type='application/json',body='{}')
   else:
    data={'enabled':True,'configured':True} if '/api/identity/config' in route.request.url else []
    await route.fulfill(status=200,content_type='application/json',body=json.dumps(data))
  await context.route('**/api/**',api)
  page=await context.new_page()
  await page.goto('http://127.0.0.1:5173/login')
  await page.get_by_role('heading',name='Welcome to Bolo.').wait_for()
  await page.locator('.phone-fit').wait_for()
  direct=await page.locator('.identity-card').bounding_box()
  assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  await page.screenshot(path=str(OUT/'sign-in-desktop.png'))
  await page.goto('http://127.0.0.1:5173/demo#driver')
  frame=page.frame_locator('iframe[title="Driver: Gate entry and POD"]')
  await frame.get_by_role('heading',name='Welcome to Bolo.').wait_for()
  demo=await frame.locator('.identity-card').bounding_box()
  assert abs(direct['width']-demo['width'])<2,(direct,demo)
  assert await frame.locator('.phone').count()==0,'Nested device frame'
  assert await frame.locator('.auth-phone-body').evaluate('(el)=>el.getBoundingClientRect().height >= innerHeight - 2'),'Auth background does not fill device'
  background=await page.locator('.demo-nav').evaluate('(el)=>getComputedStyle(el).backgroundColor')
  assert background=='rgb(24, 24, 27)',background
  await page.screenshot(path=str(OUT/'demo-sign-in-desktop.png'))
  for width in [390,768]:
   await page.set_viewport_size({'width':width,'height':844})
   assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  await page.goto('http://127.0.0.1:5173/login')
  await page.get_by_role('heading',name='Welcome to Bolo.').wait_for()
  await page.set_viewport_size({'width':390,'height':844})
  assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  assert await page.get_by_role('button',name='Send verification code').is_visible()
  await page.screenshot(path=str(OUT/'sign-in-mobile.png'))
  print('PASS: matching sign-in cards, shared framed phone, matching black sidebar, no nested phones, desktop/mobile fit')
  await browser.close()
asyncio.run(main())
