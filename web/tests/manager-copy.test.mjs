import test from 'node:test';
import assert from 'node:assert/strict';
import { managerCopy } from '../src/managerCopy.ts';
test('all manager locales retain every label and exact version placeholder',()=>{
 const reference=managerCopy('English');
 for(const language of ['English','Hinglish','हिंदी','తెలుగు','தமிழ்']){
  const labels=managerCopy(language);
  assert.deepEqual(Object.keys(labels).sort(),Object.keys(reference).sort());
  for(const value of Object.values(labels))assert.ok(value.trim());
  assert.ok(labels.version.includes('{version}'));
  if(!['English','Hinglish'].includes(language))assert.notEqual(labels.reviewTitle,reference.reviewTitle);
 }
});
