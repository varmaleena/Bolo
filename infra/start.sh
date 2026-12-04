#!/usr/bin/env bash
# The real application starts without seeded data or imitation external services.
set -euo pipefail
cd /app
# The demo web ERP runs only for demo data, or when it is the ERP Bolo is connected to (it operates it through its UI).
case "${BOLO_CONNECTED_ERP_URL:-}" in
  http://127.0.0.1:3001*|http://localhost:3001*) START_ERP=1 ;;
  *) START_ERP="${BOLO_ALLOW_DEMO_DATA:-0}" ;;
esac
if [ "$START_ERP" = "1" ]; then
  (cd apps/erp-demo && PORT=3001 node src/server.js) &
fi
exec python -m uvicorn gateway.main:app --host 0.0.0.0 --port "${PORT:-8080}" \
  --ws-ping-interval 20 --ws-ping-timeout 30 --timeout-keep-alive 75 --ws-max-size 262144
