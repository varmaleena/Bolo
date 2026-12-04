import test from 'node:test';
import assert from 'node:assert/strict';
import { cleanChatText, voiceCopy } from '../src/voiceCopy.ts';
test('private context and SVG artifacts are removed from saved chat text', () => {
  assert.equal(cleanChatText('[BOLO EVENT] The worker is uploading the challan now.'), '');
  assert.equal(cleanChatText('నమస్తే.\n[BOLO EVENT] private'), 'నమస్తే.');
  assert.equal(cleanChatText('svgsvg'), '');
  assert.equal(cleanChatText('చలాన్ పంపండి.'), 'చలాన్ పంపండి.');
});
test('Telugu voice controls have Telugu copy rather than Hinglish placeholders', () => {
  assert.match(voiceCopy['తెలుగు'].listening, /వింటున్నాను/);
  assert.doesNotMatch(Object.values(voiceCopy['తెలుగు']).join(' '), /Sun raha|Bolo se|[\u0900-\u097f]/);
  for (const value of Object.values(voiceCopy)) assert.ok(value.connecting && value.listening && value.speaking && value.saved);
});
