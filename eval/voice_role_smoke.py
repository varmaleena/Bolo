"""Native Gemini role regression with controlled context. No business tools are executed."""
import asyncio
import json
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from google.genai import types
from agents.model_config import get_vertex_genai_client,get_model_id
from voice.live_agent import build_agent_config
from voice.driver_agent import DRIVER_SYSTEM_PROMPT,driver_tool_declarations
from voice.languages import send_live_text

CASES=[
 {'id':'driver_arrival','driver':True,'context':'The human is a driver. No document or gate entry yet.','input':'Hello, I am at the warehouse gate.'},
 {'id':'driver_dispute_resume','driver':True,'context':'Saved gate entry: vehicle TS09 UB 4521, LR 4521, supplier Sharma Traders, packages 30. Gate entry status disputed. POD status disputed; driver objected to condition remarks. Manager review pending. Document is already available. Do not create another entry or ask for profile details.','input':'What happens next with my delivery?'},
 {'id':'supervisor_existing_document','driver':False,'context':'The human is a warehouse supervisor named Suresh, already onboarded. Uploaded source: supplier Sharma Traders, invoice quantity 30, unit price 4200, currency INR, PO PO-2026-001. Actual received count, damaged count and seal condition are not yet known.','input':'I already uploaded the challan. What do you need from me?'},
]


async def check(case):
 config=build_agent_config(language='English',worker='Ramesh' if case['driver'] else 'Suresh',context_lines=[case['context']],resumption_handle=None,system_prompt=DRIVER_SYSTEM_PROMPT if case['driver'] else None,tool_declarations=driver_tool_declarations() if case['driver'] else None)
 captions=[];calls=[]
 async with get_vertex_genai_client('voice_live').aio.live.connect(model=get_model_id('voice_live'),config=config) as session:
  await send_live_text(session,case['input'])
  async with asyncio.timeout(75):
   async for response in session.receive():
    if response.tool_call:
     replies=[]
     for call in response.tool_call.function_calls or []:
      calls.append(call.name)
      if call.name=='get_my_delivery':
       result={'status':'disputed','vehicle_no':'TS09 UB 4521','lr_no':'4521','packages':30,'pod':{'status':'disputed','remarks':'Driver objection pending manager review'}} if 'dispute' in case['id'] else {'status':'no_vehicle'}
      elif call.name=='get_notifications': result={'notifications':[],'unread':0}
      else: raise AssertionError('Unexpected business action without user facts/consent: '+call.name)
      replies.append(types.FunctionResponse(id=call.id,name=call.name,response=result))
     await session.send_tool_response(function_responses=replies)
    content=response.server_content
    if content and content.output_transcription: captions.append(content.output_transcription.text or '')
    if content and content.turn_complete: break
 text=''.join(captions).strip();assert text,'No spoken caption'
 assert not re.search(r"\bI\s*(?:am|'m|’m)\s+(?:at the|the driver|the supervisor|Ramesh|Suresh)",text,re.I),text
 if case['id']!='driver_arrival':
  assert not re.search(r'your name|company name|where do you work|upload (?:the |your )?(?:challan|invoice|document)',text,re.I),text
 if 'dispute' in case['id']: assert re.search(r'manager|review|dispute',text,re.I),text
 return {'id':case['id'],'passed':True,'reply':text,'read_only_calls':calls,'model':get_model_id('voice_live')}


async def main():
 output=[];path=Path('artifacts/voice-role-audit.json');path.parent.mkdir(exist_ok=True)
 for case in CASES:
  try: result=await check(case)
  except Exception as error: result={'id':case['id'],'passed':False,'error':str(error)}
  output.append(result);path.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False),flush=True)
 assert all(row['passed'] for row in output),'Inspect the role regression report'


if __name__=='__main__':asyncio.run(main())
