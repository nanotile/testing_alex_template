#!/usr/bin/env python3
"""
Alex Template Deployment Orchestrator

Automates deployment of the full 8-module Alex AI agent infrastructure with:
- Interactive configuration generation
- Automatic ARN synchronization
- Health checks and verification
- Cost estimation and tracking
- Dry-run mode support

Usage:
    uv run deploy_alex.py --interactive
    uv run deploy_alex.py --modules database,agents
    uv run deploy_alex.py --modules all
    uv run deploy_alex.py --modules all --dry-run
    uv run deploy_alex.py --status
"""

import argparse
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Try to import boto3 for health checks (optional)
try:
    import boto3
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    print("⚠️  Warning: boto3 not available. Health checks will be skipped.")
    print("   Install with: uv add boto3")


# ============================================================================
# Data Models
# ============================================================================

class ModuleStatus(Enum):
    """Status of a deployment module"""
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class Module:
    """Definition of an Alex deployment module"""
    name: str  # Internal name (e.g., "database")
    display_name: str  # User-facing name (e.g., "Aurora Database")
    module_id: str  # Directory name (e.g., "5_database")
    terraform_dir: str  # Full path to terraform directory
    required_tfvars: List[str]  # Required terraform variables
    dependencies: List[str] = field(default_factory=list)  # Module names this depends on
    estimated_monthly_cost: float = 0.0  # Monthly cost in USD
    cost_notes: str = ""  # Additional cost information
    health_check_fn: Optional[str] = None  # Name of health check function
    output_arns: List[str] = field(default_factory=list)  # ARNs to extract from outputs
    status: ModuleStatus = ModuleStatus.NOT_STARTED

    def __post_init__(self):
        """Resolve full terraform directory path"""
        if not os.path.isabs(self.terraform_dir):
            project_root = Path(__file__).parent
            self.terraform_dir = str(project_root / self.terraform_dir)


# ============================================================================
# Module Registry - 8 Alex Modules
# ============================================================================

def get_module_registry() -> Dict[str, Module]:
    """Define all 8 Alex deployment modules with full metadata"""

    modules = {
        "permissions": Module(
            name="permissions",
            display_name="IAM Permissions",
            module_id="1_permissions",
            terraform_dir="terraform/1_permissions",
            required_tfvars=["aws_region", "app_name"],
            dependencies=[],
            estimated_monthly_cost=0.0,
            cost_notes="Free tier",
            health_check_fn=None,  # IAM doesn't need health check
            output_arns=[]
        ),

        "embeddings": Module(
            name="embeddings",
            display_name="SageMaker Embeddings",
            module_id="2_sagemaker",
            terraform_dir="terraform/2_sagemaker",
            required_tfvars=["aws_region", "app_name", "sagemaker_model_id"],
            dependencies=["permissions"],
            estimated_monthly_cost=10.0,
            cost_notes="Serverless endpoint idle cost",
            health_check_fn="check_sagemaker_endpoint",
            output_arns=["sagemaker_endpoint"]
        ),

        "ingestion": Module(
            name="ingestion",
            display_name="Document Ingestion",
            module_id="3_ingestion",
            terraform_dir="terraform/3_ingestion",
            required_tfvars=["aws_region", "app_name", "sagemaker_endpoint"],
            dependencies=["permissions", "embeddings"],
            estimated_monthly_cost=1.0,
            cost_notes="Lambda + API Gateway",
            health_check_fn="check_lambda_function",
            output_arns=["vector_bucket", "api_gateway_url"]
        ),

        "researcher": Module(
            name="researcher",
            display_name="Research Agent",
            module_id="4_researcher",
            terraform_dir="terraform/4_researcher",
            required_tfvars=["aws_region", "app_name", "vector_bucket"],
            dependencies=["permissions", "ingestion"],
            estimated_monthly_cost=51.0,
            cost_notes="App Runner 1vCPU always on",
            health_check_fn="check_apprunner_service",
            output_arns=["apprunner_url"]
        ),

        "database": Module(
            name="database",
            display_name="Aurora Database",
            module_id="5_database",
            terraform_dir="terraform/5_database",
            required_tfvars=["aws_region", "app_name", "database_name"],
            dependencies=["permissions"],
            estimated_monthly_cost=65.0,
            cost_notes="⚠️  BIGGEST COST - Aurora Serverless v2",
            health_check_fn="check_aurora_cluster",
            output_arns=["cluster_arn", "secret_arn", "database_name"]
        ),

        "agents": Module(
            name="agents",
            display_name="AI Agents",
            module_id="6_agents",
            terraform_dir="terraform/6_agents",
            required_tfvars=[
                "aws_region", "app_name",
                "cluster_arn", "secret_arn", "database_name",
                "bedrock_model_id"
            ],
            dependencies=["permissions", "database"],
            estimated_monthly_cost=1.0,
            cost_notes="Lambda + SQS pay-per-use",
            health_check_fn="check_lambda_agents",
            output_arns=["sqs_queue_url", "lambda_function_arns"]
        ),

        "frontend": Module(
            name="frontend",
            display_name="Frontend",
            module_id="7_frontend",
            terraform_dir="terraform/7_frontend",
            required_tfvars=[
                "aws_region", "app_name",
                "api_gateway_url", "clerk_publishable_key"
            ],
            dependencies=["agents"],
            estimated_monthly_cost=2.0,
            cost_notes="S3 + CloudFront",
            health_check_fn="check_cloudfront_distribution",
            output_arns=["cloudfront_url", "s3_bucket"]
        ),

        "monitoring": Module(
            name="monitoring",
            display_name="Monitoring",
            module_id="8_enterprise",
            terraform_dir="terraform/8_enterprise",
            required_tfvars=["aws_region", "app_name"],
            dependencies=["frontend"],
            estimated_monthly_cost=6.0,
            cost_notes="CloudWatch dashboards",
            health_check_fn="check_cloudwatch_dashboards",
            output_arns=["dashboard_urls"]
        ),
    }

    return modules


# ============================================================================
# ConfigManager - Environment and Terraform Configuration
# ============================================================================

class ConfigManager:
    """Manages .env file and terraform.tfvars generation"""

    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.env_file = project_root / ".env"
        self.env_vars: Dict[str, str] = {}
        self.load_env()

    def load_env(self) -> None:
        """Load .env file into memory"""
        if not self.env_file.exists():
            print(f"⚠️  Warning: {self.env_file} not found")
            return

        with open(self.env_file, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    self.env_vars[key.strip()] = value.strip()

        print(f"✓ Loaded {len(self.env_vars)} variables from .env")

    def get_env_var(self, key: str, default: str = "") -> str:
        """Get environment variable value"""
        return self.env_vars.get(key, default)

    def set_env_var(self, key: str, value: str) -> None:
        """Set environment variable in memory and file"""
        self.env_vars[key] = value
        self._write_env_file()

    def _write_env_file(self) -> None:
        """Write all env vars back to .env file"""
        with open(self.env_file, 'w') as f:
            for key, value in sorted(self.env_vars.items()):
                f.write(f"{key}={value}\n")

    def generate_tfvars(self, module: Module) -> bool:
        """Generate terraform.tfvars for a module"""
        tfvars_path = Path(module.terraform_dir) / "terraform.tfvars"

        # Check if already exists
        if tfvars_path.exists():
            print(f"  ℹ️  Using existing {tfvars_path.name}")
            return True

        # Try to copy from .example
        example_path = Path(module.terraform_dir) / "terraform.tfvars.example"
        if example_path.exists():
            print(f"  ℹ️  Found {example_path.name}, will prompt for values")

        print(f"\n  Configuring: {module.display_name}")
        print(f"  Required variables: {', '.join(module.required_tfvars)}")

        tfvars_content = {}

        # Map of terraform var to env var
        tfvar_to_env = {
            "aws_region": "AWS_REGION",
            "aws_account_id": "AWS_ACCOUNT_ID",
            "app_name": "APP_NAME",
            "database_name": "AURORA_DATABASE",
            "cluster_arn": "AURORA_CLUSTER_ARN",
            "secret_arn": "AURORA_SECRET_ARN",
            "bedrock_model_id": "BEDROCK_MODEL_ID",
            "sagemaker_model_id": "SAGEMAKER_MODEL_ID",
            "sagemaker_endpoint": "SAGEMAKER_ENDPOINT",
            "vector_bucket": "VECTOR_BUCKET",
            "api_gateway_url": "API_GATEWAY_URL",
            "clerk_publishable_key": "CLERK_PUBLISHABLE_KEY",
        }

        for tfvar in module.required_tfvars:
            env_key = tfvar_to_env.get(tfvar, tfvar.upper())
            default_value = self.get_env_var(env_key, "")

            # Prompt user
            if default_value:
                prompt = f"    {tfvar} [{default_value}]: "
            else:
                prompt = f"    {tfvar}: "

            user_input = input(prompt).strip()
            value = user_input if user_input else default_value

            if not value:
                print(f"  ❌ Error: {tfvar} is required")
                return False

            tfvars_content[tfvar] = value

        # Write terraform.tfvars
        with open(tfvars_path, 'w') as f:
            for key, value in tfvars_content.items():
                # Quote strings in tfvars
                if isinstance(value, str) and not value.startswith('"'):
                    value = f'"{value}"'
                f.write(f'{key} = {value}\n')

        print(f"  ✓ Generated {tfvars_path}")
        return True


# ============================================================================
# ARNSyncManager - Critical ARN Synchronization
# ============================================================================

class ARNSyncManager:
    """Manages ARN synchronization between terraform outputs and configuration files"""

    def __init__(self, config_manager: ConfigManager, modules: Dict[str, Module]):
        self.config = config_manager
        self.modules = modules

    def extract_terraform_outputs(self, module: Module) -> Dict[str, str]:
        """Extract terraform outputs from a deployed module"""
        try:
            result = subprocess.run(
                ["terraform", "output", "-json"],
                cwd=module.terraform_dir,
                capture_output=True,
                text=True,
                check=True
            )

            outputs_json = json.loads(result.stdout)

            # Extract values from terraform output format
            # Format: {"key": {"value": "actual_value", "type": "string"}}
            outputs = {}
            for key, data in outputs_json.items():
                if isinstance(data, dict) and "value" in data:
                    outputs[key] = data["value"]
                else:
                    outputs[key] = data

            return outputs

        except subprocess.CalledProcessError as e:
            print(f"  ⚠️  Failed to extract outputs: {e.stderr}")
            return {}
        except json.JSONDecodeError as e:
            print(f"  ⚠️  Failed to parse outputs JSON: {e}")
            return {}

    def sync_arns_to_env(self, module: Module, outputs: Dict[str, str]) -> None:
        """Sync ARNs from terraform outputs to .env file"""
        if not outputs:
            return

        print(f"\n  Syncing ARNs to .env...")

        # Map of terraform output to env var
        output_to_env = {
            "cluster_arn": "AURORA_CLUSTER_ARN",
            "secret_arn": "AURORA_SECRET_ARN",
            "database_name": "AURORA_DATABASE",
            "sqs_queue_url": "SQS_QUEUE_URL",
            "sagemaker_endpoint": "SAGEMAKER_ENDPOINT",
            "vector_bucket": "VECTOR_BUCKET",
            "api_gateway_url": "API_GATEWAY_URL",
            "apprunner_url": "APPRUNNER_URL",
            "cloudfront_url": "CLOUDFRONT_URL",
            "s3_bucket": "S3_BUCKET",
        }

        for output_key, env_key in output_to_env.items():
            if output_key in outputs:
                value = outputs[output_key]
                self.config.set_env_var(env_key, value)
                print(f"  ✓ Updated {env_key}")

    def sync_arns_to_dependent_modules(self, module: Module, outputs: Dict[str, str]) -> None:
        """Sync ARNs to terraform.tfvars of dependent modules"""
        if not outputs:
            return

        # Find modules that depend on this one
        dependent_modules = [
            m for m in self.modules.values()
            if module.name in m.dependencies
        ]

        if not dependent_modules:
            return

        print(f"\n  Syncing ARNs to dependent modules...")

        for dep_module in dependent_modules:
            tfvars_path = Path(dep_module.terraform_dir) / "terraform.tfvars"

            if not tfvars_path.exists():
                continue

            # Read existing tfvars
            with open(tfvars_path, 'r') as f:
                lines = f.readlines()

            # Update or append ARN values
            updated = False
            for output_key, value in outputs.items():
                # Convert output key to tfvar key (e.g., cluster_arn stays cluster_arn)
                tfvar_key = output_key

                # Check if this tfvar is in the module's required vars
                if tfvar_key not in dep_module.required_tfvars:
                    continue

                # Update existing line or append
                found = False
                for i, line in enumerate(lines):
                    if line.strip().startswith(f"{tfvar_key} ="):
                        lines[i] = f'{tfvar_key} = "{value}"\n'
                        found = True
                        updated = True
                        break

                if not found:
                    lines.append(f'{tfvar_key} = "{value}"\n')
                    updated = True

            if updated:
                with open(tfvars_path, 'w') as f:
                    f.writelines(lines)
                print(f"  ✓ Updated {dep_module.module_id}/terraform.tfvars")


# ============================================================================
# TerraformExecutor - Terraform Command Execution
# ============================================================================

class TerraformExecutor:
    """Executes terraform commands with proper error handling"""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run

    def check_terraform_installed(self) -> bool:
        """Check if terraform is installed"""
        try:
            result = subprocess.run(
                ["terraform", "version"],
                capture_output=True,
                text=True,
                check=True
            )
            version_line = result.stdout.split('\n')[0]
            print(f"✓ {version_line}")
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("❌ Terraform not found. Install from: https://www.terraform.io/downloads")
            return False

    def terraform_init(self, module: Module) -> bool:
        """Run terraform init"""
        print(f"\n  Running: terraform init")

        try:
            result = subprocess.run(
                ["terraform", "init"],
                cwd=module.terraform_dir,
                capture_output=True,
                text=True,
                check=True
            )
            print(f"  ✅ Init complete")
            return True
        except subprocess.CalledProcessError as e:
            print(f"  ❌ Init failed: {e.stderr}")
            return False

    def terraform_plan(self, module: Module) -> Tuple[bool, str]:
        """Run terraform plan"""
        print(f"\n  Running: terraform plan")

        try:
            result = subprocess.run(
                ["terraform", "plan", "-detailed-exitcode"],
                cwd=module.terraform_dir,
                capture_output=True,
                text=True
            )

            # Exit code 0 = no changes, 2 = changes present, 1 = error
            if result.returncode == 0:
                print(f"  ℹ️  No changes needed")
                return True, result.stdout
            elif result.returncode == 2:
                # Parse plan output for change summary
                output = result.stdout
                if "Plan:" in output:
                    plan_line = [line for line in output.split('\n') if line.strip().startswith('Plan:')]
                    if plan_line:
                        print(f"  {plan_line[0].strip()}")
                else:
                    print(f"  ℹ️  Changes detected")
                return True, output
            else:
                print(f"  ❌ Plan failed: {result.stderr}")
                return False, result.stderr

        except subprocess.CalledProcessError as e:
            print(f"  ❌ Plan failed: {e.stderr}")
            return False, e.stderr

    def terraform_apply(self, module: Module) -> bool:
        """Run terraform apply"""
        if self.dry_run:
            print(f"  [DRY RUN] Would run: terraform apply")
            return True

        print(f"\n  Running: terraform apply (this may take 10-20 minutes)...")
        start_time = time.time()

        try:
            result = subprocess.run(
                ["terraform", "apply", "-auto-approve"],
                cwd=module.terraform_dir,
                capture_output=True,
                text=True,
                check=True,
                timeout=1200  # 20 minute timeout
            )

            duration = time.time() - start_time
            minutes = int(duration // 60)
            seconds = int(duration % 60)
            print(f"  ✅ Apply complete ({minutes}m {seconds}s)")
            return True

        except subprocess.TimeoutExpired:
            print(f"  ❌ Apply timeout (exceeded 20 minutes)")
            return False
        except subprocess.CalledProcessError as e:
            print(f"  ❌ Apply failed: {e.stderr}")
            return False


# ============================================================================
# HealthChecker - AWS Resource Health Validation
# ============================================================================

class HealthChecker:
    """Performs health checks on deployed AWS resources"""

    def __init__(self, skip_health_checks: bool = False):
        self.skip_health_checks = skip_health_checks

        if BOTO3_AVAILABLE and not skip_health_checks:
            self.rds = boto3.client('rds')
            self.lambda_client = boto3.client('lambda')
            self.sagemaker = boto3.client('sagemaker')
            self.apprunner = boto3.client('apprunner')
            self.cloudfront = boto3.client('cloudfront')
            self.cloudwatch = boto3.client('cloudwatch')
        else:
            self.rds = None
            self.lambda_client = None
            self.sagemaker = None
            self.apprunner = None
            self.cloudfront = None
            self.cloudwatch = None

    def run_health_check(self, module: Module, outputs: Dict[str, str]) -> Tuple[bool, str]:
        """Run module-specific health check"""
        if self.skip_health_checks or not BOTO3_AVAILABLE:
            return True, "Skipped"

        if not module.health_check_fn:
            return True, "No health check needed"

        print(f"\n  Health check: {module.display_name}")

        try:
            # Call the appropriate health check method
            check_method = getattr(self, module.health_check_fn, None)
            if check_method:
                return check_method(outputs)
            else:
                return True, f"Health check '{module.health_check_fn}' not implemented"
        except Exception as e:
            return False, f"Health check failed: {str(e)}"

    def check_aurora_cluster(self, outputs: Dict[str, str]) -> Tuple[bool, str]:
        """Check Aurora cluster status"""
        cluster_arn = outputs.get('cluster_arn', '')
        if not cluster_arn:
            return False, "No cluster ARN found"

        # Extract cluster identifier from ARN
        cluster_id = cluster_arn.split(':')[-1].split('/')[-1]

        try:
            response = self.rds.describe_db_clusters(
                DBClusterIdentifier=cluster_id
            )

            if not response['DBClusters']:
                return False, "Cluster not found"

            status = response['DBClusters'][0]['Status']

            if status == 'available':
                return True, "✅ Healthy (status: available)"
            elif status == 'creating':
                return True, "⚠️  Still initializing (status: creating)"
            else:
                return False, f"Status: {status}"

        except Exception as e:
            return False, f"Failed to check: {str(e)}"

    def check_lambda_agents(self, outputs: Dict[str, str]) -> Tuple[bool, str]:
        """Check Lambda agent functions"""
        try:
            response = self.lambda_client.list_functions(MaxItems=100)

            # Count functions starting with 'alex-'
            alex_functions = [
                f for f in response['Functions']
                if f['FunctionName'].startswith('alex-')
            ]

            count = len(alex_functions)

            if count >= 5:
                return True, f"✅ Healthy ({count}/5 functions deployed)"
            elif count > 0:
                return True, f"⚠️  Partial ({count}/5 functions deployed)"
            else:
                return False, "No functions found"

        except Exception as e:
            return False, f"Failed to check: {str(e)}"

    def check_lambda_function(self, outputs: Dict[str, str]) -> Tuple[bool, str]:
        """Check single Lambda function (ingestion)"""
        try:
            response = self.lambda_client.list_functions(MaxItems=100)

            # Look for ingestion function
            ingestion_funcs = [
                f for f in response['Functions']
                if 'ingest' in f['FunctionName'].lower()
            ]

            if ingestion_funcs:
                return True, "✅ Healthy (function deployed)"
            else:
                return False, "Function not found"

        except Exception as e:
            return False, f"Failed to check: {str(e)}"

    def check_sagemaker_endpoint(self, outputs: Dict[str, str]) -> Tuple[bool, str]:
        """Check SageMaker endpoint status"""
        endpoint_name = outputs.get('sagemaker_endpoint', '')
        if not endpoint_name:
            return False, "No endpoint name found"

        try:
            response = self.sagemaker.describe_endpoint(
                EndpointName=endpoint_name
            )

            status = response['EndpointStatus']

            if status == 'InService':
                return True, "✅ Healthy (status: InService)"
            elif status in ['Creating', 'Updating']:
                return True, f"⚠️  Still initializing (status: {status})"
            else:
                return False, f"Status: {status}"

        except Exception as e:
            return False, f"Failed to check: {str(e)}"

    def check_apprunner_service(self, outputs: Dict[str, str]) -> Tuple[bool, str]:
        """Check App Runner service status"""
        apprunner_url = outputs.get('apprunner_url', '')
        if not apprunner_url:
            return False, "No App Runner URL found"

        try:
            # List services and find ours
            response = self.apprunner.list_services()

            for service_summary in response['ServiceSummaryList']:
                service_arn = service_summary['ServiceArn']

                # Get detailed service info
                detail_response = self.apprunner.describe_service(
                    ServiceArn=service_arn
                )

                service = detail_response['Service']
                status = service['Status']

                if status == 'RUNNING':
                    return True, "✅ Healthy (status: RUNNING)"
                elif status in ['OPERATION_IN_PROGRESS', 'CREATE_FAILED']:
                    return True, f"⚠️  Status: {status}"
                else:
                    return False, f"Status: {status}"

            return False, "Service not found"

        except Exception as e:
            return False, f"Failed to check: {str(e)}"

    def check_cloudfront_distribution(self, outputs: Dict[str, str]) -> Tuple[bool, str]:
        """Check CloudFront distribution status"""
        cloudfront_url = outputs.get('cloudfront_url', '')
        if not cloudfront_url:
            return False, "No CloudFront URL found"

        try:
            response = self.cloudfront.list_distributions()

            if 'DistributionList' not in response or 'Items' not in response['DistributionList']:
                return False, "No distributions found"

            for dist in response['DistributionList']['Items']:
                status = dist['Status']

                if status == 'Deployed':
                    return True, "✅ Healthy (status: Deployed)"
                elif status == 'InProgress':
                    return True, "⚠️  Deploying (status: InProgress)"
                else:
                    return False, f"Status: {status}"

            return False, "Distribution not found"

        except Exception as e:
            return False, f"Failed to check: {str(e)}"

    def check_cloudwatch_dashboards(self, outputs: Dict[str, str]) -> Tuple[bool, str]:
        """Check CloudWatch dashboards exist"""
        try:
            response = self.cloudwatch.list_dashboards()

            # Look for alex-related dashboards
            alex_dashboards = [
                d for d in response['DashboardEntries']
                if 'alex' in d['DashboardName'].lower()
            ]

            if alex_dashboards:
                count = len(alex_dashboards)
                return True, f"✅ Healthy ({count} dashboards found)"
            else:
                return False, "No dashboards found"

        except Exception as e:
            return False, f"Failed to check: {str(e)}"


# ============================================================================
# CostTracker - Cost Estimation and Tracking
# ============================================================================

class CostTracker:
    """Tracks deployment costs"""

    def __init__(self):
        self.deployed_modules: List[Tuple[Module, float]] = []  # (module, duration_seconds)
        self.total_cost = 0.0
        self.total_duration = 0.0

    def add_module(self, module: Module, duration_seconds: float) -> None:
        """Add a deployed module to cost tracking"""
        self.deployed_modules.append((module, duration_seconds))
        self.total_cost += module.estimated_monthly_cost
        self.total_duration += duration_seconds

    def get_running_total(self) -> float:
        """Get current running cost total"""
        return self.total_cost

    def print_module_cost(self, module: Module, duration_seconds: float) -> None:
        """Print cost info for a single module"""
        minutes = int(duration_seconds // 60)
        seconds = int(duration_seconds % 60)

        cost_str = f"${module.estimated_monthly_cost:.2f}/mo"
        if module.estimated_monthly_cost == 0:
            cost_str = "Free"
        elif module.estimated_monthly_cost >= 50:
            cost_str = f"${module.estimated_monthly_cost:.2f}/mo ⚠️"

        print(f"  Duration: {minutes}m {seconds}s")
        print(f"  Cost: {cost_str}")
        if module.cost_notes:
            print(f"  Note: {module.cost_notes}")
        print(f"  Running total: ${self.get_running_total():.2f}/month")

    def print_final_summary(self) -> None:
        """Print final cost summary"""
        print("\n" + "=" * 70)
        print("🎉 Deployment Complete!")
        print("=" * 70)

        total_minutes = int(self.total_duration // 60)
        total_seconds = int(self.total_duration % 60)

        print(f"\nSummary:")
        print(f"  Modules deployed: {len(self.deployed_modules)}")
        print(f"  Total duration: {total_minutes}m {total_seconds}s")
        print(f"  Total cost: ${self.total_cost:.2f}/month")

        print(f"\nCost breakdown:")
        for module, _ in self.deployed_modules:
            cost_str = f"${module.estimated_monthly_cost:.2f}/mo"
            if module.estimated_monthly_cost == 0:
                cost_str = "Free"
            elif module.estimated_monthly_cost >= 50:
                cost_str = f"${module.estimated_monthly_cost:.2f}/mo ⚠️"

            print(f"  • {module.display_name}: {cost_str}")

        # Find most expensive module
        if self.deployed_modules:
            most_expensive = max(self.deployed_modules, key=lambda x: x[0].estimated_monthly_cost)
            if most_expensive[0].estimated_monthly_cost > 0:
                print(f"\n💡 Cost-saving tip:")
                print(f"   {most_expensive[0].display_name} is your biggest cost (~${most_expensive[0].estimated_monthly_cost:.0f}/mo)")
                print(f"   Destroy when not working: cd {most_expensive[0].terraform_dir} && terraform destroy")


# ============================================================================
# DeploymentOrchestrator - Main Workflow Coordination
# ============================================================================

class DeploymentOrchestrator:
    """Main orchestrator for the deployment workflow"""

    def __init__(self, args):
        self.args = args
        self.project_root = Path(__file__).parent
        self.modules = get_module_registry()
        self.config_manager = ConfigManager(self.project_root)
        self.arn_sync_manager = ARNSyncManager(self.config_manager, self.modules)
        self.terraform_executor = TerraformExecutor(dry_run=args.dry_run)
        self.health_checker = HealthChecker(skip_health_checks=args.skip_health_checks)
        self.cost_tracker = CostTracker()

    def validate_prerequisites(self) -> bool:
        """Validate all prerequisites before deployment"""
        print("\n" + "=" * 70)
        print("Validating Prerequisites")
        print("=" * 70 + "\n")

        # Check terraform
        if not self.terraform_executor.check_terraform_installed():
            return False

        # Check AWS CLI
        try:
            result = subprocess.run(
                ["aws", "sts", "get-caller-identity"],
                capture_output=True,
                text=True,
                check=True
            )
            identity = json.loads(result.stdout)
            account_id = identity.get('Account', 'unknown')
            print(f"✓ AWS CLI configured (account: {account_id})")
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("❌ AWS CLI not configured. Run: aws configure")
            return False

        # Check Docker (warning only)
        try:
            subprocess.run(
                ["docker", "ps"],
                capture_output=True,
                check=True
            )
            print("✓ Docker Desktop running")
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("⚠️  Docker Desktop not running (needed for agents module)")

        return True

    def select_modules(self) -> List[str]:
        """Interactive module selection"""
        print("\n" + "=" * 70)
        print("Module Selection")
        print("=" * 70 + "\n")

        print("Available modules:")
        for i, (name, module) in enumerate(self.modules.items(), 1):
            cost_str = f"${module.estimated_monthly_cost:.0f}/mo"
            if module.estimated_monthly_cost == 0:
                cost_str = "Free"
            elif module.estimated_monthly_cost >= 50:
                cost_str = f"${module.estimated_monthly_cost:.0f}/mo ⚠️"

            print(f"  {i}. {module.display_name} ({cost_str})")

        print("\nOptions:")
        print("  - Type 'all' to deploy everything")
        print("  - Type numbers: '5,6,7'")
        print("  - Type names: 'database,agents'")

        selection = input("\nSelect modules: ").strip()

        if selection.lower() == 'all':
            return list(self.modules.keys())

        # Parse selection
        selected = []

        # Try as numbers
        if ',' in selection or selection.isdigit():
            try:
                indices = [int(x.strip()) for x in selection.split(',')]
                module_list = list(self.modules.keys())
                selected = [module_list[i-1] for i in indices if 0 < i <= len(module_list)]
            except (ValueError, IndexError):
                pass

        # Try as names
        if not selected:
            names = [x.strip() for x in selection.split(',')]
            selected = [name for name in names if name in self.modules]

        return selected

    def resolve_dependencies(self, selected_modules: List[str]) -> List[Module]:
        """Resolve module dependencies using topological sort"""
        print("\n" + "=" * 70)
        print("Dependency Resolution")
        print("=" * 70 + "\n")

        print(f"You selected: {', '.join(selected_modules)}")

        # Add all dependencies
        to_process = set(selected_modules)
        all_modules = set()

        while to_process:
            current = to_process.pop()
            if current in all_modules:
                continue

            all_modules.add(current)
            module = self.modules[current]

            for dep in module.dependencies:
                if dep not in all_modules:
                    to_process.add(dep)

        # Topological sort (Kahn's algorithm)
        in_degree = {name: 0 for name in all_modules}
        adjacency = {name: [] for name in all_modules}

        for name in all_modules:
            module = self.modules[name]
            for dep in module.dependencies:
                if dep in all_modules:
                    adjacency[dep].append(name)
                    in_degree[name] += 1

        # Start with modules that have no dependencies
        queue = [name for name in all_modules if in_degree[name] == 0]
        sorted_modules = []

        while queue:
            current = queue.pop(0)
            sorted_modules.append(self.modules[current])

            for neighbor in adjacency[current]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        # Check for circular dependencies
        if len(sorted_modules) != len(all_modules):
            print("❌ Error: Circular dependencies detected")
            sys.exit(1)

        # Show added dependencies
        added_deps = all_modules - set(selected_modules)
        if added_deps:
            print(f"Required dependencies: {', '.join(added_deps)}")

        print(f"Final deployment order: {', '.join([m.name for m in sorted_modules])}")

        return sorted_modules

    def show_deployment_plan(self, modules: List[Module]) -> bool:
        """Show deployment plan and get confirmation"""
        print("\n" + "=" * 70)
        print("Deployment Plan")
        print("=" * 70 + "\n")

        total_cost = sum(m.estimated_monthly_cost for m in modules)

        for i, module in enumerate(modules, 1):
            cost_str = f"${module.estimated_monthly_cost:.0f}/mo"
            if module.estimated_monthly_cost == 0:
                cost_str = "Free"
            elif module.estimated_monthly_cost >= 50:
                cost_str = f"${module.estimated_monthly_cost:.0f}/mo ⚠️"

            print(f"{i}. {module.display_name} ({cost_str})")
            if module.dependencies:
                print(f"   Dependencies: {', '.join(module.dependencies)}")

        print(f"\nTotal: ${total_cost:.0f}/month")

        if total_cost >= 50:
            print("\n⚠️  WARNING: This deployment will incur significant AWS costs!")

        if self.args.auto_confirm:
            return True

        response = input("\nProceed with deployment? [y/N]: ").strip().lower()
        return response == 'y'

    def deploy_module(self, module: Module, index: int, total: int) -> bool:
        """Deploy a single module"""
        print("\n" + "=" * 70)
        print(f"[{index}/{total}] {module.display_name}")
        print("=" * 70)

        start_time = time.time()

        # Check if terraform directory exists
        if not Path(module.terraform_dir).exists():
            print(f"  ⚠️  Warning: {module.terraform_dir} not found, skipping")
            module.status = ModuleStatus.SKIPPED
            return True

        # Generate terraform.tfvars
        if not self.config_manager.generate_tfvars(module):
            module.status = ModuleStatus.FAILED
            return False

        # Terraform init
        if not self.terraform_executor.terraform_init(module):
            module.status = ModuleStatus.FAILED
            return False

        # Terraform plan
        plan_success, plan_output = self.terraform_executor.terraform_plan(module)
        if not plan_success:
            module.status = ModuleStatus.FAILED
            return False

        # Terraform apply
        if not self.terraform_executor.terraform_apply(module):
            module.status = ModuleStatus.FAILED
            return False

        # Extract and sync ARNs
        if not self.args.dry_run:
            outputs = self.arn_sync_manager.extract_terraform_outputs(module)
            self.arn_sync_manager.sync_arns_to_env(module, outputs)
            self.arn_sync_manager.sync_arns_to_dependent_modules(module, outputs)

            # Health check
            health_ok, health_msg = self.health_checker.run_health_check(module, outputs)
            if health_ok:
                print(f"  {health_msg}")
            else:
                print(f"  ⚠️  {health_msg}")

        # Track cost and duration
        duration = time.time() - start_time
        self.cost_tracker.add_module(module, duration)
        self.cost_tracker.print_module_cost(module, duration)

        module.status = ModuleStatus.COMPLETED
        return True

    def run(self) -> int:
        """Main deployment workflow"""
        print("\n" + "=" * 70)
        print("Alex Template Deployment Orchestrator")
        print("=" * 70)

        # Validate prerequisites
        if not self.validate_prerequisites():
            return 1

        # Module selection
        if self.args.modules:
            if self.args.modules == 'all':
                selected_modules = list(self.modules.keys())
            else:
                selected_modules = [m.strip() for m in self.args.modules.split(',')]
        else:
            selected_modules = self.select_modules()

        if not selected_modules:
            print("\n❌ No modules selected")
            return 1

        # Resolve dependencies
        modules_to_deploy = self.resolve_dependencies(selected_modules)

        # Show deployment plan
        if not self.show_deployment_plan(modules_to_deploy):
            print("\n❌ Deployment cancelled")
            return 0

        # Deploy modules
        for i, module in enumerate(modules_to_deploy, 1):
            success = self.deploy_module(module, i, len(modules_to_deploy))

            if not success:
                print(f"\n❌ Deployment failed at: {module.display_name}")

                if not self.args.auto_confirm:
                    print("\nWhat would you like to do?")
                    print("  1. Keep resources for debugging (recommended)")
                    print("  2. Exit")

                    choice = input("\nSelect [1-2]: ").strip()

                    if choice == '2':
                        return 1

                return 1

        # Print final summary
        self.cost_tracker.print_final_summary()

        print("\nNext steps:")
        print("  1. Test agents: uv run backend/planner/test_simple.py")
        print("  2. Monitor costs: aws ce get-cost-and-usage")
        print("  3. View resources: uv run deploy_alex.py --status")

        return 0


# ============================================================================
# Main Entry Point
# ============================================================================

def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Alex Template Deployment Orchestrator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --interactive
  %(prog)s --modules database,agents
  %(prog)s --modules all
  %(prog)s --modules all --dry-run
  %(prog)s --status
        """
    )

    parser.add_argument(
        '--modules',
        help='Comma-separated module names or "all"'
    )
    parser.add_argument(
        '--interactive',
        action='store_true',
        help='Interactive mode (default)'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Preview deployment without applying changes'
    )
    parser.add_argument(
        '--skip-health-checks',
        action='store_true',
        help='Skip health checks (faster deployment)'
    )
    parser.add_argument(
        '--auto-confirm',
        action='store_true',
        help='No confirmation prompts (for automation)'
    )
    parser.add_argument(
        '--status',
        action='store_true',
        help='Show current deployment status'
    )

    args = parser.parse_args()

    # Show status and exit
    if args.status:
        print("Status feature not yet implemented")
        return 0

    # Default to interactive if no modules specified
    if not args.modules and not args.interactive:
        args.interactive = True

    # Create orchestrator and run
    orchestrator = DeploymentOrchestrator(args)
    return orchestrator.run()


if __name__ == "__main__":
    sys.exit(main())
