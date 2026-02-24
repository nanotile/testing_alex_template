# Deployment Script Example - Step by Step

This document shows exactly what happens when you run the deployment script, with real example output.

## Example 1: Deploy Database and Agents (Interactive)

```bash
$ uv run deploy_alex.py --interactive

======================================================================
Alex Template Deployment Orchestrator
======================================================================

======================================================================
Validating Prerequisites
======================================================================

✓ Terraform 1.5.0 installed
✓ AWS CLI configured (account: 123456789012)
⚠️  Docker Desktop not running (needed for agents module)

✓ Loaded 8 variables from .env

======================================================================
Module Selection
======================================================================

Available modules:
  1. IAM Permissions (Free)
  2. SageMaker Embeddings ($10/mo)
  3. Document Ingestion ($1/mo)
  4. Research Agent ($51/mo)
  5. Aurora Database ($65/mo) ⚠️
  6. AI Agents ($1/mo)
  7. Frontend ($2/mo)
  8. Monitoring ($6/mo)

Options:
  - Type 'all' to deploy everything
  - Type numbers: '5,6,7'
  - Type names: 'database,agents'

Select modules: database,agents

======================================================================
Dependency Resolution
======================================================================

You selected: database, agents
Required dependencies: permissions
Final deployment order: permissions, database, agents

======================================================================
Deployment Plan
======================================================================

1. IAM Permissions (Free)
   Dependencies: none
2. Aurora Database ($65/mo) ⚠️
   Dependencies: permissions
3. AI Agents ($1/mo)
   Dependencies: permissions, database

Total: $66/month

⚠️  WARNING: This deployment will incur significant AWS costs!

Proceed with deployment? [y/N]: y

======================================================================
[1/3] IAM Permissions
======================================================================

  Configuring: IAM Permissions

  Required variables: aws_region, app_name
    aws_region [us-east-1]:
    app_name [myapp]: alex-prod
  ✓ Generated terraform/1_permissions/terraform.tfvars

  Running: terraform init
  ✅ Init complete

  Running: terraform plan
  Plan: 3 to add, 0 to change, 0 to destroy

  Running: terraform apply
  ✅ Apply complete (2m 15s)

  Duration: 2m 15s
  Cost: Free
  Running total: $0.00/month

======================================================================
[2/3] Aurora Database
======================================================================

  Configuring: Aurora Database

  Required variables: aws_region, app_name, database_name
    aws_region [us-east-1]:
    app_name [alex-prod]:
    database_name [appdb]: alexdb
  ✓ Generated terraform/5_database/terraform.tfvars

  Running: terraform init
  ✅ Init complete

  Running: terraform plan
  Plan: 8 to add, 0 to change, 0 to destroy

  Running: terraform apply (this may take 10-20 minutes)...
  ✅ Apply complete (15m 32s)

  Syncing ARNs to .env...
  ✓ Updated AURORA_CLUSTER_ARN
  ✓ Updated AURORA_SECRET_ARN
  ✓ Updated AURORA_DATABASE

  Syncing ARNs to dependent modules...
  ✓ Updated 6_agents/terraform.tfvars

  Health check: Aurora Database
  ✅ Healthy (status: available)

  Duration: 15m 32s
  Cost: $65.00/month ⚠️
  Note: ⚠️  BIGGEST COST - Aurora Serverless v2
  Running total: $65.00/month

======================================================================
[3/3] AI Agents
======================================================================

  Configuring: AI Agents

  Required variables: aws_region, app_name, cluster_arn, secret_arn, database_name, bedrock_model_id
    aws_region [us-east-1]:
    app_name [alex-prod]:
    cluster_arn: ✓ (from database output)
    secret_arn: ✓ (from database output)
    database_name [alexdb]:
    bedrock_model_id [us.amazon.nova-pro-v1:0]:
  ✓ Generated terraform/6_agents/terraform.tfvars

  Running: terraform init
  ✅ Init complete

  Running: terraform plan
  Plan: 12 to add, 0 to change, 0 to destroy

  Running: terraform apply (this may take 10-20 minutes)...
  ✅ Apply complete (8m 45s)

  Syncing ARNs to .env...
  ✓ Updated SQS_QUEUE_URL

  Health check: Lambda Functions
  ✅ Healthy (5/5 functions deployed)

  Duration: 8m 45s
  Cost: $1.00/month
  Note: Lambda + SQS pay-per-use
  Running total: $66.00/month

======================================================================
🎉 Deployment Complete!
======================================================================

Summary:
  Modules deployed: 3
  Total duration: 26m 32s
  Total cost: $66.00/month

Cost breakdown:
  • IAM Permissions: Free
  • Aurora Database: $65.00/mo ⚠️
  • AI Agents: $1.00/mo

💡 Cost-saving tip:
   Aurora Database is your biggest cost (~$65/mo)
   Destroy when not working: cd terraform/5_database && terraform destroy

Next steps:
  1. Test agents: uv run backend/planner/test_simple.py
  2. Monitor costs: aws ce get-cost-and-usage
  3. View resources: uv run deploy_alex.py --status
```

## Example 2: Dry-Run Mode (Preview Only)

```bash
$ uv run deploy_alex.py --modules all --dry-run

======================================================================
Alex Template Deployment Orchestrator
======================================================================

======================================================================
Validating Prerequisites
======================================================================

✓ Terraform 1.5.0 installed
✓ AWS CLI configured (account: 123456789012)
⚠️  Docker Desktop not running (needed for agents module)

✓ Loaded 8 variables from .env

======================================================================
Dependency Resolution
======================================================================

You selected: permissions, embeddings, ingestion, researcher, database, agents, frontend, monitoring
Final deployment order: permissions, embeddings, ingestion, researcher, database, agents, frontend, monitoring

======================================================================
Deployment Plan
======================================================================

1. IAM Permissions (Free)
2. SageMaker Embeddings ($10/mo)
3. Document Ingestion ($1/mo)
4. Research Agent ($51/mo)
5. Aurora Database ($65/mo) ⚠️
6. AI Agents ($1/mo)
7. Frontend ($2/mo)
8. Monitoring ($6/mo)

Total: $136/month

⚠️  WARNING: This deployment will incur significant AWS costs!

Proceed with deployment? [y/N]: y

======================================================================
[1/8] IAM Permissions
======================================================================

  ℹ️  Using existing terraform.tfvars

  Running: terraform init
  ✅ Init complete

  Running: terraform plan
  Plan: 3 to add, 0 to change, 0 to destroy

  [DRY RUN] Would run: terraform apply

  Duration: 0m 5s
  Cost: Free
  Running total: $0.00/month

======================================================================
[2/8] SageMaker Embeddings
======================================================================

  ℹ️  Using existing terraform.tfvars

  Running: terraform init
  ✅ Init complete

  Running: terraform plan
  Plan: 5 to add, 0 to change, 0 to destroy

  [DRY RUN] Would run: terraform apply

  Duration: 0m 8s
  Cost: $10.00/month
  Running total: $10.00/month

... (continues for all 8 modules) ...

======================================================================
🎉 Deployment Complete!
======================================================================

Summary:
  Modules deployed: 8
  Total duration: 1m 20s
  Total cost: $136.00/month

Cost breakdown:
  • IAM Permissions: Free
  • SageMaker Embeddings: $10.00/mo
  • Document Ingestion: $1.00/mo
  • Research Agent: $51.00/mo
  • Aurora Database: $65.00/mo ⚠️
  • AI Agents: $1.00/mo
  • Frontend: $2.00/mo
  • Monitoring: $6.00/mo

💡 Cost-saving tip:
   Aurora Database is your biggest cost (~$65/mo)
   Destroy when not working: cd terraform/5_database && terraform destroy

NOTE: This was a DRY RUN - no resources were actually deployed.
```

## Example 3: Command-Line Module Selection

```bash
$ uv run deploy_alex.py --modules permissions,database

======================================================================
Alex Template Deployment Orchestrator
======================================================================

======================================================================
Validating Prerequisites
======================================================================

✓ Terraform 1.5.0 installed
✓ AWS CLI configured (account: 123456789012)
✓ Docker Desktop running

✓ Loaded 8 variables from .env

======================================================================
Dependency Resolution
======================================================================

You selected: permissions, database
Final deployment order: permissions, database

======================================================================
Deployment Plan
======================================================================

1. IAM Permissions (Free)
   Dependencies: none
2. Aurora Database ($65/mo) ⚠️
   Dependencies: permissions

Total: $65/month

⚠️  WARNING: This deployment will incur significant AWS costs!

Proceed with deployment? [y/N]: y

... (deployment proceeds) ...
```

## Example 4: Error Handling

```bash
$ uv run deploy_alex.py --modules agents

======================================================================
Alex Template Deployment Orchestrator
======================================================================

======================================================================
Validating Prerequisites
======================================================================

✓ Terraform 1.5.0 installed
✓ AWS CLI configured (account: 123456789012)
✓ Docker Desktop running

✓ Loaded 8 variables from .env

======================================================================
Dependency Resolution
======================================================================

You selected: agents
Required dependencies: permissions, database
Final deployment order: permissions, database, agents

======================================================================
Deployment Plan
======================================================================

1. IAM Permissions (Free)
2. Aurora Database ($65/mo) ⚠️
3. AI Agents ($1/mo)

Total: $66/month

Proceed with deployment? [y/N]: y

======================================================================
[1/3] IAM Permissions
======================================================================

  ✅ Apply complete (2m 15s)

======================================================================
[2/3] Aurora Database
======================================================================

  Running: terraform apply (this may take 10-20 minutes)...
  ❌ Apply failed: Error creating DB Cluster: DBClusterAlreadyExistsFault

❌ Deployment failed at: Aurora Database

What would you like to do?
  1. Keep resources for debugging (recommended)
  2. Exit

Select [1-2]: 1

Exiting. Resources have been preserved for debugging.
To destroy: cd terraform/5_database && terraform destroy
```

## Example 5: Automated Deployment (CI/CD)

```bash
$ uv run deploy_alex.py --modules all --auto-confirm --skip-health-checks

======================================================================
Alex Template Deployment Orchestrator
======================================================================

======================================================================
Validating Prerequisites
======================================================================

✓ Terraform 1.5.0 installed
✓ AWS CLI configured (account: 123456789012)
✓ Docker Desktop running

✓ Loaded 8 variables from .env

======================================================================
Dependency Resolution
======================================================================

You selected: permissions, embeddings, ingestion, researcher, database, agents, frontend, monitoring
Final deployment order: permissions, embeddings, ingestion, researcher, database, agents, frontend, monitoring

======================================================================
Deployment Plan
======================================================================

1. IAM Permissions (Free)
2. SageMaker Embeddings ($10/mo)
3. Document Ingestion ($1/mo)
4. Research Agent ($51/mo)
5. Aurora Database ($65/mo) ⚠️
6. AI Agents ($1/mo)
7. Frontend ($2/mo)
8. Monitoring ($6/mo)

Total: $136/month

[AUTO-CONFIRM MODE - Proceeding without confirmation]

======================================================================
[1/8] IAM Permissions
======================================================================

  ℹ️  Using existing terraform.tfvars
  ✅ Init complete
  Plan: 3 to add, 0 to change, 0 to destroy
  ✅ Apply complete (2m 15s)

... (continues for all modules without prompts) ...

======================================================================
🎉 Deployment Complete!
======================================================================

Summary:
  Modules deployed: 8
  Total duration: 45m 12s
  Total cost: $136.00/month
```

## Key Observations

### What Gets Auto-Synced

After deploying the **database** module, these ARNs are automatically synced:

**To `.env`**:
- `AURORA_CLUSTER_ARN`
- `AURORA_SECRET_ARN` ⚠️ (most important - random suffix!)
- `AURORA_DATABASE`

**To `agents/terraform.tfvars`**:
- `cluster_arn = "arn:aws:rds:..."`
- `secret_arn = "arn:aws:secretsmanager:...-012072a2-C8hdps"`
- `database_name = "alexdb"`

This prevents the dreaded **AccessDenied** error when deploying agents!

### Configuration Reuse

Once you've deployed a module, its `terraform.tfvars` is saved. On subsequent runs:

```
  ℹ️  Using existing terraform.tfvars
```

The script won't prompt again unless you delete the file.

### Dependency Auto-Inclusion

Notice how selecting just `agents` automatically included `permissions` and `database`:

```
You selected: agents
Required dependencies: permissions, database
Final deployment order: [permissions, database, agents]
```

No circular dependencies allowed - script validates!

### Cost Warnings

Modules costing $50+ get a ⚠️ warning:

```
5. Aurora Database ($65/mo) ⚠️
```

And the final summary shows the biggest cost:

```
💡 Cost-saving tip:
   Aurora Database is your biggest cost (~$65/mo)
   Destroy when not working: cd terraform/5_database && terraform destroy
```

### Health Check Output

When health checks pass:

```
Health check: Lambda Functions
✅ Healthy (5/5 functions deployed)
```

When still initializing:

```
Health check: Aurora Cluster
⚠️  Still initializing (status: creating)
```

When failed:

```
Health check: SageMaker Endpoint
❌ Status: Failed
```

---

**Tip**: Run with `--dry-run` first to preview everything before actual deployment!
