"""Secret Manager helper with local environment variable fallback."""

from __future__ import annotations

import os


def get_secret(secret_id: str, *, project_id: str | None = None, default: str | None = None) -> str | None:
    """Read a secret from GCP Secret Manager when USE_SECRET_MANAGER=1, else from env."""
    env_key = secret_id.upper().replace("-", "_")
    if os.getenv("USE_SECRET_MANAGER", "0") != "1":
        return os.getenv(env_key, default)

    try:
        from google.cloud import secretmanager  # type: ignore[import-untyped]

        proj = project_id or os.getenv("GOOGLE_CLOUD_PROJECT", "work-511514")
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{proj}/secrets/{secret_id}/versions/latest"
        resp = client.access_secret_version(request={"name": name})
        return resp.payload.data.decode("utf-8")
    except Exception:
        return os.getenv(env_key, default)
