# ==========================================================================
# Alex Multi-Agent Infrastructure
# ==========================================================================
# Dynamic Lambda deployment using for_each to deploy agents from agents.yaml
# Supports selective deployment via --agents flag

terraform {
  required_version = ">= 1.0"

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

# ==========================================================================
# Locals - Dynamic agent mapping
# ==========================================================================

locals {
  agents_map = {
    for agent in var.agent_names : agent => {
      name        = agent
      memory_size = lookup(var.agent_configs[agent], "memory_size", 512)
      timeout     = lookup(var.agent_configs[agent], "timeout", 300)
    }
  }
}

# ==========================================================================
# SQS Queue for Agent Orchestration
# ==========================================================================

resource "aws_sqs_queue" "jobs" {
  name                      = "${var.app_name}-jobs"
  message_retention_seconds = 86400  # 24 hours
  visibility_timeout_seconds = 360   # 6 minutes (max Lambda timeout)

  tags = {
    Name        = "${var.app_name}-jobs"
    Environment = "production"
    ManagedBy   = "terraform"
  }
}

# ==========================================================================
# CloudWatch Log Groups (one per agent)
# ==========================================================================

resource "aws_cloudwatch_log_group" "agent_logs" {
  for_each = local.agents_map

  name              = "/aws/lambda/${var.app_name}-${each.key}"
  retention_in_days = 7

  tags = {
    Name        = "${var.app_name}-${each.key}-logs"
    Agent       = each.key
    Environment = "production"
    ManagedBy   = "terraform"
  }
}

# ==========================================================================
# IAM Role for Agents
# ==========================================================================

resource "aws_iam_role" "agent" {
  name = "${var.app_name}-agent-role"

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

  tags = {
    Name        = "${var.app_name}-agent-role"
    Environment = "production"
    ManagedBy   = "terraform"
  }
}

# ==========================================================================
# IAM Policies for Agent Permissions
# ==========================================================================

resource "aws_iam_role_policy" "agent_permissions" {
  name = "${var.app_name}-agent-permissions"
  role = aws_iam_role.agent.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "CloudWatchLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        Sid    = "AuroraDataAPI"
        Effect = "Allow"
        Action = [
          "rds-data:ExecuteStatement",
          "rds-data:BatchExecuteStatement"
        ]
        Resource = var.cluster_arn
      },
      {
        Sid      = "SecretsManagerAccess"
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = var.secret_arn
      },
      {
        Sid    = "BedrockInference"
        Effect = "Allow"
        Action = ["bedrock:InvokeModel"]
        # Grant access to all models in the specified region
        Resource = "arn:aws:bedrock:${var.bedrock_region}::foundation-model/*"
      },
      {
        Sid    = "LambdaInvoke"
        Effect = "Allow"
        Action = [
          "lambda:InvokeFunction",
          "lambda:InvokeAsync"
        ]
        # Allow agents to call other agents
        Resource = "arn:aws:lambda:${var.aws_region}:*:function:${var.app_name}-*"
      },
      {
        Sid    = "SQSAccess"
        Effect = "Allow"
        Action = [
          "sqs:SendMessage",
          "sqs:ReceiveMessage",
          "sqs:DeleteMessage",
          "sqs:GetQueueAttributes"
        ]
        Resource = aws_sqs_queue.jobs.arn
      }
    ]
  })
}

# ==========================================================================
# Lambda Functions (one per agent)
# ==========================================================================

resource "aws_lambda_function" "agents" {
  for_each = local.agents_map

  function_name = "${var.app_name}-${each.key}"
  filename      = "${path.module}/../../backend/${each.key}/deployment-package.zip"
  handler       = "lambda_handler.handler"
  runtime       = "python3.11"

  memory_size = each.value.memory_size
  timeout     = each.value.timeout

  role = aws_iam_role.agent.arn

  environment {
    variables = {
      AURORA_CLUSTER_ARN = var.cluster_arn
      AURORA_SECRET_ARN  = var.secret_arn
      AURORA_DATABASE    = var.database_name
      BEDROCK_MODEL_ID   = var.bedrock_model_id
      BEDROCK_REGION     = var.bedrock_region
      AWS_REGION_NAME    = var.bedrock_region  # CRITICAL for LiteLLM
      SQS_QUEUE_URL      = aws_sqs_queue.jobs.url
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.agent_logs,
    aws_iam_role_policy.agent_permissions
  ]

  tags = {
    Name        = "${var.app_name}-${each.key}"
    Agent       = each.key
    Environment = "production"
    ManagedBy   = "terraform"
  }
}
