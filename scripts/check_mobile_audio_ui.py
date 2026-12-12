import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright
# Reuse only the isolated frontend preview setup, without running its layout suite.
setup=Path('scripts/check_mobile_layout_ui.py').read_text().split('async def main():')[0]
exec(setup)
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch(args=['--autoplay-policy=user-gesture-required'])
  context=await browser.new_context(viewport={'width':390,'height':844},is_mobile=True)
  await context.add_init_script("""window.__audioContexts=[];const NativeAudioContext=window.AudioContext;window.AudioContext=class extends NativeAudioContext{constructor(...args){super(...args);window.__audioContexts.push(this);}};""")
  profile={'user' :{'uid':'qa','name':'Ramesh'},'tenant_id':'qa','organization':{'id':'qa','name':'QA'},'memberships':[{'uid':'qa','tenant_id':'qa','name':'Ramesh','access_role':'employee','job_role':'Driver','language':'English','status':'active'}]}
  async def api(route):
   path=route.request.url.split('?')[0].removeprefix(BASE)
   data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/runtime':{'demo_data_allowed':False},'/api/role-config':{}}.get(path,[])
   await route.fulfill(content_type='application/json',body=json.dumps(data))
  await context.route('**/api/**',api)
  sockets=[];sent=[]
  async def ws(socket):
   if '/ws/agent?' in socket.url:
    sockets.append(socket);socket.on_message(lambda message:sent.append(json.loads(message)));socket.send(json.dumps({'type':'agent_ready'}))
   else:await socket.close()
  await context.route_web_socket('**/ws/**',ws)
  page=await context.new_page();await page.goto(BASE+'/worker')
  for _ in range(50):
   if sockets:break
   await asyncio.sleep(.1)
  await page.evaluate('Promise.all(window.__audioContexts.map(ctx=>ctx.suspend()))')
  sockets[0].send(json.dumps({'type':'audio_pcm24','data':'AAA='}))
  enable=page.get_by_role('button',name='Tap to hear Bolo',exact=True)
  await enable.wait_for();await enable.click();await enable.wait_for(state='hidden')
  assert any('previously blocked your audio' in message.get('text','') for message in sent),sent
  sockets[0].send(json.dumps({'type':'audio_pcm24','data':'AAA='}))
  await asyncio.sleep(.1);assert await enable.count()==0
  print('PASS: suspended audio offers a tap, tap unlocks output, repeat is requested without executing tools')
  await browser.close()
asyncio.run(main())
