import test from 'node:test';
import assert from 'node:assert/strict';
import {wav16} from '../src/trialAudio.ts';
test('field recordings export mono 16-kHz PCM with bounded signed samples',async()=>{
 const blob=wav16(new Float32Array([-2,-1,0,1,2]));
 const bytes=await blob.arrayBuffer(),view=new DataView(bytes);
 assert.equal(new TextDecoder().decode(bytes.slice(0,4)),'RIFF');
 assert.equal(view.getUint16(22,true),1);assert.equal(view.getUint32(24,true),16000);
 assert.equal(view.getUint16(34,true),16);assert.equal(view.getUint32(40,true),10);
 assert.equal(view.getInt16(44,true),-32768);assert.equal(view.getInt16(48,true),0);assert.equal(view.getInt16(52,true),32767);
});
