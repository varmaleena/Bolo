import test from 'node:test';
import assert from 'node:assert/strict';
import { hasWorkerProfile,workerEntryView } from '../src/workerProfile.ts';
import { uiText,jobLabel,accessLabel } from '../src/uiLanguage.ts';
const organization={id:'org',name:'Company'};
const member={name:'Ramesh',job_role:'Lorry Unloading',language:'हिंदी',access_role:'employee',status:'active'};
test('a complete employee profile bypasses stale onboarding and old presentation screens',()=>{
 assert.equal(hasWorkerProfile(member,organization),true);
 for(const saved of ['onboard','home','manager','phone','review','receipt']) assert.equal(workerEntryView(true,saved),'phone');
});
test('missing employee details still require setup',()=>{
 for(const details of [{...member,name:''},{...member,language:''},{...member,status:'suspended'}]) assert.equal(hasWorkerProfile(details,organization),false);
 assert.equal(hasWorkerProfile(member,null),false);
 assert.equal(workerEntryView(false,'phone'),'onboard');
});
test('worker navigation, account labels and assigned job use the selected native language',()=>{
 for(const language of ['हिंदी','తెలుగు','தமிழ்']){
  const text=uiText(language);
  assert.notEqual(text.worker,'Worker');assert.notEqual(text.signOut,'Sign out');
  assert.notEqual(accessLabel('employee',language),'employee');assert.notEqual(jobLabel('Lorry Unloading',language),'Lorry Unloading');
 }
 assert.equal(uiText('unknown').worker,'Worker');
});
