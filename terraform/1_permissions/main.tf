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
