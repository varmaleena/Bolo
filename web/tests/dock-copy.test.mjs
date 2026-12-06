import {test} from 'node:test';
import assert from 'node:assert/strict';
import {dockCopy,dockRequestError} from '../src/dockCopy.ts';
test('dock controls, errors and voice activation have complete localized copy',()=>{
 const english=dockCopy('English');
 for(const language of ['English','Hinglish','हिंदी','తెలుగు','தமிழ்']){
  const copy=dockCopy(language);
  assert.deepEqual(Object.keys(copy),Object.keys(english));
  for(const [key,value] of Object.entries(copy))assert.ok(typeof value==='string' && value.trim(),`${language}.${key}`);
 }
 for(const [language,script] of [['हिंदी',/[\u0900-\u097f]/],['తెలుగు',/[\u0c00-\u0c7f]/],['தமிழ்',/[\u0b80-\u0bff]/]]){
  assert.match(dockCopy(language).voiceStart,script);
  assert.match(dockCopy(language).report,script);
 }
});
test('missing-field and permission feedback stays in the selected language',()=>{
 const response=new Response('',{status:422,headers:{'X-Bolo-Missing-Field':'vehicle_no'}});
 assert.match(dockRequestError('తెలుగు',response,'What is the vehicle number?'),/వాహనం/);
 assert.doesNotMatch(dockRequestError('हिंदी',new Response('',{status:403}),'Forbidden'),/Forbidden/);
 assert.equal(dockRequestError('English',new Response('',{status:422}),'Readable source required'),'Readable source required');
});
