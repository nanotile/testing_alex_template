# Alex Template Quick Start
## 30-Minute Setup Guide

This is the **fastest path** to getting a multi-agent AWS application running using the Alex template.

---

## Prerequisites

- AWS account with IAM user configured (`aws configure`)
- Docker Desktop installed and running
- Node.js 18+ and npm
- Python 3.11+
- uv installed: `curl -LsSf https://astral.sh/uv/install.sh | sh`

---

## The 7-Step Quick Start

### 1. Create Project (2 minutes)

```bash
# Create and initialize
mkdir my-ai-app && cd my-ai-app
git init

# Create structure
mkdir -p backend/{orchestrator,agent1,agent2,database,api}
mkdir -p terraform/{1_permissions,2_core_infra,3_agents}
mkdir -p scripts frontend tests

# Initialize root project
uv init

# Copy template
cp /path/to/alex/TEMPLATE_ALEX_KB.md ./CLAUDE.md
```

### 2. Configure Environment (3 minutes)

```bash
# Create .env
cat > .env << 'EOF'
AWS_REGION=us-east-1
AWS_ACCOUNT_ID=123456789012
BEDROCK_MODEL_ID=us.amazon.nova-pro-v1:0
BEDROCK_REGION=us-east-1
AURORA_CLUSTER_ARN=
AURORA_SECRET_ARN=
AURORA_DATABASE=myapp
SQS_QUEUE_URL=
EOF

# Create .gitignore
cat > .gitignore << 'EOF'
__pycache__/
*.py[cod]
.env
*.tfstate*
.terraform/
terraform.tfvars
node_modules/
.next/
*.zip
lambda_package/
EOF
```

### 3. Deploy Core Infrastructure (10 minutes)

**Permissions:**

```bash
cd terraform/1_permissions

# Create minimal main.tf
cat > main.tf << 'EOF'
terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" {
  default = "us-east-1"
}

variable "app_name" {
  default = "myapp"
}

resource "aws_iam_group" "app_access" {
  name = "${var.app_name}-access"
}

resource "aws_iam_group_policy_attachment" "lambda" {
  group      = aws_iam_group.app_access.name
  policy_arn = "arn:aws:iam::aws:policy/AWSLambda_FullAccess"
}

resource "aws_iam_group_policy_attachment" "bedrock" {
  group      = aws_iam_group.app_access.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonBedrockFullAccess"
}
EOF

terraform init
terraform apply -auto-approve
```

**Database + SQS:**

```bash
cd ../2_core_infra

# Use the complete main.tf from TEMPLATE_IMPLEMENTATION_GUIDE.md Phase 3.2
# Or use simplified version:

cat > variables.tf << 'EOF'
variable "aws_region" { default = "us-east-1" }
variable "app_name" { default = "myapp" }
variable "database_name" { default = "appdb" }
EOF

# Copy main.tf from implementation guide (too long for quick start)
# Then:
terraform init
terraform apply -auto-approve

# CRITICAL: Update .env with outputs
echo "AURORA_CLUSTER_ARN=$(terraform output -raw cluster_arn)" >> ../../.env
echo "AURORA_SECRET_ARN=$(terraform output -raw secret_arn)" >> ../../.env
echo "SQS_QUEUE_URL=$(terraform output -raw sqs_queue_url)" >> ../../.env
```

### 4. Create Database Schema (2 minutes)

```bash
cd ../../backend/database
uv init

# Create schema
cat > schema.sql << 'EOF'
CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(255) PRIMARY KEY,
    email VARCHAR(255) UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id VARCHAR(255) PRIMARY KEY,
    user_id VARCHAR(255) REFERENCES users(user_id),
    status VARCHAR(50) NOT NULL,
    input_data JSONB,
    result_data JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
EOF

# Create init script
cat > init_db.py << 'EOF'
import boto3
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

client = boto3.client('rds-data', region_name=os.getenv('AWS_REGION'))

with open(Path(__file__).parent / 'schema.sql') as f:
    sql = f.read()

response = client.execute_statement(
    resourceArn=os.getenv('AURORA_CLUSTER_ARN'),
    secretArn=os.getenv('AURORA_SECRET_ARN'),
    database=os.getenv('AURORA_DATABASE'),
    sql=sql
)

print("✓ Database initialized!")
EOF

uv add boto3 python-dotenv
uv run init_db.py
```

### 5. Create Simple Agent (5 minutes)

```bash
cd ../orchestrator
uv init

# Create minimal agent
cat > agent.py << 'EOF'
import os
from agents import Agent, Runner, trace
from litellm import LitellmModel

os.environ["AWS_REGION_NAME"] = os.getenv("BEDROCK_REGION", "us-east-1")

async def run_agent(request: str):
    model = LitellmModel(model=f"bedrock/{os.getenv('BEDROCK_MODEL_ID')}")

    with trace("Simple Agent"):
        agent = Agent(
            name="Helper",
            instructions="You are a helpful assistant.",
            model=model
        )

        result = await Runner.run(agent, input=request, max_turns=5)
        return result.final_output
EOF

# Create Lambda handler
cat > lambda_handler.py << 'EOF'
import json
import asyncio
from agent import run_agent

def lambda_handler(event, context):
    body = json.loads(event.get('body', '{}'))
    result = asyncio.run(run_agent(body.get('request', 'Hello')))

    return {
        'statusCode': 200,
        'body': json.dumps({'result': result})
    }
EOF

# Add dependencies
uv add openai-agents litellm boto3 python-dotenv

# Test locally
cat > test_local.py << 'EOF'
import asyncio
from agent import run_agent

async def test():
    result = await run_agent("What is 2+2?")
    print(f"Result: {result}")

asyncio.run(test())
EOF

# Make sure you've requested Bedrock model access!
# Then: uv run test_local.py
```

### 6. Package and Deploy Agent (5 minutes)

```bash
# Copy package_docker.py from Alex project
# Or create minimal version:

cat > package_docker.py << 'EOF'
#!/usr/bin/env python3
"""Package Lambda for deployment"""
import subprocess
import shutil
from pathlib import Path

def main():
    print("📦 Packaging Lambda function...")

    # Clean old package
    if Path('lambda_package').exists():
        shutil.rmtree('lambda_package')
    if Path('lambda_package.zip').exists():
        Path('lambda_package.zip').unlink()

    # Export dependencies
    subprocess.run(['uv', 'export', '--no-hashes', '-o', 'requirements.txt'], check=True)

    # Build in Docker
    subprocess.run([
        'docker', 'run', '--rm',
        '--platform', 'linux/amd64',
        '-v', f'{Path.cwd()}:/workspace',
        '-w', '/workspace',
        'public.ecr.aws/lambda/python:3.11',
        'bash', '-c',
        'pip install -r requirements.txt -t lambda_package && cp *.py lambda_package/'
    ], check=True)

    # Zip
    shutil.make_archive('lambda_package', 'zip', 'lambda_package')
    print("✓ Package created: lambda_package.zip")

if __name__ == '__main__':
    main()
EOF

chmod +x package_docker.py

# Package (Docker must be running!)
uv run package_docker.py
```

**Deploy with Terraform:**

```bash
cd ../../terraform/3_agents

cat > main.tf << 'EOF'
terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" { default = "us-east-1" }
variable "app_name" { default = "myapp" }

# Lambda execution role
resource "aws_iam_role" "lambda_role" {
  name = "${var.app_name}-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy_attachment" "bedrock" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonBedrockFullAccess"
}

# Lambda function
resource "aws_lambda_function" "orchestrator" {
  filename         = "../../backend/orchestrator/lambda_package.zip"
  function_name    = "${var.app_name}-orchestrator"
  role            = aws_iam_role.lambda_role.arn
  handler         = "lambda_handler.lambda_handler"
  source_code_hash = filebase64sha256("../../backend/orchestrator/lambda_package.zip")
  runtime         = "python3.11"
  timeout         = 300
  memory_size     = 1024

  environment {
    variables = {
      BEDROCK_MODEL_ID = "us.amazon.nova-pro-v1:0"
      BEDROCK_REGION   = var.aws_region
      AWS_REGION       = var.aws_region
    }
  }
}

output "lambda_arn" {
  value = aws_lambda_function.orchestrator.arn
}
EOF

terraform init
terraform apply -auto-approve
```

### 7. Test Your Agent (3 minutes)

```bash
# Test Lambda directly
aws lambda invoke \
  --function-name myapp-orchestrator \
  --payload '{"body": "{\"request\": \"Hello, how are you?\"}"}' \
  --cli-binary-format raw-in-base64-out \
  response.json

cat response.json
```

---

## What You Just Built

✅ **Multi-agent foundation** (1 agent, easily add more)
✅ **Serverless infrastructure** (Lambda, Aurora, SQS)
✅ **Database** (Aurora Serverless v2 with Data API)
✅ **AI integration** (AWS Bedrock with Nova Pro)
✅ **Production-ready patterns** (from Alex template)

---

## Next Steps

### Add More Agents

```bash
cd backend
cp -r orchestrator agent2
cd agent2
# Modify agent.py, lambda_handler.py
# Package and deploy with terraform
```

### Add Frontend

**Next.js:**
```bash
cd frontend
npx create-next-app@latest . --typescript --tailwind
npm run dev
```

**Vite:**
```bash
cd frontend
npm create vite@latest . -- --template react-ts
npm install && npm run dev
```

### Add Orchestration

Modify orchestrator to invoke other agents:

```python
# In orchestrator/agent.py
import boto3

lambda_client = boto3.client('lambda')

# Invoke specialist agent
response = lambda_client.invoke(
    FunctionName='myapp-agent2',
    InvocationType='RequestResponse',
    Payload=json.dumps({'data': 'task for agent2'})
)
```

### Add Vector Search (Optional)

If you need RAG:

1. Deploy SageMaker embeddings endpoint (see Alex Guide 2)
2. Create S3 Vectors bucket (see Alex Guide 3)
3. Add ingestion Lambda for documents

### Add Authentication (Optional)

**Clerk (Next.js):**
```bash
npm install @clerk/nextjs
# Follow Clerk setup guide
```

**Cognito (Any frontend):**
```bash
# Create Cognito User Pool with Terraform
# Integrate with frontend
```

---

## Cost Management

**Current setup costs ~$5-10/month:**
- Aurora Serverless v2: ~$40/month (biggest cost)
- Lambda: ~$0 (free tier covers most development)
- SQS: ~$0 (free tier)
- CloudWatch: ~$5/month

**To minimize costs:**

```bash
# Destroy database when not using
cd terraform/2_core_infra
terraform destroy -target=aws_rds_cluster.main
terraform destroy -target=aws_rds_cluster_instance.main

# Recreate when needed
terraform apply -target=aws_rds_cluster.main
terraform apply -target=aws_rds_cluster_instance.main

# Update ARNs (secret ARN changes!)
echo "AURORA_SECRET_ARN=$(terraform output -raw secret_arn)" >> ../../.env
```

---

## Troubleshooting

### "AccessDenied" errors
→ Check IAM permissions, request Bedrock model access in console

### "Docker not found"
→ Start Docker Desktop before running `package_docker.py`

### "Secret not found" after recreating database
→ Aurora secret ARN has random suffix that changes
→ Update .env with new ARN from `terraform output`

### Agent tests fail locally
→ Check `.env` has correct AWS credentials and ARNs
→ Test AWS connection: `aws sts get-caller-identity`

---

## Full Documentation

For complete patterns and detailed explanations:

1. **TEMPLATE_IMPLEMENTATION_GUIDE.md** - Comprehensive step-by-step guide
2. **TEMPLATE_ALEX_KB.md** - Full pattern reference
3. **Alex `/guides` directory** - Educational walkthroughs

---

## Summary Commands

```bash
# Daily workflow
cd backend/my-agent
uv run test_local.py           # Test locally
uv run package_docker.py       # Package for Lambda
cd ../../terraform/3_agents
terraform apply                # Deploy

# Test deployed
aws lambda invoke --function-name myapp-my-agent \
  --payload '{"test": "data"}' response.json

# Check costs
aws ce get-cost-and-usage --time-period Start=2025-12-01,End=2025-12-02 \
  --granularity DAILY --metrics BlendedCost

# Cleanup
cd terraform/2_core_infra && terraform destroy  # Saves most cost
```

---

**You now have a working multi-agent AWS application!** 🎉

Add more agents, connect to your data sources, and scale as needed.
