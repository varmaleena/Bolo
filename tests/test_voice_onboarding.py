"""Setup tool contracts: no model calls or microphone access."""
import asyncio
from types import SimpleNamespace

from voice.onboarding import match_companies, onboarding_tools, setup_handlers
from voice.live_agent import build_agent_config

ORGS = [
    {"id": "a", "name": "Sharma Logistics", "city": "Hyderabad", "roles": ["Warehouse Supervisor"], "aliases": ["sharma"]},
    {"id": "b", "name": "Sharma Transport", "city": "Delhi", "roles": ["Driver"], "aliases": ["sharma"]},
]


def test_company_lookup_preserves_ambiguity_and_exact_names():
    assert len(match_companies(ORGS, "sharma")) == 2
    assert [row['id'] for row in match_companies(ORGS, "Sharma Logistics")] == ['a']
    assert match_companies(ORGS, "") == []
    assert match_companies(ORGS, "zzzzzzzz") == []


def test_completion_requires_lookup_confirmation_and_valid_role():
    async def check():
        events = []
        async def send(event):
            events.append(event)
        session = SimpleNamespace(language="हिंदी", send=send)
        tools = setup_handlers(ORGS)
        args = {"name": "Arjun", "company_id": "a", "confirmed": True}
        assert "error" in await tools['complete_setup'](session, args)
        await tools['find_company'](session, {"query": "Sharma Logistics"})
        assert "error" in await tools['complete_setup'](session, {**args, "confirmed": False})
        assert "error" in await tools['complete_setup'](session, {**args, "role": "Admin"})
        assert events == []
        assert (await tools['complete_setup'](session, args))['status'] == 'completed'
        assert events[0]['profile']['lang'] == "हिंदी"
        assert events[0]['profile']['occ'] == 'Warehouse Supervisor'
        assert (await tools['complete_setup'](session, args))['status'] == 'already_completed'
        assert len(events) == 1
    asyncio.run(check())


def test_new_lookup_invalidates_previous_company_choice():
    async def check():
        tools = setup_handlers(ORGS)
        await tools['find_company'](None, {"query": "Sharma Logistics"})
        await tools['find_company'](None, {"query": "Sharma Transport"})
        result = await tools['complete_setup'](None, {"name": "Arjun", "company_id": "a", "confirmed": True})
        assert 'error' in result
    asyncio.run(check())


def test_setup_has_no_business_action_tools_and_keeps_native_audio():
    for language in ("English", "Hinglish", "हिंदी", "తెలుగు", "தமிழ்"):
        config = build_agent_config(language=language, worker="New worker", context_lines=[], resumption_handle=None, system_prompt="Profile setup only", tool_declarations=onboarding_tools())
        names = {tool.name for group in config.tools for tool in group.function_declarations}
        assert names == {'find_company', 'complete_setup'}
        assert config.input_audio_transcription is not None
        assert config.output_audio_transcription is not None
        assert language in str(config.system_instruction)
    default = build_agent_config(language="English", worker="Worker", context_lines=[], resumption_handle=None)
    assert any(tool.name == 'submit_task' for group in default.tools for tool in group.function_declarations)

def test_private_context_and_control_artifacts_are_not_public_captions():
    from voice.live_agent import public_transcript
    assert public_transcript('[BOLO EVENT] The worker is uploading the challan now.') == ''
    assert public_transcript('Hello.\n[BOLO EVENT] private context') == 'Hello.'
    assert public_transcript('<ctrl12>దయచేసి చలాన్ పంపండి. svgsvg') == 'దయచేసి చలాన్ పంపండి.'
    assert public_transcript('నమస్తే రమేష్. దయచేసి చలాన్ పంపండి.') == 'నమస్తే రమేష్. దయచేసి చలాన్ పంపండి.'
