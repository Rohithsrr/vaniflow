#!/usr/bin/env bash
# ==========================================================
# VaniFlow GCP Deployment Script
# Team VaaniX | PS 02: Voice-Driven Agentic Workflow
#
# COST GUARDRAILS:
#   - Cloud Run: min=0, max=2, cpu=1, mem=512Mi (scales to zero)
#   - Cloud SQL: db-f1-micro (Enterprise shared-core)
#   - Total estimated demo cost: $5-15 USD
#   - Run teardown_gcp.sh AFTER demo to stop all charges
#
# USAGE:
#   export PROJECT_ID=your-project-id
#   export GEMINI_API_KEY=your-api-key   # or use Vertex AI
#   bash deploy/deploy_gcp.sh
# ==========================================================

set -euo pipefail

# --- Configuration ---
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project)}"
REGION="${REGION:-us-central1}"
SERVICE_NAME="vaniflow-backend"
DB_INSTANCE_NAME="vaniflow-db"
DB_NAME="vaniflow"
DB_USER="vaniflow"
DB_PASS="${DB_PASSWORD:-$(openssl rand -base64 16 | tr -dc 'a-zA-Z0-9' | head -c 20)}"
AR_REPO="vaniflow-repo"
IMAGE_TAG="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "=============================================="
echo "VaniFlow GCP Deployment"
echo "Project: ${PROJECT_ID}"
echo "Region:  ${REGION}"
echo "=============================================="

# --- Enable APIs ---
echo "→ Enabling required APIs..."
gcloud services enable \
  run.googleapis.com \
  sqladmin.googleapis.com \
  aiplatform.googleapis.com \
  cloudbuild.googleapis.com \
  secretmanager.googleapis.com \
  --project="${PROJECT_ID}" \
  --quiet

# --- Cloud SQL PostgreSQL (db-f1-micro = ~$7/mo, free-tier-ish) ---
echo "→ Creating Cloud SQL instance (db-f1-micro)..."
if ! gcloud sql instances describe "${DB_INSTANCE_NAME}" --project="${PROJECT_ID}" &>/dev/null; then
  gcloud sql instances create "${DB_INSTANCE_NAME}" \
    --database-version=POSTGRES_15 \
    --tier=db-f1-micro \
    --edition=ENTERPRISE \
    --region="${REGION}" \
    --no-backup \
    --no-deletion-protection \
    --project="${PROJECT_ID}"
  echo "  → Cloud SQL instance created."
else
  echo "  → Cloud SQL instance already exists, skipping."
fi

echo "→ Creating database and user..."
gcloud sql databases create "${DB_NAME}" \
  --instance="${DB_INSTANCE_NAME}" \
  --project="${PROJECT_ID}" \
  --quiet 2>/dev/null || echo "  → DB already exists."

gcloud sql users create "${DB_USER}" \
  --instance="${DB_INSTANCE_NAME}" \
  --password="${DB_PASS}" \
  --project="${PROJECT_ID}" \
  --quiet 2>/dev/null || \
gcloud sql users set-password "${DB_USER}" \
  --instance="${DB_INSTANCE_NAME}" \
  --password="${DB_PASS}" \
  --project="${PROJECT_ID}" \
  --quiet

echo "DB Password saved — SAVE THIS:"
echo "  DB_PASSWORD=${DB_PASS}"
echo "  (Store this in your .env file)"

# --- Store DB password in Secret Manager ---
echo "→ Storing DB password in Secret Manager..."
echo -n "${DB_PASS}" | gcloud secrets create vaniflow-db-password \
  --data-file=- \
  --project="${PROJECT_ID}" \
  --quiet 2>/dev/null || \
echo -n "${DB_PASS}" | gcloud secrets versions add vaniflow-db-password \
  --data-file=- \
  --project="${PROJECT_ID}"

# --- Build and Push Container (Full-Stack: React + FastAPI) ---
echo "→ Building and pushing container image..."
gcloud builds submit \
  --config=deploy/cloudbuild.yaml \
  --substitutions="_IMAGE_TAG=${IMAGE_TAG}" \
  --project="${PROJECT_ID}" \
  --timeout=10m \
  .

# --- Cloud SQL Connection String ---
INSTANCE_CONNECTION="${PROJECT_ID}:${REGION}:${DB_INSTANCE_NAME}"
DATABASE_URL="postgresql+asyncpg://${DB_USER}:${DB_PASS}@/${DB_NAME}?host=/cloudsql/${INSTANCE_CONNECTION}"

# --- Deploy to Cloud Run ---
echo "→ Deploying to Cloud Run..."
echo "  Constraints: min=0 max=2 cpu=1 memory=512Mi (cost-optimized)"
gcloud run deploy "${SERVICE_NAME}" \
  --image="${IMAGE_TAG}" \
  --platform=managed \
  --region="${REGION}" \
  --min-instances=0 \
  --max-instances=2 \
  --cpu=1 \
  --memory=512Mi \
  --timeout=300 \
  --concurrency=20 \
  --set-env-vars="DATABASE_URL=${DATABASE_URL}" \
  --set-env-vars="USE_VERTEX_AI=true" \
  --set-env-vars="GOOGLE_GENAI_USE_VERTEXAI=true" \
  --set-env-vars="GOOGLE_CLOUD_PROJECT=${PROJECT_ID}" \
  --set-env-vars="GOOGLE_CLOUD_LOCATION=${REGION}" \
  --set-env-vars="SESSION_IDLE_TIMEOUT_SECONDS=300" \
  --set-env-vars="DEBUG=false" \
  --set-env-vars="GEMINI_LIVE_MODEL=gemini-3.8-live" \
  --add-cloudsql-instances="${INSTANCE_CONNECTION}" \
  --allow-unauthenticated \
  --project="${PROJECT_ID}"

# --- Get Service URL ---
SERVICE_URL=$(gcloud run services describe "${SERVICE_NAME}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --format="value(status.url)")

echo ""
echo "=============================================="
echo "✅ VaniFlow Backend Deployed!"
echo "  URL: ${SERVICE_URL}"
echo "  Health: ${SERVICE_URL}/api/v1/health"
echo "  Docs:   ${SERVICE_URL}/docs"
echo ""
echo "⚠️  COST REMINDER:"
echo "  Cloud Run scales to ZERO when idle."
echo "  Cloud SQL charges ~\$0.015/hr while running."
echo "  Run teardown_gcp.sh after your demo!"
echo "=============================================="
echo ""
echo "→ Update frontend/vite.config.ts proxy target to:"
echo "  ${SERVICE_URL}"
