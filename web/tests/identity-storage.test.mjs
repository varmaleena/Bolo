import test from 'node:test';
import assert from 'node:assert/strict';
import { setIdentity, draftStorage, clearPrivateDrafts } from '../src/identity.ts';

test('shared devices use tab storage and logout clears private drafts', () => {
  const storage = () => {
    const value = {};
    Object.defineProperty(value,'removeItem',{value(key){delete value[key]},enumerable:false});
    return value;
  };
  globalThis.localStorage=storage();globalThis.sessionStorage=storage();
  globalThis.window={localStorage,sessionStorage};
  setIdentity({user:{uid:'worker'},tenant_id:'org',memberships:[],organization:null,remember_device:false});
  assert.equal(draftStorage(),sessionStorage);
  localStorage['bolo.live.v1.worker.org.chat']='private';
  sessionStorage['bolo.live.v1.worker.org.chat']='private';
  localStorage['unrelated']='keep';
  setIdentity(null);
  assert.equal(localStorage['bolo.live.v1.worker.org.chat'],undefined);
  assert.equal(sessionStorage['bolo.live.v1.worker.org.chat'],undefined);
  assert.equal(localStorage.unrelated,'keep');
  setIdentity({user:{uid:'worker'},tenant_id:'org',memberships:[],organization:null,remember_device:true});
  assert.equal(draftStorage(),localStorage);
  clearPrivateDrafts();setIdentity(null);
});
