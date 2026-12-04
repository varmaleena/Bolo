"""Gemini Live API bidirectional PCM audio bridge (16 kHz in -> 24 kHz out)."""

from __future__ import annotations

import asyncio
import base64
from voice.languages import send_live_text
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from agents.model_config import get_model_id, get_vertex_genai_client
from voice.live_tools import build_live_connect_config


def _ensure_target_script(text: str, language: str) -> str:
    """If Gemini Live ASR outputs the wrong Indic script (e.g. Devanagari for Telugu), transliterate it."""
    import os
    import re

    if not text.strip() or os.getenv("BOLO_LIVE_MODELS", "0") != "1":
        return text
    wrong_script = (
        (language == "తెలుగు" and re.search(r"[\u0900-\u097F\u0B80-\u0BFF]", text))
        or (language == "हिंदी" and re.search(r"[\u0C00-\u0C7F\u0B80-\u0BFF]", text))
        or (language == "தமிழ்" and re.search(r"[\u0900-\u097F\u0C00-\u0C7F]", text))
    )
    if not wrong_script:
        return text
    try:
        from google.genai import types
        from agents.model_config import get_model_id, get_vertex_genai_client

        client = get_vertex_genai_client("flash")
        resp = client.models.generate_content(
            model=get_model_id("flash"),
            contents=f"Transliterate this text phonetically into {language} script only. Return ONLY the transliterated text: {text}",
            config=types.GenerateContentConfig(
                temperature=0,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        out = (resp.text or "").strip()
        return out or text
    except Exception:
        return text


async def run_live_audio_bridge(
    websocket: WebSocket,
    resumption_handle: str | None = None,
    language: str = "English",
) -> None:
    """Bridge browser PCM16 audio frames to Vertex AI Gemini Live API."""
    await websocket.accept()
    client = get_vertex_genai_client("voice_live")
    model_id = get_model_id("voice_live")
    cfg = build_live_connect_config(resumption_handle=resumption_handle, language=language)

    try:
        async with client.aio.live.connect(model=model_id, config=cfg) as session:
            async def _browser_to_gemini() -> None:
                while True:
                    msg = await websocket.receive_json()
                    if msg.get("type") == "audio_pcm16" and msg.get("data"):
                        pcm_bytes = base64.b64decode(msg["data"])
                        await session.send_realtime_input(
                            audio={"data": pcm_bytes, "mime_type": "audio/pcm;rate=16000"}
                        )
                    elif msg.get("type") == "text" and msg.get("text"):
                        await send_live_text(session, str(msg["text"]))

            async def _gemini_to_browser() -> None:
                async for response in session.receive():
                    server_content = getattr(response, "server_content", None)
                    if server_content is None:
                        continue
                    if getattr(server_content, "interrupted", False):
                        await websocket.send_json({"type": "interrupted"})
                    in_tr = getattr(server_content, "input_transcription", None)
                    if in_tr and getattr(in_tr, "text", None):
                        finished = bool(getattr(in_tr, "finished", False))
                        txt = await asyncio.to_thread(_ensure_target_script, in_tr.text, language) if finished else in_tr.text
                        await websocket.send_json(
                            {
                                "type": "input_transcript",
                                "text": txt,
                                "finished": finished,
                            }
                        )
                    out_tr = getattr(server_content, "output_transcription", None)
                    if out_tr and getattr(out_tr, "text", None):
                        await websocket.send_json({"type": "output_transcript", "text": out_tr.text})
                    if getattr(server_content, "turn_complete", False):
                        await websocket.send_json({"type": "turn_complete"})
                    model_turn = getattr(server_content, "model_turn", None)
                    if model_turn:
                        for part in getattr(model_turn, "parts", []):
                            inline = getattr(part, "inline_data", None)
                            if inline and getattr(inline, "data", None):
                                await websocket.send_json(
                                    {
                                        "type": "audio_pcm24",
                                        "data": base64.b64encode(inline.data).decode("ascii"),
                                    }
                                )
                            text = getattr(part, "text", None)
                            if text:
                                await websocket.send_json({"type": "transcript", "role": "assistant", "text": text})

            await asyncio.gather(_browser_to_gemini(), _gemini_to_browser())
    except WebSocketDisconnect:
        return
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "detail": str(exc)})
        except Exception:
            pass
