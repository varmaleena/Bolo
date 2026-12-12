import asyncio
from types import SimpleNamespace
from executor.playwright_driver import PlaywrightDriver
from agents.contracts import Step


def test_live_frames_continue_during_execution_and_stop_after(monkeypatch):
    import executor.playwright_driver as module
    events = []
    driver = object.__new__(PlaywrightDriver)
    driver.event_sink = events.append
    driver.screenshot_dir = None
    driver.get_page = lambda app: SimpleNamespace(url='http://erp.test/goods-receipt')
    async def capture(*args):
        return 'task_erp_post_live.png'
    async def execute(*args, **kwargs):
        await asyncio.sleep(.85)
        return 'verified'
    monkeypatch.setattr(module, 'capture_step_screenshot', capture)
    driver._execute_step = execute
    async def run():
        result = await driver.execute_step('task', Step(id='erp_post', app='erp', action='create_goods_receipt', params={}, expected_state='Saved'))
        assert result == 'verified'
        assert len(events) >= 2
        count = len(events)
        await asyncio.sleep(.8)
        assert len(events) == count
        assert all(event['task_id'] == 'task' and event['step_id'] == 'erp_post' for event in events)
    asyncio.run(run())
