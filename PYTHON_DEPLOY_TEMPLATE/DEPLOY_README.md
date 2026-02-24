# Alex Template Deployment Script

Comprehensive Python deployment orchestrator for the Alex multi-agent AI system infrastructure.

## Overview

`deploy_alex.py` is a fully interactive deployment script that automates the deployment of all 8 Alex template modules to AWS with:

- **Interactive configuration** - Prompts for all required values
- **Automatic ARN synchronization** - Prevents AccessDenied errors from stale ARNs
- **Health checks** - Verifies AWS resources are ready after deployment
- **Cost tracking** - Shows estimated monthly costs before and during deployment
- **Dry-run mode** - Preview all changes without deploying
- **Dependency resolution** - Automatically includes required prerequisite modules
- **Error handling** - Graceful recovery options on failure

## Quick Start

### Prerequisites

1. **Terraform** >= 1.5
   ```bash
   terraform version
   ```

2. **AWS CLI** configured
   ```bash
   aws configure
   aws sts get-caller-identity
   ```

3. **Docker Desktop** (optional, needed for agents module Lambda packaging)
   ```bash
   docker ps
   ```

4. **Python 3.11+** with **uv**
   ```bash
   uv --version
   ```

5. **boto3** (automatically installed)
   ```bash
   uv add boto3
   ```

### Installation

The script is ready to use. No installation needed beyond the prerequisites above.

### Basic Usage

```bash
# Interactive mode (recommended for first-time users)
uv run deploy_alex.py --interactive

# Deploy specific modules
uv run deploy_alex.py --modules database,agents

# Deploy all modules
uv run deploy_alex.py --modules all

# Preview deployment without applying changes (dry-run)
uv run deploy_alex.py --modules all --dry-run

# Fast deployment (skip health checks)
uv run deploy_alex.py --modules all --skip-health-checks

# Automated deployment (no prompts, for CI/CD)
uv run deploy_alex.py --modules all --auto-confirm

# Check current deployment status
uv run deploy_alex.py --status
```

## The 8 Alex Modules

### Module Architecture

```
1. permissions (Free)
   ├─→ 2. embeddings ($10/mo)
   │   └─→ 3. ingestion ($1/mo)
   │       └─→ 4. researcher ($51/mo)
   │
   ├─→ 5. database ($65/mo) ⚠️ BIGGEST COST
   │   └─→ 6. agents ($1/mo)
   │       └─→ 7. frontend ($2/mo)
   │           └─→ 8. monitoring ($6/mo)
```

**Total Cost**: ~$136/month for all modules

### Module Details

#### 1. IAM Permissions (`1_permissions`)
- **Cost**: Free
- **Dependencies**: None
- **Resources**: IAM groups, policy attachments
- **Required tfvars**: `aws_region`, `app_name`
- **Deploy time**: ~2 minutes

#### 2. SageMaker Embeddings (`2_sagemaker`)
- **Cost**: $10/month
- **Dependencies**: permissions
- **Resources**: SageMaker Serverless endpoint for text embeddings
- **Required tfvars**: `aws_region`, `app_name`, `sagemaker_model_id`
- **Deploy time**: ~5-10 minutes
- **Health check**: Endpoint status is 'InService'

#### 3. Document Ingestion (`3_ingestion`)
- **Cost**: $1/month
- **Dependencies**: permissions, embeddings
- **Resources**: Lambda function, API Gateway, S3 Vectors bucket
- **Required tfvars**: `aws_region`, `app_name`, `sagemaker_endpoint`
- **Deploy time**: ~5 minutes
- **Health check**: Lambda function deployed

#### 4. Research Agent (`4_researcher`)
- **Cost**: $51/month
- **Dependencies**: permissions, ingestion
- **Resources**: App Runner service (1vCPU always on)
- **Required tfvars**: `aws_region`, `app_name`, `vector_bucket`
- **Deploy time**: ~10-15 minutes
- **Health check**: Service status is 'RUNNING'

#### 5. Aurora Database (`5_database`) ⚠️
- **Cost**: $65/month (BIGGEST COST)
- **Dependencies**: permissions
- **Resources**: Aurora Serverless v2 PostgreSQL, Secrets Manager
- **Required tfvars**: `aws_region`, `app_name`, `database_name`
- **Deploy time**: ~15-20 minutes
- **Health check**: Cluster status is 'available'
- **CRITICAL**: Secret ARN has random suffix that changes on recreation!

#### 6. AI Agents (`6_agents`)
- **Cost**: $1/month
- **Dependencies**: permissions, database
- **Resources**: 5 Lambda functions (Orchestrator + 4 specialists), SQS queue
- **Required tfvars**: `aws_region`, `app_name`, `cluster_arn`, `secret_arn`, `database_name`, `bedrock_model_id`
- **Deploy time**: ~8-10 minutes
- **Health check**: All 5 functions deployed

#### 7. Frontend (`7_frontend`)
- **Cost**: $2/month
- **Dependencies**: agents
- **Resources**: S3 static hosting, CloudFront CDN
- **Required tfvars**: `aws_region`, `app_name`, `api_gateway_url`, `clerk_publishable_key`
- **Deploy time**: ~10-15 minutes
- **Health check**: CloudFront distribution is 'Deployed'

#### 8. Monitoring (`8_enterprise`)
- **Cost**: $6/month
- **Dependencies**: frontend
- **Resources**: CloudWatch dashboards, alarms
- **Required tfvars**: `aws_region`, `app_name`
- **Deploy time**: ~5 minutes
- **Health check**: Dashboards exist

## How It Works

### 1. Module Selection

The script offers three ways to select modules:

**Interactive (recommended)**:
```
Available modules:
  1. IAM Permissions (Free)
  2. SageMaker Embeddings ($10/mo)
  ...
  8. Monitoring ($6/mo)

Select modules: database,agents
```

**Command-line**:
```bash
# By name
uv run deploy_alex.py --modules database,agents

# By number
uv run deploy_alex.py --modules 5,6

# All modules
uv run deploy_alex.py --modules all
```

### 2. Dependency Resolution

The script automatically includes prerequisite modules using topological sort:

```
You selected: agents
Required dependencies: permissions, database
Final order: [permissions, database, agents]
```

**No circular dependencies allowed** - script will detect and error.

### 3. Configuration Generation

For each module, the script:

1. Checks if `terraform.tfvars` already exists
2. If not, copies from `terraform.tfvars.example` (if present)
3. Reads `.env` file for existing values
4. Prompts for missing required variables
5. Generates complete `terraform.tfvars` file

**Example prompt sequence**:
```
Configuring: Aurora Database

Required variables:
  aws_region [us-east-1]: (press Enter)
  app_name [myapp]: alex-prod
  database_name [appdb]: alexdb

✓ Generated: terraform/5_database/terraform.tfvars
```

**Smart defaults**: Values from `.env` are suggested as defaults.

### 4. Deployment Pipeline

For each module, the script executes:

1. **Generate terraform.tfvars** (if needed)
2. **terraform init** - Initialize providers
3. **terraform plan** - Preview changes
4. **terraform apply** - Deploy resources (skipped in --dry-run)
5. **Extract outputs** - Get ARNs from `terraform output -json`
6. **Sync ARNs to .env** - Update environment variables
7. **Sync ARNs to dependent modules** - Update their terraform.tfvars
8. **Health check** - Verify resource is ready
9. **Track cost** - Show running total

**Example output**:
```
[2/3] Aurora Database ($65/mo)

Configuring terraform.tfvars...
✓ Generated terraform.tfvars

Running: terraform init
✅ Init complete

Running: terraform plan
Plan: 8 to add, 0 to change, 0 to destroy

Running: terraform apply (this may take 10-20 minutes)...
✅ Apply complete (15m 32s)

Syncing ARNs...
✓ Updated AURORA_CLUSTER_ARN in .env
✓ Updated AURORA_SECRET_ARN in .env
✓ Updated agents/terraform.tfvars

Health check: Aurora Cluster
✅ Healthy (status: available)

Duration: 15m 32s
Cost: $65.00/month ⚠️
Running total: $65.00/month
```

### 5. ARN Synchronization (CRITICAL)

**The Problem**: Aurora secret ARN has a **random 6-character suffix** that changes every time you recreate the database:

- Old: `arn:aws:secretsmanager:us-east-1:123:secret:alex-db-e9e539bc-v98Ubw`
- New: `arn:aws:secretsmanager:us-east-1:123:secret:alex-db-012072a2-C8hdps`

If your code references the old ARN, you'll get **AccessDenied** errors!

**The Solution**: After deploying the database module, the script:

1. Extracts the new secret ARN from terraform outputs
2. Updates `.env` with `AURORA_SECRET_ARN=<new_arn>`
3. Updates `agents/terraform.tfvars` with `secret_arn="<new_arn>"`

This prevents AccessDenied errors when deploying the agents module!

**Also syncs**: `sagemaker_endpoint`, `vector_bucket`, `api_gateway_url`, `sqs_queue_url`, etc.

### 6. Health Checks

After each module deploys, the script verifies resources are ready:

**Aurora Database**:
```python
aws rds describe-db-clusters
# Checks: Status == 'available'
```

**Lambda Functions**:
```python
aws lambda list-functions
# Checks: Count >= 5 functions starting with 'alex-'
```

**SageMaker Endpoint**:
```python
aws sagemaker describe-endpoint
# Checks: EndpointStatus == 'InService'
```

**App Runner Service**:
```python
aws apprunner list-services
# Checks: Status == 'RUNNING'
```

**CloudFront Distribution**:
```python
aws cloudfront list-distributions
# Checks: Status == 'Deployed'
```

**Skip health checks** for faster deployment:
```bash
uv run deploy_alex.py --modules all --skip-health-checks
```

### 7. Cost Tracking

Throughout deployment, the script shows:

**Running total after each module**:
```
[2/3] Aurora Database
  Duration: 15m 32s
  Cost: $65.00/month ⚠️
  Running total: $65.00/month
```

**Final summary**:
```
Cost breakdown:
  • IAM Permissions: Free
  • Aurora Database: $65.00/mo ⚠️
  • AI Agents: $1.00/mo

Total: $66.00/month

💡 Cost-saving tip:
   Aurora Database is your biggest cost (~$65/mo)
   Destroy when not working: cd terraform/5_database && terraform destroy
```

### 8. Error Handling

**Pre-deployment validation** (fail fast):
- ✓ Terraform >= 1.5 installed?
- ✓ AWS CLI configured?
- ⚠️ Docker running? (warning only)

**During deployment**:
- Terraform error → Display error message, offer to exit
- Health check failure → Warning, continue
- Timeout → Retry once with increased timeout

**Cleanup options on failure**:
```
Deployment failed at: Aurora Database

What would you like to do?
  1. Keep resources for debugging (recommended)
  2. Exit

Select [1-2]: _
```

## Command-Line Options

### `--modules <module_names>`

Specify which modules to deploy:

```bash
# Single module
uv run deploy_alex.py --modules database

# Multiple modules (by name)
uv run deploy_alex.py --modules database,agents,frontend

# Multiple modules (by number)
uv run deploy_alex.py --modules 5,6,7

# All modules
uv run deploy_alex.py --modules all
```

**Auto-includes dependencies**: If you select `agents`, script auto-includes `permissions` and `database`.

### `--interactive`

Interactive mode with prompts for module selection (default behavior):

```bash
uv run deploy_alex.py --interactive
```

### `--dry-run`

Preview deployment without applying changes:

```bash
uv run deploy_alex.py --modules all --dry-run
```

**What it does**:
- Runs `terraform plan` (not apply)
- Skips ARN sync
- Skips health checks
- Shows what **would** be deployed

### `--skip-health-checks`

Skip health checks for faster deployment:

```bash
uv run deploy_alex.py --modules all --skip-health-checks
```

**Use when**: You trust the deployment and want to save 2-5 minutes per module.

### `--auto-confirm`

No confirmation prompts (for CI/CD automation):

```bash
uv run deploy_alex.py --modules all --auto-confirm
```

**WARNING**: This will deploy without asking! Only use in automation.

### `--status`

Show current deployment status:

```bash
uv run deploy_alex.py --status
```

**Shows**:
- Which modules are deployed
- Current resource status
- Monthly cost estimate

**Note**: This feature is planned but not yet implemented.

## Configuration Files

### `.env` (Root directory)

Environment variables used as defaults for terraform:

```bash
AWS_REGION=us-east-1
AWS_ACCOUNT_ID=123456789012
BEDROCK_MODEL_ID=us.amazon.nova-pro-v1:0
BEDROCK_REGION=us-east-1

# These are auto-populated by the script after deployment:
AURORA_CLUSTER_ARN=arn:aws:rds:...
AURORA_SECRET_ARN=arn:aws:secretsmanager:...  # ⚠️ Random suffix!
AURORA_DATABASE=alexdb
SQS_QUEUE_URL=https://sqs...
SAGEMAKER_ENDPOINT=alex-embeddings
VECTOR_BUCKET=alex-vectors
API_GATEWAY_URL=https://...
APPRUNNER_URL=https://...
CLOUDFRONT_URL=https://...
```

**IMPORTANT**: This file is **auto-updated** by ARNSyncManager after each deployment!

### `terraform/*/terraform.tfvars` (Per module)

Module-specific configuration, **auto-generated** by ConfigManager:

```hcl
# terraform/5_database/terraform.tfvars
aws_region = "us-east-1"
app_name = "alex-prod"
database_name = "alexdb"
```

**How it's generated**:
1. Script checks if file exists
2. If not, copies from `terraform.tfvars.example`
3. Prompts user for required values
4. Uses `.env` as defaults
5. Writes complete tfvars file

### `terraform/*/terraform.tfvars.example` (Per module)

Template configuration files (optional). If present, script uses these as a starting point.

**Create manually** or the script will prompt for all values.

## Typical Deployment Workflows

### 1. First-Time Deployment (Interactive)

```bash
# Step 1: Ensure .env has basic config
cat .env  # Check AWS_REGION, AWS_ACCOUNT_ID, etc.

# Step 2: Run interactive deployment
uv run deploy_alex.py --interactive

# Step 3: Select modules
Select modules: all

# Step 4: Review plan and confirm
Proceed with deployment? [y/N]: y

# Step 5: Wait for deployment (30-60 minutes for all modules)
# Script will:
#   - Prompt for config values
#   - Deploy each module
#   - Sync ARNs automatically
#   - Run health checks
#   - Show cost summary
```

**Result**: All modules deployed, `.env` updated with ARNs, ready to use!

### 2. Deploy Database and Agents Only

```bash
# Deploy core AI infrastructure without embeddings/research/frontend
uv run deploy_alex.py --modules database,agents

# Script auto-includes 'permissions' dependency:
# Final order: [permissions, database, agents]
```

**Result**: Minimal viable AI agent system deployed (~$66/month).

### 3. Preview Deployment (Dry Run)

```bash
# See what would be deployed without actually deploying
uv run deploy_alex.py --modules all --dry-run

# Output shows:
#   - Which modules would be deployed
#   - Terraform plan for each
#   - Estimated costs
#   - ARN sync plan (not executed)
```

**Result**: No resources created, no AWS charges.

### 4. Fast Deployment (Skip Health Checks)

```bash
# Deploy without health checks (saves 2-5 min per module)
uv run deploy_alex.py --modules all --skip-health-checks
```

**Result**: Faster deployment, but you won't know if resources are ready.

### 5. Automated Deployment (CI/CD)

```bash
# Prepare terraform.tfvars files manually first
cp terraform/5_database/terraform.tfvars.example terraform/5_database/terraform.tfvars
# ... edit terraform.tfvars with actual values ...

# Deploy without prompts
uv run deploy_alex.py --modules all --auto-confirm --skip-health-checks
```

**Result**: Fully automated deployment for CI/CD pipelines.

## Troubleshooting

### Error: "Terraform not found"

**Problem**: Terraform not installed or not in PATH.

**Solution**:
```bash
# Install terraform
brew install terraform  # Mac
# or download from: https://www.terraform.io/downloads

# Verify
terraform version
```

### Error: "AWS CLI not configured"

**Problem**: AWS credentials not set up.

**Solution**:
```bash
# Configure AWS CLI
aws configure

# Verify
aws sts get-caller-identity
```

### Error: "Docker Desktop not running"

**Problem**: Docker needed for Lambda packaging in agents module.

**Solution**:
```bash
# Start Docker Desktop (Mac/Windows)
open -a Docker

# Verify
docker ps
```

### Error: "AccessDenied" when deploying agents

**Problem**: Stale Aurora secret ARN in `.env` or `terraform.tfvars`.

**Solution**: The script should auto-sync ARNs, but if it fails:

```bash
# Get current ARNs from database module
cd terraform/5_database
terraform output -json

# Manually update .env with new AURORA_SECRET_ARN
# Then redeploy agents:
cd ../..
uv run deploy_alex.py --modules agents
```

### Error: "Health check failed"

**Problem**: Resource not ready or boto3 not available.

**Solution**:
```bash
# Option 1: Wait and redeploy (resource may still be initializing)
uv run deploy_alex.py --modules <module_name>

# Option 2: Skip health checks
uv run deploy_alex.py --modules <module_name> --skip-health-checks

# Option 3: Install boto3
uv add boto3
```

### Error: "Module directory not found"

**Problem**: Terraform directory doesn't exist (e.g., `terraform/2_sagemaker`).

**Solution**: Create missing terraform modules:

```bash
# Create module directory
mkdir -p terraform/2_sagemaker

# Add terraform files (main.tf, variables.tf, outputs.tf)
# Reference TEMPLATE_ALEX_KB_REACT.md for terraform configurations
```

The script will **skip** missing modules with a warning.

## Cost Management

### Monthly Cost Breakdown

| Module | Monthly Cost | Notes |
|--------|--------------|-------|
| Permissions | $0 | IAM only (free) |
| Embeddings | $10 | SageMaker Serverless idle cost |
| Ingestion | $1 | Lambda + API Gateway |
| Researcher | $51 | App Runner 1vCPU always on |
| Database | **$65** | ⚠️ **BIGGEST COST** - Aurora Serverless v2 |
| Agents | $1 | Lambda + SQS pay-per-use |
| Frontend | $2 | S3 + CloudFront |
| Monitoring | $6 | CloudWatch dashboards |
| **Total** | **$136/mo** | Full deployment |

### Cost-Saving Strategies

**1. Destroy when not working** (RECOMMENDED):
```bash
# Destroy expensive resources
cd terraform/5_database && terraform destroy  # Saves $65/mo
cd terraform/4_researcher && terraform destroy  # Saves $51/mo

# Total savings: $116/month
```

**2. Deploy minimal infrastructure**:
```bash
# Just permissions + database + agents = $66/month
uv run deploy_alex.py --modules database,agents
```

**3. Use --dry-run to preview costs**:
```bash
# See costs before deploying
uv run deploy_alex.py --modules all --dry-run
```

**4. Monitor costs regularly**:
```bash
# Check AWS Cost Explorer
aws ce get-cost-and-usage --time-period Start=2025-12-01,End=2025-12-02 --granularity DAILY --metrics BlendedCost
```

## Advanced Usage

### Deploying to Multiple Environments

```bash
# Development
export ENV=dev
uv run deploy_alex.py --modules all

# Staging
export ENV=staging
uv run deploy_alex.py --modules all

# Production
export ENV=prod
uv run deploy_alex.py --modules all --skip-health-checks
```

**Tip**: Create separate `.env.dev`, `.env.staging`, `.env.prod` files.

### Selective Redeployment

```bash
# Redeploy just the agents module (e.g., after code changes)
cd terraform/6_agents
terraform destroy -auto-approve
cd ../..
uv run deploy_alex.py --modules agents
```

### Parallel Module Testing

```bash
# Test each module individually before full deployment
uv run deploy_alex.py --modules permissions --dry-run
uv run deploy_alex.py --modules database --dry-run
uv run deploy_alex.py --modules agents --dry-run
```

## Next Steps

After successful deployment:

1. **Test agents**:
   ```bash
   uv run backend/planner/test_simple.py
   ```

2. **Monitor costs**:
   ```bash
   aws ce get-cost-and-usage
   ```

3. **View resources**:
   ```bash
   uv run deploy_alex.py --status  # (when implemented)
   ```

4. **Destroy expensive resources when not working**:
   ```bash
   cd terraform/5_database && terraform destroy
   ```

## Contributing

This script is part of the Alex template project. To contribute:

1. Test thoroughly with --dry-run first
2. Document any new modules in this README
3. Update cost estimates if AWS pricing changes
4. Add health checks for new resource types

## Support

For issues or questions:

- Check the [TEMPLATE_ALEX_KB_REACT.md](./TEMPLATE_ALEX_KB_REACT.md) for architecture details
- Review the [QUICK_START.md](./QUICK_START.md) for manual deployment
- Open an issue in the GitHub repository

## License

[Your license here]

---

**Version**: 1.0
**Last Updated**: December 2025
**Author**: Alex Template Project
