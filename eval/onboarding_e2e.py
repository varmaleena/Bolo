"""Exercise onboarding over its real native-audio WebSocket with scripted text turns.

Checks generated audio, tool calls and the confirmation boundary. This does not
claim microphone/noise accuracy: no real person is recorded by this script.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import urlencode
import websockets

async def scenario(language):
    result = {'language': language, 'audio_chunks': 0, 'turns': [], 'profile': None}
    yes_sent = False
    url = 'ws://127.0.0.1:8000/ws/onboarding?' + urlencode({'language': language})
    async with websockets.connect(url, open_timeout=15) as ws:
        async def receive_turn(until_ready=False):
            spoken = ''
            async with asyncio.timeout(65):
                while True:
                    event = json.loads(await ws.recv())
                    kind = event.get('type')
                    if kind == 'audio_pcm24': result['audio_chunks'] += 1
                    if kind == 'output_transcript': spoken += event.get('text', '')
                    if kind == 'onboarding_complete':
                        assert yes_sent, 'Completed before the confirmation turn'
                        result['profile'] = event['profile']
                        return spoken
                    if kind == 'tool_result':
                        print(json.dumps({'tool': event.get('name'), 'result': event.get('result')}, ensure_ascii=False), flush=True)
                    if kind == 'error': raise RuntimeError(event.get('detail'))
                    if until_ready and kind == 'agent_ready': return ''
                    if not until_ready and kind == 'turn_complete' and spoken.strip(): return spoken
        await receive_turn(True)
        phrases = {
            'English': ('My name is Arjun.', 'I work at Sharma Logistics, Hyderabad Dock 1.', 'Yes, my name is Arjun and that company is correct. Please continue.'),
            'Hinglish': ('Mera naam Arjun hai.', 'Main Hyderabad mein Sharma Logistics mein kaam karta hoon.', 'Haan, naam Arjun aur company Sharma Logistics sahi hai. Aage badhiye.'),
            'हिंदी': ('मेरा नाम अर्जुन है।', 'मैं हैदराबाद में शर्मा लॉजिस्टिक्स में काम करता हूँ।', 'हाँ, मेरा नाम अर्जुन और कंपनी शर्मा लॉजिस्टिक्स सही है। आगे बढ़िए।'),
            'తెలుగు': ('నా పేరు అర్జున్.', 'నేను హైదరాబాద్‌లో శర్మ లాజిస్టిక్స్‌లో పని చేస్తున్నాను.', 'అవును, నా పేరు అర్జున్, కంపెనీ శర్మ లాజిస్టిక్స్ సరైనవే. కొనసాగించండి.'),
            'தமிழ்': ('என் பெயர் அர்ஜுன்.', 'நான் ஹைதராபாத் ஷர்மா லாஜிஸ்டிக்ஸில் வேலை செய்கிறேன்.', 'ஆம், என் பெயர் அர்ஜுன், நிறுவனம் ஷர்மா லாஜிஸ்டிக்ஸ். விவரங்கள் சரி. தொடருங்கள்.'),
        }
        turns = [('context', f'Begin setup. Ask my name only in the configured language {language}.'), *[('text', text) for text in phrases[language]]]
        for index, (kind, text) in enumerate(turns):
            if index == 3: yes_sent = True
            await ws.send(json.dumps({'type': kind, 'text': text}))
            spoken = await receive_turn()
            result['turns'].append({'input': text, 'output': spoken})
            print(json.dumps({'language': language, 'turn': index, 'reply': spoken, 'completed': bool(result['profile'])}, ensure_ascii=False), flush=True)
            if result['profile']: break
        assert result['profile'], 'No profile completed after explicit confirmation'
        assert result['audio_chunks'] > 0, 'No native audio output'
        assert result['profile']['lang'] == language
        assert 'Sharma' in result['profile']['org']['name']
        result['passed'] = True
    return result

async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--language', default='English')
    args = parser.parse_args()
    result = await scenario(args.language)
    slug = {'English':'english','Hinglish':'hinglish','हिंदी':'hindi','తెలుగు':'telugu','தமிழ்':'tamil'}[args.language]
    target = Path(f'artifacts/onboarding-{slug}.json')
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': True, 'audio_chunks': result['audio_chunks'], 'report': str(target)}), flush=True)

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    asyncio.run(main())
