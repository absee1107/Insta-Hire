#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-${1:-$(gcloud config get-value project 2>/dev/null)}}"
REGION="${REGION:-asia-south1}"
TIMEZONE="${TIMEZONE:-Asia/Kolkata}"
SCHEDULE="${SCHEDULE:-0 7 * * *}"
JOB_NAME="${JOB_NAME:-jobpilot-search-agent}"
SCHEDULER_NAME="${SCHEDULER_NAME:-${JOB_NAME}-daily}"
PIPELINE_NAME="${PIPELINE_NAME:-jobpilot-pipeline}"
TARGET_NAME="${TARGET_NAME:-jobpilot-prod}"
REPOSITORY="${REPOSITORY:-jobpilot-repo}"
API_KEY_SECRET="${API_KEY_SECRET:-jobpilot-api-key}"
GMAIL_TOKEN_SECRET="${GMAIL_TOKEN_SECRET:-jobpilot-gmail-token}"

if [[ -z "$PROJECT_ID" ]]; then
  echo "Set PROJECT_ID or pass it as the first argument." >&2
  exit 2
fi
if [[ -z "${API_KEY:-}" ]]; then
  echo "Set API_KEY in the environment; it will be stored in Secret Manager." >&2
  exit 2
fi

IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPOSITORY}/${JOB_NAME}:latest"
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
COMPUTE_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
RUN_URI="https://run.googleapis.com/v2/projects/${PROJECT_ID}/locations/${REGION}/jobs/${JOB_NAME}:run"

echo "Enabling required APIs..."
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  cloudscheduler.googleapis.com \
  clouddeploy.googleapis.com \
  secretmanager.googleapis.com \
  gmail.googleapis.com \
  --project="$PROJECT_ID"

if ! gcloud artifacts repositories describe "$REPOSITORY" \
  --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud artifacts repositories create "$REPOSITORY" \
    --repository-format=docker \
    --location="$REGION" \
    --description="JobPilot Cloud Run Job images" \
    --project="$PROJECT_ID"
fi

echo "Building and publishing ${IMAGE}..."
gcloud builds submit --tag="$IMAGE" backend --project="$PROJECT_ID"

if ! gcloud secrets describe "$API_KEY_SECRET" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud secrets create "$API_KEY_SECRET" --replication-policy=automatic --project="$PROJECT_ID"
fi
printf '%s' "$API_KEY" | gcloud secrets versions add "$API_KEY_SECRET" \
  --data-file=- --project="$PROJECT_ID"
unset API_KEY

JOB_FLAGS=(
  --image="$IMAGE"
  --region="$REGION"
  --project="$PROJECT_ID"
  --memory=2Gi
  --cpu=1
  --max-retries=1
  --task-timeout=3600
  --service-account="$COMPUTE_SA"
  --command=python
  --args=-m,app.cli
  --set-secrets="API_KEY=${API_KEY_SECRET}:latest"
)
JOB_ENV_VARS="GCP_PROJECT_ID=${PROJECT_ID},GCP_PROJECT_NUMBER=${PROJECT_NUMBER},GCP_REGION=${REGION},TZ=${TIMEZONE},DATA_DIR=/tmp/jobpilot-data"

gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${COMPUTE_SA}" \
  --role="roles/secretmanager.secretAccessor" >/dev/null
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${COMPUTE_SA}" \
  --role="roles/cloudscheduler.jobEditor" >/dev/null

if [[ -n "${GMAIL_TOKEN_FILE:-}" ]]; then
  if [[ ! -f "$GMAIL_TOKEN_FILE" ]]; then
    echo "GMAIL_TOKEN_FILE does not exist: ${GMAIL_TOKEN_FILE}" >&2
    exit 2
  fi
  if ! gcloud secrets describe "$GMAIL_TOKEN_SECRET" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud secrets create "$GMAIL_TOKEN_SECRET" --replication-policy=automatic --project="$PROJECT_ID"
  fi
  gcloud secrets versions add "$GMAIL_TOKEN_SECRET" \
    --data-file="$GMAIL_TOKEN_FILE" --project="$PROJECT_ID"
  JOB_ENV_VARS+=",GMAIL_TOKEN_FILE=/app/secrets/gmail_token.json"
  JOB_FLAGS+=(--set-secrets="/app/secrets/gmail_token.json=${GMAIL_TOKEN_SECRET}:latest")
fi
JOB_FLAGS+=(--set-env-vars="$JOB_ENV_VARS")

echo "Deploying Cloud Run Job..."
gcloud run jobs deploy "$JOB_NAME" "${JOB_FLAGS[@]}"
gcloud run jobs add-iam-policy-binding "$JOB_NAME" \
  --region="$REGION" \
  --project="$PROJECT_ID" \
  --member="serviceAccount:${COMPUTE_SA}" \
  --role="roles/run.invoker"

DEPLOY_CONFIG="$(mktemp)"
trap 'rm -f "$DEPLOY_CONFIG"' EXIT
cat >"$DEPLOY_CONFIG" <<EOF
apiVersion: deploy.cloud.google.com/v1
kind: DeliveryPipeline
metadata:
  name: ${PIPELINE_NAME}
serialPipeline:
  stages:
    - targetId: ${TARGET_NAME}
---
apiVersion: deploy.cloud.google.com/v1
kind: Target
metadata:
  name: ${TARGET_NAME}
run:
  location: projects/${PROJECT_ID}/locations/${REGION}
EOF

echo "Registering Cloud Deploy pipeline..."
gcloud deploy apply --file="$DEPLOY_CONFIG" --region="$REGION" --project="$PROJECT_ID"

if gcloud scheduler jobs describe "$SCHEDULER_NAME" \
  --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  echo "Updating existing Cloud Scheduler job (its paused/enabled state is unchanged)..."
  gcloud scheduler jobs update http "$SCHEDULER_NAME" \
    --location="$REGION" \
    --schedule="$SCHEDULE" \
    --time-zone="$TIMEZONE" \
    --uri="$RUN_URI" \
    --http-method=POST \
    --oauth-service-account-email="$COMPUTE_SA" \
    --project="$PROJECT_ID"
else
  echo "Creating Cloud Scheduler job in PAUSED state until dashboard approval..."
  gcloud scheduler jobs create http "$SCHEDULER_NAME" \
    --location="$REGION" \
    --schedule="$SCHEDULE" \
    --time-zone="$TIMEZONE" \
    --uri="$RUN_URI" \
    --http-method=POST \
    --oauth-service-account-email="$COMPUTE_SA" \
    --paused \
    --project="$PROJECT_ID"
fi

echo "Deployment complete."
echo "Cloud Run Job: ${JOB_NAME}"
echo "Initial scheduler command (the deployed job is currently paused):"
printf 'gcloud scheduler jobs create http %q --location=%q --schedule=%q --time-zone=%q --uri=%q --http-method=POST --oauth-service-account-email=%q --paused --project=%q\n' \
  "$SCHEDULER_NAME" "$REGION" "$SCHEDULE" "$TIMEZONE" "$RUN_URI" "$COMPUTE_SA" "$PROJECT_ID"
