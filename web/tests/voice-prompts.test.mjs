import test from 'node:test';
import assert from 'node:assert/strict';
import { fallbackVoicePrompts, deliveryGreeting } from '../src/voicePrompts.ts';

test('greetings and offline prompts use the chosen language, preserving worker names', () => {
  for (const [language, script] of [['తెలుగు', /[\u0c00-\u0c7f]/], ['हिंदी', /[\u0900-\u097f]/], ['தமிழ்', /[\u0b80-\u0bff]/]]) {
    const greeting = deliveryGreeting(language, 'Ramesh');
    assert.ok(greeting.includes('Ramesh'));
    assert.match(greeting, script);
    for (const text of Object.values(fallbackVoicePrompts(language))) {
      assert.match(text, script);
      assert.doesNotMatch(text, /Hello|Welcome|Please|What are/);
    }
  }
  assert.match(deliveryGreeting('English', 'Ramesh'), /^Hello Ramesh/);
  assert.match(deliveryGreeting('Hinglish', 'Ramesh'), /^Namaste Ramesh/);
});
