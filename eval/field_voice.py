"""Replay consented 16-kHz mono PCM WAVs into the real isolated demo, optionally mixed with recorded noise.

This tests the production Live transport, not ADK text-turn simulation. Requires BOLO_PUBLIC_DEMO=1.
No recordings ship with this harness. Reports contain private transcripts: keep them in artifacts/.
"""
import argparse
import asyncio
import base64
import json
import math
import struct
import time
import uuid
import wave
from pathlib import Path
from urllib.parse import urlencode, urlsplit
import httpx
import websockets


def read_pcm(path):
    with wave.open(str(path),'rb') as wav:
        if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getcomptype()) != (1,2,16000,'NONE'):
            raise ValueError('Recordings must be uncompressed mono 16-bit 16-kHz WAV')
        if not 0 < wav.getnframes() <= 16000*90: raise ValueError('Recording must contain 0–90 seconds of audio')
        data=wav.readframes(wav.getnframes())
    return list(struct.unpack('<'+'h'*(len(data)//2),data))


def mix_snr(speech, noise, snr_db):
    if not speech or not noise or not math.isfinite(snr_db): raise ValueError('Invalid audio/SNR')
    background=[noise[i % len(noise)] for i in range(len(speech))]
    signal_rms=math.sqrt(sum(v*v for v in speech)/len(speech))
    noise_rms=math.sqrt(sum(v*v for v in background)/len(background))
    if not signal_rms or not noise_rms: raise ValueError('Cannot mix silent recordings')
    gain=signal_rms/(noise_rms*10**(snr_db/20))
    mixed=[s+n*gain for s,n in zip(speech,background)]
    # Scale both signal and noise equally to avoid clipping without changing SNR.
    scale=min(1,32760/max(abs(v) for v in mixed))
    return [round(v*scale) for v in mixed]


async def run(args):
    manifest=json.loads(args.manifest.read_text(encoding='utf-8'))
    root=args.manifest.parent
    noise=read_pcm(args.noise) if args.noise else None
    # Validate all recordings before creating any workspace or making model calls.
    cases=[]
    for case in manifest['cases']:
        turns=[read_pcm(root/turn['wav']) for turn in case['turns']]
        if noise: turns=[mix_snr(turn,noise,args.snr_db) for turn in turns]
        cases.append((case,turns))
    results=[]
    async with httpx.AsyncClient(base_url=args.base_url,timeout=30) as client:
        opened=await client.post('/api/demo-sandbox');opened.raise_for_status()
        tenant=opened.json()['tenant_id']
        headers={'X-Bolo-Demo':'1','X-Bolo-Slot':'2'}
        me=await client.get('/api/identity/me',headers=headers);me.raise_for_status()
        cookie='; '.join(f'{c.name}={c.value}' for c in client.cookies.jar)
        for case,turns in cases:
            updated=await client.patch('/api/identity/profile',headers=headers,json={'name':'Suresh','language':case['language']});updated.raise_for_status()
            session=f'field-{uuid.uuid4().hex}'
            query=urlencode({'bolo_demo':'1','bolo_slot':'2','language':case['language'],'tenant_id':tenant,'session_id':session,'worker':'Suresh'})
            base=urlsplit(args.base_url)
            url=f'{"wss" if base.scheme=="https" else "ws"}://{base.netloc}/ws/agent?{query}'
            events=[]
            async with websockets.connect(url,additional_headers={'Cookie':cookie,'Origin':args.base_url},max_size=2**20) as socket:
                async def until(kind,timeout=90):
                    async with asyncio.timeout(timeout):
                        while True:
                            event=json.loads(await socket.recv())
                            if event.get('type')!='audio_pcm24': events.append(event)
                            if event.get('type')=='error': raise RuntimeError(event.get('detail','Live error'))
                            if event.get('type')==kind: return
                await until('agent_ready')
                for index,pcm in enumerate(turns):
                    async def send():
                        # Silence after the recording lets native VAD close the turn.
                        samples=pcm+[0]*16000
                        start=time.monotonic()
                        for offset in range(0,len(samples),320):
                            chunk=samples[offset:offset+320]
                            await socket.send(json.dumps({'type':'audio_pcm16','data':base64.b64encode(struct.pack('<'+'h'*len(chunk),*chunk)).decode()}))
                            await asyncio.sleep(max(0,start+(offset+320)/16000-time.monotonic()))
                    sender=asyncio.create_task(send())
                    try: await until('turn_complete');await sender
                    finally:
                        if not sender.done(): sender.cancel();await asyncio.gather(sender,return_exceptions=True)
            calls=[e for e in events if e.get('type')=='tool_call']
            checks=[]
            for expected in case.get('expected_tools',[]):
                checks.append(any(c.get('name')==expected['name'] and all(c.get('args',{}).get(k)==v for k,v in expected.get('args',{}).items()) for c in calls))
            forbidden=[call['name'] for call in calls if call.get('name') in case.get('forbidden_tools',[])]
            if case.get('forbidden_tools'): checks.append(not forbidden)
            clarification_count=sum(bool(e.get('result',{}).get('needs_clarification')) for e in events if e.get('type')=='tool_result')
            if case.get('require_clarification'): checks.append(clarification_count>0)
            latencies=[e['last_ms'] for e in events if e.get('type')=='latency' and e.get('input_kind')=='audio']
            results.append({'id':case['id'],'language':case['language'],'noise':'recorded mix' if noise else 'original recording','snr_db':args.snr_db if noise else None,'tool_checks':checks,'forbidden_calls':forbidden,'clarification_tool_results':clarification_count,'server_voice_ms':latencies,'automated_pass':all(checks) if checks else None,'human_review_required':['transcription','numbers','preferred language','turn-taking','spoken read-back','noise behavior'],'events':events})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps({'method':'real Gemini native audio over Bolo WebSocket; lab replay, not field certification','results':results},ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Wrote {len(results)} native-audio trials to {args.output}; human review required')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--base-url',default='http://127.0.0.1:8010')
    parser.add_argument('--noise',type=Path)
    parser.add_argument('--snr-db',type=float,default=10)
    parser.add_argument('--output',type=Path,required=True)
    asyncio.run(run(parser.parse_args()))
