# VaultDrop SaaS

VaultDrop is a lightweight cloud file-drop and audit-trail SaaS application built on FastAPI and AWS Free Tier (`us-east-1`) infrastructure. It also serves as the live target repository monitored by **IaC Sentinal** for automated drift detection and GitHub PR remediation.

## Architecture

- **Terraform (`terraform/`)**: Provisions Free Tier AWS resources in `us-east-1`:
  - Private S3 bucket (`vaultdrop-storage-<account_id>`) with versioning and full public access block
  - DynamoDB table (`vaultdrop-file-metadata`) with `PAY_PER_REQUEST` billing and `file_id` hash key
  - VPC Security Group (`vaultdrop-app-sg`) allowing HTTPS (`443`) ingress only from `10.0.0.0/16`
- **FastAPI App (`app/`)**:
  - `GET /` — Dashboard showing live AWS resource health, file upload form, and DynamoDB audit table
  - `GET /health` — JSON health check for S3 and DynamoDB
  - `POST /api/files/upload` & `POST /upload` — Uploads files to S3 and writes audit metadata to DynamoDB
  - `GET /api/files` — Returns normalized JSON audit records from DynamoDB
- **Drift Watch Workflow (`.github/workflows/iac-sentinal-watch.yml`)**:
  - Runs every 6 hours (and via `workflow_dispatch`) to check `terraform plan -detailed-exitcode` and forward drift plans to IaC Sentinal (`/api/pipeline/run`).

## Local Setup

1. Create and activate the virtual environment (or use the pre-configured `.venv`):
   ```bash
   python3.11 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Create a local `.env` file (never commit `.env` to Git):
   ```dotenv
   AWS_REGION=us-east-1
   AWS_ACCESS_KEY_ID=<your-iam-access-key>
   AWS_SECRET_ACCESS_KEY=<your-iam-secret-key>
   VAULTDROP_S3_BUCKET=vaultdrop-storage-<your-aws-account-id>
   VAULTDROP_DYNAMODB_TABLE=vaultdrop-file-metadata
   ```

3. Run VaultDrop locally on port `8080`:
   ```bash
   .venv/bin/python -m app.main
   ```
   Open [http://localhost:8080](http://localhost:8080).

## Terraform Deployment

```bash
cd terraform
terraform init
terraform validate
terraform plan -out=tf.plan
terraform apply tf.plan
```
