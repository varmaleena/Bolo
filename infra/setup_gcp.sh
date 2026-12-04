#!/usr/bin/env bash
# Bolo GCP Infrastructure Setup (Dry-run / Print-only by default).
# Review these commands before running against a live GCP project.
# Requires: PROJECT_ID and REGION environment variables.

set -euo pipefail

PROJECT_ID="${PROJECT_ID:-your-gcp-project-id}"
REGION="${REGION:-us-central1}"

echo "=== 1. Enable required GCP APIs (SPEC.md section 3) ==="
cat <<EOF
gcloud config set project ${PROJECT_ID}
gcloud services enable \\
  aiplatform.googleapis.com \\
  run.googleapis.com \\
  firestore.googleapis.com \\
  secretmanager.googleapis.com \\
  storage.googleapis.com \\
  gmail.googleapis.com \\
  sheets.googleapis.com \\
  logging.googleapis.com \\
  cloudtrace.googleapis.com \\
  artifactregistry.googleapis.com \\
  cloudbuild.googleapis.com
EOF

echo ""
echo "=== 2. Create least-privilege Service Accounts ==="
cat <<EOF
# Gateway service account (WebSocket, API, Firestore, Secret Manager read, Cloud Trace/Logging)
gcloud iam service-accounts create bolo-gateway --display-name="Bolo Gateway Service"

# Executor service account (Playwright browser sandbox, GCS screenshots, Secret Manager read for tenant creds)
gcloud iam service-accounts create bolo-executor --display-name="Bolo Executor Service"

# Agent service account (ADK / Vertex AI Agent Engine, Vertex AI, Firestore, Drive/Sheets/Gmail)
gcloud iam service-accounts create bolo-agent --display-name="Bolo ADK Agent"
EOF

echo ""
echo "=== 3. Grant least-privilege IAM roles ==="
cat <<EOF
# bolo-gateway roles
for role in roles/datastore.user roles/secretmanager.secretAccessor roles/cloudtrace.agent roles/logging.logWriter roles/run.invoker; do
  gcloud projects add-iam-policy-binding ${PROJECT_ID} \\
    --member="serviceAccount:bolo-gateway@${PROJECT_ID}.iam.gserviceaccount.com" \\
    --role="\${role}"
done

# bolo-executor roles
for role in roles/storage.objectCreator roles/secretmanager.secretAccessor roles/cloudtrace.agent roles/logging.logWriter; do
  gcloud projects add-iam-policy-binding ${PROJECT_ID} \\
    --member="serviceAccount:bolo-executor@${PROJECT_ID}.iam.gserviceaccount.com" \\
    --role="\${role}"
done

# bolo-agent roles
for role in roles/aiplatform.user roles/datastore.user roles/cloudtrace.agent roles/logging.logWriter; do
  gcloud projects add-iam-policy-binding ${PROJECT_ID} \\
    --member="serviceAccount:bolo-agent@${PROJECT_ID}.iam.gserviceaccount.com" \\
    --role="\${role}"
done
EOF
