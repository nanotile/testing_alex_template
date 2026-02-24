# ==========================================================================
# Terraform Outputs for Multi-Agent Infrastructure
# ==========================================================================

output "lambda_function_arns" {
  description = "ARNs of deployed Lambda agent functions"
  value = {
    for agent_name, lambda_fn in aws_lambda_function.agents :
    agent_name => lambda_fn.arn
  }
}

output "lambda_function_names" {
  description = "Names of deployed Lambda functions"
  value = {
    for agent_name, lambda_fn in aws_lambda_function.agents :
    agent_name => lambda_fn.function_name
  }
}

output "sqs_queue_url" {
  description = "URL of the jobs queue for agent orchestration"
  value       = aws_sqs_queue.jobs.url
}

output "sqs_queue_arn" {
  description = "ARN of the jobs queue"
  value       = aws_sqs_queue.jobs.arn
}

output "agent_role_arn" {
  description = "IAM role ARN used by all agents"
  value       = aws_iam_role.agent.arn
}

output "deployed_agents" {
  description = "List of deployed agent names"
  value       = var.agent_names
}
