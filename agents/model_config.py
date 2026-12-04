"""Config loader for model IDs, policies, and Vertex AI GenAI client (no API keys)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_models_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or (ROOT / "config" / "models.yaml")
    with cfg_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_policies_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or (ROOT / "config" / "policies.yaml")
    with cfg_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def get_model_id(role: str) -> str:
    """Return configured model ID for role ('voice_live', 'computer_use', 'planner', 'flash')."""
    cfg = load_models_config()
    models = cfg.get("models", {})
    if role not in models or "id" not in models[role]:
        raise KeyError(f"Model role '{role}' not configured in config/models.yaml")
    return str(models[role]["id"])


_CLIENTS: dict[tuple[str, str], Any] = {}


def _relax_live_handshake_timeout() -> None:
    """google-genai opens Live sessions with websockets' 10 s handshake timeout and no way to change it.

    On slow networks (and while refreshing user credentials) the handshake can exceed that, so allow 30 s.
    Configurable with BOLO_LIVE_OPEN_TIMEOUT_S.
    """
    try:
        import functools

        import google.genai.live as live_mod

        if getattr(live_mod.ws_connect, "_bolo_patched", False):
            return
        patched = functools.partial(live_mod.ws_connect, open_timeout=float(os.getenv("BOLO_LIVE_OPEN_TIMEOUT_S", "30")))
        patched._bolo_patched = True  # type: ignore[attr-defined]
        live_mod.ws_connect = patched  # type: ignore[assignment]
    except Exception:
        pass


_relax_live_handshake_timeout()


def get_vertex_genai_client(role: str = "flash") -> Any:
    """Return a google.genai.Client authenticated via Vertex AI ADC (no API key).

    Clients are cached per (project, location) so credentials are not re-created and refreshed on every call.
    """
    from google import genai

    cfg = load_models_config()
    vcfg = cfg.get("vertexai", {})
    mcfg = cfg.get("models", {}).get(role, {})
    project = os.getenv("GOOGLE_CLOUD_PROJECT") or vcfg.get("project")
    location = mcfg.get("location") or vcfg.get("location", "global")
    key = (str(project), str(location))
    if key not in _CLIENTS:
        _CLIENTS[key] = genai.Client(vertexai=True, project=project, location=location)
    return _CLIENTS[key]
