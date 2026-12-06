#!/usr/bin/env bash
# One public process; FastAPI owns the private ERP and serves the built application.
set -euo pipefail
cd /app
export BOLO_ALLOW_DEMO_DATA=0
export BOLO_INTERNAL_ERP="${BOLO_INTERNAL_ERP:-1}"
exec python -m uvicorn gateway.main:app --host 0.0.0.0 --port "${PORT:-8080}" \
  --ws-ping-interval 20 --ws-ping-timeout 30 --timeout-keep-alive 75 --ws-max-size 262144
