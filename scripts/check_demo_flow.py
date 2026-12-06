"""Isolated browser regression checks. No records, sign-ins or provider messages are created."""
import asyncio
import json
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context(viewport={"width":1440,"height":1000})
        profiles = {}
        for slot, uid, role, job in [("", "manager", "manager", "Warehouse Supervisor"), ("1", "driver", "employee", "Driver"), ("2", "supervisor", "employee", "Warehouse Supervisor")]:
            profiles[slot] = {"user":{"uid":uid,"name":uid.title()},"tenant_id":"demo-qa","organization":{"id":"demo-qa","name":"Isolated QA Organization"},"memberships":[{"uid":uid,"tenant_id":"demo-qa","name":uid.title(),"access_role":role,"job_role":job,"language":"English","status":"active"}]}
        profiles["3"] = profiles[""]
        tasks = []
        deliveries = [{"id":"qa-delivery","revision":1,"supplier":"QA supplier","task_status":"done","source":{"invoice_no":"QA-1","invoice_qty":10},"actual":{"cartons_received":9,"cartons_damaged":1},"stock":{"accepted":8,"held":1,"rejected":0,"confirmed":True},"inventory_sync":{"status":"pending"},"claims":[],"pod":{"status":"awaiting_driver"},"erp":{"status":"posted_unverified"},"progress":{"operational":"pending","financial":"resolved","next_step":"Verify the company ERP receipt"},"history":[],"documents_ready":True,"documents_base":"/api/deliveries/qa-delivery/documents","closed_at":None}]
        sockets = []
        async def api(route):
            request = route.request
            path = request.url.split("5173")[-1].split("?")[0]
            profile = profiles[request.headers.get("x-bolo-slot", "")]
            data = {"/api/deliveries":deliveries,"/api/identity/config":{"enabled":True,"configured":True},"/api/identity/me":profile,"/api/tasks":tasks,"/api/runtime":{"demo_data_allowed":False},"/api/role-config":{"ask_doc":"Upload the document","ask_work":"Describe the delivery","ask_photo_damaged":"Photo","ask_photo_ok":"Photo","unit_label":"cartons"}}.get(path, [])
            await route.fulfill(status=200,content_type="application/json",body=json.dumps(data))
        await context.route("**/api/**", api)
        async def socket(ws):
            if "/ws/voice" in ws.url: sockets.append(ws)
            else: await ws.close()
        await context.route_web_socket("**/ws/**", socket)
        await context.add_init_script("navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('Denied for QA','NotAllowedError'));")
        page = await context.new_page()
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        await page.goto("http://127.0.0.1:5173/demo#manager")
        activity=page.frame_locator('iframe[title="Manager: Approvals"]')
        await activity.get_by_role('button',name='Deliveries',exact=True).click()
        await activity.locator('.delivery-next').filter(has_text='Verify the company ERP receipt').wait_for()
        assert await page.get_by_role('button',name='Live workspace',exact=True).count()==0
        assert await activity.locator('.judge-panel:visible').count()==0
        assert await activity.get_by_role('link',name='Download receiving packet',exact=True).count()==1
        await activity.get_by_text('Automation details · latest execution',exact=True).click()
        await activity.get_by_text('Agent steps',exact=True).wait_for()
        await activity.get_by_text('Automation details · latest execution',exact=True).click()
        for name in ['Supervisor','Driver','Manager','Company ERP']:
            await page.get_by_role('button',name=name,exact=True).click()
            assert await page.locator('.demo-col:visible').count()==1
        assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        await page.set_viewport_size({'width':390,'height':844})
        assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors,errors
        print('PASS: four roles, one visible panel, unified delivery outcome, packet download, optional automation and desktop/mobile fit')
        await context.close()
        context=await browser.new_context()
        profiles['']=profiles['2']
        profiles['3']=profiles['2']
        await context.route("**/api/**",api)
        await context.route_web_socket("**/ws/**",lambda ws:ws.close())
        page=await context.new_page()
        await page.goto("http://127.0.0.1:5173/demo#manager")
        activity=page.frame_locator('iframe[title="Manager: Approvals"]')
        await activity.get_by_role("heading",name="Manager sign-in required").wait_for()
        assert await activity.locator('.workspace-connection').count()==0
        await page.get_by_role('button',name='Manager',exact=False).first.click()
        await page.frame_locator('iframe[title="Manager: Approvals"]').get_by_role('heading',name='Manager sign-in required').wait_for()
        print("PASS: employee sessions get an actionable role message, never a manager console or endless activity reconnect")
        await browser.close()

asyncio.run(main())
