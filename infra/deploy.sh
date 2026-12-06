#!/usr/bin/env bash
# Build and deploy Bolo to Cloud Run (one service). Review before running; it creates billable resources.
#
#   PROJECT_ID=work-511514 REGION=asia-south1 bash infra/deploy.sh
#
# Why these Cloud Run settings:
#   --min-instances 1 / --max-instances 1 + --session-affinity : live voice sessions, the approval that resumes a
#       task, and the judge view's event stream must all reach the same instance (in-process WebSocket fan-out).
#   --no-cpu-throttling : the executor and approval reminders keep running after a request returns.
#   --timeout 3600      : long-lived WebSocket voice sessions.
#   --memory 4Gi --cpu 2: headless Chromium for the browser executor.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-work-511514}"
REGION="${REGION:-asia-south1}"            # same region as the Firestore database
REPO="${REPO:-bolo}"
SERVICE="${SERVICE:-bolo}"
SA="bolo-gateway@${PROJECT_ID}.iam.gserviceaccount.com"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/bolo:$(date +%Y%m%d-%H%M%S)"

export PROJECT_ID
# Cloud Run terminates HTTPS in front of the container, so the gateway sees plain HTTP. The service's own public
# URLs are therefore listed as the browser origins it accepts for state-changing requests.
service_urls() {
  gcloud run services describe "${SERVICE}" --project "${PROJECT_ID}" --region "${REGION}"     --format 'value(metadata.annotations."run.googleapis.com/urls")' 2>/dev/null | tr -d '[]" ' || true
}
if [ -z "${BOLO_PUBLIC_ORIGINS:-}" ]; then BOLO_PUBLIC_ORIGINS="$(service_urls)"; fi
export BOLO_PUBLIC_ORIGINS
ENV_FILE="artifacts/local-run/cloud-run-env.json"
python infra/runtime_config.py "${ENV_FILE}"

gcloud config set project "${PROJECT_ID}"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  aiplatform.googleapis.com firestore.googleapis.com identitytoolkit.googleapis.com storage.googleapis.com sheets.googleapis.com secretmanager.googleapis.com

gcloud artifacts repositories describe "${REPO}" --location "${REGION}" >/dev/null 2>&1 || \
  gcloud artifacts repositories create "${REPO}" --repository-format=docker --location "${REGION}"

gcloud iam service-accounts describe "${SA}" >/dev/null 2>&1 || \
  gcloud iam service-accounts create bolo-gateway --display-name "Bolo gateway"
for role in roles/aiplatform.user roles/datastore.user roles/logging.logWriter roles/cloudtrace.agent roles/firebaseauth.viewer; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" --member "serviceAccount:${SA}" --role "${role}" --condition=None >/dev/null
done

# Private media access is scoped to the configured bucket.
gcloud storage buckets add-iam-policy-binding "gs://${GCS_BUCKET}" --member "serviceAccount:${SA}" --role roles/storage.objectUser >/dev/null

if [ -n "${ERP_GCS_BUCKET:-}" ] && [ "${ERP_GCS_BUCKET}" != "${GCS_BUCKET}" ]; then
  gcloud storage buckets add-iam-policy-binding "gs://${ERP_GCS_BUCKET}" --member "serviceAccount:${SA}" --role roles/storage.objectUser >/dev/null
fi

# Optional delivery credentials are references to existing Secret Manager secrets, never public env-file values.
DELIVERY_FLAGS=()
if [ -n "${BOLO_DELIVERY_SECRETS:-}" ]; then
  DELIVERY_FLAGS=(--set-secrets "${BOLO_DELIVERY_SECRETS}")
  IFS=',' read -ra SECRET_BINDINGS <<< "${BOLO_DELIVERY_SECRETS}"
  for binding in "${SECRET_BINDINGS[@]}"; do
    secret="${binding#*=}"; secret="${secret%:*}"
    gcloud secrets add-iam-policy-binding "${secret}" --member "serviceAccount:${SA}" --role roles/secretmanager.secretAccessor >/dev/null
  done
fi

gcloud builds submit --region "${REGION}" --config infra/cloudbuild.deploy.yaml --substitutions "_IMAGE=${IMAGE}" .

gcloud run deploy "${SERVICE}" \
  --image "${IMAGE}" --region "${REGION}" --service-account "${SA}" \
  --allow-unauthenticated --port 8080 \
  --memory 4Gi --cpu 2 --min-instances 1 --max-instances 1 --session-affinity \
  --no-cpu-throttling --timeout 3600 --concurrency 80 \
  --env-vars-file "${ENV_FILE}" "${DELIVERY_FLAGS[@]}"

if [ -z "${BOLO_PUBLIC_ORIGINS}" ]; then
  # First deployment: the URLs exist only now.
  gcloud run services update "${SERVICE}" --region "${REGION}" --update-env-vars "^@^BOLO_PUBLIC_ORIGINS=$(service_urls)"
fi

URL="$(gcloud run services describe "${SERVICE}" --region "${REGION}" --format 'value(status.url)')"
echo "Deployed: ${URL}"
echo "Home: ${URL}/   Health: ${URL}/api/health"
