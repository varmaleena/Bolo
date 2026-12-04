import asyncio,json
from playwright.async_api import async_playwright
async def main():
 async with async_playwright() as p:
  b=await p.chromium.launch()
  page=await b.new_page()
  profile={'user':{'uid':'reset-qa','name':'Ramesh'},'tenant_id':'reset-org','organization':{'id':'reset-org','name':'Review Company'},'remember_device':True,'memberships':[{'uid':'reset-qa','tenant_id':'reset-org','name':'Ramesh','access_role':'employee','job_role':'Lorry Unloading','language':'English','status':'active'}]}
  async def route(r):
   path=r.request.url.split('5173')[-1].split('?')[0]
   data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/runtime':{'demo_data_allowed':False},'/api/role-config':{'ask_doc':'Upload your delivery document','ask_work':'Count','ask_photo_damaged':'Photo','ask_photo_ok':'Photo','unit_label':'cartons'}}.get(path,[])
   await r.fulfill(status=200,content_type='application/json',body=json.dumps(data))
  await page.route('**/api/**',route)
  await page.route_web_socket('**/ws/**',lambda ws:ws.close())
  await page.add_init_script('''for (const storage of [localStorage,sessionStorage]) { for(const [key,value] of Object.entries({messages:[{id:'old',role:'assistant',text:'STALE CONVERSATION'}],challan:{supplier:'STALE SUPPLIER',invoice_no:'OLD-1187'},imageAnalysis:{summary:'STALE ANALYSIS'},activeTaskId:'old-task',pendingConfirm:{supplier:'STALE SUPPLIER',received:10},generatedReceipt:{gr_number:'OLD-GR'},inputText:'OLD UNSENT TEXT',liveSessionId:'old-session'})) storage.setItem('bolo.live.v1.reset-qa.reset-org.'+key,JSON.stringify({at:Date.now(),value}));}''')
  await page.goto('http://127.0.0.1:5173/worker')
  await page.locator('.worker-empty').wait_for()
  for attempt in range(2):
   if attempt: await page.reload();await page.locator('.worker-empty').wait_for()
   text=await page.locator('body').inner_text()
   assert all(x not in text for x in ['STALE CONVERSATION','STALE SUPPLIER','STALE ANALYSIS','OLD-1187','OLD-GR'])
   assert await page.get_by_test_id('new-delivery').count()==1
   assert 'Review Company' in text and 'Ramesh' in text
  print('PASS: old conversation, attachment, task, confirmation and receipt ignored on open and reload; profile retained')
  await b.close()
asyncio.run(main())
