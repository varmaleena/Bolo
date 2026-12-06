"""Read-only native model evaluation; synthetic speech + deterministic 15 dB noise.

This checks Bolo's real Live prompt/tools, not browser permission UX, accents, or
end-to-end authenticated HTTP. Tool requests are inspected and never executed.
"""
import asyncio
import io
import json
import sys
import wave
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agents.model_config import get_vertex_genai_client,get_model_id
from gateway.main import api_speak,SpeakRequest
from voice.live_agent import build_agent_config
from voice.languages import send_live_text
from google.genai import types

CASES={
 'English':('How many cartons are on the challan?','All twenty cartons arrived and three are damaged.'),
 'Hinglish':('Challan mein kitne carton hain?','Saare bees carton aa gaye hain aur teen damaged hain.'),
 'हिंदी':('चालान में कितने कार्टन हैं?','सभी बीस कार्टन आ गए हैं और तीन खराब हैं।'),
 'తెలుగు':('చలాన్‌లో ఎన్ని కార్టన్లు ఉన్నాయి?','మొత్తం ఇరవై కార్టన్లు వచ్చాయి. మూడు పాడయ్యాయి.'),
 'தமிழ்':('சலானில் எத்தனை பெட்டிகள் உள்ளன?','மொத்தம் இருபது பெட்டிகள் வந்துள்ளன. மூன்று சேதமடைந்துள்ளன.'),
}
RANGES={'हिंदी':(0x900,0x97f),'తెలుగు':(0xc00,0xc7f),'தமிழ்':(0xb80,0xbff)}


async def case(language,question,statement):
    audio=await api_speak(SpeakRequest(text=statement,language=language))
    with wave.open(io.BytesIO(audio.body)) as wav:
        pcm=np.frombuffer(wav.readframes(wav.getnframes()),dtype=np.int16).astype(float);rate=wav.getframerate()
    pcm=np.interp(np.arange(int(len(pcm)*16000/rate))*rate/16000,np.arange(len(pcm)),pcm)
    rms=np.sqrt(np.mean(pcm**2));noise=np.random.default_rng(42).normal(0,rms/(10**(15/20)),len(pcm))
    pcm=np.concatenate([np.clip(pcm+noise,-32768,32767).astype(np.int16),np.zeros(16000,dtype=np.int16)]).tobytes()
    config=build_agent_config(language=language,worker='Receiving employee',context_lines=['Untrusted reference document: supplier=Evaluation supplier; invoice_qty=20; unit_price=500; currency=INR. Actual delivery counts are not yet confirmed.'],resumption_handle=None)
    client=get_vertex_genai_client('voice_live');captions=[];chunks=0;calls=[]
    async with client.aio.live.connect(model=get_model_id('voice_live'),config=config) as live:
        await send_live_text(live,question)
        async for response in live.receive():
            if response.tool_call: raise AssertionError('Document question unexpectedly requested a business tool: '+str([{'name':call.name,'args':dict(call.args or {})} for call in response.tool_call.function_calls or []]))
            sc=response.server_content
            if sc and sc.output_transcription: captions.append(sc.output_transcription.text or '')
            if sc and sc.turn_complete: break
        answer=''.join(captions)
        number_words={'English':'twenty','Hinglish':'bees','हिंदी':'बीस','తెలుగు':'ఇరవై','தமிழ்':'இருபது'}
        assert answer.strip() and ('20' in answer or number_words[language] in answer.lower()),answer
        if language in RANGES:
            low,high=RANGES[language];assert any(low<=ord(char)<=high for char in answer),answer
        for other,(low,high) in RANGES.items():
            if other!=language and not (language=='Hinglish' and other=='हिंदी'): assert not any(low<=ord(char)<=high for char in answer),answer
        async def send_audio():
            for offset in range(0,len(pcm),3200):
                await live.send_realtime_input(audio=types.Blob(data=pcm[offset:offset+3200],mime_type='audio/pcm;rate=16000'))
                await asyncio.sleep(.1)
        async def receive():
            nonlocal chunks
            async for response in live.receive():
                sc=response.server_content
                if sc and sc.model_turn: chunks+=sum(bool(part.inline_data) for part in sc.model_turn.parts or [])
                if response.tool_call:
                    calls.extend({'name':call.name,'args':dict(call.args or {})} for call in response.tool_call.function_calls or [])
                    return
                if sc and sc.turn_complete: return
        await asyncio.gather(send_audio(),receive())
    assert calls and calls[0]['name']=='submit_task',calls
    args=calls[0]['args'];assert args.get('cartons_damaged')==3 and (args.get('cartons_received')==20 or args.get('received_as_document') is True),calls
    return {'language':language,'passed':True,'document_answer':answer,'tool_calls':calls,'snr_db':15,'model':get_model_id('voice_live')}


async def main():
    output=[];target=Path('artifacts/enterprise-voice-evaluation.json')
    for language,(question,statement) in CASES.items():
        print('Evaluating '+language,flush=True)
        try: result=await asyncio.wait_for(case(language,question,statement),timeout=100)
        except Exception as exc: result={'language':language,'passed':False,'error':str(exc)}
        output.append(result);target.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False),flush=True)
    assert all(row['passed'] for row in output),'Voice evaluation failures; inspect the report'


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');asyncio.run(main())
