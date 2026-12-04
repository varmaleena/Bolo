import test from 'node:test';
import assert from 'node:assert/strict';
import { workerPhase,workerUx } from '../src/workerUx.ts';
test('worker guidance follows actual task states instead of showing success for failed or pending work',()=>{
 const base={status:'',pending:false,document:false};
 assert.equal(workerPhase(base),'upload');
 assert.equal(workerPhase({...base,document:true}),'describe');
 assert.equal(workerPhase({...base,pending:true}),'confirm');
 for(const status of ['queued','running'])assert.equal(workerPhase({...base,status}),'processing');
 assert.equal(workerPhase({...base,status:'awaiting_approval',receipt:'Completed'}),'pending');
 for(const status of ['failed','blocked','rejected'])assert.equal(workerPhase({...base,status,receipt:'Completed'}),'failed');
 assert.equal(workerPhase({...base,status:'undone',receipt:'Completed'}),'cancelled');
 assert.equal(workerPhase({...base,status:'done'}),'complete');
});
test('guidance, microphone recovery and document controls cover every supported language',()=>{
 for(const language of ['English','Hinglish','हिंदी','తెలుగు','தமிழ்']){
  const copy=workerUx(language);
  for(const key of ['upload','describe','confirm','processing','pending','complete','failed','cancelled','thinking','paused','micHelp','enableMic','source','evidence','open','edit'])assert.ok(copy[key],`${language}: ${key}`);
  if(!['English','Hinglish'].includes(language))assert.notEqual(copy.thinking,workerUx('English').thinking);
 }
});
