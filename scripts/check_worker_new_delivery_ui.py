"""Browser correction fixtures, no live model or customer records."""
import asyncio,json
from playwright.async_api import async_playwright
BASE='http://127.0.0.1:8010'
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch();context=await browser.new_context()
  profile={'user':{'uid':'qa','name':'Worker'},'tenant_id':'qa','organization':{'id':'qa','name':'QA'},'memberships':[{'uid':'qa','tenant_id':'qa','name':'Worker','access_role':'employee','job_role':'Lorry Unloading','language':'Hinglish','status':'active'}]}
  confirmed=[]
  async def api(route):
   path=route.request.url.removeprefix(BASE).split('?')[0]
   if path.endswith('/confirm'):confirmed.append(json.loads(route.request.post_data))
   data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/runtime':{'demo_data_allowed':False},'/api/role-config':{'ask_doc':'Upload document','ask_work':'Report actual delivery','ask_photo_damaged':'Photo','ask_photo_ok':'Photo','unit_label':'Cartons'}}.get(path,[])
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
  def update(count,version):live.send(json.dumps({'type':'task_update','task_id':'task-correction-ui','read_back':{'supplier':'Supplier','po_ref':'PO-2026-001','cartons_received':30,'cartons_damaged':count,'claim_inr':count*4200,'plan_version':version,'sentence':'Read back updated values'},'correction':{'field':'cartons_damaged','new_value':count}}))
  update(2,1)
  card=page.locator('.chat-confirm-card').filter(has_text='Claim value:')
  await card.get_by_text('PO: PO-2026-001',exact=True).wait_for()
  assert '8,400' in await card.inner_text()
  live.send(json.dumps({'type':'tool_call','name':'apply_correction','args':{'field':'cartons_damaged','new_value':'3'}}))
  button=card.get_by_role('button',name='Haan, Confirm Karein',exact=False)
  await asyncio.sleep(.1);assert await button.is_disabled()
  update(3,2)
  await card.get_by_text('Claim value: ₹12,600',exact=True).wait_for()
  assert '30' in await card.inner_text() and 'Damaged: 3' in await card.inner_text()
  await button.click();assert confirmed[-1]['plan_version']==2
  # New delivery clears the prepared case and detaches the previous socket.
  await page.get_by_test_id('new-delivery').click()
  await page.get_by_text('Namaste Worker. Main aapki kaise madad kar sakta hoon?',exact=True).count()
  await asyncio.sleep(.3)
  assert await page.locator('.chat-confirm-card').filter(has_text='Claim value:').count() == 0
  assert '12,600' not in await page.locator('body').inner_text()
  assert len(sockets) >= 2, 'A fresh voice session must connect'
  assert sockets[-1].url != live.url, 'New delivery must use a new session ID'
  assert not errors,errors
  print('PASS: PO preserved, 8400 -> 12600, received 30 retained, confirmation disabled during correction and latest version confirmed')
  await browser.close()
asyncio.run(main())
