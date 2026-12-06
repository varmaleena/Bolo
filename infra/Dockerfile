# Bolo production image: gateway (FastAPI + Gemini Live + ADK agents + Playwright executor),
# the demo ERP (internal, 127.0.0.1:3001) and the built web app, in one Cloud Run service.

# --- 1. Build the web app ---------------------------------------------------------------------------------------
FROM node:22-slim AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# --- 2. Runtime: Python + Chromium (Playwright image), plus Node for the demo ERP ---------------------------------
FROM mcr.microsoft.com/playwright/python:v1.54.0-jammy
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8080
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates fonts-noto-core poppler-utils \
 && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
 && apt-get install -y --no-install-recommends nodejs \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY apps/erp-demo/package*.json apps/erp-demo/
RUN cd apps/erp-demo && npm ci --omit=dev
COPY apps/erp-demo/src apps/erp-demo/src

COPY config/ config/
COPY agents/ agents/
COPY voice/ voice/
COPY executor/ executor/
COPY mcp/ mcp/
COPY gateway/ gateway/
COPY scripts/ scripts/
COPY --from=web /web/dist web/dist
COPY infra/start.sh /app/start.sh
RUN tr -d "\015" < /app/start.sh > /tmp/start.sh && mv /tmp/start.sh /app/start.sh && chmod +x /app/start.sh && mkdir -p artifacts/uploads artifacts/screenshots apps/erp-demo/data

EXPOSE 8080
CMD ["/app/start.sh"]
