# Alex Project Template - Production AI Agent System

## Overview

This document describes the **Alex** (Agentic Learning Equities eXplainer) project architecture and patterns that can be templated for building production-grade multi-agent AI systems on AWS. Alex is a complete SaaS platform featuring orchestrated AI agents, serverless infrastructure, and enterprise-grade observability.

---

## Table of Contents

1. [Architecture Patterns](#architecture-patterns)
2. [Technology Stack](#technology-stack)
3. [Project Structure](#project-structure)
4. [Core Components](#core-components)
5. [Infrastructure Patterns](#infrastructure-patterns)
6. [Agent Design Patterns](#agent-design-patterns)
7. [DevOps & Deployment](#devops--deployment)
8. [Local Development Environment](#local-development-environment)
   - [Pattern Overview](#pattern-overview) - Basic vs Advanced vs Dual Frontend
   - [Architecture Comparison](#architecture-comparison-basic-vs-advanced-patterns)
   - [Why ARN Synchronization Matters](#why-arn-synchronization-matters)
   - [kb_start.py (Advanced Pattern)](#complete-advanced-development-server-script-kb_startpy)
   - [kb_start_vite.py (Vite Variant)](#kb_start_vitepy-variant---vite-frontend-support)
   - [Customization Guide](#customization-guide-with-decision-matrix)
   - [Usage Patterns](#usage-patterns-and-workflows)
   - [Troubleshooting](#troubleshooting)
9. [Cost Management](#cost-management)
10. [Reusable Utilities](#reusable-utilities)
11. [Best Practices](#best-practices)
12. [Adaptation Guide](#adaptation-guide)

---

## Architecture Patterns

### 1. Multi-Agent Orchestration

**Pattern**: Orchestrator + Specialist Agents

```
User Request → API Gateway → SQS Queue → Orchestrator Agent
                                          ├─→ Specialist Agent 1 ──┐
                                          ├─→ Specialist Agent 2 ──┼─→ Results → Database
                                          └─→ Specialist Agent N ──┘
```

**Key Characteristics**:
- **Orchestrator (Planner)**: Coordinates workflow, delegates to specialists
- **Specialist Agents**: Each has domain-specific expertise and tools
- **Async Communication**: SQS for decoupling and resilience
- **Parallel Execution**: Independent agents run concurrently when possible
- **Context Passing**: User context threaded through agent chain via `RunContextWrapper`

**Benefits**:
- Separation of concerns
- Independent scaling per agent
- Easy to add new specialist agents
- Fault isolation

---

### 2. Serverless-First Architecture

**Pattern**: Lambda + Aurora Serverless + SQS + S3

**Why Serverless**:
- Pay only for actual usage
- No server management overhead
- Automatic scaling
- Built-in high availability
- Perfect for variable workloads

**Components**:
- **Lambda**: Agent execution, API handlers, data processing
- **Aurora Serverless v2**: PostgreSQL with Data API (no VPC complexity)
- **SQS**: Async job queue with dead-letter queue
- **S3**: Static frontend hosting, Lambda packages, vector storage
- **API Gateway**: RESTful API with API key authentication
- **CloudFront**: Global CDN for frontend

---

### 3. Agent Implementation Pattern (OpenAI Agents SDK)

**Standard Pattern**:

```python
# agent.py - Agent definition
from agents import Agent, Runner, trace
from litellm import LitellmModel

def create_agent(job_id, context_data, db):
    """Create agent with model, tools, and task"""
    # 1. Configure LLM (Bedrock via LiteLLM)
    model = LitellmModel(model=f"bedrock/{BEDROCK_MODEL}")

    # 2. Define tools (if using tools, NOT structured outputs)
    tools = [tool_function_1, tool_function_2]

    # 3. Define task
    task = f"Process {context_data} for job {job_id}"

    return model, tools, task

# lambda_handler.py - Lambda execution
async def lambda_handler(event, context):
    # Parse input
    job_id = event['job_id']
    context_data = event['data']

    # Create agent
    model, tools, task = create_agent(job_id, context_data, db)

    # Run agent with context passing
    with trace("Agent Name"):
        agent = Agent[ContextType](
            name="Agent Name",
            instructions=INSTRUCTIONS,
            model=model,
            tools=tools
        )

        result = await Runner.run(
            agent,
            input=task,
            context=context,  # Pass user context
            max_turns=20
        )

        return result.final_output
```

**Critical Constraints**:
- **Cannot use BOTH Structured Outputs AND Tool calling** in the same agent (LiteLLM + Bedrock limitation)
- Each agent uses EITHER structured outputs OR tools, never both
- Must set `os.environ["AWS_REGION_NAME"]` for LiteLLM + Bedrock

---

### 4. Database Access Pattern (Aurora Data API)

**Pattern**: Shared library with async SQL execution

```python
# backend/database/db.py
from database.connection import DatabaseConnection

class Database:
    def __init__(self):
        self.conn = DatabaseConnection(
            cluster_arn=AURORA_CLUSTER_ARN,
            secret_arn=AURORA_SECRET_ARN,
            database=DATABASE_NAME
        )

    async def execute_query(self, sql: str, params: dict = None):
        """Execute SQL with parameters"""
        response = await self.conn.execute_statement(
            sql=sql,
            parameters=params
        )
        return self.conn.parse_results(response)
```

**Benefits**:
- No VPC configuration needed
- No connection pool management
- IAM-based authentication via ARN
- Simpler Lambda integration
- Automatic retries and failover

**Trade-off**: ~50-100ms additional latency vs direct connection

---

### 5. Vector Storage Pattern (Cost-Optimized)

**Pattern**: S3 Vectors instead of dedicated vector database

```
Document → Embedding Generation (SageMaker) → S3 Vectors
                                              ↓
Search Query → Embedding → S3 Vector Search → Relevant Documents
```

**Benefits**:
- **90% cost reduction** vs OpenSearch/Pinecone
- Serverless (no cluster management)
- Simple integration
- Good enough performance for many use cases

**When to Use**:
- < 1M vectors
- Latency requirements > 100ms acceptable
- Cost is primary concern
- Educational/proof-of-concept projects

**When NOT to Use**:
- Need sub-50ms query latency
- > 1M vectors
- Complex vector operations (filtering, hybrid search)
- Real-time indexing requirements

---

### 6. Independent Terraform Modules Pattern

**Pattern**: Each guide/component has independent terraform directory with local state

```
terraform/
├── 2_sagemaker/          # Independent state
│   ├── main.tf
│   ├── terraform.tfvars  # Must configure!
│   └── terraform.tfstate # Local state
├── 3_ingestion/          # Independent state
│   ├── main.tf
│   ├── terraform.tfvars
│   └── terraform.tfstate
├── 5_database/           # Independent state
│   └── ...
└── 6_agents/             # Independent state
    └── ...
```

**Benefits**:
- Deploy incrementally (component by component)
- Destroy independently (cost management)
- No complex remote state setup needed
- Easier to understand for students/learners
- Failure in one component doesn't block others

**Trade-offs**:
- Must manually copy ARNs between modules
- No automated cross-module dependencies
- Risk of state file loss (mitigate with backups)

**For Production**: Consider remote state in S3 with DynamoDB locking

---

## Technology Stack

### Core Technologies

**Backend**:
- **Language**: Python 3.11+
- **Package Manager**: uv (modern, fast Python package manager)
- **Agent Framework**: OpenAI Agents SDK
- **LLM Gateway**: LiteLLM (multi-cloud abstraction)
- **LLM Provider**: AWS Bedrock (Nova Pro model)
- **Testing**: pytest, moto (AWS mocking)

**Infrastructure**:
- **IaC**: Terraform (independent modules)
- **Cloud**: AWS (single-cloud, multi-cloud-ready design)
- **Compute**: Lambda, App Runner
- **Database**: Aurora Serverless v2 PostgreSQL
- **Queue**: SQS (Standard + DLQ)
- **Storage**: S3 (static hosting, vectors, packages)
- **CDN**: CloudFront
- **API**: API Gateway (REST)

**Frontend**:
- **Framework**: Next.js (Pages Router, not App Router)
- **Language**: TypeScript
- **UI Library**: React
- **Authentication**: Clerk
- **Testing**: Jest, React Testing Library, Playwright (E2E)
- **Deployment**: Static export to S3 + CloudFront

**Observability**:
- **Metrics**: CloudWatch
- **Logging**: CloudWatch Logs
- **Tracing**: OpenAI Agents SDK trace decorator
- **Optional**: LangFuse for agent observability

---

## Project Structure

```
alex/
├── guides/                      # Step-by-step implementation guides
│   ├── 1_permissions.md         # IAM setup
│   ├── 2_sagemaker.md          # Embeddings endpoint
│   ├── 3_ingest.md             # Document ingestion
│   ├── 4_researcher.md         # Research agent
│   ├── 5_database.md           # Aurora database
│   ├── 6_agents.md             # Multi-agent system
│   ├── 7_frontend.md           # Frontend deployment
│   ├── 8_enterprise.md         # Enterprise features
│   ├── architecture.md         # System architecture
│   └── agent_architecture.md   # Agent design patterns
│
├── backend/                     # All agent and Lambda code
│   ├── planner/                # Orchestrator agent
│   │   ├── agent.py            # Agent logic
│   │   ├── lambda_handler.py   # Lambda entry point
│   │   ├── templates.py        # Prompts
│   │   ├── test_simple.py      # Local tests (mocked)
│   │   ├── test_full.py        # Deployment tests
│   │   ├── package_docker.py   # Lambda packaging
│   │   └── pyproject.toml      # uv project
│   │
│   ├── tagger/                 # Classification specialist
│   ├── reporter/               # Analysis specialist
│   ├── charter/                # Visualization specialist
│   ├── retirement/             # Financial projection specialist
│   ├── researcher/             # Research agent (App Runner)
│   ├── ingest/                 # Document ingestion Lambda
│   ├── database/               # Shared database library
│   │   ├── __init__.py
│   │   ├── connection.py       # Aurora Data API wrapper
│   │   └── models.py           # Data models
│   └── api/                    # FastAPI backend for frontend
│
├── frontend/                    # Next.js React application
│   ├── pages/                  # Pages Router
│   │   ├── index.tsx           # Home page
│   │   ├── dashboard.tsx       # User dashboard
│   │   └── api/                # API routes
│   ├── components/             # React components
│   ├── lib/                    # Utilities
│   ├── styles/                 # CSS
│   ├── public/                 # Static assets
│   ├── tests/                  # Jest + Playwright tests
│   └── package.json
│
├── terraform/                   # Infrastructure as Code (IMPORTANT!)
│   ├── 2_sagemaker/            # Each directory is INDEPENDENT
│   │   ├── main.tf
│   │   ├── variables.tf
│   │   ├── outputs.tf
│   │   ├── terraform.tfvars.example
│   │   └── terraform.tfvars    # MUST create and configure!
│   ├── 3_ingestion/
│   ├── 4_researcher/
│   ├── 5_database/
│   ├── 6_agents/
│   ├── 7_frontend/
│   └── 8_enterprise/
│
├── scripts/                     # Deployment and utilities
│   ├── AWS_START_STOP/         # Cost management scripts
│   │   ├── deployment_status.py
│   │   ├── minimize_costs.py
│   │   ├── restart_infrastructure.py
│   │   └── README.md
│   ├── deploy_multi_cloud.py   # Unified deployment
│   ├── destroy_multi_cloud.py  # Unified destruction
│   ├── sync_arns.py            # ARN synchronization
│   └── verify_arns.py          # ARN validation
│
├── KB_github_UTILITIES/        # Git workflow utilities
│   └── git_utilities/
│       ├── github_new_branch.py
│       ├── burn_it_down_start_new.py
│       ├── what_has_changed_in_branch.py
│       └── delete_branches.py
│
├── .github/                    # CI/CD workflows
│   └── workflows/
│       ├── test.yml            # Mock tests (no AWS)
│       └── deployment-tests.yml # Real AWS tests
│
├── start_dev_server.py         # Development environment startup (one command!)
├── .env                        # Root environment variables
├── CLAUDE.md                   # Project instructions for AI
├── pyproject.toml              # Root uv project
└── README.md
```

---

## Core Components

### 1. Agent Components

Each agent directory follows this pattern:

```
agent_name/
├── agent.py              # Agent creation and logic
├── lambda_handler.py     # AWS Lambda entry point
├── templates.py          # Prompt templates
├── test_simple.py        # Local tests with mocks (MOCK_LAMBDAS=true)
├── test_full.py          # AWS deployment tests (real invocations)
├── package_docker.py     # Docker-based Lambda packaging for linux/amd64
├── pyproject.toml        # uv project definition
└── .python-version       # Python version (3.11+)
```

**Key Files**:

**agent.py**:
```python
from agents import Agent, Runner, trace
from litellm import LitellmModel
import os

# CRITICAL: LiteLLM needs this specific env var for Bedrock
os.environ["AWS_REGION_NAME"] = bedrock_region

def create_agent(job_id: str, context_data: dict, db):
    """Create agent with model, tools, and task"""
    model = LitellmModel(model=f"bedrock/{BEDROCK_MODEL}")

    # Define tools OR use structured outputs (NOT BOTH)
    tools = [search_tool, analyze_tool]

    task = f"Analyze {context_data} for job {job_id}"

    return model, tools, task

# Define tools with context wrapper for user-specific data
@function_tool
async def get_user_data(
    wrapper: RunContextWrapper[AgentContext],
    user_id: str
) -> dict:
    """Tool with access to user context"""
    db = wrapper.context.database
    return await db.get_user_data(user_id)
```

**lambda_handler.py**:
```python
import json
import asyncio
from agent import create_agent

def lambda_handler(event, context):
    """AWS Lambda entry point"""
    return asyncio.run(async_handler(event, context))

async def async_handler(event, context):
    # Parse event
    body = json.loads(event.get('body', '{}'))
    job_id = body['job_id']

    # Create database connection
    db = Database()

    # Create and run agent
    model, tools, task = create_agent(job_id, body, db)

    with trace("Agent Name"):
        agent = Agent(
            name="Agent Name",
            instructions=INSTRUCTIONS,
            model=model,
            tools=tools
        )

        result = await Runner.run(
            agent,
            input=task,
            max_turns=20
        )

        return {
            'statusCode': 200,
            'body': json.dumps(result.final_output)
        }
```

**templates.py**:
```python
"""Prompt templates for the agent"""

AGENT_INSTRUCTIONS = """
You are a specialist agent responsible for [domain].

Your capabilities:
- [Capability 1]
- [Capability 2]

Guidelines:
- [Guideline 1]
- [Guideline 2]

Always provide structured, accurate responses.
"""
```

**package_docker.py**:
```python
#!/usr/bin/env python3
"""
Package Lambda function using Docker for linux/amd64 compatibility.
REQUIRES: Docker Desktop must be running!
"""
import subprocess
import sys
from pathlib import Path

def package():
    """Build Lambda package in Docker"""
    # Check Docker is running
    try:
        subprocess.run(["docker", "ps"], capture_output=True, check=True)
    except Exception:
        print("ERROR: Docker Desktop is not running!")
        print("Please start Docker Desktop and try again.")
        sys.exit(1)

    # Build package
    result = subprocess.run([
        "docker", "run",
        "--platform", "linux/amd64",
        "-v", f"{Path.cwd()}:/workspace",
        "public.ecr.aws/lambda/python:3.11",
        "bash", "-c",
        "cd /workspace && pip install -r requirements.txt -t package/ && "
        "cd package && zip -r ../lambda.zip ."
    ])

    if result.returncode == 0:
        print("✅ Lambda package created: lambda.zip")
    else:
        print("❌ Packaging failed")
        sys.exit(1)

if __name__ == "__main__":
    package()
```

---

### 2. Database Component

**Shared Library Pattern** (`backend/database/`):

```python
# connection.py
import boto3
import os
from typing import Dict, List, Any

class DatabaseConnection:
    """Aurora Data API wrapper"""

    def __init__(self, cluster_arn: str, secret_arn: str, database: str):
        self.client = boto3.client('rds-data')
        self.cluster_arn = cluster_arn
        self.secret_arn = secret_arn
        self.database = database

    async def execute_statement(
        self,
        sql: str,
        parameters: List[Dict] = None
    ) -> Dict:
        """Execute SQL statement"""
        params = {
            'resourceArn': self.cluster_arn,
            'secretArn': self.secret_arn,
            'database': self.database,
            'sql': sql,
            'includeResultMetadata': True
        }

        if parameters:
            params['parameters'] = parameters

        return self.client.execute_statement(**params)

    def parse_results(self, response: Dict) -> List[Dict[str, Any]]:
        """Parse Data API response into dicts"""
        if 'records' not in response:
            return []

        columns = [col['name'] for col in response['columnMetadata']]
        results = []

        for record in response['records']:
            row = {}
            for i, col in enumerate(columns):
                # Extract value from Data API format
                value = record[i]
                if 'stringValue' in value:
                    row[col] = value['stringValue']
                elif 'longValue' in value:
                    row[col] = value['longValue']
                elif 'doubleValue' in value:
                    row[col] = value['doubleValue']
                elif 'isNull' in value and value['isNull']:
                    row[col] = None
            results.append(row)

        return results

# __init__.py
from .connection import DatabaseConnection

class Database:
    """High-level database interface"""

    def __init__(self):
        self.conn = DatabaseConnection(
            cluster_arn=os.getenv('AURORA_CLUSTER_ARN'),
            secret_arn=os.getenv('AURORA_SECRET_ARN'),
            database=os.getenv('AURORA_DATABASE', 'alex')
        )

    async def get_user_portfolio(self, user_id: str) -> List[Dict]:
        """Get user's portfolio holdings"""
        sql = """
            SELECT symbol, quantity, purchase_price, purchase_date
            FROM holdings
            WHERE user_id = :user_id
            ORDER BY purchase_date DESC
        """
        params = [{'name': 'user_id', 'value': {'stringValue': user_id}}]

        response = await self.conn.execute_statement(sql, params)
        return self.conn.parse_results(response)
```

---

### 3. Frontend Component (Next.js)

**Key Patterns**:

```typescript
// pages/index.tsx - Home page
import { useAuth } from '@clerk/nextjs'
import { useState } from 'react'

export default function Home() {
  const { userId, isLoaded } = useAuth()
  const [analysis, setAnalysis] = useState(null)

  const requestAnalysis = async () => {
    const response = await fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ userId })
    })
    const data = await response.json()
    setAnalysis(data)
  }

  return (
    <div>
      <h1>AI Analysis</h1>
      <button onClick={requestAnalysis}>Analyze Portfolio</button>
      {analysis && <Results data={analysis} />}
    </div>
  )
}

// pages/api/analyze.ts - API route
import type { NextApiRequest, NextApiResponse } from 'next'

export default async function handler(
  req: NextApiRequest,
  res: NextApiResponse
) {
  if (req.method !== 'POST') {
    return res.status(405).json({ error: 'Method not allowed' })
  }

  const { userId } = req.body

  // Call backend API Gateway endpoint
  const response = await fetch(`${process.env.API_URL}/analyze`, {
    method: 'POST',
    headers: {
      'x-api-key': process.env.API_KEY!,
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ userId })
  })

  const data = await response.json()
  res.status(200).json(data)
}

// lib/api.ts - API client
export async function analyzePortfolio(userId: string) {
  const response = await fetch('/api/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ userId })
  })

  if (!response.ok) {
    throw new Error('Analysis failed')
  }

  return response.json()
}
```

**Testing**:

```typescript
// __tests__/analyze.test.tsx - Jest unit test
import { render, screen, fireEvent } from '@testing-library/react'
import Home from '../pages/index'

jest.mock('@clerk/nextjs', () => ({
  useAuth: () => ({ userId: 'test-user', isLoaded: true })
}))

test('renders analyze button', () => {
  render(<Home />)
  expect(screen.getByText('Analyze Portfolio')).toBeInTheDocument()
})

// tests/e2e/analyze.spec.ts - Playwright E2E test
import { test, expect } from '@playwright/test'

test('user can request analysis', async ({ page }) => {
  await page.goto('/')
  await page.click('text=Analyze Portfolio')
  await expect(page.locator('.results')).toBeVisible()
})
```

---

## Infrastructure Patterns

### 1. Lambda Agent Deployment

**Terraform Pattern**:

```hcl
# terraform/6_agents/main.tf

# Lambda function
resource "aws_lambda_function" "agent" {
  function_name = "alex-${var.agent_name}"
  role          = aws_iam_role.agent.arn

  # For packages < 50MB: use inline zip
  filename      = "${path.module}/../../backend/${var.agent_name}/lambda.zip"

  # For packages > 50MB: use S3
  s3_bucket     = var.lambda_bucket
  s3_key        = "${var.agent_name}/lambda.zip"

  handler       = "lambda_handler.lambda_handler"
  runtime       = "python3.11"
  timeout       = 300  # 5 minutes
  memory_size   = 512  # Adjust based on needs

  environment {
    variables = {
      AURORA_CLUSTER_ARN = var.aurora_cluster_arn
      AURORA_SECRET_ARN  = var.aurora_secret_arn
      AURORA_DATABASE    = var.aurora_database
      BEDROCK_MODEL_ID   = var.bedrock_model_id
      BEDROCK_REGION     = var.bedrock_region
      AWS_REGION_NAME    = var.bedrock_region  # For LiteLLM
    }
  }

  # Layers for large dependencies
  layers = [
    aws_lambda_layer_version.dependencies.arn
  ]
}

# IAM role
resource "aws_iam_role" "agent" {
  name = "alex-${var.agent_name}-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
}

# IAM policies
resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.agent.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "agent_permissions" {
  role = aws_iam_role.agent.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "rds-data:ExecuteStatement",
          "rds-data:BatchExecuteStatement"
        ]
        Resource = var.aurora_cluster_arn
      },
      {
        Effect = "Allow"
        Action = ["secretsmanager:GetSecretValue"]
        Resource = var.aurora_secret_arn
      },
      {
        Effect = "Allow"
        Action = ["bedrock:InvokeModel"]
        Resource = "arn:aws:bedrock:${var.bedrock_region}::foundation-model/*"
      },
      {
        Effect = "Allow"
        Action = ["sqs:SendMessage", "sqs:ReceiveMessage"]
        Resource = var.sqs_queue_arn
      }
    ]
  })
}

# CloudWatch Log Group
resource "aws_cloudwatch_log_group" "agent" {
  name              = "/aws/lambda/alex-${var.agent_name}"
  retention_in_days = 7  # Adjust for cost vs compliance
}

# Outputs
output "function_name" {
  value = aws_lambda_function.agent.function_name
}

output "function_arn" {
  value = aws_lambda_function.agent.arn
}
```

---

### 2. Aurora Serverless Database

```hcl
# terraform/5_database/main.tf

resource "aws_rds_cluster" "main" {
  cluster_identifier      = "alex-cluster"
  engine                  = "aurora-postgresql"
  engine_mode             = "provisioned"
  engine_version          = "15.4"
  database_name           = var.database_name
  master_username         = var.master_username
  master_password         = random_password.db.result

  # Enable Data API (critical!)
  enable_http_endpoint    = true

  # Serverless v2 scaling
  serverlessv2_scaling_configuration {
    min_capacity = 0.5  # 0.5 ACU = ~$0.12/hr
    max_capacity = 2.0  # Adjust based on load
  }

  # Skip final snapshot for dev (change for prod!)
  skip_final_snapshot     = true

  # Encryption
  storage_encrypted       = true

  # Backup
  backup_retention_period = 7
  preferred_backup_window = "03:00-04:00"
}

resource "aws_rds_cluster_instance" "main" {
  count               = 1
  identifier          = "alex-instance-${count.index}"
  cluster_identifier  = aws_rds_cluster.main.id
  instance_class      = "db.serverless"
  engine              = aws_rds_cluster.main.engine
  engine_version      = aws_rds_cluster.main.engine_version
}

# Store credentials in Secrets Manager
resource "aws_secretsmanager_secret" "db_credentials" {
  name = "alex-aurora-credentials-${random_id.secret_suffix.hex}"
}

resource "aws_secretsmanager_secret_version" "db_credentials" {
  secret_id = aws_secretsmanager_secret.db_credentials.id
  secret_string = jsonencode({
    username = var.master_username
    password = random_password.db.result
  })
}

resource "random_password" "db" {
  length  = 32
  special = true
}

resource "random_id" "secret_suffix" {
  byte_length = 4
}

# Outputs (CRITICAL: Copy these to .env and terraform.tfvars!)
output "cluster_arn" {
  value       = aws_rds_cluster.main.arn
  description = "Aurora cluster ARN (for Data API)"
}

output "secret_arn" {
  value       = aws_secretsmanager_secret.db_credentials.arn
  description = "Secrets Manager ARN for DB credentials"
  sensitive   = true
}

output "cluster_endpoint" {
  value       = aws_rds_cluster.main.endpoint
  description = "Cluster endpoint (not used with Data API)"
}
```

---

### 3. SQS Queue for Orchestration

```hcl
# terraform/6_agents/sqs.tf

resource "aws_sqs_queue" "analysis_jobs" {
  name                       = "alex-analysis-jobs"
  visibility_timeout_seconds = 300  # Match Lambda timeout
  message_retention_seconds  = 86400  # 1 day
  receive_wait_time_seconds  = 10  # Long polling

  # Dead letter queue for failed jobs
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dlq.arn
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue" "dlq" {
  name                      = "alex-analysis-jobs-dlq"
  message_retention_seconds = 1209600  # 14 days
}

# Lambda trigger from SQS
resource "aws_lambda_event_source_mapping" "sqs_trigger" {
  event_source_arn = aws_sqs_queue.analysis_jobs.arn
  function_name    = aws_lambda_function.planner.arn
  batch_size       = 1  # Process one job at a time

  # Partial batch responses
  function_response_types = ["ReportBatchItemFailures"]
}

# IAM permission for Lambda to read SQS
resource "aws_iam_role_policy" "sqs_permissions" {
  role = aws_iam_role.planner.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "sqs:ReceiveMessage",
        "sqs:DeleteMessage",
        "sqs:GetQueueAttributes"
      ]
      Resource = aws_sqs_queue.analysis_jobs.arn
    }]
  })
}
```

---

### 4. Frontend Deployment (S3 + CloudFront)

```hcl
# terraform/7_frontend/main.tf

# S3 bucket for static hosting
resource "aws_s3_bucket" "frontend" {
  bucket = "alex-frontend-${random_id.bucket_suffix.hex}"
}

resource "random_id" "bucket_suffix" {
  byte_length = 4
}

# Block public access (CloudFront will access via OAC)
resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# CloudFront Origin Access Control (OAC)
resource "aws_cloudfront_origin_access_control" "frontend" {
  name                              = "alex-frontend-oac"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

# CloudFront distribution
resource "aws_cloudfront_distribution" "frontend" {
  enabled             = true
  is_ipv6_enabled     = true
  default_root_object = "index.html"

  origin {
    domain_name              = aws_s3_bucket.frontend.bucket_regional_domain_name
    origin_id                = "S3-alex-frontend"
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend.id
  }

  default_cache_behavior {
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = "S3-alex-frontend"
    viewer_protocol_policy = "redirect-to-https"

    forwarded_values {
      query_string = false
      cookies { forward = "none" }
    }

    min_ttl     = 0
    default_ttl = 3600
    max_ttl     = 86400
  }

  # Custom error responses for SPA routing
  custom_error_response {
    error_code         = 404
    response_code      = 200
    response_page_path = "/index.html"
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
    # For custom domain: use ACM certificate
  }
}

# S3 bucket policy for CloudFront access
resource "aws_s3_bucket_policy" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid    = "AllowCloudFrontServicePrincipal"
      Effect = "Allow"
      Principal = {
        Service = "cloudfront.amazonaws.com"
      }
      Action   = "s3:GetObject"
      Resource = "${aws_s3_bucket.frontend.arn}/*"
      Condition = {
        StringEquals = {
          "AWS:SourceArn" = aws_cloudfront_distribution.frontend.arn
        }
      }
    }]
  })
}

output "cloudfront_url" {
  value       = "https://${aws_cloudfront_distribution.frontend.domain_name}"
  description = "CloudFront distribution URL"
}

output "s3_bucket" {
  value       = aws_s3_bucket.frontend.bucket
  description = "S3 bucket name for frontend"
}
```

---

## Agent Design Patterns

### 1. Context Passing Pattern

**Problem**: Agents need access to user-specific data (user ID, preferences, permissions) when calling tools.

**Solution**: Use `Agent[ContextType]` with `RunContextWrapper` in tools:

```python
from agents import Agent, Runner, RunContextWrapper, function_tool
from dataclasses import dataclass

# Define context type
@dataclass
class UserContext:
    user_id: str
    database: Database
    preferences: dict

# Tool with context access
@function_tool
async def get_portfolio(
    wrapper: RunContextWrapper[UserContext],
    filters: dict = None
) -> dict:
    """Get user's portfolio with optional filters"""
    # Access user context
    user_id = wrapper.context.user_id
    db = wrapper.context.database

    # User-specific query
    portfolio = await db.get_portfolio(user_id, filters)
    return portfolio

# Agent execution
async def run_agent(user_id: str, task: str):
    # Create context
    context = UserContext(
        user_id=user_id,
        database=Database(),
        preferences=await load_preferences(user_id)
    )

    # Create agent with context type
    agent = Agent[UserContext](
        name="Portfolio Agent",
        instructions=INSTRUCTIONS,
        model=model,
        tools=[get_portfolio]
    )

    # Run with context
    result = await Runner.run(
        agent,
        input=task,
        context=context,  # Pass context
        max_turns=10
    )

    return result.final_output
```

---

### 2. Orchestrator Pattern

**Planner Agent** coordinates specialist agents:

```python
# backend/planner/agent.py
from agents import Agent, Runner, function_tool
import boto3
import json

# Tool for invoking specialist agents
@function_tool
async def invoke_specialist(
    agent_name: str,
    input_data: dict
) -> dict:
    """Invoke a specialist agent"""
    lambda_client = boto3.client('lambda')

    response = lambda_client.invoke(
        FunctionName=f'alex-{agent_name}',
        InvocationType='RequestResponse',
        Payload=json.dumps(input_data)
    )

    result = json.loads(response['Payload'].read())
    return result

# Planner agent
async def run_planner(job_id: str, user_request: str):
    agent = Agent(
        name="Planner",
        instructions="""
        You coordinate specialist agents to fulfill user requests.

        Available specialists:
        - tagger: Classifies financial instruments
        - reporter: Analyzes portfolios and generates reports
        - charter: Creates visualizations
        - retirement: Projects retirement scenarios

        Break down the request into subtasks and delegate to specialists.
        Combine their outputs into a cohesive response.
        """,
        model=model,
        tools=[invoke_specialist]
    )

    result = await Runner.run(
        agent,
        input=f"Job {job_id}: {user_request}",
        max_turns=20
    )

    return result.final_output
```

---

### 3. Structured Output Pattern

**For agents that DON'T need tools** (remember: can't use both):

```python
from pydantic import BaseModel
from typing import List

# Define output schema
class AnalysisResult(BaseModel):
    summary: str
    risk_score: float
    recommendations: List[str]
    confidence: float

# Agent with structured output
async def analyze_portfolio(portfolio_data: dict):
    agent = Agent(
        name="Analyzer",
        instructions="Analyze portfolio and provide structured insights",
        model=model,
        response_format=AnalysisResult  # Enforce schema
    )

    result = await Runner.run(
        agent,
        input=f"Analyze: {portfolio_data}",
        max_turns=5
    )

    # result.final_output is guaranteed to be AnalysisResult
    analysis: AnalysisResult = result.final_output
    return analysis
```

---

### 4. Retry and Error Handling Pattern

```python
import asyncio
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)

class AgentExecutor:
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((TimeoutError, ConnectionError))
    )
    async def execute_with_retry(self, agent, task):
        """Execute agent with exponential backoff retry"""
        try:
            result = await Runner.run(
                agent,
                input=task,
                max_turns=20
            )
            return result.final_output

        except Exception as e:
            # Log error
            print(f"Agent execution failed: {e}")

            # Re-raise for retry
            raise

    async def execute_with_timeout(self, agent, task, timeout=60):
        """Execute agent with timeout"""
        try:
            return await asyncio.wait_for(
                self.execute_with_retry(agent, task),
                timeout=timeout
            )
        except asyncio.TimeoutError:
            return {"error": "Agent execution timed out"}
```

---

## DevOps & Deployment

### 1. GitHub Actions CI/CD

**Two-tier testing strategy**:

**Mock Tests** (`.github/workflows/test.yml`):
```yaml
name: Mock Tests

on:
  push:
    branches: [main, develop]
  pull_request:

jobs:
  backend-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Install uv
        uses: astral-sh/setup-uv@v1

      - name: Run backend tests (mocked)
        run: |
          cd backend/planner
          uv run pytest test_simple.py -v
        env:
          MOCK_LAMBDAS: "true"

  frontend-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Setup Node
        uses: actions/setup-node@v3
        with:
          node-version: '18'

      - name: Install dependencies
        run: cd frontend && npm ci

      - name: Run unit tests
        run: cd frontend && npm test

      - name: Run E2E tests
        run: cd frontend && npm run test:e2e
```

**Deployment Tests** (`.github/workflows/deployment-tests.yml`):
```yaml
name: Deployment Tests

on:
  pull_request:
    branches: [main, develop]

jobs:
  test-deployed-infrastructure:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v2
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: ${{ secrets.AWS_REGION }}

      - name: Install uv
        uses: astral-sh/setup-uv@v1

      - name: Test against real AWS
        run: |
          cd backend/planner
          uv run pytest test_full.py -v
        env:
          AURORA_CLUSTER_ARN: ${{ secrets.AURORA_CLUSTER_ARN }}
          AURORA_SECRET_ARN: ${{ secrets.AURORA_SECRET_ARN }}
          AURORA_DATABASE: ${{ secrets.AURORA_DATABASE }}
          BEDROCK_MODEL_ID: ${{ secrets.BEDROCK_MODEL_ID }}
          BEDROCK_REGION: ${{ secrets.BEDROCK_REGION }}
```

---

### 2. Deployment Scripts

**Unified Deployment** (`scripts/deploy_multi_cloud.py`):

```python
#!/usr/bin/env python3
"""
AWS Deployment Tool
Handles multi-module deployment with dependency resolution.
"""

from dataclasses import dataclass
from enum import Enum
from typing import List, Dict
import subprocess

@dataclass
class Module:
    name: str
    display_name: str
    terraform_dir: str
    dependencies: List[str]  # Deploy after these modules
    estimated_monthly_cost: float

AWS_MODULES = {
    "embeddings": Module(
        name="embeddings",
        display_name="SageMaker Embeddings",
        terraform_dir="terraform/2_sagemaker",
        dependencies=[],
        estimated_monthly_cost=10.0
    ),
    "database": Module(
        name="database",
        display_name="Aurora Database",
        terraform_dir="terraform/5_database",
        dependencies=[],
        estimated_monthly_cost=65.0
    ),
    "agents": Module(
        name="agents",
        display_name="AI Agents",
        terraform_dir="terraform/6_agents",
        dependencies=["database"],
        estimated_monthly_cost=1.0
    ),
    # ... more modules
}

class DeploymentOrchestrator:
    def deploy(self, module_names: List[str]):
        """Deploy modules in dependency order"""
        modules = self.resolve_dependencies(module_names)

        for module in modules:
            print(f"Deploying {module.display_name}...")
            self.terraform_apply(module)

    def resolve_dependencies(self, names: List[str]) -> List[Module]:
        """Topological sort of modules"""
        # ... dependency resolution logic
        pass

    def terraform_apply(self, module: Module):
        """Run terraform apply in module directory"""
        subprocess.run(
            ["terraform", "init"],
            cwd=module.terraform_dir,
            check=True
        )
        subprocess.run(
            ["terraform", "apply", "-auto-approve"],
            cwd=module.terraform_dir,
            check=True
        )
```

**Usage**:
```bash
# Deploy everything
uv run deploy_multi_cloud.py --modules all

# Deploy specific modules
uv run deploy_multi_cloud.py --modules database,agents

# Dry run
uv run deploy_multi_cloud.py --modules all --dry-run
```

---

### 3. ARN Synchronization

**Critical Pattern**: Aurora secret ARNs change on recreation!

```python
#!/usr/bin/env python3
"""
Sync ARNs from Terraform outputs to config files
"""

import subprocess
import json
from pathlib import Path

def get_terraform_output(directory: str) -> dict:
    """Get terraform outputs as JSON"""
    result = subprocess.run(
        ["terraform", "output", "-json"],
        cwd=directory,
        capture_output=True,
        text=True
    )
    return json.loads(result.stdout)

def sync_arns():
    """Sync ARNs from terraform to .env and terraform.tfvars"""
    # Get outputs from database module
    db_outputs = get_terraform_output("terraform/5_database")

    cluster_arn = db_outputs["cluster_arn"]["value"]
    secret_arn = db_outputs["secret_arn"]["value"]

    # Update .env
    env_path = Path(".env")
    env_content = env_path.read_text()

    # Replace old ARNs with new ones
    env_content = update_env_var(env_content, "AURORA_CLUSTER_ARN", cluster_arn)
    env_content = update_env_var(env_content, "AURORA_SECRET_ARN", secret_arn)

    env_path.write_text(env_content)

    # Update terraform.tfvars in agents module
    agents_tfvars = Path("terraform/6_agents/terraform.tfvars")
    # ... similar update logic

    print("✅ ARNs synchronized")

def update_env_var(content: str, key: str, value: str) -> str:
    """Update environment variable in .env content"""
    import re
    pattern = f"{key}=.*"
    replacement = f"{key}={value}"
    return re.sub(pattern, replacement, content)

if __name__ == "__main__":
    sync_arns()
```

---

## Local Development Environment

### Pattern Overview

**Single-Command Development Startup** is a critical pattern for developer productivity and production-ready AWS projects. This section documents three development server patterns, from basic to production-grade:

1. **Basic Pattern** (`start_dev_server.py`) - Simple IP detection + service startup
2. **Advanced Pattern** (`kb_start.py`) - Production-grade with ARN synchronization
3. **Dual Frontend Variant** (`kb_start_vite.py`) - Support for multiple frontends

**Why This Matters**:
- 🚀 **One Command Startup**: Start entire stack with a single command
- 🔄 **ARN Synchronization**: Critical for AWS projects (Aurora secret ARN changes on recreation)
- 🌐 **Auto-Configuration**: Detects VM IPs, updates environment files automatically
- 🎯 **Multi-Phase Orchestration**: System checks → ARN sync → IP config → services → status
- ⚡ **Dual Frontend Support**: Run Next.js and Vite simultaneously for migration projects
- ✅ **Production-Ready**: Integrated with verify_arns.py and sync_arns.py for reliability

**When to Use Each Pattern**:

| Pattern | Use Case | ARN Sync | Multi-Phase | Best For |
|---------|----------|----------|-------------|----------|
| `start_dev_server.py` | Simple projects without AWS infrastructure | ❌ | ❌ | Non-AWS projects, learning |
| `kb_start.py` | Production AWS projects with Next.js | ✅ | ✅ | AWS + Next.js frontend |
| `kb_start_vite.py` | Production AWS projects with Vite | ✅ | ✅ | AWS + Vite frontend |

**Use Case**: Essential for full-stack applications with AWS infrastructure, especially when:
- Using Aurora Serverless database (secret ARN changes on recreation)
- Developing on cloud VMs (IP addresses change)
- Running multiple frontends (migration projects)
- Need reliable daily startup workflow

---

### Architecture Comparison: Basic vs Advanced Patterns

**Basic Pattern (start_dev_server.py)** - 3 Phases:
```
1. Detect Environment
   ├── Try cloud metadata (GCP, AWS, Azure)
   ├── Fallback to external IP service
   └── Fallback to local network IP

2. Configure & Start
   ├── Update backend/.env (CORS_ORIGINS)
   ├── Update frontend/.env.local (API_URL)
   ├── Kill existing processes
   ├── Start backend (uvicorn on port 8000)
   └── Start frontend (npm on port 3000)

3. Monitor
   ├── Display access URLs
   └── Handle Ctrl+C shutdown
```

**Advanced Pattern (kb_start.py / kb_start_vite.py)** - 5 Phases:
```
Phase 1: System Checks
├── VM IP detection (GCP metadata → ipify.org → local IP)
├── Check terraform deployed (database state)
└── Verify required configuration files exist

Phase 2: ARN Synchronization ⭐ NEW!
├── Run verify_arns.py to check sync status
├── If out of sync → auto-run sync_arns.py
├── Re-verify after sync
├── Check if GitHub secrets need updating
└── Report sync status

Phase 3: IP Configuration
├── Update backend .env (CORS_ORIGINS with VM IP)
└── Update frontend .env.local (API_URL with VM IP)

Phase 4: Service Startup
├── Kill existing processes (clean slate)
├── Start API backend (uvicorn with uv)
├── Start frontend (Next.js or Vite)
├── Health check backend (/docs endpoint)
└── Health check frontend (root endpoint)

Phase 5: Status Reporting
├── Display all service URLs with VM IP
├── Show ARN sync status
├── List manual actions needed (GitHub secrets)
├── Display access instructions
└── Monitor services with graceful shutdown
```

**Key Differences**:

| Feature | Basic Pattern | Advanced Pattern |
|---------|--------------|------------------|
| **ARN Synchronization** | ❌ None | ✅ Auto-sync with verify_arns.py |
| **System Checks** | ❌ None | ✅ Terraform state, config files |
| **GitHub Integration** | ❌ None | ✅ Alerts for secrets updates |
| **Command Options** | ❌ None | ✅ --skip-arn-check, --ip-only, --verify-only |
| **Status Reporting** | ⚠️ Basic URLs | ✅ Comprehensive with sync status |
| **Error Recovery** | ⚠️ Manual | ✅ Auto-sync ARNs, detailed errors |
| **Use Case** | Simple projects | Production AWS projects |

---

### Why ARN Synchronization Matters

**The Problem**: AWS Aurora secret ARNs have a random 6-character suffix that changes every time you recreate the database.

**Example**:
```
Old ARN: arn:aws:secretsmanager:us-east-1:123:secret:alex-credentials-e9e539bc-v98Ubw
New ARN: arn:aws:secretsmanager:us-east-1:123:secret:alex-credentials-012072a2-C8hdps
                                                                    ^^^^^^^^^ Changed!
```

**What Happens If Out of Sync**:
- ❌ Lambda functions get "AccessDenied" errors when accessing database
- ❌ Analysis jobs stuck in "pending" status forever
- ❌ Deployment tests fail with "Secret not found"
- ❌ Manual copy-paste errors across `.env` and `terraform.tfvars` files

**The Solution**: Automatic ARN synchronization integrated into daily development workflow.

**How kb_start.py Handles This**:
1. **Check**: Runs `verify_arns.py` to compare terraform outputs vs config files
2. **Sync**: If mismatch detected, automatically runs `sync_arns.py` to update all files
3. **Re-Verify**: Confirms sync succeeded
4. **Alert**: Notifies if GitHub Actions secrets need manual update
5. **Continue**: Only proceeds to start services if ARNs are in sync

**Files Synchronized**:
- `.env` (backend configuration)
- `terraform/6_agents/terraform.tfvars` (agent deployment)
- `terraform/8_enterprise/terraform.tfvars` (monitoring)
- GitHub Actions secrets (manual update required)

**When ARN Sync Triggers**:
- After `terraform destroy` + `terraform apply` on database
- After database recreation for any reason
- When terraform outputs don't match config files
- On first run after cloning repository

**Skip ARN Sync Only If**:
- Project doesn't use AWS Aurora database
- Using basic `start_dev_server.py` pattern
- Database hasn't been recreated (use `--skip-arn-check` flag)

---

### Complete Advanced Development Server Script (kb_start.py)

**NOTE**: This is a condensed version showing the key patterns. Full implementation is ~650 lines. See the actual kb_start.py in your project for complete code.

```python
#!/usr/bin/env python3
"""
KB Start - Advanced Development Server with ARN Synchronization

Handles:
- VM IP detection and configuration
- ARN synchronization verification and auto-sync
- Multi-phase orchestration (5 phases)
- Service startup (API + Frontend)
- Comprehensive status reporting

Usage:
    python3 kb_start.py                    # Start everything (recommended)
    python3 kb_start.py --skip-arn-check  # Skip ARN verification
    python3 kb_start.py --ip-only         # Only update IP config
    python3 kb_start.py --verify-only     # Only verify ARNs
"""

import os
import sys
import subprocess
import time
import socket
import urllib.request
import argparse
from pathlib import Path
from typing import Dict, List, Optional

# ANSI colors for terminal output
class Colors:
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    BOLD = '\033[1m'
    RESET = '\033[0m'

# Import ARN management from existing scripts
sys.path.insert(0, str(Path(__file__).parent))
from scripts.sync_arns import ARNSyncManager
from scripts.verify_arns import ARNVerifier

def print_header(text: str):
    """Print formatted section header."""
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*70}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text:^70}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*70}{Colors.RESET}\n")

def print_success(text: str):
    print(f"{Colors.GREEN}✓{Colors.RESET} {text}")

def print_warning(text: str):
    print(f"{Colors.YELLOW}⚠{Colors.RESET} {text}")

def print_error(text: str):
    print(f"{Colors.RED}✗{Colors.RESET} {text}")

def print_info(text: str):
    print(f"{Colors.CYAN}ℹ{Colors.RESET} {text}")

# ============================================================================
# PHASE 1: SYSTEM CHECKS
# ============================================================================

def get_vm_external_ip() -> Optional[str]:
    """
    Get VM's external IP using multiple methods.

    Tries in order:
    1. GCP metadata service
    2. ipify.org external service
    3. Local network IP
    """
    # Try GCP metadata
    try:
        req = urllib.request.Request(
            'http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip',
            headers={'Metadata-Flavor': 'Google'}
        )
        with urllib.request.urlopen(req, timeout=2) as response:
            ip = response.read().decode('utf-8').strip()
            print_info(f"Detected VM IP via GCP metadata: {ip}")
            return ip
    except Exception:
        pass

    # Fallback: use external service
    try:
        with urllib.request.urlopen('https://api.ipify.org', timeout=5) as response:
            ip = response.read().decode('utf-8').strip()
            print_info(f"Detected VM IP via ipify.org: {ip}")
            return ip
    except Exception:
        pass

    # Last resort: local network IP
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        print_info(f"Using local network IP: {ip}")
        return ip
    except Exception:
        return None

def check_terraform_deployed() -> bool:
    """Check if database terraform is deployed (required for ARN sync)."""
    project_root = Path(__file__).parent
    database_state = project_root / "terraform/5_database/terraform.tfstate"

    if not database_state.exists():
        print_warning("Database terraform state not found")
        print_info("Database must be deployed for ARN synchronization")
        print_info("Deploy: cd terraform/5_database && terraform apply")
        return False

    return True

def check_required_files() -> bool:
    """Verify required configuration files exist."""
    project_root = Path(__file__).parent
    required_files = [
        project_root / ".env",
        project_root / "frontend/.env.local",
    ]

    missing_files = []
    for file_path in required_files:
        if not file_path.exists():
            missing_files.append(str(file_path))

    if missing_files:
        print_error("Missing required configuration files:")
        for file_path in missing_files:
            print(f"  • {file_path}")
        print_info("Create these files from their .example templates")
        return False

    return True

# ============================================================================
# PHASE 2: ARN SYNCHRONIZATION
# ============================================================================

def verify_and_sync_arns(skip_check: bool = False) -> Dict:
    """
    Verify ARNs are in sync. If not, auto-sync and re-verify.

    Returns:
        dict: {"synced": bool, "auto_synced": bool, "actions_needed": List[str]}
    """
    if skip_check:
        print_warning("Skipping ARN verification (--skip-arn-check flag)")
        return {"synced": True, "auto_synced": False, "actions_needed": []}

    print_header("ARN Synchronization Check")

    project_root = Path(__file__).parent

    # Check if database is deployed
    if not check_terraform_deployed():
        print_warning("Database not deployed - skipping ARN sync")
        return {"synced": True, "auto_synced": False, "actions_needed": []}

    # Run verify_arns.py
    print_info("Verifying ARN synchronization...")
    verifier = ARNVerifier(project_root)
    is_synced = verifier.verify()

    if is_synced:
        print_success("ARNs are in sync - ready to go!")
        return {"synced": True, "auto_synced": False, "actions_needed": []}

    # ARNs out of sync - auto-fix
    print_warning("ARNs are out of sync. Auto-syncing now...")
    print()

    sync_manager = ARNSyncManager(project_root)
    sync_manager.sync(dry_run=False, auto=True)

    # Re-verify after sync
    print()
    print_info("Re-verifying ARN synchronization...")
    verifier_after = ARNVerifier(project_root)
    is_synced_after = verifier_after.verify()

    if not is_synced_after:
        print_error("ARN sync failed! Manual intervention required.")
        print_info("Run manually: uv run scripts/sync_arns.py")
        sys.exit(1)

    print_success("ARN synchronization complete!")

    # Check if GitHub secrets likely need updating
    actions_needed = []
    database_state = project_root / "terraform/5_database/terraform.tfstate"

    if database_state.exists():
        import json
        try:
            with open(database_state, 'r') as f:
                state_data = json.load(f)
                state_mtime = os.path.getmtime(database_state)
                current_time = time.time()
                if current_time - state_mtime < 3600:  # 1 hour
                    actions_needed.append("Update GitHub Actions secrets (AURORA_CLUSTER_ARN, AURORA_SECRET_ARN)")
        except Exception:
            pass

    return {
        "synced": True,
        "auto_synced": True,
        "actions_needed": actions_needed
    }

# ============================================================================
# PHASE 3: IP CONFIGURATION
# ============================================================================

def update_env_file(file_path: Path, key: str, value: str) -> bool:
    """Update or add a key-value pair in an env file."""
    if not file_path.exists():
        print_error(f"{file_path} does not exist!")
        return False

    try:
        lines = file_path.read_text().splitlines()
        updated = False

        new_lines = []
        for line in lines:
            if line.startswith(f"{key}="):
                new_lines.append(f"{key}={value}")
                updated = True
            else:
                new_lines.append(line)

        if not updated:
            new_lines.append(f"{key}={value}")

        file_path.write_text('\n'.join(new_lines) + '\n')
        return True
    except Exception as e:
        print_error(f"Failed to update {file_path}: {e}")
        return False

def configure_ip_settings(vm_ip: str):
    """Configure environment files with VM IP for CORS and API URL."""
    print_header("IP Configuration")

    base_dir = Path(__file__).parent

    # Update backend API .env for CORS
    backend_env = base_dir / '.env'
    cors_value = f'http://localhost:3000,http://{vm_ip}:3000'
    if update_env_file(backend_env, 'CORS_ORIGINS', cors_value):
        print_success(f"Updated backend CORS: {cors_value}")

    # Update frontend .env.local for API URL
    frontend_env = base_dir / 'frontend' / '.env.local'
    api_url = f'http://{vm_ip}:8000'
    if update_env_file(frontend_env, 'NEXT_PUBLIC_API_URL', api_url):
        print_success(f"Updated frontend API URL: {api_url}")

# ============================================================================
# PHASE 4: SERVICE STARTUP
# ============================================================================

def kill_existing_processes():
    """Kill existing API backend and Next.js frontend processes."""
    print_header("Stopping Existing Services")

    # Kill API backend (port 8000)
    try:
        result = subprocess.run(
            "lsof -ti:8000 | xargs kill -9 2>/dev/null",
            shell=True,
            capture_output=True
        )
        if result.returncode == 0:
            print_success("Stopped existing API backend")
        else:
            print_info("No existing API backend found")
    except Exception:
        print_warning("Could not check for existing API backend")

    # Kill Next.js frontend (port 3000)
    try:
        result = subprocess.run(
            "lsof -ti:3000 | xargs kill -9 2>/dev/null",
            shell=True,
            capture_output=True
        )
        if result.returncode == 0:
            print_success("Stopped existing Next.js frontend")
        else:
            print_info("No existing Next.js frontend found")
    except Exception:
        print_warning("Could not check for existing Next.js frontend")

    time.sleep(2)

def start_api_backend() -> Optional[subprocess.Popen]:
    """Start the FastAPI backend on port 8000."""
    print_header("Starting API Backend")

    base_dir = Path(__file__).parent
    api_dir = base_dir / 'backend' / 'api'

    if not api_dir.exists():
        print_error(f"API directory not found: {api_dir}")
        return None

    print_info(f"Starting uvicorn on http://0.0.0.0:8000...")

    # Start API in background
    env = os.environ.copy()
    env['ENABLE_PROGRESS_TRACKING'] = 'false'

    try:
        proc = subprocess.Popen(
            ['uv', 'run', 'uvicorn', 'main:app', '--reload', '--host', '0.0.0.0', '--port', '8000'],
            cwd=api_dir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        time.sleep(3)

        # Health check
        try:
            with urllib.request.urlopen('http://localhost:8000/docs', timeout=5) as response:
                if response.status in [200, 304]:
                    print_success("API backend started successfully")
                    return proc
        except Exception:
            print_warning("API backend may still be starting...")
            return proc
    except Exception as e:
        print_error(f"Failed to start API backend: {e}")
        return None

def start_nextjs_frontend() -> Optional[subprocess.Popen]:
    """Start the Next.js frontend on port 3000."""
    print_header("Starting Next.js Frontend")

    base_dir = Path(__file__).parent
    frontend_dir = base_dir / 'frontend'

    if not frontend_dir.exists():
        print_error(f"Frontend directory not found: {frontend_dir}")
        return None

    print_info(f"Starting Next.js dev server on http://localhost:3000...")

    try:
        proc = subprocess.Popen(
            ['npm', 'run', 'dev'],
            cwd=frontend_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        time.sleep(5)

        # Health check
        try:
            with urllib.request.urlopen('http://localhost:3000', timeout=5) as response:
                if response.status in [200, 304, 307, 308]:
                    print_success("Next.js frontend started successfully")
                    return proc
        except Exception:
            print_warning("Next.js frontend may still be starting...")
            return proc
    except Exception as e:
        print_error(f"Failed to start Next.js frontend: {e}")
        return None

# ============================================================================
# PHASE 5: STATUS REPORTING
# ============================================================================

def print_final_status(vm_ip: str, arn_status: Dict):
    """Print comprehensive status report with all service URLs and sync status."""
    print_header("Alex Development Environment - Ready!")

    # Service URLs
    print(f"{Colors.GREEN}✓{Colors.RESET} {Colors.BOLD}API Backend:{Colors.RESET}    http://{vm_ip}:8000")
    print(f"{Colors.GREEN}✓{Colors.RESET} {Colors.BOLD}API Docs:{Colors.RESET}       http://{vm_ip}:8000/docs")
    print(f"{Colors.GREEN}✓{Colors.RESET} {Colors.BOLD}Next.js:{Colors.RESET}        http://{vm_ip}:3000")

    # ARN Status
    print()
    if arn_status.get("auto_synced"):
        print(f"{Colors.YELLOW}⚠  ARNs were automatically synchronized{Colors.RESET}")
    else:
        print(f"{Colors.GREEN}✓  ARNs verified - in sync{Colors.RESET}")

    # Manual actions needed
    if arn_status.get("actions_needed"):
        print(f"\n{Colors.YELLOW}{Colors.BOLD}MANUAL ACTION REQUIRED:{Colors.RESET}")
        for action in arn_status["actions_needed"]:
            print(f"  {Colors.YELLOW}•{Colors.RESET} {action}")

    # Access instructions
    print(f"\n{Colors.CYAN}{'─'*70}{Colors.RESET}")
    print(f"{Colors.CYAN}Access the application:{Colors.RESET}")
    print(f"  Frontend: {Colors.BOLD}http://{vm_ip}:3000{Colors.RESET}")
    print(f"  API Docs: {Colors.BOLD}http://{vm_ip}:8000/docs{Colors.RESET}")

    print(f"\n{Colors.YELLOW}Note:{Colors.RESET} Make sure ports 3000 and 8000 are open in your firewall")
    print(f"{Colors.RED}Press Ctrl+C to stop all services{Colors.RESET}\n")

def monitor_services(api_proc: subprocess.Popen, frontend_proc: subprocess.Popen):
    """Keep services running and handle graceful shutdown."""
    try:
        while True:
            if api_proc.poll() is not None:
                print_error("API backend stopped unexpectedly")
                break
            if frontend_proc.poll() is not None:
                print_error("Next.js frontend stopped unexpectedly")
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print_header("Shutting Down Services")
        print_info("Stopping services gracefully...")

        api_proc.terminate()
        frontend_proc.terminate()
        time.sleep(2)

        try:
            api_proc.kill()
        except:
            pass
        try:
            frontend_proc.kill()
        except:
            pass

        print_success("All services stopped")

# ============================================================================
# MAIN ORCHESTRATION
# ============================================================================

def main():
    """Main entry point for kb_start.py"""

    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description="KB Start - Advanced development server with ARN sync",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 kb_start.py                    # Start everything (recommended)
  python3 kb_start.py --skip-arn-check  # Skip ARN verification
  python3 kb_start.py --ip-only         # Only update IP config
  python3 kb_start.py --verify-only     # Only verify ARNs
        """
    )
    parser.add_argument("--skip-arn-check", action="store_true", help="Skip ARN verification")
    parser.add_argument("--ip-only", action="store_true", help="Only update IP configuration")
    parser.add_argument("--verify-only", action="store_true", help="Only verify ARN synchronization")

    args = parser.parse_args()

    print_header("KB Start - Alex Development Environment")

    # PHASE 1: System Checks
    print_info("Running system checks...")

    vm_ip = get_vm_external_ip()
    if not vm_ip:
        print_error("Could not detect VM IP address!")
        sys.exit(1)
    print_success(f"VM IP detected: {Colors.BOLD}{vm_ip}{Colors.RESET}")

    if not check_required_files():
        sys.exit(1)
    print_success("Required configuration files exist")

    # PHASE 2: ARN Synchronization
    arn_status = verify_and_sync_arns(skip_check=args.skip_arn_check)

    # If verify-only mode, exit here
    if args.verify_only:
        print()
        print_success("ARN verification complete")
        sys.exit(0)

    # PHASE 3: IP Configuration
    configure_ip_settings(vm_ip)

    # If ip-only mode, exit here
    if args.ip_only:
        print()
        print_success("IP configuration complete")
        sys.exit(0)

    # PHASE 4: Service Startup
    kill_existing_processes()

    api_proc = start_api_backend()
    if not api_proc:
        print_error("Failed to start API backend. Exiting.")
        sys.exit(1)

    frontend_proc = start_nextjs_frontend()
    if not frontend_proc:
        print_error("Failed to start Next.js frontend. Stopping API backend.")
        api_proc.terminate()
        sys.exit(1)

    # PHASE 5: Status Report
    print_final_status(vm_ip, arn_status)

    # Monitor services
    monitor_services(api_proc, frontend_proc)


if __name__ == '__main__':
    main()
```

**Key Takeaways from kb_start.py**:
- 🔄 **5-Phase Orchestration**: System checks → ARN sync → IP config → Services → Status
- ⚡ **Auto-Sync ARNs**: Integrates with verify_arns.py and sync_arns.py
- 🎯 **Command Options**: `--skip-arn-check`, `--ip-only`, `--verify-only`
- ✅ **Production-Ready**: Comprehensive error handling and status reporting

---

### kb_start_vite.py Variant - Vite Frontend Support

**When to Use**: If your project uses Vite instead of Next.js, or you're running dual frontends (Next.js + Vite simultaneously).

**What's Different**:

| Feature | kb_start.py (Next.js) | kb_start_vite.py (Vite) |
|---------|----------------------|------------------------|
| **Frontend Port** | 3000 | 5173 |
| **Frontend Directory** | `frontend/` | `frontend-vite/` |
| **Environment Variable** | `NEXT_PUBLIC_API_URL` | `VITE_API_URL` |
| **CORS Ports** | `http://localhost:3000,http://{vm_ip}:3000` | `http://localhost:5173,http://{vm_ip}:5173` |
| **Startup Time** | ~5 seconds | ~2 seconds (Vite is faster) |
| **Everything Else** | ✅ Identical | ✅ Identical |

**99% Identical Code**: The only differences are in 4 places:

```python
# 1. Required files check (Phase 1)
required_files = [
    project_root / ".env",
    project_root / "frontend-vite/.env.local",  # Changed from frontend/
]

# 2. IP Configuration (Phase 3)
def configure_ip_settings(vm_ip: str):
    # Backend CORS - port 5173 instead of 3000
    cors_value = f'http://localhost:5173,http://{vm_ip}:5173'
    if update_env_file(backend_env, 'CORS_ORIGINS', cors_value):
        print_success(f"Updated backend CORS: {cors_value}")

    # Frontend env - VITE_API_URL instead of NEXT_PUBLIC_API_URL
    frontend_env = base_dir / 'frontend-vite' / '.env.local'
    api_url = f'http://{vm_ip}:8000'
    if update_env_file(frontend_env, 'VITE_API_URL', api_url):
        print_success(f"Updated Vite frontend API URL: {api_url}")

# 3. Kill processes (Phase 4)
def kill_existing_processes():
    # Kill Vite frontend (port 5173 instead of 3000)
    subprocess.run("lsof -ti:5173 | xargs kill -9 2>/dev/null", shell=True)

# 4. Start frontend (Phase 4)
def start_vite_frontend() -> Optional[subprocess.Popen]:
    """Start the Vite frontend on port 5173."""
    print_header("Starting Vite Frontend")

    base_dir = Path(__file__).parent
    frontend_dir = base_dir / 'frontend-vite'  # Changed directory

    print_info(f"Starting Vite dev server on http://0.0.0.0:5173...")

    proc = subprocess.Popen(
        ['npm', 'run', 'dev'],
        cwd=frontend_dir,
        # ... rest identical
    )

    time.sleep(2)  # Faster startup - only 2 seconds instead of 5

    # Health check on port 5173
    with urllib.request.urlopen('http://localhost:5173', timeout=5) as response:
        # ... check response
```

**Dual Frontend Setup**: Run both frontends simultaneously!

```bash
# Terminal 1: Next.js (port 3000)
python3 kb_start.py

# Terminal 2: Vite (port 5173)
python3 kb_start_vite.py
```

**Both share the same backend** (port 8000). The second script will update CORS to allow its port.

**Use Cases for Dual Frontend**:
- Frontend migration projects (Next.js → Vite)
- A/B testing different frameworks
- Experimental UI development while maintaining production frontend
- Learning/comparison purposes

---

### Customization Guide with Decision Matrix

**Which pattern should you use?** Use this decision matrix:

| Your Setup | Choose Pattern | Frontend | Backend | ARN Sync? | Notes |
|------------|---------------|----------|---------|-----------|-------|
| **Single frontend (Next.js)** + AWS | kb_start.py | Next.js (port 3000) | FastAPI | ✅ Yes | Production-ready with ARN sync |
| **Single frontend (Vite)** + AWS | kb_start_vite.py | Vite (port 5173) | FastAPI | ✅ Yes | Modern, fast HMR |
| **Dual frontend** + AWS | Both scripts | Both simultaneously | Shared (port 8000) | ✅ Yes | Migration or A/B testing |
| **Other frontend** + AWS | Modify kb_start.py | Custom | Custom | ✅ Yes | Adapt ports and commands |
| **Any frontend, no AWS** | start_dev_server.py (basic) | Any | Any | ❌ No | Simple IP + service startup |

---

**Step 1: Choose Your Base Pattern**:

```python
# For Next.js projects with AWS:
python3 kb_start.py

# For Vite projects with AWS:
python3 kb_start_vite.py

# For non-AWS projects (simpler):
uv run start_dev_server.py
```

---

**Step 2: Adapt Ports** (if using custom ports):

```python
# In kill_existing_processes()
"lsof -ti:YOUR_BACKEND_PORT | xargs kill -9"
"lsof -ti:YOUR_FRONTEND_PORT | xargs kill -9"

# In start_backend()
'--port', 'YOUR_BACKEND_PORT'

# In configure_environment()
f'http://{vm_ip}:YOUR_FRONTEND_PORT'
f'http://{vm_ip}:YOUR_BACKEND_PORT'
```

**Step 2: Update Directory Paths**:

```python
# In start_backend()
backend_dir = base_dir / 'your_backend_path'

# In start_frontend()
frontend_dir = base_dir / 'your_frontend_path'
```

**Step 3: Update Start Commands**:

```python
# Backend - Replace uvicorn with your command
['uv', 'run', 'your_backend_command']

# Frontend - Replace npm run dev with your command
['yarn', 'dev']  # or pnpm, or other
```

**Step 4: Update Environment Variables**:

```python
# In configure_environment()
# Add your project-specific environment variables
update_env_file(backend_env, 'YOUR_VAR_NAME', 'value')
update_env_file(frontend_env, 'YOUR_VAR_NAME', 'value')
```

---

### Optional Enhancements

**Add Database Startup** (PostgreSQL in Docker):

```python
def start_database():
    """Start PostgreSQL database in Docker."""
    print_header("Starting Database")

    # Check if container already exists
    result = subprocess.run(
        ['docker', 'ps', '-a', '-q', '-f', 'name=dev-postgres'],
        capture_output=True,
        text=True
    )

    if result.stdout.strip():
        # Container exists, start it
        subprocess.run(['docker', 'start', 'dev-postgres'])
        print_success("Started existing PostgreSQL container")
    else:
        # Create new container
        subprocess.run([
            'docker', 'run', '-d',
            '--name', 'dev-postgres',
            '-e', 'POSTGRES_PASSWORD=dev',
            '-e', 'POSTGRES_DB=your_db',
            '-p', '5432:5432',
            'postgres:15'
        ])
        print_success("Created new PostgreSQL container")

    time.sleep(3)
    return True

# Call in main()
if not start_database():
    print_error("Failed to start database")
    sys.exit(1)
```

**Add Mock AWS Services** (LocalStack):

```python
def start_localstack():
    """Start LocalStack for local AWS testing."""
    print_header("Starting LocalStack")

    result = subprocess.run(
        ['docker', 'ps', '-a', '-q', '-f', 'name=dev-localstack'],
        capture_output=True,
        text=True
    )

    if result.stdout.strip():
        subprocess.run(['docker', 'start', 'dev-localstack'])
        print_success("Started existing LocalStack container")
    else:
        subprocess.run([
            'docker', 'run', '-d',
            '--name', 'dev-localstack',
            '-p', '4566:4566',
            '-e', 'SERVICES=s3,dynamodb,lambda,sqs',
            'localstack/localstack'
        ])
        print_success("Created new LocalStack container")

    time.sleep(5)
    return True
```

**Add Log Tailing** (show output in terminal):

```python
# In start_backend() and start_frontend()
# Replace subprocess.PIPE with None to show logs
proc = subprocess.Popen(
    ['uv', 'run', 'uvicorn', 'main:app', '--reload'],
    cwd=backend_dir,
    stdout=None,  # Show in terminal
    stderr=None,  # Show in terminal
    text=True
)
```

---

### Usage Patterns and Workflows

**Daily Development (AWS Projects)**:

```bash
# Recommended: Advanced pattern with ARN sync
python3 kb_start.py              # Next.js frontend
# OR
python3 kb_start_vite.py         # Vite frontend

# The script will:
# 1. Check system requirements
# 2. Verify ARNs are in sync (auto-fixes if needed)
# 3. Update IP configuration
# 4. Start services
# 5. Display access URLs

# Access from browser:
# Frontend: http://YOUR_VM_IP:3000 (or :5173 for Vite)
# API Docs: http://YOUR_VM_IP:8000/docs

# Stop everything: Press Ctrl+C
```

**After Database Recreation** (Critical!):

```bash
# You just ran: cd terraform/5_database && terraform destroy && terraform apply

# ARNs have changed! Run kb_start.py - it will auto-sync
python3 kb_start.py

# Output will show:
# ⚠ ARNs are out of sync. Auto-syncing now...
# ✓ ARN synchronization complete!
# ⚠ MANUAL ACTION REQUIRED:
#   • Update GitHub Actions secrets (AURORA_CLUSTER_ARN, AURORA_SECRET_ARN)
```

**IP-Only Update** (VM IP changed):

```bash
# Just update environment files without starting services
python3 kb_start.py --ip-only

# Useful when:
# - VM was stopped/restarted and got new IP
# - You want to update config without full startup
```

**Verify ARNs Only** (Debugging):

```bash
# Just check if ARNs are in sync
python3 kb_start.py --verify-only

# Useful for troubleshooting
# No services started, just verification
```

**Skip ARN Check** (Not Recommended):

```bash
# Skip ARN verification (use only if database hasn't changed)
python3 kb_start.py --skip-arn-check

# Only use if:
# - You're 100% sure ARNs haven't changed
# - Database wasn't recently recreated
# - You're in a hurry (at your own risk!)
```

**Dual Frontend Development**:

```bash
# Terminal 1: Next.js (production)
python3 kb_start.py

# Terminal 2: Vite (experimental)
python3 kb_start_vite.py

# Access both:
# Next.js: http://YOUR_VM_IP:3000
# Vite:    http://YOUR_VM_IP:5173
# Both use same backend: http://YOUR_VM_IP:8000
```

**First Time Setup (AWS Projects)**:

```bash
1# Install dependencies
cd frontend && npm install
cd ../frontend-vite && npm install  # If using Vite

# Create environment files
cp .env.example .env
cp frontend/.env.local.example frontend/.env.local
cp frontend-vite/.env.production frontend-vite/.env.local  # If using Vite

# Deploy database (required for ARN sync)
cd terraform/5_database
terraform init
terraform apply

# Configure terraform.tfvars in each directory
# (ARNs will be auto-synced by kb_start.py)

# Start development
cd ../..
python3 kb_start.py
```

**Cloud VM Development (GCP)**:

```bash
# SSH into GCP VM
gcloud compute ssh your-vm-name

# Clone project
git clone https://github.com/your-org/your-project.git
cd your-project

# First time setup (above)
# ...

# Start development
python3 kb_start.py

# Script detects GCP metadata automatically:
# ℹ Detected VM IP via GCP metadata: 35.123.456.789

# Access from local browser:
# http://35.123.456.789:3000

# Firewall rules (one-time):
gcloud compute firewall-rules create dev-frontend \
  --allow tcp:3000,tcp:5173,tcp:8000 \
  --source-ranges YOUR_LOCAL_IP/32
```

**Local Development (No AWS)**:

```bash
# For simple projects without AWS infrastructure:
uv run start_dev_server.py

# This uses the basic pattern:
# - IP detection
# - Service startup
# - No ARN synchronization
```

---

### Troubleshooting

**Issue: "ARN sync failed!" or "AccessDenied" errors**

This is the most common issue with AWS projects. The Aurora secret ARN suffix changes when you recreate the database.

Solution:
```bash
# Run manual sync
uv run scripts/sync_arns.py

# Verify sync succeeded
uv run scripts/verify_arns.py

# Then restart
python3 kb_start.py
```

Root causes:
- Database was recently recreated (`terraform destroy` + `terraform apply`)
- `.env` or `terraform.tfvars` files have stale ARNs
- GitHub Actions secrets have old ARNs

**Issue: "Analysis jobs stuck in pending status"**

This means Lambda functions can't access the database due to ARN mismatch.

Solution:
```bash
# Check ARN sync status
python3 kb_start.py --verify-only

# If out of sync, the script will show exactly which ARNs don't match
# Then run: python3 kb_start.py (will auto-sync)
```

**Issue: "Database terraform state not found"**

kb_start.py checks if `terraform/5_database/terraform.tfstate` exists.

Solution:
```bash
# Deploy database first
cd terraform/5_database
terraform init
terraform apply

# Then run kb_start.py
cd ../..
python3 kb_start.py
```

Or skip ARN check if you don't use Aurora:
```bash
python3 kb_start.py --skip-arn-check
```

**Issue: "Could not detect IP address!"**

Solution:
```python
# Add manual IP override at top of main()
def main():
    # Force specific IP for testing
    vm_ip = "192.168.1.100"  # Your IP here
    # Comment out auto-detection
    # vm_ip = get_vm_external_ip()
```

**Issue: "Port already in use"**

The script should auto-kill processes, but if it fails:

```bash
# Manual kill (Linux/Mac)
lsof -ti:3000 | xargs kill -9
lsof -ti:8000 | xargs kill -9

# Manual kill (Windows)
netstat -ano | findstr :3000
taskkill /PID <pid> /F
```

**Issue: "Backend failed to start"**

Check logs manually:
```bash
cd backend/api
uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
# See actual error message
```

**Issue: "Frontend failed to start"**

Check logs manually:
```bash
cd frontend
npm run dev
# See actual error message
```

**Issue: "Connection refused from browser"**

1. **Firewall blocking ports**:
   ```bash
   # Check firewall (Linux)
   sudo ufw status
   sudo ufw allow 3000
   sudo ufw allow 8000

   # Check security group (AWS)
   # Add inbound rules for ports 3000, 8000 from your IP
   ```

2. **CORS issues**:
   - Verify `.env` has correct CORS_ORIGINS
   - Check browser console for CORS errors
   - Restart backend after changing CORS config

**Issue: Script terminates immediately**

Check health check URLs:
```python
# In start_backend()
# Change health check endpoint if /docs doesn't exist
urllib.request.urlopen('http://localhost:8000/health', timeout=5)

# Or disable health checks for debugging
# return proc  # Skip health check
```

---

### Integration with Project Template

**Project Structure** (updated):

```
your-project/
├── start_dev_server.py         # ← Add this file
├── backend/
│   └── api/
│       └── main.py
├── frontend/
│   └── package.json
├── .env                         # Backend environment
└── frontend/.env.local          # Frontend environment
```

**Quick Start Commands** (updated):

```bash
# Local Development (Single Command)
uv run start_dev_server.py      # Start frontend + backend + auto-config

# Manual Development (Traditional)
cd backend/api && uv run uvicorn main:app --reload  # Terminal 1
cd frontend && npm run dev                          # Terminal 2
```

**Benefits Summary**:

| Traditional Approach | Development Server Script |
|---------------------|---------------------------|
| 2-3 terminal windows | 1 terminal window |
| Manual port checking | Auto port cleanup |
| Manual IP configuration | Auto IP detection |
| Manual CORS setup | Auto CORS config |
| Manual service coordination | Coordinated startup/shutdown |
| Platform-specific scripts | Cross-platform Python |

---

## Cost Management

### 1. Cost Monitoring Script

```python
#!/usr/bin/env python3
"""
Monitor and report AWS costs for Alex project
"""

import boto3
from datetime import datetime, timedelta

def get_costs(start_date, end_date):
    """Get AWS costs for date range"""
    ce = boto3.client('ce')

    response = ce.get_cost_and_usage(
        TimePeriod={
            'Start': start_date.strftime('%Y-%m-%d'),
            'End': end_date.strftime('%Y-%m-%d')
        },
        Granularity='DAILY',
        Metrics=['UnblendedCost'],
        Filter={
            'Tags': {
                'Key': 'Project',
                'Values': ['alex']
            }
        },
        GroupBy=[
            {'Type': 'SERVICE', 'Key': 'SERVICE'}
        ]
    )

    return response['ResultsByTime']

def print_cost_report():
    """Print cost breakdown by service"""
    end = datetime.now()
    start = end - timedelta(days=30)

    costs = get_costs(start, end)

    service_totals = {}
    for day in costs:
        for group in day['Groups']:
            service = group['Keys'][0]
            amount = float(group['Metrics']['UnblendedCost']['Amount'])
            service_totals[service] = service_totals.get(service, 0) + amount

    print("💰 30-Day Cost Breakdown:\n")
    for service, cost in sorted(service_totals.items(), key=lambda x: -x[1]):
        print(f"  {service:30} ${cost:8.2f}")

    total = sum(service_totals.values())
    print(f"\n  {'TOTAL':30} ${total:8.2f}")
    print(f"\n  Monthly projection: ${total:.2f}")

if __name__ == "__main__":
    print_cost_report()
```

---

### 2. Cost Minimization Script

```python
#!/usr/bin/env python3
"""
Minimize costs by destroying expensive resources
Keeps cheap services running for quick restart
"""

import subprocess

EXPENSIVE_MODULES = [
    "terraform/5_database",      # $65/month
    "terraform/4_researcher",    # $51/month
]

CHEAP_MODULES = [
    "terraform/2_sagemaker",     # $10/month
    "terraform/3_ingestion",     # $1/month
    "terraform/6_agents",        # $1/month
]

def minimize_costs():
    """Destroy expensive resources"""
    print("💰 Minimizing AWS costs...")
    print("\nDestroying expensive resources:")

    for module in EXPENSIVE_MODULES:
        print(f"  - {module}")
        subprocess.run(
            ["terraform", "destroy", "-auto-approve"],
            cwd=module
        )

    print("\n✅ Cost minimization complete!")
    print(f"   Savings: ~$116/month")
    print(f"\nKeeping cheap services running (~$12/month):")
    for module in CHEAP_MODULES:
        print(f"  - {module}")

if __name__ == "__main__":
    minimize_costs()
```

---

### 3. Infrastructure Restart Script

```python
#!/usr/bin/env python3
"""
Restart infrastructure after cost minimization
Automatically syncs ARNs after database recreation
"""

import subprocess
import time

def restart_infrastructure():
    """Restart destroyed infrastructure"""
    print("🚀 Restarting infrastructure...\n")

    # Restart database
    print("1. Recreating database...")
    subprocess.run(
        ["terraform", "apply", "-auto-approve"],
        cwd="terraform/5_database"
    )

    # Wait for database initialization
    print("   Waiting for database to initialize...")
    time.sleep(60)

    # Sync ARNs (CRITICAL!)
    print("\n2. Syncing ARNs...")
    subprocess.run(["uv", "run", "scripts/sync_arns.py"])

    # Redeploy agents
    print("\n3. Redeploying agents...")
    subprocess.run(
        ["terraform", "apply", "-auto-approve"],
        cwd="terraform/6_agents"
    )

    # Restart researcher
    print("\n4. Restarting researcher...")
    subprocess.run(
        ["terraform", "apply", "-auto-approve"],
        cwd="terraform/4_researcher"
    )

    print("\n✅ Infrastructure restart complete!")

if __name__ == "__main__":
    restart_infrastructure()
```

---

## Reusable Utilities

### 1. Git Workflow Utilities

**Cross-platform git utilities** (`KB_github_UTILITIES/git_utilities/`):

```python
#!/usr/bin/env python3
"""
github_new_branch.py
Create new branch from main and push to GitHub
"""

import subprocess
import sys

def create_branch():
    """Create and push new branch"""
    # Get branch name
    branch_name = input("Enter branch name: ").strip()

    if not branch_name:
        print("❌ Branch name required")
        sys.exit(1)

    try:
        # Checkout main and pull latest
        subprocess.run(["git", "checkout", "main"], check=True)
        subprocess.run(["git", "pull", "origin", "main"], check=True)

        # Create new branch
        subprocess.run(["git", "checkout", "-b", branch_name], check=True)

        # Push to remote
        subprocess.run(
            ["git", "push", "-u", "origin", branch_name],
            check=True
        )

        print(f"✅ Branch '{branch_name}' created and pushed to GitHub")

    except subprocess.CalledProcessError as e:
        print(f"❌ Git operation failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    create_branch()
```

**Why use utilities instead of raw git**:
- ✅ Cross-platform (Windows/Mac/Linux)
- ✅ One command does everything
- ✅ Better error handling
- ✅ Interactive prompts
- ✅ Consistent with project standards

---

### 2. Testing Utilities

**Mock AWS services** for local testing:

```python
# test_simple.py - Local tests with mocks

import pytest
import os
from moto import mock_lambda, mock_rds, mock_secretsmanager
import boto3

# Enable mocking
os.environ["MOCK_LAMBDAS"] = "true"

@pytest.fixture
def mock_aws():
    """Setup mock AWS services"""
    with mock_lambda(), mock_rds(), mock_secretsmanager():
        # Create mock database
        rds = boto3.client('rds-data')
        secrets = boto3.client('secretsmanager')

        # ... setup mock resources

        yield

def test_agent_local(mock_aws):
    """Test agent with mocked AWS"""
    from agent import create_agent

    result = await create_agent("test-job", {"test": "data"}, mock_db)

    assert result is not None
    assert "analysis" in result
```

**Real AWS tests** (`test_full.py`):

```python
# test_full.py - Deployment tests

import pytest
import boto3
import json

# No mocking - test real infrastructure

@pytest.fixture
def lambda_client():
    """Real AWS Lambda client"""
    return boto3.client('lambda')

def test_agent_deployed(lambda_client):
    """Test deployed Lambda function"""
    response = lambda_client.invoke(
        FunctionName='alex-planner',
        InvocationType='RequestResponse',
        Payload=json.dumps({
            'job_id': 'test-123',
            'user_id': 'test-user',
            'request': 'Test request'
        })
    )

    result = json.loads(response['Payload'].read())

    assert response['StatusCode'] == 200
    assert 'analysis' in result
```

---

## Best Practices

### 1. Security

**Secrets Management**:
- ✅ Never hardcode credentials
- ✅ Use AWS Secrets Manager for database credentials
- ✅ Use environment variables for Lambda config
- ✅ Rotate secrets regularly
- ✅ Use IAM roles instead of access keys where possible

**API Security**:
- ✅ API Gateway with API key authentication
- ✅ CloudFront for DDoS protection
- ✅ Rate limiting on API Gateway
- ✅ Input validation on all endpoints
- ✅ CORS properly configured

**Database Security**:
- ✅ Data API with IAM authentication
- ✅ Encryption at rest
- ✅ Encryption in transit (SSL)
- ✅ Least privilege IAM policies
- ✅ No public access to database

---

### 2. Observability

**Logging Pattern**:
```python
import logging
import json

# Structured logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

def log_event(event_type: str, data: dict):
    """Log structured event"""
    logger.info(json.dumps({
        'event_type': event_type,
        'timestamp': datetime.utcnow().isoformat(),
        **data
    }))

# Usage
log_event('agent_started', {
    'agent': 'planner',
    'job_id': job_id,
    'user_id': user_id
})
```

**Tracing Pattern**:
```python
from agents import trace

# Agent tracing
with trace("Portfolio Analysis"):
    with trace("Data Retrieval"):
        data = await fetch_data()

    with trace("LLM Processing"):
        result = await agent.run(data)

    with trace("Result Storage"):
        await save_result(result)
```

**Metrics Pattern**:
```python
import boto3

cloudwatch = boto3.client('cloudwatch')

def record_metric(metric_name: str, value: float, unit: str = 'Count'):
    """Record custom metric"""
    cloudwatch.put_metric_data(
        Namespace='Alex/Agents',
        MetricData=[{
            'MetricName': metric_name,
            'Value': value,
            'Unit': unit,
            'Timestamp': datetime.utcnow()
        }]
    )

# Usage
record_metric('AnalysisCompleted', 1)
record_metric('ProcessingTime', duration, 'Milliseconds')
```

---

### 3. Error Handling

**Lambda Error Pattern**:
```python
import traceback
import json

def lambda_handler(event, context):
    """Lambda with comprehensive error handling"""
    try:
        # Validate input
        if 'job_id' not in event:
            return {
                'statusCode': 400,
                'body': json.dumps({'error': 'job_id required'})
            }

        # Process
        result = process_job(event)

        return {
            'statusCode': 200,
            'body': json.dumps(result)
        }

    except ValueError as e:
        # Client error
        logger.error(f"Validation error: {e}")
        return {
            'statusCode': 400,
            'body': json.dumps({'error': str(e)})
        }

    except Exception as e:
        # Server error
        logger.error(f"Internal error: {e}")
        logger.error(traceback.format_exc())
        return {
            'statusCode': 500,
            'body': json.dumps({'error': 'Internal server error'})
        }
```

---

### 4. Testing Strategy

**3-Tier Testing**:

1. **Unit Tests**: Fast, no external dependencies
   ```python
   def test_parse_portfolio():
       data = {"symbol": "AAPL", "quantity": 10}
       result = parse_portfolio(data)
       assert result['symbol'] == 'AAPL'
   ```

2. **Integration Tests**: Mock AWS services
   ```python
   @mock_aws
   def test_database_integration():
       db = Database()
       result = await db.save_portfolio(test_data)
       assert result['success'] == True
   ```

3. **E2E Tests**: Real AWS infrastructure
   ```python
   def test_full_workflow():
       # Test complete user workflow on deployed infrastructure
       response = lambda_client.invoke(
           FunctionName='alex-planner',
           Payload=json.dumps(test_request)
       )
       assert response['StatusCode'] == 200
   ```

---

## Adaptation Guide

### How to Adapt This Template for Your Project

#### 1. Define Your Domain

**Questions to answer**:
- What problem does your system solve?
- What are the core entities? (e.g., portfolios → your domain objects)
- What specialist tasks are needed? (e.g., analysis, visualization → your tasks)
- What data sources do you need? (e.g., financial data → your data)

**Example Adaptations**:

**E-commerce AI Assistant**:
- Orchestrator: Order fulfillment coordinator
- Specialists:
  - Inventory checker
  - Pricing calculator
  - Shipping estimator
  - Customer support responder

**Healthcare Diagnostics**:
- Orchestrator: Diagnostic coordinator
- Specialists:
  - Symptom analyzer
  - Lab result interpreter
  - Treatment recommender
  - Drug interaction checker

---

#### 2. Design Your Agents

**For each specialist**:

1. **Define purpose**: What specific task does it handle?
2. **Choose tools vs structured output**:
   - Tools: Needs external APIs, database queries, calculations
   - Structured output: Pure LLM reasoning, classification, summarization
3. **Define context**: What user-specific data does it need?
4. **Write instructions**: Clear, domain-specific prompt
5. **Implement tests**: Local mocks first, then deployment tests

**Template**:
```python
# backend/your_specialist/agent.py

from agents import Agent, Runner, function_tool
from litellm import LitellmModel

SPECIALIST_INSTRUCTIONS = """
You are a [specialist role] responsible for [specific task].

Your capabilities:
- [Capability 1]
- [Capability 2]

Guidelines:
- [Guideline 1]
- [Guideline 2]
"""

@function_tool
async def your_tool(wrapper: RunContextWrapper[YourContext], param: str) -> dict:
    """Tool description"""
    # Access context
    user_id = wrapper.context.user_id
    db = wrapper.context.database

    # Tool logic
    result = await db.query(user_id, param)
    return result

def create_agent(job_id: str, context_data: dict, db):
    model = LitellmModel(model=f"bedrock/{BEDROCK_MODEL}")
    tools = [your_tool]
    task = f"Process {context_data} for job {job_id}"
    return model, tools, task
```

---

#### 3. Adapt Infrastructure

**Database Schema**:
```sql
-- Start with your core entities
CREATE TABLE your_entities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    -- Your domain fields
    created_at TIMESTAMP DEFAULT NOW()
);

-- Add indexes for common queries
CREATE INDEX idx_user_id ON your_entities(user_id);
```

**Terraform Modules**:
- Copy `terraform/5_database/` → Update database name, schema
- Copy `terraform/6_agents/` → Update agent names, environment vars
- Copy `terraform/7_frontend/` → Update bucket names, CloudFront config

**Key Changes**:
```hcl
# terraform/5_database/variables.tf
variable "database_name" {
  default = "your_project_name"  # Change this
}

# terraform/6_agents/main.tf
locals {
  agents = ["orchestrator", "specialist1", "specialist2"]  # Your agents
}
```

---

#### 4. Adapt Frontend

**Pages**:
```typescript
// pages/index.tsx - Your home page
import { useAuth } from '@clerk/nextjs'
import { YourComponent } from '@/components/YourComponent'

export default function Home() {
  const { userId } = useAuth()

  return (
    <div>
      <h1>Your Project Name</h1>
      <YourComponent userId={userId} />
    </div>
  )
}
```

**API Routes**:
```typescript
// pages/api/your-action.ts
import type { NextApiRequest, NextApiResponse } from 'next'

export default async function handler(
  req: NextApiRequest,
  res: NextApiResponse
) {
  const { userId, actionData } = req.body

  // Call your backend
  const response = await fetch(`${process.env.API_URL}/your-endpoint`, {
    method: 'POST',
    headers: {
      'x-api-key': process.env.API_KEY!,
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ userId, actionData })
  })

  const data = await response.json()
  res.status(200).json(data)
}
```

---

#### 5. Update Configuration

**Environment Variables** (`.env`):
```bash
# AWS Configuration
AWS_ACCOUNT_ID=your_account_id
AWS_REGION=your_region

# Database
AURORA_CLUSTER_ARN=your_cluster_arn
AURORA_SECRET_ARN=your_secret_arn
AURORA_DATABASE=your_database_name

# Bedrock
BEDROCK_MODEL_ID=your_model_id
BEDROCK_REGION=your_bedrock_region

# Your Project Specific
YOUR_API_KEY=your_api_key
YOUR_CONFIG=your_config
```

**Terraform Variables** (`terraform.tfvars.example`):
```hcl
# Copy this to terraform.tfvars and fill in your values

aws_account_id  = "123456789012"
aws_region      = "us-east-1"
project_name    = "your-project"
environment     = "dev"

# Your project specific variables
your_config_var = "your_value"
```

---

#### 6. Update Deployment Scripts

**Update module definitions** (`scripts/deploy_multi_cloud.py`):

```python
AWS_MODULES = {
    "your_module_1": Module(
        name="your_module_1",
        display_name="Your Module 1",
        terraform_dir="terraform/your_module_1",
        dependencies=[],
        estimated_monthly_cost=10.0
    ),
    "your_module_2": Module(
        name="your_module_2",
        display_name="Your Module 2",
        terraform_dir="terraform/your_module_2",
        dependencies=["your_module_1"],
        estimated_monthly_cost=20.0
    ),
}
```

---

#### 7. Update Documentation

**Update README.md**:
- Project name and description
- Your domain-specific examples
- Your agents and their purposes
- Your API endpoints

**Update CLAUDE.md**:
- Project context
- Your architecture decisions
- Your agent patterns
- Common issues specific to your domain

**Create guides/** directory:
- Step-by-step deployment guides
- Architecture documentation
- Troubleshooting guides

---

### Quick Start Checklist for New Project

- [ ] **Define domain and agents**
  - [ ] List specialist agents needed
  - [ ] Define their responsibilities
  - [ ] Choose tools vs structured outputs

- [ ] **Setup infrastructure**
  - [ ] Copy terraform modules
  - [ ] Update variable names
  - [ ] Configure terraform.tfvars files

- [ ] **Implement agents**
  - [ ] Create agent directories
  - [ ] Write agent logic
  - [ ] Implement tools
  - [ ] Write tests

- [ ] **Database**
  - [ ] Design schema
  - [ ] Create migration scripts
  - [ ] Implement database library

- [ ] **Frontend**
  - [ ] Setup Next.js project
  - [ ] Implement pages
  - [ ] Configure Clerk auth
  - [ ] Write tests

- [ ] **Deployment**
  - [ ] Update deployment scripts
  - [ ] Configure GitHub Actions
  - [ ] Setup monitoring

- [ ] **Documentation**
  - [ ] Update README
  - [ ] Write deployment guides
  - [ ] Document API

---

## Conclusion

This template provides a complete, production-ready architecture for building multi-agent AI systems on AWS. The patterns are proven, cost-optimized, and designed for educational clarity.

**Key Takeaways**:

1. **Orchestrator + Specialists**: Cleanly separates concerns
2. **Serverless-first**: Minimize operational overhead
3. **Independent Terraform**: Deploy incrementally
4. **OpenAI Agents SDK**: Simple, idiomatic agent implementation
5. **Cost-conscious**: Destroy expensive resources when not needed
6. **Observable**: Structured logging, tracing, metrics
7. **Testable**: Three-tier testing strategy
8. **Documented**: Comprehensive guides and inline documentation

**Next Steps**:

1. Read all guides in `guides/` directory
2. Understand the architecture diagrams
3. Deploy incrementally, testing each component
4. Adapt patterns for your domain
5. Build your own multi-agent system!

---

## Resources

**Documentation**:
- OpenAI Agents SDK: https://github.com/openai/agents
- LiteLLM: https://docs.litellm.ai/
- AWS Bedrock: https://docs.aws.amazon.com/bedrock/
- Terraform AWS Provider: https://registry.terraform.io/providers/hashicorp/aws/

**Tools**:
- uv: https://github.com/astral-sh/uv
- Next.js: https://nextjs.org/docs
- Clerk: https://clerk.com/docs
- Playwright: https://playwright.dev/

**Alex Project**:
- GitHub: [Your repo URL]
- Documentation: `guides/` directory
- Issues: [Your issues URL]

---

**Version**: 1.0
**Last Updated**: December 2025
**License**: [Your license]
**Author**: [Your name/organization]
