import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {transform} from 'esbuild';
const source=await fs.readFile(new URL('../src/liveAgent.ts',import.meta.url),'utf8');
const {code}=await transform(source,{loader:'ts',format:'esm',target:'es2022'});
const {LiveAgent}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
test('device voice proof includes scheduling delay once and excludes typed turns',()=>{
 const originalFetch=globalThis.fetch;const requests=[];globalThis.fetch=(url,options)=>{requests.push({url,body:JSON.parse(options.body)});return Promise.resolve({ok:true});};
 try{
  const events=[];const agent=new LiveAgent({language:'English',worker:'Test',tenantId:'test',sessionId:'session',onEvent:event=>events.push(event)});
  agent.play=()=>40;agent.lastInputKind='audio';agent.lastSpeechAt=performance.now()-600;agent.awaitingReply=true;agent.speechTurnId='one';
  agent.onMessage({data:JSON.stringify({type:'audio_pcm24',data:''})});
  agent.onMessage({data:JSON.stringify({type:'audio_pcm24',data:''})});
  assert.equal(requests.length,1);assert.equal(requests[0].url,'/api/competition-evidence/device-voice');
  assert.ok(requests[0].body.milliseconds>=640 && requests[0].body.milliseconds<1000);
  agent.lastInputKind='text';agent.lastSpeechAt=performance.now()-600;agent.awaitingReply=true;agent.speechTurnId='two';
  agent.onMessage({data:JSON.stringify({type:'audio_pcm24',data:''})});
  agent.onMessage({data:JSON.stringify({type:'tool_call',name:'confirm',args:{decision:'yes'}})});
  assert.equal(requests.length,1);assert.equal(events.at(-1).client_speech_end_ms,null);
 }finally{globalThis.fetch=originalFetch;}
});

test('blocked mobile audio never reports speaking and unlock repeats speech without tools',async()=>{
 const events=[];const sent=[];let scheduled=0;
 const agent=new LiveAgent({language:'English',worker:'Test',tenantId:'test',sessionId:'session',onEvent:event=>events.push(event)});
 const ctx={state:'suspended',sampleRate:48000,destination:{},currentTime:0,
  resume(){this.state='running';return Promise.resolve();},
  createBuffer(){return {duration:.02,getChannelData:()=>new Float32Array(1)};},
  createBufferSource(){return {connect(){},start(){scheduled++;},stop(){}};}};
 agent.ctx=ctx;agent.connected=true;agent.sendContext=text=>sent.push(text);
 assert.equal(agent.play('AAA='),null);
 assert.equal(agent.speaking,false);assert.equal(scheduled,0);
 assert.equal(events.at(-1).type,'audio_blocked');
 agent.play('AAA=');assert.equal(events.filter(e=>e.type==='audio_blocked').length,1);
 assert.equal(await agent.enableAudio(),true);
 assert.equal(events.at(-1).type,'audio_unlocked');assert.equal(sent.length,1);
 assert.match(sent[0],/Do not repeat or execute any tool action/);
 agent.play('AAA=');assert.equal(agent.speaking,true);
 assert.equal(await agent.enableAudio(),true);assert.equal(sent.length,1);
});

test('Safari interrupted audio offers recovery instead of silently queueing samples',()=>{
 const events=[];
 const agent=new LiveAgent({language:'English',worker:'Test',tenantId:'test',sessionId:'session',onEvent:e=>events.push(e)});
 agent.ctx={state:'interrupted'};
 assert.equal(agent.play('AAA='),null);assert.equal(agent.speaking,false);
 assert.equal(events.at(-1).type,'audio_blocked');
});
