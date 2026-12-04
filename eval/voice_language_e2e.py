"""Native-audio language checks over the real Bolo/Gemini Live transport.

Uses synthesized speech as microphone input. Measures language/script consistency,
not real-person accent coverage or field-noise accuracy. No transactions are run.
"""
import asyncio, base64, io, json, sys, time, wave
from pathlib import Path
from urllib.parse import urlencode
import httpx
import numpy as np
import websockets
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agents.model_config import get_model_id

CASES = {
    'English': 'Hello Bolo. Please tell me what document I should upload.',
    'Hinglish': 'Namaste Bolo. Kaunsa document upload karna hai, bataiye.',
    'हिंदी': 'नमस्ते बोलो। मुझे कौन सा दस्तावेज़ भेजना है, बताइए।',
    'తెలుగు': 'నమస్తే బోలో. నేను ఏ పత్రం పంపాలో చెప్పండి.',
    'தமிழ்': 'வணக்கம் போலோ. நான் எந்த ஆவணத்தை அனுப்ப வேண்டும் என்று சொல்லுங்கள்.',
}
RANGES = {'हिंदी': (0x900,0x97f), 'తెలుగు': (0xc00,0xc7f), 'தமிழ்': (0xb80,0xbff)}

def assert_script(language, text):
    assert text.strip() and '[BOLO EVENT]' not in text and 'svgsvg' not in text, text
    if language in RANGES:
        low, high=RANGES[language]
        assert any(low <= ord(char) <= high for char in text), text
    for other,(low,high) in RANGES.items():
        if other != language:
            assert not any(low <= ord(char) <= high for char in text), f'{language} used {other}: {text}'

async def scenario(language, words):
    # Synthesize an actual audio input in the requested language.
    async with httpx.AsyncClient(timeout=65) as http:
        response=await http.post('http://127.0.0.1:8000/api/speak',json={'text':words,'language':language})
        response.raise_for_status()
    with wave.open(io.BytesIO(response.content)) as wav:
        pcm=np.frombuffer(wav.readframes(wav.getnframes()),dtype=np.int16).astype(float)
        rate=wav.getframerate()
    pcm=np.interp(np.arange(int(len(pcm)*16000/rate))*rate/16000,np.arange(len(pcm)),pcm).astype(np.int16)
    pcm=np.concatenate([pcm,np.zeros(16000,dtype=np.int16)])
    result={'language':language,'model':get_model_id('voice_live'),'audio_chunks':0,'replies':[],'heard':''}
    url='ws://127.0.0.1:8000/ws/agent?'+urlencode({'language':language,'worker':'Arjun','session_id':f'eval-{time.time_ns()}','tenant_id':'demo-warehouse'})
    async with websockets.connect(url) as ws:
        async def receive_turn(ready=False):
            reply=''
            async with asyncio.timeout(55):
                while True:
                    event=json.loads(await ws.recv());kind=event.get('type')
                    if ready and kind=='agent_ready': return
                    if kind=='audio_pcm24': result['audio_chunks']+=1
                    if kind=='input_transcript': result['heard']+=event.get('text','')
                    if kind=='output_transcript': reply+=event.get('text','')
                    if kind=='error': raise RuntimeError(event.get('detail'))
                    if kind=='tool_call': raise AssertionError('A document question must not create a transaction')
                    if not ready and kind=='turn_complete' and reply.strip():
                        assert_script(language,reply);result['replies'].append(reply);return
        await receive_turn(True)
        await ws.send(json.dumps({'type':'context','text':'Greet Arjun briefly and ask for the delivery challan in the configured language. Do not create a task.'}))
        await receive_turn()
        # Feed PCM16 audio at microphone cadence while receiving the answer.
        async def send_audio():
            data=pcm.tobytes()
            for offset in range(0,len(data),3200):
                await ws.send(json.dumps({'type':'audio_pcm16','data':base64.b64encode(data[offset:offset+3200]).decode()}))
                await asyncio.sleep(.1)
        started=time.monotonic()
        await asyncio.gather(send_audio(),receive_turn())
        result['audio_roundtrip_seconds']=round(time.monotonic()-started,2)
        assert result['audio_chunks']>0 and result['heard'].strip(), result
    result['passed']=True
    return result

async def main():
    results=[]
    for language,words in CASES.items():
        print(f'Testing {language}...',flush=True)
        try: result=await scenario(language,words)
        except Exception as error: result={'language':language,'passed':False,'error':str(error)}
        results.append(result)
        Path('artifacts/voice-language-report.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False),flush=True)
    assert all(row['passed'] for row in results), 'Some language checks failed; see report'

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    asyncio.run(main())
