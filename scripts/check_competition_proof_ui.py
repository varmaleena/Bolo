"""Isolated browser fixtures for the competition evidence panel. No cloud calls."""
import asyncio,json
from pathlib import Path
from playwright.async_api import async_playwright
BASE='http://127.0.0.1:8010'
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch()
  context=await browser.new_context(viewport={'width':1440,'height':1000})
  profile={'user':{'uid':'proof-qa','name':'Manager'},'tenant_id':'proof-qa','organization':{'id':'proof-qa','name':'Isolated proof QA'},'memberships':[{'uid':'proof-qa','tenant_id':'proof-qa','name':'Manager','access_role':'manager','job_role':'Warehouse Supervisor','language':'English','status':'active'}]}
  proof={'demo_layout':{'enabled':True,'ui_version':'v1'},'device_voice':{'samples_ms':[],'method':'client-reported scheduled playback'},'client_confirm_to_erp':[],'recent_timelines':[{'task_id':'proof-task','status':'done','erp_status':'posted','path':'computer_use','verifier_verdict':'pass','verification':{'reason':'Receipt quantities match confirmed values','cross_check_passed':True},'erp_duration_ms':3000,'approval_wait_ms':60000,'confirmation_to_verified_erp_ms':65000,'processing_and_queue_ms':5000,'stages':{'worker_confirmed':'2026-12-12T10:00:00Z'},'client_proofs':[]}],'observed_trials':[],'trial_totals':{'attempts':0,'successful':0,'quantity_correct':0,'noisy_attempts':0},'paired_comparison':{'matched_successful_pairs':0,'fully_priced_pairs':0,'mean_active_seconds_saved':None,'mean_processing_cost_difference_inr':None,'method':'Same pair, same conditions'},'limitations':'Client-reported timing and human observations, not certification.'}
  evidence={'completed_transactions':1,'verified_erp_posts':1,'voice_response_ms':{'sample_count':0,'p50':None,'p95':None},'observed_voice_languages':[],'proof':proof}
  submissions=[]
  async def api(route):
   path=route.request.url.removeprefix(BASE).split('?')[0]
   if path=='/api/competition-evidence/erp-layout':proof['demo_layout']['ui_version']=json.loads(route.request.post_data)['ui_version']
   if path=='/api/competition-evidence/trials' and route.request.method=='POST':
    body=json.loads(route.request.post_data);submissions.append(body);proof['trial_totals']['attempts']+=1
   data={'/api/identity/config':{'enabled':True,'configured':True},'/api/identity/me':profile,'/api/competition-evidence':evidence}.get(path,[])
   await route.fulfill(content_type='application/json',body=json.dumps(data))
  await context.route('**/api/**',api)
  await context.route_web_socket('**/ws/**',lambda ws:ws.close())
  await context.add_init_script("navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('Denied for isolated QA','NotAllowedError'));")
  page=await context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  await page.goto(BASE+'/manager')
  await page.get_by_role('button',name='Scorecard & Analytics',exact=True).click()
  await page.get_by_role('heading',name='Timing and recovery evidence').wait_for()
  await page.get_by_text('Record cross-check: passed',exact=True).wait_for()
  await page.get_by_label('Isolated ERP layout').select_option('v2')
  await page.get_by_text('Capture evaluation audio locally',exact=True).click()
  await page.get_by_role('button',name='Record WAV',exact=True).click()
  await page.get_by_text('Microphone unavailable. Allow access and retry.',exact=True).wait_for()
  await page.get_by_text('Record an observed trial',exact=True).click()
  await page.get_by_label('Scenario',exact=True).fill('Count correction attempt')
  await page.get_by_label('Pair ID',exact=True).fill('observed-one')
  await page.locator('.proof-trial-form select[name=language]').select_option('English')
  await page.locator('.proof-trial-form select[name=environment]').select_option('fan')
  await page.locator('.proof-trial-form select[name=mode]').select_option('bolo')
  await page.get_by_label('Active handling time (seconds)',exact=True).fill('60')
  await page.locator('.proof-trial-form select[name=success]').select_option('no')
  await page.locator('.proof-trial-form select[name=quantities_correct]').select_option('no')
  await page.get_by_label('Clarification requests',exact=True).fill('2')
  await page.get_by_role('button',name='Save observation',exact=True).click()
  await page.get_by_text('Observation saved.',exact=True).wait_for()
  assert submissions[0]['success'] is False and submissions[0]['cost_inr'] is None
  assert proof['demo_layout']['ui_version']=='v2'
  await page.get_by_text('Record an observed trial',exact=True).click()
  Path('artifacts/competition-proof-ui').mkdir(parents=True,exist_ok=True)
  await page.screenshot(path='artifacts/competition-proof-ui/desktop.png',full_page=True)
  await page.set_viewport_size({'width':390,'height':844})
  assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  await page.screenshot(path='artifacts/competition-proof-ui/mobile.png',full_page=True)
  assert not errors,errors
  print('PASS: trace timings, verification evidence, demo layout control, denied-mic recovery, failed observation and unknown cost; desktop/mobile fit')
  await browser.close()
asyncio.run(main())
