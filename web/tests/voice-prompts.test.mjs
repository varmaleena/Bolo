import test from 'node:test';
import assert from 'node:assert/strict';
import { fallbackVoicePrompts, deliveryGreeting, driverStatusGreeting, dockGreeting, isOldDocumentGreeting, clearOpeningGreetings } from '../src/voicePrompts.ts';

test('language changes remove only introductory greetings, retaining business conversation',()=>{
 const greeting={role:'assistant',text:'Hello Ramesh. How can I help you?'};
 assert.deepEqual(clearOpeningGreetings([greeting]),[]);
 const business=[{role:'worker',text:'30 cartons arrived'},{role:'assistant',text:'3 damaged. Confirm?'}];
 assert.deepEqual(clearOpeningGreetings([greeting,...business]),business);
 assert.equal(clearOpeningGreetings([{role:'assistant',text:'Your gate entry is saved.'}]).length,1);
 assert.deepEqual(clearOpeningGreetings([{role:'assistant',text:'नमस्ते रमेश, मैं आपकी किस प्रकार सहायता कर सकता हूँ?'}]),[]);
});

test('obsolete opening upload greetings do not remain on screen',()=>{
 assert.equal(isOldDocumentGreeting('नमस्ते Ramesh, कृपया डिलीवरी चालान या बिल्टी दिखाइए।'),true);
 assert.equal(isOldDocumentGreeting('Hello Ramesh, please upload the delivery challan.'),true);
 assert.equal(isOldDocumentGreeting(deliveryGreeting('हिंदी','Ramesh')),false);
 assert.equal(isOldDocumentGreeting('कृपया डिलीवरी चालान भेजिए।'),false);
});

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
  for(const language of ['English','Hinglish','हिंदी','తెలుగు','தமிழ்']) {
    assert.doesNotMatch(deliveryGreeting(language,'Ramesh'),/upload|invoice|challan|चालान|बिल|చలాన్|బిల్లు|சலான்|விலைப்பட்டியல்/i);
  }
  assert.match(deliveryGreeting('English','Ramesh'),/How can I help you/);
});

test('saved driver status does not restart uploads or profile setup',()=>{
 for(const language of ['English','Hinglish','हिंदी','తెలుగు','தமிழ்']){
  for(const state of ['at_dock','unloaded','disputed','gated_out','refused']){
   assert.ok(driverStatusGreeting(language,state));
  }
  assert.equal(driverStatusGreeting(language,'unknown'),undefined);
 }
 assert.match(driverStatusGreeting('English','disputed'),/manager review/);
 assert.doesNotMatch(driverStatusGreeting('English','at_dock'),/upload|name|company/i);
 assert.match(dockGreeting('English',false),/provide.*challan/);
 assert.doesNotMatch(dockGreeting('English',false),/already uploaded/);
});
