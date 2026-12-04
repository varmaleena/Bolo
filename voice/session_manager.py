"""Live voice session manager: barge-in, latency metrics (p50/p95), and challan/speech merge."""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import Any

from voice.challan import ChallanReadResult
from voice.languages import mismatch_sentence


@dataclass
class VoiceSessionState:
    """Tracks a single worker voice session, latencies, and challan prefill."""

    session_id: str
    tenant_id: str = "demo-warehouse"
    language: str = "hi-Latn"
    resumption_handle: str | None = None
    speaking: bool = False
    interrupted: bool = False
    challan: ChallanReadResult | None = None
    voice_latencies_ms: list[int] = field(default_factory=list)

    def record_voice_latency(self, latency_ms: int) -> dict[str, Any]:
        self.voice_latencies_ms.append(latency_ms)
        ordered = sorted(self.voice_latencies_ms)
        p50 = int(statistics.median(ordered))
        p95_idx = min(len(ordered) - 1, max(0, int(round(0.95 * (len(ordered) - 1)))))
        p95 = int(ordered[p95_idx])
        return {"last_ms": latency_ms, "p50_ms": p50, "p95_ms": p95, "count": len(ordered)}

    def handle_barge_in(self) -> dict[str, Any]:
        """Stop assistant audio immediately on worker interruption."""
        was_speaking = self.speaking
        self.speaking = False
        self.interrupted = True
        return {"interrupted": True, "was_speaking": was_speaking}

    def check_challan_mismatch(self, spoken_qty: int) -> str | None:
        """Compare spoken quantity against challan invoice_qty; never silently resolve."""
        if self.challan is not None and self.challan.invoice_qty != spoken_qty:
            return mismatch_sentence(self.language, self.challan.invoice_qty, spoken_qty)
        return None
