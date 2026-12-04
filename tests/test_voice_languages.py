"""Contract checks for all five supported voice languages."""
from types import SimpleNamespace
import asyncio
import pytest
from voice.languages import LANGUAGES, normalize_language, language_rule, speech_config, read_back_sentence, approval_sentence, fallback_role_prompts, send_live_text
from voice.live_agent import build_agent_config
from voice.live_tools import build_live_connect_config

@pytest.mark.parametrize('language', list(LANGUAGES))
def test_every_voice_entrypoint_uses_the_same_locale_and_policy(language):
    code = LANGUAGES[language][1]
    assert speech_config(language).language_code == code
    main = build_agent_config(language=language, worker='Test', context_lines=[], resumption_handle=None)
    legacy = build_live_connect_config(language=language)
    for config in (main, legacy):
        assert config.speech_config.language_code == code
        assert language_rule(language) in str(config.system_instruction)
    sentence = read_back_sentence(language, 'Supplier', 28, 3, 12600)
    assert all(value in sentence for value in ('Supplier', '28', '3', '12,600'))
    outcome = approval_sentence(language, 'approved', 'Priya', 'GR-42', '')
    assert 'Priya' in outcome and 'GR-42' in outcome
    prompts = fallback_role_prompts(language)
    assert '{name}' in prompts['ask_doc']
    assert len(prompts) == 5


def test_aliases_and_hinglish_are_not_silently_treated_as_english():
    assert normalize_language('hi-Latn') == 'Hinglish'
    assert normalize_language('te-IN') == 'తెలుగు'
    assert normalize_language('Tamil') == 'தமிழ்'
    assert 'carton aaye' in read_back_sentence('hi-Latn', 'Supplier', 28, 3, 12600)


def test_new_audio_model_uses_realtime_text_transport(monkeypatch):
    import voice.languages as module
    monkeypatch.setattr(module, 'load_models_config', lambda: {'models': {'voice_live': {'text_transport': 'realtime'}}})
    calls=[]
    async def realtime(**kwargs): calls.append(kwargs)
    asyncio.run(send_live_text(SimpleNamespace(send_realtime_input=realtime), 'Hello'))
    assert calls == [{'text': 'Hello'}]

def test_cumulative_or_repeated_model_captions_do_not_duplicate_sentences():
    from voice.live_agent import merge_caption
    assert merge_caption('Please send the challan.', 'Please send the challan.') == 'Please send the challan.'
    assert merge_caption('మీ పేరు ఏమిటి', 'మీ పేరు ఏమిటి?') == 'మీ పేరు ఏమిటి?'
    assert merge_caption('నమ', 'స్తే') == 'నమస్తే'

@pytest.mark.parametrize('language', list(LANGUAGES))
def test_fixed_prompts_and_outcomes_use_the_selected_script(language):
    from voice.languages import matches_language_script
    assert all(matches_language_script(value, language) for value in fallback_role_prompts(language).values())
    assert matches_language_script(read_back_sentence(language, 'Supplier', 28, 3, 12600), language)
    assert matches_language_script(approval_sentence(language, 'approved', 'Priya', 'GR-42', ''), language)
    if language != 'हिंदी': assert not matches_language_script('कृपया चालान भेजें', language)


@pytest.mark.parametrize('language', list(LANGUAGES))
def test_internal_english_events_keep_the_selected_language_from_the_first_word(language):
    from voice.languages import live_context_note
    for event in ('Welcome back Ramesh. Ask for the challan.', 'Connection restored. Continue.', 'Receipt GR-42 is ready.'):
        note = live_context_note(language, event)
        assert event in note
        assert note.endswith(language_rule(language))
        assert 'first spoken word' in note
        assert 'not a request to speak English' in note
