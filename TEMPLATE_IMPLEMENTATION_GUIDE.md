# Alex Template Implementation Guide
## Building Your Multi-Agent AWS Application from the Template

This guide provides **concrete, step-by-step instructions** for using the Alex template to build a new multi-agent serverless application. Unlike the Alex project (which is a learning exercise with 8 guides), this approach lets you quickly scaffold a production-ready multi-agent system.

---

## Table of Contents

1. [Pre-Implementation Decisions](#pre-implementation-decisions)
2. [Phase 1: Project Setup](#phase-1-project-setup)
3. [Phase 2: Define Your Agents](#phase-2-define-your-agents)
4. [Phase 3: Infrastructure Foundation](#phase-3-infrastructure-foundation)
5. [Phase 4: Agent Implementation](#phase-4-agent-implementation)
6. [Phase 5: Frontend Selection](#phase-5-frontend-selection)
7. [Phase 6: Testing Strategy](#phase-6-testing-strategy)
8. [Phase 7: Deployment](#phase-7-deployment)
9. [Quick Start Checklist](#quick-start-checklist)
10. [Common Patterns by Use Case](#common-patterns-by-use-case)

---

## Pre-Implementation Decisions

### Decision Matrix

Before starting, answer these questions:

| Question | Options | Template Recommendation |
|----------|---------|------------------------|
| **Frontend Framework?** | Next.js, Vite+React, Both, None (API-only) | Next.js (Alex uses Pages Router) |
| **Number of Agents?** | 1-2, 3-5, 6+ | Start with 3-5 (orchestrator + 2-4 specialists) |
| **Database Needed?** | Yes (Aurora), Yes (Local Postgres), No | Yes if multi-user SaaS, No for simple use cases |
| **Vector Search?** | Yes (S3 Vectors), Yes (OpenSearch), No | S3 Vectors (90% cheaper for < 1M vectors) |
| **Embeddings?** | SageMaker, OpenAI, Bedrock, None | SageMaker Serverless (cost-effective) |
| **Development Server?** | Basic, Advanced (ARN sync), Dual frontend | Advanced for AWS projects, Basic otherwise |
| **Authentication?** | Clerk, Cognito, Custom, None | Clerk (easiest with Next.js) |
| **Observability?** | CloudWatch only, + LangFuse, + OpenTelemetry | CloudWatch + LangFuse for agents |

### Example Decision Sets

**Simple Customer Support Bot** (3 agents, no vector search):
- Frontend: Vite+React (simpler than Next.js)
- Agents: Classifier, Responder, Escalator (3 total)
- Database: Aurora (track tickets)
- Vector Search: No
- Embeddings: No
- Dev Server: Basic
- Auth: None (internal tool)

**Document Analysis Platform** (4 agents, RAG required):
- Frontend: Next.js (need Clerk auth)
- Agents: Orchestrator, Ingester, Analyzer, Summarizer (4 total)
- Database: Aurora (multi-tenant)
- Vector Search: S3 Vectors
- Embeddings: SageMaker
- Dev Server: Advanced (ARN sync)
- Auth: Clerk

**Financial Research Tool** (5 agents, like Alex):
- Frontend: Next.js
- Agents: Planner, Classifier, Analyzer, Visualizer, Reporter (5 total)
- Database: Aurora
- Vector Search: S3 Vectors
- Embeddings: SageMaker
- Dev Server: Advanced
- Auth: Clerk

---

## Phase 1: Project Setup

### Step 1.1: Create Project Structure

```bash
# Create project directory
mkdir my-ai-app
cd my-ai-app

# Initialize git
git init

# Create directory structure
mkdir -p backend/{orchestrator,database,api}
mkdir -p terraform/{1_permissions,2_core_infra}
mkdir -p scripts/{AWS_START_STOP,utilities}
mkdir -p frontend
mkdir -p tests

# Create essential files
touch .env
touch .gitignore
touch README.md
```

### Step 1.2: Copy Template as Project Documentation

```bash
# Copy the Alex template as your CLAUDE.md
cp /path/to/alex/TEMPLATE_ALEX_KB.md ./CLAUDE.md

# IMPORTANT: This becomes your project's AI assistant instructions
# Claude Code will automatically read CLAUDE.md when helping you
```

### Step 1.3: Initialize uv Projects

```bash
# Root project (for utility scripts)
uv init

# Backend projects (create one for each agent directory later)
cd backend/orchestrator
uv init
cd ../database
uv init
cd ../api
uv init
cd ../..
```

### Step 1.4: Configure .gitignore

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
env/
venv/
.venv/
*.egg-info/
dist/
build/
.pytest_cache/

# Terraform
*.tfstate
*.tfstate.*
.terraform/
.terraform.lock.hcl
terraform.tfvars

# Environment
.env
.env.local
*.env

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# Frontend
node_modules/
.next/
out/
build/
dist/

# AWS
*.zip
lambda_package/

# Testing
coverage/
.coverage
htmlcov/
```

### Step 1.5: Create Root .env Template

```bash
# .env (template - fill in values as you deploy infrastructure)

# AWS Configuration
AWS_REGION=us-east-1
AWS_ACCOUNT_ID=your-account-id-here
BEDROCK_MODEL_ID=us.amazon.nova-pro-v1:0
BEDROCK_REGION=us-east-1

# Database (filled after terraform/2_database deployment)
AURORA_CLUSTER_ARN=
AURORA_SECRET_ARN=
AURORA_DATABASE=myapp

# SQS (filled after terraform/3_agents deployment)
SQS_QUEUE_URL=

# SageMaker (if using embeddings)
SAGEMAKER_ENDPOINT=

# S3 Vectors (if using RAG)
VECTOR_BUCKET=

# Frontend (if applicable)
NEXT_PUBLIC_API_URL=
CLERK_PUBLISHABLE_KEY=
CLERK_SECRET_KEY=
```

---

## Phase 2: Define Your Agents

### Step 2.1: Plan Your Agent Architecture

**Template: Orchestrator + Specialists Pattern**

Document your agents (create `docs/agent_architecture.md`):

```markdown
# My App Agent Architecture

## Orchestrator Agent
- **Name**: Orchestrator / Planner
- **Role**: Receives user requests, delegates to specialists
- **Tools**: None (uses structured outputs to plan)
- **Output**: Execution plan with agent assignments

## Specialist Agents

### Agent 1: [Your Agent Name]
- **Role**: [What does it do?]
- **Input**: [What data does it need?]
- **Tools**: [What tools/APIs does it call?]
- **Output**: [What does it return?]

### Agent 2: [Your Agent Name]
- **Role**: [What does it do?]
- **Input**: [What data does it need?]
- **Tools**: [What tools/APIs does it call?]
- **Output**: [What does it return?]

### Agent 3: [Your Agent Name]
- **Role**: [What does it do?]
- **Input**: [What data does it need?]
- **Tools**: [What tools/APIs does it call?]
- **Output**: [What does it return?]
```

**Example for Customer Support Bot:**

```markdown
## Orchestrator Agent
- Receives support tickets, routes to appropriate agent

## Specialist Agents

### Classifier Agent
- **Role**: Categorize ticket (billing, technical, sales)
- **Input**: Ticket text, customer metadata
- **Tools**: None (structured output)
- **Output**: Category, priority, confidence score

### Responder Agent
- **Role**: Draft response to customer
- **Input**: Ticket text, category, customer history
- **Tools**: get_customer_history, get_knowledge_base_articles
- **Output**: Draft response text

### Escalator Agent
- **Role**: Determine if human intervention needed
- **Input**: Ticket, AI response, customer sentiment
- **Tools**: check_escalation_rules, create_escalation
- **Output**: Escalation decision + reasoning
```

### Step 2.2: Create Agent Directory Structure

```bash
# For each specialist agent, create a directory
cd backend

# Example: 3 specialist agents
mkdir classifier responder escalator

# Each agent gets the standard structure
for agent in classifier responder escalator; do
  cd $agent
  uv init
  touch agent.py lambda_handler.py templates.py
  touch test_simple.py test_full.py
  touch pyproject.toml
  cd ..
done
```

---

## Phase 3: Infrastructure Foundation

### Step 3.1: AWS Permissions (Terraform Module 1)

```bash
cd terraform/1_permissions
```

**Create `main.tf`:**

```hcl
# terraform/1_permissions/main.tf
terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

# IAM group for your app
resource "aws_iam_group" "app_access" {
  name = "${var.app_name}-access"
  path = "/"
}

# Attach required AWS managed policies
resource "aws_iam_group_policy_attachment" "lambda_full" {
  group      = aws_iam_group.app_access.name
  policy_arn = "arn:aws:iam::aws:policy/AWSLambda_FullAccess"
}

resource "aws_iam_group_policy_attachment" "bedrock_full" {
  group      = aws_iam_group.app_access.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonBedrockFullAccess"
}

resource "aws_iam_group_policy_attachment" "rds_full" {
  group      = aws_iam_group.app_access.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonRDSFullAccess"
}

resource "aws_iam_group_policy_attachment" "sqs_full" {
  group      = aws_iam_group.app_access.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSQSFullAccess"
}

resource "aws_iam_group_policy_attachment" "s3_full" {
  group      = aws_iam_group.app_access.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonS3FullAccess"
}

# Add your IAM user to this group manually in AWS Console
# Or use: aws iam add-user-to-group --user-name <your-user> --group-name ${var.app_name}-access
```

**Create `variables.tf`:**

```hcl
variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "app_name" {
  description = "Application name (lowercase, no spaces)"
  type        = string
}
```

**Create `terraform.tfvars.example`:**

```hcl
aws_region = "us-east-1"
app_name   = "myapp"
```

**Copy and configure:**

```bash
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your app name

# Deploy
terraform init
terraform plan
terraform apply
```

### Step 3.2: Core Infrastructure (Database + SQS)

```bash
cd terraform/2_core_infra
```

**Create `main.tf`:**

```hcl
# terraform/2_core_infra/main.tf
terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

# Random password for database
resource "random_password" "db_password" {
  length  = 32
  special = true
}

# Aurora Serverless v2 Cluster
resource "aws_rds_cluster" "main" {
  cluster_identifier      = "${var.app_name}-cluster"
  engine                  = "aurora-postgresql"
  engine_mode             = "provisioned"
  engine_version          = "15.4"
  database_name           = var.database_name
  master_username         = "postgres"
  master_password         = random_password.db_password.result
  enable_http_endpoint    = true  # CRITICAL: Enables Data API
  skip_final_snapshot     = true

  serverlessv2_scaling_configuration {
    max_capacity = 2.0
    min_capacity = 0.5
  }

  tags = {
    Name = "${var.app_name}-aurora-cluster"
  }
}

# Aurora Serverless v2 Instance
resource "aws_rds_cluster_instance" "main" {
  cluster_identifier   = aws_rds_cluster.main.id
  instance_class       = "db.serverless"
  engine               = aws_rds_cluster.main.engine
  engine_version       = aws_rds_cluster.main.engine_version
  publicly_accessible  = false

  tags = {
    Name = "${var.app_name}-aurora-instance"
  }
}

# Store credentials in Secrets Manager
resource "aws_secretsmanager_secret" "db_credentials" {
  name = "${var.app_name}-db-credentials"
  description = "Aurora database credentials"

  recovery_window_in_days = 0  # Set to 0 for immediate deletion (dev only)
}

resource "aws_secretsmanager_secret_version" "db_credentials" {
  secret_id = aws_secretsmanager_secret.db_credentials.id
  secret_string = jsonencode({
    username = aws_rds_cluster.main.master_username
    password = aws_rds_cluster.main.master_password
  })
}

# SQS Queue for agent orchestration
resource "aws_sqs_queue" "jobs_queue" {
  name                       = "${var.app_name}-jobs"
  delay_seconds              = 0
  max_message_size           = 262144  # 256 KB
  message_retention_seconds  = 1209600 # 14 days
  receive_wait_time_seconds  = 0
  visibility_timeout_seconds = 900     # 15 minutes (Lambda max)

  # Dead-letter queue configuration
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dlq.arn
    maxReceiveCount     = 3
  })

  tags = {
    Name = "${var.app_name}-jobs-queue"
  }
}

# Dead Letter Queue
resource "aws_sqs_queue" "dlq" {
  name                      = "${var.app_name}-jobs-dlq"
  message_retention_seconds = 1209600 # 14 days

  tags = {
    Name = "${var.app_name}-jobs-dlq"
  }
}

# Outputs
output "cluster_arn" {
  value       = aws_rds_cluster.main.arn
  description = "Aurora cluster ARN"
}

output "secret_arn" {
  value       = aws_secretsmanager_secret.db_credentials.arn
  description = "Database credentials secret ARN"
}

output "database_name" {
  value       = aws_rds_cluster.main.database_name
  description = "Database name"
}

output "sqs_queue_url" {
  value       = aws_sqs_queue.jobs_queue.url
  description = "SQS queue URL"
}

output "sqs_queue_arn" {
  value       = aws_sqs_queue.jobs_queue.arn
  description = "SQS queue ARN"
}
```

**Create `variables.tf`:**

```hcl
variable "aws_region" {
  description = "AWS region"
  type        = string
}

variable "app_name" {
  description = "Application name"
  type        = string
}

variable "database_name" {
  description = "Database name"
  type        = string
  default     = "appdb"
}
```

**Create `terraform.tfvars.example` and deploy:**

```bash
cp terraform.tfvars.example terraform.tfvars
# Edit with your values

terraform init
terraform plan
terraform apply

# IMPORTANT: Copy outputs to .env file
terraform output
```

**Update root `.env` with terraform outputs:**

```bash
# Get ARNs
cd terraform/2_core_infra
CLUSTER_ARN=$(terraform output -raw cluster_arn)
SECRET_ARN=$(terraform output -raw secret_arn)
DATABASE_NAME=$(terraform output -raw database_name)
SQS_URL=$(terraform output -raw sqs_queue_url)

# Update .env (do this manually or use sync script from template)
echo "AURORA_CLUSTER_ARN=$CLUSTER_ARN" >> ../../.env
echo "AURORA_SECRET_ARN=$SECRET_ARN" >> ../../.env
echo "AURORA_DATABASE=$DATABASE_NAME" >> ../../.env
echo "SQS_QUEUE_URL=$SQS_URL" >> ../../.env
```

### Step 3.3: Create Database Schema

```bash
cd backend/database
```

**Create `schema.sql`:**

```sql
-- backend/database/schema.sql
-- Customize this for your application

-- Example: Users table (if using authentication)
CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(255) PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Example: Jobs table (for tracking agent executions)
CREATE TABLE IF NOT EXISTS jobs (
    job_id VARCHAR(255) PRIMARY KEY,
    user_id VARCHAR(255) REFERENCES users(user_id),
    status VARCHAR(50) NOT NULL,  -- pending, processing, completed, failed
    input_data JSONB,
    result_data JSONB,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Example: Agent results table
CREATE TABLE IF NOT EXISTS agent_results (
    result_id SERIAL PRIMARY KEY,
    job_id VARCHAR(255) REFERENCES jobs(job_id),
    agent_name VARCHAR(100) NOT NULL,
    result_data JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes
CREATE INDEX idx_jobs_user_id ON jobs(user_id);
CREATE INDEX idx_jobs_status ON jobs(status);
CREATE INDEX idx_agent_results_job_id ON agent_results(job_id);
```

**Create `seed_data.sql` (optional):**

```sql
-- backend/database/seed_data.sql
-- Test data for development

INSERT INTO users (user_id, email) VALUES
    ('user_001', 'test1@example.com'),
    ('user_002', 'test2@example.com')
ON CONFLICT (user_id) DO NOTHING;
```

**Create `init_db.py` to run schema:**

```python
# backend/database/init_db.py
"""Initialize database schema"""
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
import boto3

load_dotenv()

async def init_database():
    """Execute schema.sql and seed_data.sql"""
    client = boto3.client('rds-data', region_name=os.getenv('AWS_REGION'))

    cluster_arn = os.getenv('AURORA_CLUSTER_ARN')
    secret_arn = os.getenv('AURORA_SECRET_ARN')
    database = os.getenv('AURORA_DATABASE')

    # Read schema
    schema_path = Path(__file__).parent / 'schema.sql'
    with open(schema_path, 'r') as f:
        schema_sql = f.read()

    # Execute schema
    print("Creating database schema...")
    response = client.execute_statement(
        resourceArn=cluster_arn,
        secretArn=secret_arn,
        database=database,
        sql=schema_sql
    )
    print("✓ Schema created")

    # Execute seed data (optional)
    seed_path = Path(__file__).parent / 'seed_data.sql'
    if seed_path.exists():
        print("Loading seed data...")
        with open(seed_path, 'r') as f:
            seed_sql = f.read()

        response = client.execute_statement(
            resourceArn=cluster_arn,
            secretArn=secret_arn,
            database=database,
            sql=seed_sql
        )
        print("✓ Seed data loaded")

    print("\n✓ Database initialization complete!")

if __name__ == '__main__':
    asyncio.run(init_database())
```

**Run initialization:**

```bash
cd backend/database
uv add boto3 python-dotenv
uv run init_db.py
```

---

## Phase 4: Agent Implementation

### Step 4.1: Create Shared Database Library

```bash
cd backend/database
```

**Create `db.py`:**

```python
# backend/database/db.py
"""Shared database access using Aurora Data API"""
import os
import boto3
from typing import Dict, List, Any, Optional

class Database:
    """Aurora Data API wrapper"""

    def __init__(self):
        self.client = boto3.client('rds-data', region_name=os.getenv('AWS_REGION'))
        self.cluster_arn = os.getenv('AURORA_CLUSTER_ARN')
        self.secret_arn = os.getenv('AURORA_SECRET_ARN')
        self.database = os.getenv('AURORA_DATABASE')

    async def execute_query(
        self,
        sql: str,
        params: Optional[List[Dict]] = None
    ) -> List[Dict[str, Any]]:
        """Execute SQL query and return results"""
        kwargs = {
            'resourceArn': self.cluster_arn,
            'secretArn': self.secret_arn,
            'database': self.database,
            'sql': sql,
            'includeResultMetadata': True
        }

        if params:
            kwargs['parameters'] = params

        response = self.client.execute_statement(**kwargs)

        # Parse results
        if 'records' not in response:
            return []

        columns = [col['name'] for col in response.get('columnMetadata', [])]
        results = []

        for record in response['records']:
            row = {}
            for i, col_name in enumerate(columns):
                # Extract value from Data API format
                value = record[i]
                # Get the actual value from the dict (longValue, stringValue, etc.)
                row[col_name] = list(value.values())[0] if value else None
            results.append(row)

        return results

    async def execute_update(
        self,
        sql: str,
        params: Optional[List[Dict]] = None
    ) -> int:
        """Execute INSERT/UPDATE/DELETE and return rows affected"""
        kwargs = {
            'resourceArn': self.cluster_arn,
            'secretArn': self.secret_arn,
            'database': self.database,
            'sql': sql
        }

        if params:
            kwargs['parameters'] = params

        response = self.client.execute_statement(**kwargs)
        return response.get('numberOfRecordsUpdated', 0)
```

**Add dependencies:**

```bash
cd backend/database
uv add boto3
```

### Step 4.2: Implement Orchestrator Agent

```bash
cd backend/orchestrator
```

**Create `templates.py`:**

```python
# backend/orchestrator/templates.py
"""Prompts for orchestrator agent"""

ORCHESTRATOR_INSTRUCTIONS = """
You are an orchestrator agent that coordinates specialist agents.

Your job:
1. Analyze the user's request
2. Determine which specialist agents are needed
3. Create an execution plan with agent assignments
4. Return a structured plan

Available specialist agents:
- classifier: Categorizes and prioritizes requests
- responder: Generates responses or content
- escalator: Handles escalations and edge cases

Output a plan with:
- agents: List of agents to invoke (in order)
- reasoning: Why you chose these agents
- parallel: Whether agents can run in parallel
"""
```

**Create `agent.py`:**

```python
# backend/orchestrator/agent.py
"""Orchestrator agent using OpenAI Agents SDK"""
import os
from typing import List, Optional
from pydantic import BaseModel
from agents import Agent, Runner, trace
from litellm import LitellmModel
from .templates import ORCHESTRATOR_INSTRUCTIONS

# CRITICAL: Set for LiteLLM + Bedrock
os.environ["AWS_REGION_NAME"] = os.getenv("BEDROCK_REGION", "us-east-1")

class AgentTask(BaseModel):
    """Individual agent task"""
    agent_name: str
    input_data: dict
    priority: int

class ExecutionPlan(BaseModel):
    """Orchestrator's execution plan"""
    tasks: List[AgentTask]
    reasoning: str
    parallel_execution: bool

async def create_orchestrator_agent(request_data: dict):
    """Create and run orchestrator agent"""

    # Configure LLM
    model_id = os.getenv('BEDROCK_MODEL_ID', 'us.amazon.nova-pro-v1:0')
    model = LitellmModel(model=f"bedrock/{model_id}")

    # Task for orchestrator
    task = f"""
Analyze this request and create an execution plan:

Request: {request_data.get('request')}
User Context: {request_data.get('user_context', {})}

Determine which specialist agents to invoke and in what order.
"""

    # Run orchestrator (using structured outputs, NOT tools)
    with trace("Orchestrator Agent"):
        agent = Agent(
            name="Orchestrator",
            instructions=ORCHESTRATOR_INSTRUCTIONS,
            model=model
        )

        result = await Runner.run(
            agent,
            input=task,
            max_turns=5
        )

        # Parse result into ExecutionPlan (simplified - in real impl, use structured outputs)
        return result.final_output
```

**Create `lambda_handler.py`:**

```python
# backend/orchestrator/lambda_handler.py
"""Lambda handler for orchestrator"""
import json
import os
import asyncio
from .agent import create_orchestrator_agent

def lambda_handler(event, context):
    """Lambda entry point"""

    # Parse input
    body = json.loads(event.get('body', '{}')) if isinstance(event.get('body'), str) else event

    # Run agent
    result = asyncio.run(orchestrate(body))

    return {
        'statusCode': 200,
        'body': json.dumps(result)
    }

async def orchestrate(request_data):
    """Orchestrate specialist agents"""

    # Step 1: Get plan from orchestrator
    plan = await create_orchestrator_agent(request_data)

    # Step 2: Invoke specialist agents (simplified)
    # In production, use boto3 to invoke Lambda functions or send SQS messages

    return {
        'plan': plan,
        'status': 'completed'
    }
```

**Add dependencies:**

```bash
cd backend/orchestrator
uv add openai-agents litellm boto3 python-dotenv pydantic
```

### Step 4.3: Implement Specialist Agents

**Follow the same pattern for each specialist agent:**

1. `templates.py` - Agent prompts
2. `agent.py` - Agent logic with OpenAI Agents SDK
3. `lambda_handler.py` - Lambda entry point
4. `test_simple.py` - Local tests with mocks
5. `test_full.py` - Deployment tests
6. `package_docker.py` - Lambda packaging script

**Example for Classifier agent:**

```python
# backend/classifier/agent.py
"""Classifier agent"""
import os
from agents import Agent, Runner, trace
from litellm import LitellmModel
from .templates import CLASSIFIER_INSTRUCTIONS

os.environ["AWS_REGION_NAME"] = os.getenv("BEDROCK_REGION", "us-east-1")

async def create_classifier_agent(data: dict):
    """Create and run classifier agent"""

    model = LitellmModel(model=f"bedrock/{os.getenv('BEDROCK_MODEL_ID')}")

    task = f"Classify this request: {data}"

    with trace("Classifier Agent"):
        agent = Agent(
            name="Classifier",
            instructions=CLASSIFIER_INSTRUCTIONS,
            model=model
        )

        result = await Runner.run(agent, input=task, max_turns=5)
        return result.final_output
```

**Copy `package_docker.py` from Alex template** to each agent directory for Lambda packaging.

---

## Phase 5: Frontend Selection

### Option A: Next.js (Recommended for Full-Stack SaaS)

```bash
cd frontend
npx create-next-app@latest . --typescript --tailwind --app=false
```

**Why Next.js:**
- ✅ Best Clerk integration
- ✅ Static export to S3
- ✅ Built-in API routes (optional)
- ✅ SEO-friendly
- ❌ More complex than Vite
- ❌ Requires Pages Router (not App Router for Clerk)

**See Alex `/frontend` for complete example.**

### Option B: Vite + React (Simpler, No SSR)

```bash
cd frontend
npm create vite@latest . -- --template react-ts
npm install
```

**Why Vite:**
- ✅ Faster dev server
- ✅ Simpler setup
- ✅ Modern tooling
- ❌ No SSR
- ❌ Clerk integration more manual

### Option C: No Frontend (API-only)

If building an API service, skip frontend entirely and focus on:
- API Gateway + Lambda (see `terraform/3_api` pattern)
- FastAPI backend (see Alex `backend/api`)

### Option D: Dual Frontend (Advanced)

Use `kb_start.py` pattern to run both Next.js + Vite simultaneously (see Alex template).

---

## Phase 6: Testing Strategy

### Test Structure (Per Agent)

Each agent directory should have:

```
backend/my_agent/
├── agent.py
├── lambda_handler.py
├── templates.py
├── test_simple.py      ← Local tests with mocks
├── test_full.py        ← AWS deployment tests
└── pyproject.toml
```

### Step 6.1: Create Mock Tests (`test_simple.py`)

```python
# backend/classifier/test_simple.py
"""Local tests with mocks (no AWS required)"""
import pytest
from moto import mock_aws
from .agent import create_classifier_agent

@mock_aws
@pytest.mark.asyncio
async def test_classifier_basic():
    """Test classifier with mock data"""

    data = {
        'request': 'I need help with billing',
        'user_id': 'user_001'
    }

    result = await create_classifier_agent(data)

    assert result is not None
    # Add more assertions
```

**Run local tests:**

```bash
cd backend/classifier
uv add pytest pytest-asyncio moto
uv run pytest test_simple.py -v
```

### Step 6.2: Create Deployment Tests (`test_full.py`)

```python
# backend/classifier/test_full.py
"""Integration tests against deployed Lambda"""
import boto3
import json
import os

def test_lambda_invocation():
    """Test deployed Lambda function"""
    client = boto3.client('lambda', region_name=os.getenv('AWS_REGION'))

    response = client.invoke(
        FunctionName='myapp-classifier',
        InvocationType='RequestResponse',
        Payload=json.dumps({
            'request': 'Test request',
            'user_id': 'user_test'
        })
    )

    result = json.loads(response['Payload'].read())
    assert result['statusCode'] == 200
```

---

## Phase 7: Deployment

### Step 7.1: Package Lambda Functions

**Use Docker to package each agent:**

```bash
# Make sure Docker Desktop is running!
cd backend/classifier
uv run package_docker.py
```

This creates `lambda_package.zip` ready for Lambda deployment.

### Step 7.2: Deploy Agents with Terraform

```bash
cd terraform/3_agents
```

**Create `main.tf` for Lambda deployments** (see Alex `terraform/6_agents` for complete example).

**Key resources:**
- `aws_lambda_function` for each agent
- `aws_iam_role` for Lambda execution
- `aws_iam_policy` for database, SQS, Bedrock access
- `aws_lambda_event_source_mapping` for SQS triggers

### Step 7.3: Deploy Frontend (if applicable)

**For Next.js:**

```bash
cd frontend
npm run build
# Deploy to S3 + CloudFront (see Alex terraform/7_frontend)
```

**For Vite:**

```bash
cd frontend
npm run build
# Deploy dist/ to S3
```

---

## Quick Start Checklist

Use this checklist for a new project:

```
Phase 1: Setup
□ Create project structure (directories, .gitignore)
□ Copy TEMPLATE_ALEX_KB.md as CLAUDE.md
□ Initialize uv projects
□ Create .env template

Phase 2: Design
□ Define agent architecture (orchestrator + specialists)
□ Document agents in docs/agent_architecture.md
□ Decide on database schema

Phase 3: Infrastructure
□ Deploy terraform/1_permissions
□ Deploy terraform/2_core_infra (Aurora + SQS)
□ Update .env with ARNs from terraform outputs
□ Initialize database schema
□ Test database connection

Phase 4: Agents
□ Create backend/database shared library
□ Implement orchestrator agent
□ Implement specialist agent 1
□ Implement specialist agent 2
□ Implement specialist agent N
□ Write test_simple.py for each agent
□ Test locally with mocks

Phase 5: Frontend (optional)
□ Choose framework (Next.js vs Vite vs None)
□ Initialize frontend
□ Integrate with API
□ Add authentication (Clerk/Cognito/etc)

Phase 6: Deployment
□ Package Lambda functions with Docker
□ Deploy terraform/3_agents
□ Deploy frontend to S3 + CloudFront
□ Test end-to-end

Phase 7: Observability
□ Set up CloudWatch dashboards
□ Configure alarms
□ Add LangFuse (optional)
□ Test error handling
```

---

## Common Patterns by Use Case

### Customer Support Automation

**Agents:** Classifier, Responder, Escalator (3 total)

**Database Schema:**
- `tickets` table
- `responses` table
- `escalations` table

**Key Infrastructure:**
- Aurora (store tickets)
- SQS (queue tickets)
- No vector search needed
- No embeddings needed

**Frontend:** Simple Vite+React dashboard

### Document Analysis Platform

**Agents:** Orchestrator, Ingester, Analyzer, Summarizer (4 total)

**Database Schema:**
- `documents` table
- `analyses` table
- `summaries` table

**Key Infrastructure:**
- Aurora (metadata)
- S3 Vectors (document embeddings)
- SageMaker (embeddings endpoint)
- SQS (processing queue)

**Frontend:** Next.js with Clerk auth

### Research & Reporting Tool

**Agents:** Planner, Researcher, Analyzer, Visualizer, Reporter (5 total)

**Database Schema:**
- `users` table
- `research_jobs` table
- `reports` table
- `visualizations` table

**Key Infrastructure:**
- Aurora (store data)
- S3 Vectors (research corpus)
- SageMaker (embeddings)
- App Runner (long-running research tasks)
- SQS (job orchestration)

**Frontend:** Next.js with charts (recharts/chart.js)

---

## Development Server Options

### Basic Pattern: `start_dev_server.py`

Simple script to run frontend dev server:

```python
#!/usr/bin/env python3
"""Basic development server"""
import subprocess
import os

def main():
    os.chdir('frontend')
    subprocess.run(['npm', 'run', 'dev'])

if __name__ == '__main__':
    main()
```

**Use when:** Simple single-frontend project, no AWS ARN syncing needed.

### Advanced Pattern: `kb_start.py`

From Alex template - includes:
- ARN synchronization with AWS
- Multiple service management
- Health checks
- Automatic port detection

**Copy from Alex:** `/kb_start.py`

**Use when:**
- AWS project with Aurora database
- Need ARN syncing (AURORA_SECRET_ARN changes)
- Multiple services (frontend, backend, etc)

### Dual Frontend Pattern: `kb_start_vite.py`

Run both Next.js AND Vite simultaneously.

**Copy from Alex:** `/kb_start_vite.py`

**Use when:**
- Building two frontends (e.g., customer portal + admin dashboard)
- Comparing Next.js vs Vite
- Gradual migration

---

## Summary: Your Implementation Path

1. **Copy template as CLAUDE.md** → Claude Code will use it as your project guide
2. **Make decisions** → Use the decision matrix above
3. **Set up project structure** → Directories, git, uv projects
4. **Deploy core infrastructure** → Permissions, Aurora, SQS
5. **Design agents** → Document architecture, create agent directories
6. **Implement agents** → Use OpenAI Agents SDK pattern from template
7. **Create tests** → Local mocks first, then deployment tests
8. **Deploy to AWS** → Package with Docker, deploy with Terraform
9. **Add frontend** → Next.js, Vite, or API-only
10. **Test end-to-end** → Verify full workflow

**Key Differences from Alex Course:**
- Alex is **educational** (8 guides, step-by-step learning)
- Template is **production** (scaffold quickly, customize as needed)
- Alex uses specific domain (financial planning)
- Template is **domain-agnostic** (adapt to any use case)

**Next Steps:**
1. Read `TEMPLATE_ALEX_KB.md` for complete pattern reference
2. Start with Phase 1 of this guide
3. Ask Claude Code questions referencing CLAUDE.md patterns
4. Adapt agents for your specific domain

---

**Questions or Issues?**
- Refer to `TEMPLATE_ALEX_KB.md` for detailed pattern documentation
- Use Claude Code with CLAUDE.md for context-aware help
- Check Alex project `/guides` for educational walkthroughs
