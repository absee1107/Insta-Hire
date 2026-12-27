# Task 28: GCP Cloud Deploy Setup Script for My First Project (project-5a8ddd45-8003-48cf-807 / 650717918111)
$ProjectId = "project-5a8ddd45-8003-48cf-807"
$ProjectNumber = "650717918111"
$Region = "us-central1"
$SaName = "jobpilot-deploy-sa"
$SaEmail = "$SaName@$ProjectId.iam.gserviceaccount.com"

Write-Host "1. Enabling required GCP APIs on $ProjectId..."
gcloud services enable `
  clouddeploy.googleapis.com `
  cloudbuild.googleapis.com `
  run.googleapis.com `
  container.googleapis.com `
  artifactregistry.googleapis.com `
  --project=$ProjectId

Write-Host "2. Creating dedicated Cloud Deploy execution Service Account ($SaEmail)..."
gcloud iam service-accounts create $SaName `
  --display-name="JobPilot Cloud Deploy Execution SA" `
  --project=$ProjectId

Write-Host "3. Binding required IAM roles..."
foreach ($Role in @(
  "roles/clouddeploy.jobRunner",
  "roles/iam.serviceAccountUser",
  "roles/run.developer",
  "roles/artifactregistry.writer"
)) {
  gcloud projects add-iam-policy-binding $ProjectId `
    --member="serviceAccount:$SaEmail" `
    --role="$Role" | Out-Null
}

Write-Host "4. Creating Artifact Registry Docker repository (if absent)..."
gcloud artifacts repositories create jobpilot-repo `
  --repository-format=docker `
  --location=$Region `
  --description="JobPilot container images" `
  --project=$ProjectId

Write-Host "5. Registering Cloud Deploy pipeline & targets from deploy/clouddeploy.yaml..."
gcloud deploy apply --file="$PSScriptRoot\clouddeploy.yaml" --region=$Region --project=$ProjectId
