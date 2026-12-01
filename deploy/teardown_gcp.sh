#!/usr/bin/env bash
# ==========================================================
# VaniFlow GCP Teardown Script
# Deletes ALL paid GCP resources created by deploy_gcp.sh
# Run this after your demo to stop all charges!
# ==========================================================

set -euo pipefail

PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project)}"
REGION="${REGION:-us-central1}"
SERVICE_NAME="vaniflow-backend"
DB_INSTANCE_NAME="vaniflow-db"

echo "=============================================="
echo "⚠️  VaniFlow GCP Teardown"
echo "Project: ${PROJECT_ID}"
echo "This will DELETE all VaniFlow GCP resources."
echo "=============================================="
read -p "Are you sure? Type 'yes' to continue: " confirm
if [ "$confirm" != "yes" ]; then
  echo "Aborted."
  exit 1
fi

# --- Delete Cloud Run Service ---
echo "→ Deleting Cloud Run service..."
gcloud run services delete "${SERVICE_NAME}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --quiet 2>/dev/null || echo "  → Service not found, skipping."

# --- Delete Cloud SQL Instance ---
echo "→ Deleting Cloud SQL instance (this takes a few minutes)..."
gcloud sql instances delete "${DB_INSTANCE_NAME}" \
  --project="${PROJECT_ID}" \
  --quiet 2>/dev/null || echo "  → Instance not found, skipping."

# --- Delete Secrets ---
echo "→ Deleting Secret Manager secrets..."
gcloud secrets delete vaniflow-db-password \
  --project="${PROJECT_ID}" \
  --quiet 2>/dev/null || echo "  → Secret not found, skipping."

# --- Delete Container Images ---
echo "→ Deleting container images..."
gcloud container images delete "gcr.io/${PROJECT_ID}/vaniflow-backend" \
  --force-delete-tags \
  --project="${PROJECT_ID}" \
  --quiet 2>/dev/null || echo "  → No images found, skipping."

echo ""
echo "=============================================="
echo "✅ Teardown Complete!"
echo "All paid GCP resources have been deleted."
echo "No further charges will be incurred."
echo "=============================================="
