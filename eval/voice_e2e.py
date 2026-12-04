"""End-to-end voice test against the real-time agent (/ws/agent) with real synthesized speech and noise.

What it does, per scenario:
  1. Synthesizes each worker line as speech with Gemini (via the gateway's /api/speak), resamples to 16 kHz PCM,
     and optionally mixes broadband "dock" noise at a target SNR.
  2. Streams the audio into /ws/agent in real time (100 ms frames), then silence, like a live microphone.
  3. Records transcripts, tool calls, voice latency (end of speech -> first reply audio, measured by the gateway),
     barge-in (interrupted events) and the task outcome. The manager approval is done through the real API.

Usage:  python eval/voice_e2e.py [--noise-snr 10] [--scenario hero|clarify|cancel|all] [--out eval/voice_report.md]
Needs a running gateway with BOLO_LIVE_MODELS=1, plus the demo ERP.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import io
import json
import os
import statistics
import sys
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import websockets

BASE = os.getenv("BOLO_BASE_URL", "http://127.0.0.1:8000")
WS = BASE.replace("https://", "wss://").replace("http://", "ws://") + "/ws/agent"
TENANT = "demo-warehouse"
FRAME_MS = 100
CACHE = Path(__file__).resolve().parent / "audio" / "tts_cache"

SCENARIOS: dict[str, list[dict[str, Any]]] = {
    # The hero story: report, interrupt Bolo mid-read-back with a correction, confirm, manager approves.
    "hero": [
        {"say": "Sharma Traders ka maal aaya hai, pachees carton, teen damaged hain.", "expect_tool": "submit_task"},
        {"say": "Ruko, pachees nahi, atthaees carton.", "expect_tool": "apply_correction", "barge_in": True},
        {"say": "Haan, theek hai, confirm.", "expect_tool": "confirm"},
    ],
    # Ambiguous supplier must trigger a clarification question, never a guess.
    "clarify": [
        {"say": "Sharma ka maal aaya hai, das carton, ek damaged.", "expect_tool": None, "expect_question": True},
        {"say": "Sharma Textiles.", "expect_tool": "submit_task"},
        {"say": "Nahi, cancel kar do.", "expect_tool": "confirm"},
    ],
    # Tamil-English mix.
    "tanglish": [
        {"say": "Patel Packaging la irundhu irubathu box vandhuchu, rendu damage aagiduchu.", "expect_tool": "submit_task"},
        {"say": "Cancel pannunga.", "expect_tool": "confirm"},
    ],
}


@dataclass
class TurnResult:
    say: str
    tools: list[str] = field(default_factory=list)
    heard: str = ""
    replied: str = ""
    latency_ms: int | None = None
    interrupted: bool = False


def _speech_pcm16k(text: str, language: str) -> np.ndarray:
    """Get speech for `text` as 16 kHz int16 mono (cached on disk)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    key = CACHE / f"{hashlib.sha1((language + '|' + text).encode()).hexdigest()[:16]}.wav"
    if not key.exists():
        resp = httpx.post(f"{BASE}/api/speak", json={"text": text, "language": language}, timeout=60)
        resp.raise_for_status()
        key.write_bytes(resp.content)
    with wave.open(io.BytesIO(key.read_bytes())) as w:
        rate = w.getframerate()
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    # Resample to 16 kHz by linear interpolation.
    n_out = int(len(pcm) * 16000 / rate)
    x_old = np.linspace(0, 1, num=len(pcm), endpoint=False)
    x_new = np.linspace(0, 1, num=n_out, endpoint=False)
    return np.interp(x_new, x_old, pcm).astype(np.float32)


def _mix_noise(speech: np.ndarray, snr_db: float | None, seed: int = 7) -> np.ndarray:
    if snr_db is None:
        return speech
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(len(speech)).astype(np.float32)
    # Shape it like dock noise: low-frequency rumble plus hiss and a 100 Hz hum.
    noise = np.convolve(noise, np.ones(8) / 8, mode="same")
    t = np.arange(len(speech)) / 16000
    noise += 0.5 * np.sin(2 * np.pi * 100 * t).astype(np.float32)
    p_speech = np.mean(speech**2) + 1e-9
    p_noise = np.mean(noise**2) + 1e-9
    noise *= np.sqrt(p_speech / (p_noise * 10 ** (snr_db / 10)))
    return speech + noise


def _to_frames(pcm: np.ndarray) -> list[bytes]:
    clipped = np.clip(pcm, -32768, 32767).astype(np.int16).tobytes()
    step = 16000 * 2 * FRAME_MS // 1000
    return [clipped[i : i + step] for i in range(0, len(clipped), step)]


async def run_scenario(name: str, snr_db: float | None, language: str) -> dict[str, Any]:
    turns = SCENARIOS[name]
    session_id = f"eval-{name}-{int(time.time())}"
    url = f"{WS}?session_id={session_id}&tenant_id={TENANT}&language={language}&worker=Ramesh"
    results: list[TurnResult] = []
    events: list[dict[str, Any]] = []
    task_id: str | None = None
    task_status: str | None = None
    model_speaking = asyncio.Event()
    turn_done = asyncio.Event()
    current: TurnResult | None = None

    async with websockets.connect(url, max_size=None) as ws:

        async def reader() -> None:
            nonlocal task_id, task_status
            async for raw in ws:
                e = json.loads(raw)
                events.append({k: v for k, v in e.items() if k != "data"})
                t = e.get("type")
                if t == "audio_pcm24":
                    model_speaking.set()
                elif t == "turn_complete":
                    model_speaking.clear()
                    turn_done.set()
                elif t == "interrupted" and current is not None:
                    current.interrupted = True
                    model_speaking.clear()
                elif t == "tool_call" and current is not None:
                    current.tools.append(e["name"])
                elif t == "input_transcript" and current is not None:
                    current.heard += e.get("text", "")
                elif t == "output_transcript" and current is not None:
                    current.replied += e.get("text", "")
                elif t == "latency" and current is not None and current.latency_ms is None:
                    current.latency_ms = e.get("last_ms")
                elif t == "task_update":
                    task_id = e.get("task_id")
                elif t == "task_result":
                    task_status = e.get("status")

        reader_task = asyncio.create_task(reader())
        await asyncio.sleep(1.0)

        async def stream(frames: list[bytes]) -> None:
            for fr in frames:
                await ws.send(json.dumps({"type": "audio_pcm16", "data": base64.b64encode(fr).decode()}))
                await asyncio.sleep(FRAME_MS / 1000)

        silence = _to_frames(np.zeros(16000 * 2, dtype=np.float32))
        for i, turn in enumerate(turns):
            pcm = _mix_noise(_speech_pcm16k(turn["say"], language), snr_db, seed=i)
            current = TurnResult(say=turn["say"])
            results.append(current)
            if turn.get("barge_in"):
                # Interrupt: start talking as soon as Bolo starts speaking its read-back.
                try:
                    await asyncio.wait_for(model_speaking.wait(), timeout=15)
                    await asyncio.sleep(0.6)
                except asyncio.TimeoutError:
                    pass
            else:
                # Let Bolo finish its previous turn first.
                try:
                    await asyncio.wait_for(turn_done.wait(), timeout=20)
                except asyncio.TimeoutError:
                    pass
            turn_done.clear()
            await stream(_to_frames(pcm))
            await stream(silence)
            try:
                await asyncio.wait_for(turn_done.wait(), timeout=25)
            except asyncio.TimeoutError:
                pass
            await asyncio.sleep(1.5)  # tool calls can add a second model turn

        # Wait for execution, approve as the manager, and let Bolo speak the outcome.
        outcome_spoken = ""
        for _ in range(60):
            if task_status:
                break
            await asyncio.sleep(1)
        if task_status == "awaiting_approval" and task_id:
            approvals = httpx.get(f"{BASE}/api/approvals", params={"tenant_id": TENANT}).json()
            apr = next((a for a in approvals if a["task_id"] == task_id and a["status"] == "pending"), None)
            if apr:
                tok = httpx.post(f"{BASE}/api/auth/session", json={"subject": "priya", "role": "manager", "tenant_id": TENANT, "pin": os.getenv("BOLO_MANAGER_PIN")}).json()
                current = TurnResult(say="[manager approves]")
                results.append(current)
                turn_done.clear()
                httpx.post(
                    f"{BASE}/api/approvals/{apr['id']}/decision",
                    json={"tenant_id": TENANT, "decision": "approved", "approver": "Priya", "reason": "ok"},
                    headers={"Authorization": f"Bearer {tok['access_token']}"},
                    timeout=120,
                )
                try:
                    await asyncio.wait_for(turn_done.wait(), timeout=25)
                except asyncio.TimeoutError:
                    pass
                outcome_spoken = current.replied
                task_status = httpx.get(f"{BASE}/api/tasks", params={"tenant_id": TENANT}).json()
                task_status = next((t["status"] for t in task_status if t["task_id"] == task_id), "unknown")
        reader_task.cancel()

    checks = []
    for turn, spec in zip(results, turns):
        if spec.get("expect_question"):
            # A clarification counts whether Bolo asked directly or via submit_task returning needs_clarification.
            ok = "?" in turn.replied or " ya " in turn.replied
        else:
            ok = spec["expect_tool"] in turn.tools if spec.get("expect_tool") else not turn.tools
        checks.append(ok)
    return {
        "scenario": name,
        "snr_db": snr_db,
        "language": language,
        "task_id": task_id,
        "final_status": task_status,
        "turns_ok": f"{sum(checks)}/{len(checks)}",
        "all_ok": all(checks),
        "turns": [t.__dict__ for t in results],
        "outcome_spoken": outcome_spoken,
    }


def write_report(runs: list[dict[str, Any]], out: Path) -> None:
    lats = [t["latency_ms"] for r in runs for t in r["turns"] if t["latency_ms"] is not None and t["latency_ms"] >= 150]
    lines = [
        "# Bolo voice end-to-end report",
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M')} by `eval/voice_e2e.py` against the live gateway (Gemini Live native audio on Vertex AI).",
        "Worker speech is Gemini-synthesized audio streamed in real time; noise is synthetic dock noise (rumble, hiss, 100 Hz hum) mixed at the stated SNR.",
        "",
        f"- Scenarios passed: {sum(r['all_ok'] for r in runs)}/{len(runs)}",
        f"- Voice latency (end of speech → first reply audio, gateway-measured): "
        + (f"p50 {int(statistics.median(lats))} ms, p95 {int(sorted(lats)[min(len(lats) - 1, int(round(0.95 * (len(lats) - 1))))])} ms, n={len(lats)}" if lats else "n/a"),
        f"- Barge-in turns where Bolo stopped speaking: {sum(1 for r in runs for t in r['turns'] if t['interrupted'])}",
        "",
    ]
    for r in runs:
        lines += [f"## {r['scenario']} ({r['language']}, SNR {r['snr_db'] if r['snr_db'] is not None else 'clean'} dB) — {'PASS' if r['all_ok'] else 'FAIL'}",
                  f"Task {r['task_id']} → {r['final_status']}", "", "| Worker said | Heard | Tools | Bolo replied | Latency | Interrupted |", "|---|---|---|---|---:|---|"]
        for t in r["turns"]:
            lines.append(
                f"| {t['say']} | {t['heard'].strip()} | {', '.join(t['tools']) or '—'} | {t['replied'].strip()[:160]} | "
                f"{t['latency_ms'] if t['latency_ms'] is not None else '—'} | {'yes' if t['interrupted'] else ''} |"
            )
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="hero", choices=[*SCENARIOS, "all"])
    ap.add_argument("--noise-snr", type=float, default=None, help="dB SNR of mixed noise; omit for clean audio")
    ap.add_argument("--language", default="Hinglish")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "voice_report.md"))
    args = ap.parse_args()
    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]
    runs = []
    for i, n in enumerate(names):
        if i:
            time.sleep(20)  # spread Live sessions out; the project's Live quota is per minute
        lang = "Tanglish" if n == "tanglish" else args.language
        try:
            res = asyncio.run(run_scenario(n, args.noise_snr, lang))
        except Exception as exc:  # record a dropped connection as a failed scenario instead of aborting the run
            res = {"scenario": n, "snr_db": args.noise_snr, "language": lang, "task_id": None,
                   "final_status": f"error: {type(exc).__name__}", "turns_ok": "0", "all_ok": False, "turns": [],
                   "outcome_spoken": ""}
        print(json.dumps(res, ensure_ascii=False, indent=1))
        runs.append(res)
    write_report(runs, Path(args.out))
    print(f"report written to {args.out}")
    return 0 if all(r["all_ok"] for r in runs) else 1


if __name__ == "__main__":
    sys.exit(main())
