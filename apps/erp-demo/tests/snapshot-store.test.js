const {test} = require('node:test');
const assert = require('node:assert/strict');
const {SnapshotStore} = require('../src/snapshot-store');

function memoryBucket() {
 const objects=new Map();let sequence=0;
 return {objects,file(name,options={}) {let file={metadata:{},
   async getMetadata(){const row=objects.get(name);if(!row)throw {code:404};return [{generation:row.generation}];},
   async download(){const row=objects.get(name);assert.equal(options.generation,row.generation);return [row.data];},
   async save(data,config){const current=objects.get(name);if(String(config.preconditionOpts.ifGenerationMatch)!==(current?.generation || '0'))throw {code:412};const generation=String(++sequence);objects.set(name,{data:Buffer.from(data),generation});file.metadata={generation};}
 };return file;}};
}
test('fresh process restores committed data; stale writers cannot overwrite it',async()=>{
 const bucket=memoryBucket(),one=new SnapshotStore(bucket),two=new SnapshotStore(bucket);
 const empty=await one.load('org-a');assert.equal(empty.data,null);
 await one.save('org-a',Buffer.from('receipt-1'),empty.generation);
 const first=await two.load('org-a');assert.equal(first.data.toString(),'receipt-1');
 await one.save('org-a',Buffer.from('receipt-2'),first.generation);
 await assert.rejects(two.save('org-a',Buffer.from('lost-update'),first.generation),{status:409});
 assert.equal((await two.load('org-a')).data.toString(),'receipt-2');
 assert.equal((await two.load('org-b')).data,null);
 assert.throws(()=>one.name('../org-a'));
});
test('storage outages propagate instead of acknowledging a local-only write',async()=>{
 const store=new SnapshotStore({file(){return {save:async()=>{throw {code:503};}};}});
 await assert.rejects(store.save('org-a',Buffer.from('receipt'),'0'),{code:503});
});
