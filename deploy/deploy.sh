#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
BACKEND_DIR="$PROJECT_ROOT/backend"

usage() {
  cat <<'EOF'
Usage:
  bash deploy/deploy.sh [PROJECT_ID] [--check]

Deploys the JobPilot backend as a Cloud Run Job, registers Cloud Deploy
resources, and creates or updates a Cloud Scheduler job.

Configuration precedence is process environment, backend/.env, then .env.
PROJECT_ID can also be taken from the active gcloud configuration.

Options:
  --check   Validate local configuration, gcloud authentication, and project
            access without creating or changing any GCP resources.
  -h, --help
EOF
}

trim() {
  local value="$1"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  printf '%s' "$value"
}

read_config() {
  local name="$1"
  local value="${!name-}"
  local file line quote found matched

  if [[ -n "$value" ]]; then
    printf '%s' "$value"
    return 0
  fi

  for file in "$BACKEND_DIR/.env" "$PROJECT_ROOT/.env"; do
    [[ -f "$file" ]] || continue
    found=""
    matched=0
    while IFS= read -r line || [[ -n "$line" ]]; do
      line="${line%$'\r'}"
      [[ "$line" =~ ^[[:space:]]*# ]] && continue
      if [[ "$line" =~ ^[[:space:]]*${name}[[:space:]]*=(.*)$ ]]; then
        value="$(trim "${BASH_REMATCH[1]}")"
        if [[ "$value" == \"* ]]; then
          value="${value:1}"
          value="${value%%\"*}"
        elif [[ "$value" == \'* ]]; then
          value="${value:1}"
          value="${value%%\'*}"
        else
          value="${value%%[[:space:]]#*}"
          value="$(trim "$value")"
        fi
        found="$value"
        matched=1
      fi
    done < "$file"
    if (( matched )); then
      printf '%s' "$found"
      return 0
    fi
  done
  return 0
}

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

ensure_service_account() {
  local account_id="$1"
  local email="${account_id}@${PROJECT_ID}.iam.gserviceaccount.com"
  if ! gcloud iam service-accounts describe "$email" \
    --project="$PROJECT_ID" >/dev/null 2>&1; then
    echo "Creating service account ${email}..." >&2
    gcloud iam service-accounts create "$account_id" \
      --display-name="$account_id" \
      --project="$PROJECT_ID"
  fi
  printf '%s' "$email"
}

bind_project_role() {
  local member="$1"
  local role="$2"
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="$member" \
    --role="$role" \
    --condition=None \
    --quiet >/dev/null
}

bind_service_account_role() {
  local account="$1"
  local member="$2"
  local role="$3"
  gcloud iam service-accounts add-iam-policy-binding "$account" \
    --project="$PROJECT_ID" \
    --member="$member" \
    --role="$role" \
    --quiet >/dev/null
}

ensure_secret() {
  local secret_name="$1"
  local value="$2"

  [[ -n "$value" ]] || return 0
  if ! gcloud secrets describe "$secret_name" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud secrets create "$secret_name" \
      --replication-policy=automatic \
      --project="$PROJECT_ID"
  fi
  printf '%s' "$value" | gcloud secrets versions add "$secret_name" \
    --data-file=- \
    --project="$PROJECT_ID"
  SECRET_IDS+=("$secret_name")
}

ensure_secret_file() {
  local secret_name="$1"
  local file_path="$2"

  if ! gcloud secrets describe "$secret_name" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud secrets create "$secret_name" \
      --replication-policy=automatic \
      --project="$PROJECT_ID"
  fi
  gcloud secrets versions add "$secret_name" \
    --data-file="$file_path" \
    --project="$PROJECT_ID"
  SECRET_IDS+=("$secret_name")
}

resolve_file_path() {
  local input="$1"
  local candidate

  [[ -n "$input" ]] || return 1
  if [[ -f "$input" ]]; then
    candidate="$input"
  elif [[ -f "$PROJECT_ROOT/$input" ]]; then
    candidate="$PROJECT_ROOT/$input"
  elif [[ -f "$BACKEND_DIR/$input" ]]; then
    candidate="$BACKEND_DIR/$input"
  else
    return 1
  fi
  (cd -- "$(dirname -- "$candidate")" && printf '%s/%s' "$PWD" "$(basename -- "$candidate")")
}

join_csv() {
  local first=1
  local value
  for value in "$@"; do
    value="${value//\\/\\\\}"
    value="${value//,/\\,}"
    if (( first )); then
      first=0
    else
      printf ','
    fi
    printf '%s' "$value"
  done
}

CHECK_ONLY=0
PROJECT_ID_ARG=""
while (($#)); do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --check)
      CHECK_ONLY=1
      ;;
    -*)
      fail "Unknown option: $1"
      ;;
    *)
      if [[ -n "$PROJECT_ID_ARG" ]]; then
        fail "Provide only one project ID."
      fi
      PROJECT_ID_ARG="$1"
      ;;
  esac
  shift
done

[[ -d "$BACKEND_DIR" && -f "$BACKEND_DIR/Dockerfile" ]] || \
  fail "Expected backend/Dockerfile in repository root ($PROJECT_ROOT); repository layout is incomplete."
command -v gcloud >/dev/null 2>&1 || \
  fail "Google Cloud CLI (gcloud) was not found. Install it and reopen Git Bash."

PROJECT_ID="${PROJECT_ID_ARG:-$(read_config PROJECT_ID)}"
if [[ -z "$PROJECT_ID" ]]; then
  PROJECT_ID="$(read_config GCP_PROJECT_ID)"
fi
if [[ -z "$PROJECT_ID" ]]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null | tr -d '\r')"
  [[ "$PROJECT_ID" == "(unset)" ]] && PROJECT_ID=""
fi
[[ -n "$PROJECT_ID" ]] || \
  fail "Set PROJECT_ID in .env, pass it as the first argument, or run gcloud config set project PROJECT_ID."

REGION="$(read_config REGION)"
[[ -n "$REGION" ]] || REGION="$(read_config GCP_REGION)"
REGION="${REGION:-asia-south1}"
TIMEZONE="$(read_config TIMEZONE)"
TIMEZONE="${TIMEZONE:-$(read_config TZ)}"
TIMEZONE="${TIMEZONE:-Asia/Kolkata}"
SCHEDULE="$(read_config SCHEDULE)"
SCHEDULE="${SCHEDULE:-$(read_config SCHEDULE_CRON)}"
SCHEDULE="${SCHEDULE:-0 7 * * *}"
read -r -a CRON_FIELDS <<<"$SCHEDULE"
[[ "${#CRON_FIELDS[@]}" -eq 5 ]] || \
  fail "SCHEDULE must be a five-field cron expression, for example '0 7 * * *'."

JOB_NAME="$(read_config JOB_NAME)"
[[ -n "$JOB_NAME" ]] || JOB_NAME="$(read_config GCP_RUN_JOB_NAME)"
JOB_NAME="${JOB_NAME:-jobpilot-search-agent}"
SCHEDULER_NAME="$(read_config SCHEDULER_NAME)"
[[ -n "$SCHEDULER_NAME" ]] || SCHEDULER_NAME="$(read_config GCP_SCHEDULER_JOB_NAME)"
SCHEDULER_NAME="${SCHEDULER_NAME:-jobpilot-search-daily}"
PIPELINE_NAME="$(read_config PIPELINE_NAME)"
PIPELINE_NAME="${PIPELINE_NAME:-jobpilot-pipeline}"
TARGET_NAME="$(read_config TARGET_NAME)"
TARGET_NAME="${TARGET_NAME:-prod-env}"
REPOSITORY="$(read_config REPOSITORY)"
REPOSITORY="${REPOSITORY:-jobpilot-repo}"
RUNNER_SA_NAME="$(read_config RUNNER_SA_NAME)"
RUNNER_SA_NAME="${RUNNER_SA_NAME:-jobpilot-runner}"
DEPLOY_SA_NAME="$(read_config DEPLOY_SA_NAME)"
DEPLOY_SA_NAME="${DEPLOY_SA_NAME:-jobpilot-deploy-sa}"

API_KEY="$(read_config API_KEY)"
[[ -n "$API_KEY" ]] || \
  fail "API_KEY is missing. Add it to the root .env or backend/.env file."
case "$API_KEY" in
  change-me|your-api-key|replace-me)
    fail "API_KEY is still a placeholder. Set a unique secret in .env before deploying."
    ;;
esac

API_KEY_SECRET="$(read_config API_KEY_SECRET)"
API_KEY_SECRET="${API_KEY_SECRET:-jobpilot-api-key}"
GEMINI_SECRET="$(read_config GEMINI_API_KEY_SECRET)"
GEMINI_SECRET="${GEMINI_SECRET:-jobpilot-gemini-api-key}"
OPENROUTER_SECRET="$(read_config OPENROUTER_API_KEY_SECRET)"
OPENROUTER_SECRET="${OPENROUTER_SECRET:-jobpilot-openrouter-api-key}"
SEARCH_SECRET="$(read_config SEARCH_API_KEY_SECRET)"
SEARCH_SECRET="${SEARCH_SECRET:-jobpilot-search-api-key}"
SMTP_PASS_SECRET="$(read_config SMTP_PASS_SECRET)"
SMTP_PASS_SECRET="${SMTP_PASS_SECRET:-jobpilot-smtp-password}"
MAIL_PASSWORD_SECRET="$(read_config MAIL_PASSWORD_SECRET)"
MAIL_PASSWORD_SECRET="${MAIL_PASSWORD_SECRET:-jobpilot-mail-password}"
DATABASE_SECRET="$(read_config DATABASE_URL_SECRET)"
DATABASE_SECRET="${DATABASE_SECRET:-jobpilot-database-url}"
GMAIL_TOKEN_SECRET="$(read_config GMAIL_TOKEN_SECRET)"
GMAIL_TOKEN_SECRET="${GMAIL_TOKEN_SECRET:-jobpilot-gmail-token}"

GEMINI_API_KEY="$(read_config GEMINI_API_KEY)"
GEMINI_MODEL="$(read_config GEMINI_MODEL)"
OPENROUTER_API_KEY="$(read_config OPENROUTER_API_KEY)"
OPENROUTER_MODEL="$(read_config OPENROUTER_MODEL)"
OPENROUTER_BASE_URL="$(read_config OPENROUTER_BASE_URL)"
OPENROUTER_BASE_URL="${OPENROUTER_BASE_URL:-https://openrouter.ai/api/v1}"
LLM_PROVIDER="$(read_config LLM_PROVIDER)"
LLM_PROVIDER="${LLM_PROVIDER:-auto}"
SEARCH_PROVIDER="$(read_config SEARCH_PROVIDER)"
SEARCH_API_KEY="$(read_config SEARCH_API_KEY)"
GOOGLE_CSE_CX="$(read_config GOOGLE_CSE_CX)"
MAIL_PROVIDER="$(read_config MAIL_PROVIDER)"
MAIL_PROVIDER="${MAIL_PROVIDER:-gmail}"
case "$MAIL_PROVIDER" in
  gmail|imap|outlook) ;;
  *) fail "MAIL_PROVIDER must be gmail, imap, or outlook." ;;
esac
SMTP_HOST="$(read_config SMTP_HOST)"
SMTP_PORT="$(read_config SMTP_PORT)"
SMTP_PORT="${SMTP_PORT:-587}"
SMTP_USER="$(read_config SMTP_USER)"
SMTP_PASS="$(read_config SMTP_PASS)"
MAIL_USERNAME="$(read_config MAIL_USERNAME)"
MAIL_PASSWORD="$(read_config MAIL_PASSWORD)"
MAIL_FROM="$(read_config MAIL_FROM)"
MAIL_SERVER="$(read_config MAIL_SERVER)"
SEND_MODE="$(read_config SEND_MODE)"
SEND_MODE="${SEND_MODE:-DRAFT_ONLY}"
case "$SEND_MODE" in
  DRAFT_ONLY|AUTO_SEND) ;;
  *) fail "SEND_MODE must be DRAFT_ONLY or AUTO_SEND." ;;
esac
case "$LLM_PROVIDER" in
  auto|gemini|openrouter) ;;
  *) fail "LLM_PROVIDER must be auto, gemini, or openrouter." ;;
esac
DATABASE_URL="$(read_config DATABASE_URL)"
LOG_LEVEL="$(read_config LOG_LEVEL)"
LOG_LEVEL="${LOG_LEVEL:-INFO}"
MAX_JOBS_PER_RUN="$(read_config MAX_JOBS_PER_RUN)"
MAX_JOBS_PER_RUN="${MAX_JOBS_PER_RUN:-15}"
MAX_EMAILS_PER_DAY="$(read_config MAX_EMAILS_PER_DAY)"
MAX_EMAILS_PER_DAY="${MAX_EMAILS_PER_DAY:-10}"
GMAIL_TOKEN_FILE="$(read_config GMAIL_TOKEN_FILE)"

if [[ -n "$GMAIL_TOKEN_FILE" ]]; then
  if resolved_token_file="$(resolve_file_path "$GMAIL_TOKEN_FILE")"; then
    GMAIL_TOKEN_FILE="$resolved_token_file"
  elif [[ "$MAIL_PROVIDER" == "gmail" ]]; then
    fail "GMAIL_TOKEN_FILE is set but does not exist. Authorize Gmail and use a project-relative path such as backend/secrets/gmail_token.json."
  else
    echo "WARNING: GMAIL_TOKEN_FILE does not exist; Gmail credentials will not be deployed." >&2
    GMAIL_TOKEN_FILE=""
  fi
fi

if ! ACTIVE_ACCOUNT="$(gcloud auth list --filter=status:ACTIVE --format='value(account)' 2>/dev/null | head -n 1)"; then
  ACTIVE_ACCOUNT=""
fi
[[ -n "$ACTIVE_ACCOUNT" ]] || \
  fail "No active gcloud account. Run gcloud auth login, then retry."
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)' 2>/dev/null)" || \
  fail "Cannot access project '$PROJECT_ID'. Check the project ID, gcloud account, IAM permissions, and billing status."
[[ -n "$PROJECT_NUMBER" ]] || fail "Could not resolve the GCP project number."

if [[ "$MAIL_PROVIDER" == "outlook" ]]; then
  echo "WARNING: Outlook COM is unavailable in Cloud Run. Configure Gmail or SMTP for cloud email sending." >&2
fi
if [[ "$MAIL_PROVIDER" == "gmail" && -z "$GMAIL_TOKEN_FILE" ]]; then
  echo "WARNING: MAIL_PROVIDER=gmail but GMAIL_TOKEN_FILE is missing; Gmail sends will not be available." >&2
fi
if [[ "$LLM_PROVIDER" == "gemini" && ( -z "$GEMINI_API_KEY" || -z "$GEMINI_MODEL" ) ]]; then
  echo "WARNING: Gemini is selected but its API key or model is missing." >&2
elif [[ "$LLM_PROVIDER" == "openrouter" && ( -z "$OPENROUTER_API_KEY" || -z "$OPENROUTER_MODEL" ) ]]; then
  echo "WARNING: OpenRouter is selected but its API key or model is missing." >&2
elif [[ "$LLM_PROVIDER" == "auto" && -z "$GEMINI_API_KEY" && -z "$OPENROUTER_API_KEY" ]]; then
  echo "WARNING: No LLM API key is configured; deterministic fallback generation will be used." >&2
fi

COMPUTE_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
SCHEDULER_AGENT="service-${PROJECT_NUMBER}@gcp-sa-cloudscheduler.iam.gserviceaccount.com"
RUN_URI="https://run.googleapis.com/v2/projects/${PROJECT_ID}/locations/${REGION}/jobs/${JOB_NAME}:run"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPOSITORY}/${JOB_NAME}:latest"
RUNNER_SA="${RUNNER_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
DEPLOY_SA="${DEPLOY_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

if (( CHECK_ONLY )); then
  printf 'Preflight passed. Project: %s | Region: %s | Account: %s\n' \
    "$PROJECT_ID" "$REGION" "$ACTIVE_ACCOUNT"
  echo "No GCP resources were changed."
  exit 0
fi

echo "Enabling required Google Cloud APIs..."
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  cloudscheduler.googleapis.com \
  clouddeploy.googleapis.com \
  secretmanager.googleapis.com \
  iam.googleapis.com \
  iamcredentials.googleapis.com \
  compute.googleapis.com \
  --project="$PROJECT_ID"

echo "Preparing Artifact Registry..."
if ! gcloud artifacts repositories describe "$REPOSITORY" \
  --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud artifacts repositories create "$REPOSITORY" \
    --repository-format=docker \
    --location="$REGION" \
    --description="JobPilot Cloud Run Job images" \
    --project="$PROJECT_ID"
fi

BUILD_SA_OUTPUT="$(gcloud builds get-default-service-account \
  --project="$PROJECT_ID" --format=json)"
BUILD_SA="$(printf '%s' "$BUILD_SA_OUTPUT" \
  | grep -Eo '[[:alnum:]._%+-]+@[[:alnum:].-]+\.gserviceaccount\.com' \
  | head -n 1 || true)"
[[ -n "$BUILD_SA" ]] || \
  fail "Could not determine Cloud Build's service account. Update gcloud CLI and retry."
gcloud artifacts repositories add-iam-policy-binding "$REPOSITORY" \
  --location="$REGION" \
  --project="$PROJECT_ID" \
  --member="serviceAccount:${BUILD_SA}" \
  --role=roles/artifactregistry.writer \
  --condition=None \
  --quiet >/dev/null

RUNNER_SA="$(ensure_service_account "$RUNNER_SA_NAME")"
DEPLOY_SA="$(ensure_service_account "$DEPLOY_SA_NAME")"
if ! gcloud iam service-accounts describe "$COMPUTE_SA" \
  --project="$PROJECT_ID" >/dev/null 2>&1; then
  fail "The default Compute Engine service account is unavailable. Enable Compute Engine API and create or restore it before deploying."
fi

DEPLOYER_MEMBER="user:${ACTIVE_ACCOUNT}"
if [[ "$ACTIVE_ACCOUNT" == *.gserviceaccount.com ]]; then
  DEPLOYER_MEMBER="serviceAccount:${ACTIVE_ACCOUNT}"
fi
bind_service_account_role "$RUNNER_SA" "$DEPLOYER_MEMBER" roles/iam.serviceAccountUser
bind_service_account_role "$DEPLOY_SA" "$DEPLOYER_MEMBER" roles/iam.serviceAccountUser
bind_service_account_role "$COMPUTE_SA" "$DEPLOYER_MEMBER" roles/iam.serviceAccountUser
bind_service_account_role "$COMPUTE_SA" "serviceAccount:${SCHEDULER_AGENT}" roles/iam.serviceAccountTokenCreator

bind_project_role "$DEPLOYER_MEMBER" roles/cloudscheduler.admin
bind_project_role "serviceAccount:${DEPLOY_SA}" roles/clouddeploy.jobRunner
bind_project_role "serviceAccount:${DEPLOY_SA}" roles/run.developer
bind_service_account_role "$RUNNER_SA" "serviceAccount:${DEPLOY_SA}" roles/iam.serviceAccountUser

SECRET_IDS=()
SECRET_BINDINGS=()
ensure_secret "$API_KEY_SECRET" "$API_KEY"
SECRET_BINDINGS+=("API_KEY=${API_KEY_SECRET}:latest")

if [[ -n "$GEMINI_API_KEY" ]]; then
  ensure_secret "$GEMINI_SECRET" "$GEMINI_API_KEY"
  SECRET_BINDINGS+=("GEMINI_API_KEY=${GEMINI_SECRET}:latest")
fi
if [[ -n "$OPENROUTER_API_KEY" ]]; then
  ensure_secret "$OPENROUTER_SECRET" "$OPENROUTER_API_KEY"
  SECRET_BINDINGS+=("OPENROUTER_API_KEY=${OPENROUTER_SECRET}:latest")
fi
if [[ -n "$SEARCH_API_KEY" ]]; then
  ensure_secret "$SEARCH_SECRET" "$SEARCH_API_KEY"
  SECRET_BINDINGS+=("SEARCH_API_KEY=${SEARCH_SECRET}:latest")
fi
if [[ -n "$SMTP_PASS" ]]; then
  ensure_secret "$SMTP_PASS_SECRET" "$SMTP_PASS"
  SECRET_BINDINGS+=("SMTP_PASS=${SMTP_PASS_SECRET}:latest")
fi
if [[ -n "$MAIL_PASSWORD" ]]; then
  ensure_secret "$MAIL_PASSWORD_SECRET" "$MAIL_PASSWORD"
  SECRET_BINDINGS+=("MAIL_PASSWORD=${MAIL_PASSWORD_SECRET}:latest")
fi
if [[ -n "$DATABASE_URL" ]]; then
  ensure_secret "$DATABASE_SECRET" "$DATABASE_URL"
  SECRET_BINDINGS+=("DATABASE_URL=${DATABASE_SECRET}:latest")
fi
if [[ -n "$GMAIL_TOKEN_FILE" ]]; then
  ensure_secret_file "$GMAIL_TOKEN_SECRET" "$GMAIL_TOKEN_FILE"
  SECRET_BINDINGS+=("/app/secrets/gmail_token.json=${GMAIL_TOKEN_SECRET}:latest")
  GMAIL_TOKEN_FILE="/app/secrets/gmail_token.json"
fi

for secret_id in "${SECRET_IDS[@]}"; do
  gcloud secrets add-iam-policy-binding "$secret_id" \
    --project="$PROJECT_ID" \
    --member="serviceAccount:${RUNNER_SA}" \
    --role=roles/secretmanager.secretAccessor \
    --quiet >/dev/null
done

echo "Building and publishing ${IMAGE}..."
gcloud builds submit \
  --tag="$IMAGE" \
  "$BACKEND_DIR" \
  --project="$PROJECT_ID"

JOB_ENV_VARS=(
  "APP_ENV=production"
  "LOG_LEVEL=${LOG_LEVEL}"
  "GCP_PROJECT_ID=${PROJECT_ID}"
  "GCP_PROJECT_NUMBER=${PROJECT_NUMBER}"
  "GCP_REGION=${REGION}"
  "TZ=${TIMEZONE}"
  "DATA_DIR=/tmp/jobpilot-data"
  "LLM_PROVIDER=${LLM_PROVIDER}"
  "GEMINI_MODEL=${GEMINI_MODEL}"
  "OPENROUTER_MODEL=${OPENROUTER_MODEL}"
  "OPENROUTER_BASE_URL=${OPENROUTER_BASE_URL}"
  "SEARCH_PROVIDER=${SEARCH_PROVIDER}"
  "GOOGLE_CSE_CX=${GOOGLE_CSE_CX}"
  "MAIL_PROVIDER=${MAIL_PROVIDER}"
  "SMTP_HOST=${SMTP_HOST}"
  "SMTP_PORT=${SMTP_PORT}"
  "SMTP_USER=${SMTP_USER}"
  "MAIL_USERNAME=${MAIL_USERNAME}"
  "MAIL_FROM=${MAIL_FROM}"
  "MAIL_SERVER=${MAIL_SERVER}"
  "SEND_MODE=${SEND_MODE}"
  "SCHEDULE_CRON=${SCHEDULE}"
  "MAX_JOBS_PER_RUN=${MAX_JOBS_PER_RUN}"
  "MAX_EMAILS_PER_DAY=${MAX_EMAILS_PER_DAY}"
)
if [[ -n "$GMAIL_TOKEN_FILE" ]]; then
  JOB_ENV_VARS+=("GMAIL_TOKEN_FILE=${GMAIL_TOKEN_FILE}")
fi

JOB_FLAGS=(
  --image="$IMAGE"
  --region="$REGION"
  --project="$PROJECT_ID"
  --memory=2Gi
  --cpu=1
  --max-retries=1
  --task-timeout=3600
  --service-account="$RUNNER_SA"
  --command=python
  --args=-m,app.cli
  --set-env-vars="$(join_csv "${JOB_ENV_VARS[@]}")"
  --set-secrets="$(join_csv "${SECRET_BINDINGS[@]}")"
)

echo "Deploying Cloud Run Job..."
gcloud run jobs deploy "$JOB_NAME" "${JOB_FLAGS[@]}"
gcloud run jobs add-iam-policy-binding "$JOB_NAME" \
  --region="$REGION" \
  --project="$PROJECT_ID" \
  --member="serviceAccount:${COMPUTE_SA}" \
  --role=roles/run.invoker \
  --quiet

DEPLOY_CONFIG="$(mktemp)"
trap 'rm -f "$DEPLOY_CONFIG"' EXIT
cat >"$DEPLOY_CONFIG" <<EOF
apiVersion: deploy.cloud.google.com/v1
kind: DeliveryPipeline
metadata:
  name: ${PIPELINE_NAME}
description: JobPilot Cloud Run deployment pipeline
serialPipeline:
  stages:
    - targetId: ${TARGET_NAME}
---
apiVersion: deploy.cloud.google.com/v1
kind: Target
metadata:
  name: ${TARGET_NAME}
description: JobPilot Cloud Run production target
executionConfigs:
  - usages:
      - RENDER
      - DEPLOY
    serviceAccount: ${DEPLOY_SA}
run:
  location: projects/${PROJECT_ID}/locations/${REGION}
EOF

echo "Registering Cloud Deploy pipeline and target..."
gcloud deploy apply \
  --file="$DEPLOY_CONFIG" \
  --region="$REGION" \
  --project="$PROJECT_ID"

if gcloud scheduler jobs describe "$SCHEDULER_NAME" \
  --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  echo "Updating the existing Scheduler job; its enabled/paused state is preserved..."
  gcloud scheduler jobs update http "$SCHEDULER_NAME" \
    --location="$REGION" \
    --schedule="$SCHEDULE" \
    --time-zone="$TIMEZONE" \
    --uri="$RUN_URI" \
    --http-method=POST \
    --oauth-service-account-email="$COMPUTE_SA" \
    --project="$PROJECT_ID"
else
  echo "Creating Scheduler job paused. Dashboard approval is required before activation..."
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

echo "Deployment completed."
printf 'Project: %s\nRegion: %s\nCloud Run Job: %s\nImage: %s\n' \
  "$PROJECT_ID" "$REGION" "$JOB_NAME" "$IMAGE"
echo "New Scheduler jobs start paused for Dashboard approval; existing jobs keep their current state."
echo "For scheduled job history, configure a durable DATABASE_URL; Cloud Run local files are ephemeral."
echo "Create command (printed for reference; the script has already created or updated the job):"
printf 'gcloud scheduler jobs create http %q --location=%q --schedule=%q --time-zone=%q --uri=%q --http-method=POST --oauth-service-account-email=%q --paused --project=%q\n' \
  "$SCHEDULER_NAME" "$REGION" "$SCHEDULE" "$TIMEZONE" "$RUN_URI" "$COMPUTE_SA" "$PROJECT_ID"
