import test from 'node:test';
import assert from 'node:assert/strict';
import { signInDestination } from '../src/identity.ts';

test('demo sign-in keeps the selected screen and embedding parameters', () => {
  assert.equal(signInDestination('manager','/workspace?panel=1'),'/workspace?panel=1');
  assert.equal(signInDestination('employee','/worker?embed=1&demo_role=driver'),'/worker?embed=1&demo_role=driver');
  for(const target of ['https://example.com','//example.com','/api/erp-view','/login','/\\example.com']) assert.equal(signInDestination('manager',target),'/manager');
  assert.equal(signInDestination('employee',null),'/worker');
});
