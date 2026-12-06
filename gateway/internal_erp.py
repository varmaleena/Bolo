"""Own the private ERP process when running the single-origin application."""
import asyncio
import os
from pathlib import Path
import secrets
import subprocess
import httpx


async def start_internal_erp():
    if os.getenv('BOLO_INTERNAL_ERP','0') != '1':
        return None
    root = Path(__file__).resolve().parents[1]
    (root/'artifacts').mkdir(exist_ok=True)
    if not os.getenv('BOLO_INTERNAL_ERP_KEY'):
        keyfile = root/'artifacts'/'internal-erp.key'
        try:
            descriptor = os.open(keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor,'w') as output: output.write(secrets.token_urlsafe(40))
        except FileExistsError:
            pass
        os.environ['BOLO_INTERNAL_ERP_KEY'] = keyfile.read_text().strip()
    url = os.getenv('BOLO_INTERNAL_ERP_URL','http://127.0.0.1:3001') + '/healthz'
    async with httpx.AsyncClient(timeout=1) as client:
        try:
            response = await client.get(url)
            if response.is_success and response.json().get('tenant_isolation'):
                return None
        except httpx.HTTPError:
            pass
    output = open(root/'artifacts'/'internal-erp.log','a',encoding='utf-8')
    process = subprocess.Popen(['node','src/server.js'],cwd=root/'apps'/'erp-demo',env={**os.environ,'PORT':'3001','BOLO_ALLOW_DEMO_DATA':'0','BOLO_INTERNAL_ERP_ONLY':'1'},stdout=output,stderr=output,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    output.close()
    for _ in range(50):
        if process.poll() is not None:
            raise RuntimeError('The private ERP could not start. Check artifacts/internal-erp.log.')
        try:
            async with httpx.AsyncClient(timeout=1) as client:
                response=await client.get(url)
                if response.is_success and response.json().get('tenant_isolation'): return process
        except httpx.HTTPError:
            pass
        await asyncio.sleep(.2)
    process.terminate()
    raise RuntimeError('The private ERP did not become ready.')
