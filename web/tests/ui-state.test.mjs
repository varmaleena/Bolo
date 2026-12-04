import test from 'node:test';
import assert from 'node:assert/strict';
import { filterApprovals, readDraft, statusLabel } from '../src/uiState.ts';
const rows = [
  { id: 'a', status: 'approved', payload: { supplier: 'Acme', po_ref: 'PO-01' } },
  { id: 'b', task_id: 'task-42', status: 'pending', payload: { supplier: 'Beta', po_ref: 'PO-02' } },
  { id: 'c', status: 'rejected', payload: null },
];
test('approval search combines status and normalized supplier, PO and task identifiers', () => {
  assert.deepEqual(filterApprovals(rows, ' acME ', 'approved').map(r => r.id), ['a']);
  assert.deepEqual(filterApprovals(rows, 'po-02', 'pending').map(r => r.id), ['b']);
  assert.deepEqual(filterApprovals(rows, 'TASK-42', 'all').map(r => r.id), ['b']);
  assert.deepEqual(filterApprovals(rows, 'Acme', 'pending'), []);
});
test('pending requests appear first without mutating source records', () => {
  assert.deepEqual(filterApprovals(rows, '', 'all').map(r => r.id), ['b','a','c']);
  assert.deepEqual(rows.map(r => r.id), ['a','b','c']);
});
test('draft recovery accepts recent state and rejects expired, corrupt and invalid data', () => {
  const now = 100000000;
  const storage = value => ({getItem: () => value});
  assert.equal(readDraft('name', '', storage(JSON.stringify({at: now - 100, value: 'Ramesh'})), now), 'Ramesh');
  for (const value of ['invalid', 'null', '{}', JSON.stringify({at: now - 86400000, value: 'old'}), JSON.stringify({at: now + 1, value: 'future'}), JSON.stringify({at: now, value: []})]) {
    assert.equal(readDraft('name', 'fallback', storage(value), now), 'fallback');
  }
  assert.equal(readDraft('name', 'fallback', {getItem: () => { throw Error('blocked'); }}, now), 'fallback');
});
test('task statuses use readable operational labels', () => {
  assert.equal(statusLabel('awaiting_approval'), 'Awaiting approval');
  assert.equal(statusLabel('done'), 'Completed');
  assert.equal(statusLabel('custom_state'), 'custom state');
});
