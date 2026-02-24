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
import logging
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Colorama for cross-platform colored terminal output
from colorama import init, Fore, Style
init(autoreset=True)  # Auto-reset colors after each print

# YAML for agents.yaml parsing
import yaml

# Try to import boto3 for health checks (optional)
try:
    import boto3
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    print("⚠️  Warning: boto3 not available. Health checks will be skipped.")
    print("   Install with: uv add boto3")


# ============================================================================
# Color Helper Functions
# ============================================================================

def success(msg: str) -> str:
    """Green text for success messages"""
    return f"{Fore.GREEN}{msg}{Style.RESET_ALL}"

def error(msg: str) -> str:
    """Red text for error messages"""
    return f"{Fore.RED}{msg}{Style.RESET_ALL}"

def warning(msg: str) -> str:
    """Yellow text for warnings"""
    return f"{Fore.YELLOW}{msg}{Style.RESET_ALL}"

def info(msg: str) -> str:
    """Blue text for informational messages"""
    return f"{Fore.BLUE}{msg}{Style.RESET_ALL}"

def header(msg: str) -> str:
    """Cyan text for section headers"""
    return f"{Fore.CYAN}{Style.BRIGHT}{msg}{Style.RESET_ALL}"

def bold(msg: str) -> str:
    """Bold text for emphasis"""
    return f"{Style.BRIGHT}{msg}{Style.RESET_ALL}"


# ============================================================================
# Logging Utilities
# ============================================================================

def setup_logging() -> Tuple[logging.Logger, Path]:
    """
    Set up dual logging: colored console + plain text file

    Returns:
        Tuple of (logger, log_file_path)
    """
    # Create logs directory
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    # Generate timestamped filename
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"deploy_{timestamp}.log"

    # Create logger
    logger = logging.getLogger("deploy_alex")
    logger.setLevel(logging.DEBUG)

    # Remove existing handlers to avoid duplicates
    logger.handlers.clear()

    # File handler (plain text, no colors)
    file_handler = logging.FileHandler(log_file, mode='w')
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_formatter)

    # Console handler (with colors)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter('%(message)s')
    console_handler.setFormatter(console_formatter)

    # Add handlers
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger, log_file

def strip_ansi_codes(text: str) -> str:
    """Remove ANSI color codes from text"""
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    return ansi_escape.sub('', text)


class DualLogger:
    """Logger that writes to both console (colored) and file (plain)"""

    def __init__(self, logger: logging.Logger):
        self.logger = logger

    def info(self, msg: str, color_fn=None):
        """Log info message"""
        console_msg = color_fn(msg) if color_fn else msg
        file_msg = strip_ansi_codes(msg)

        # Print to console with color
        print(console_msg)

        # Log to file without color
        self.logger.info(file_msg)

    def success(self, msg: str):
        """Log success message (green in console, [INFO] in file)"""
        self.info(msg, color_fn=success)

    def error(self, msg: str):
        """Log error message (red in console, [ERROR] in file)"""
        console_msg = error(msg)
        file_msg = strip_ansi_codes(msg)
        print(console_msg)
        self.logger.error(file_msg)

    def warning(self, msg: str):
        """Log warning message (yellow in console, [WARNING] in file)"""
        console_msg = warning(msg)
        file_msg = strip_ansi_codes(msg)
        print(console_msg)
        self.logger.warning(file_msg)

    def header(self, msg: str):
        """Log header message (cyan in console)"""
        self.info(msg, color_fn=header)


# ============================================================================
# Agent Registry
# ============================================================================

@dataclass
class AgentConfig:
    """Configuration for a single agent"""
    name: str
    display_name: str
    description: str
    dependencies: List[str] = field(default_factory=list)
    use_tools: bool = False
    use_structured_outputs: bool = False
    memory_size: int = 512
    timeout: int = 300

    def __post_init__(self):
        """Validate agent configuration"""
        if self.use_tools and self.use_structured_outputs:
            raise ValueError(
                f"Agent '{self.name}' cannot use both tools and structured outputs "
                "(LiteLLM limitation with Bedrock)"
            )

        if self.memory_size not in [128, 256, 512, 1024, 2048, 3072]:
            raise ValueError(f"Invalid memory_size: {self.memory_size}")

        if self.timeout < 1 or self.timeout > 900:
            raise ValueError(f"Invalid timeout: {self.timeout} (must be 1-900)")


class AgentRegistry:
    """Manages agent discovery and validation"""

    def __init__(self, config_path: str = "agents.yaml"):
        self.config_path = Path(config_path)
        self.agents: Dict[str, AgentConfig] = {}

    def load_agents(self) -> Dict[str, AgentConfig]:
        """Load agents from config file and validate against backend/ directory"""
        if not self.config_path.exists():
            print(warning(f"⚠ Agent config not found: {self.config_path}"))
            print(info("Run --new-agent to create your first agent"))
            return {}

        # Load YAML
        with open(self.config_path) as f:
            config_data = yaml.safe_load(f)

        if not config_data or 'agents' not in config_data:
            print(error(f"Invalid agents.yaml: missing 'agents' key"))
            return {}

        agents = {}
        for name, config in config_data['agents'].items():
            try:
                agent = AgentConfig(
                    name=name,
                    display_name=config.get('display_name', name),
                    description=config.get('description', ''),
                    dependencies=config.get('dependencies', []),
                    use_tools=config.get('use_tools', False),
                    use_structured_outputs=config.get('use_structured_outputs', False),
                    memory_size=config.get('memory_size', 512),
                    timeout=config.get('timeout', 300)
                )

                # Validate backend directory exists
                backend_dir = Path("backend") / name
                if not backend_dir.exists():
                    print(warning(f"⚠ Agent '{name}' in config but backend/{name}/ not found"))
                    continue

                # Validate required files
                required_files = ['lambda_handler.py', 'agent.py', 'templates.py', 'pyproject.toml']
                missing_files = [f for f in required_files if not (backend_dir / f).exists()]

                if missing_files:
                    print(warning(f"⚠ Agent '{name}' missing files: {', '.join(missing_files)}"))
                    continue

                agents[name] = agent

            except Exception as e:
                print(error(f"Failed to load agent '{name}': {e}"))
                continue

        print(success(f"✓ Loaded {len(agents)} agent(s) from {self.config_path}"))
        self.agents = agents
        return agents

    def get_agent(self, name: str) -> Optional[AgentConfig]:
        """Get single agent configuration"""
        return self.agents.get(name)

    def filter_agents(self, agent_names: Optional[List[str]]) -> Dict[str, AgentConfig]:
        """Filter agents by names (None = all agents)"""
        if agent_names is None:
            return self.agents

        filtered = {}
        for name in agent_names:
            if name in self.agents:
                filtered[name] = self.agents[name]
            else:
                print(warning(f"⚠ Agent '{name}' not found in registry"))

        return filtered

    def validate_deployment_packages(self, agents: Dict[str, AgentConfig]) -> bool:
        """Check that deployment packages exist for all agents"""
        missing = []
        for name in agents.keys():
            package_path = Path("backend") / name / "deployment-package.zip"
            if not package_path.exists():
                missing.append(name)

        if missing:
            print(error(f"Missing deployment packages for: {', '.join(missing)}"))
            print(info("Run: cd backend/<agent> && uv run package_docker.py"))
            return False

        return True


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
            cost_notes="Lambda + SQS pay-per-use (dynamic agents from agents.yaml)",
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

    def generate_tfvars_for_agents(
        self,
        module: Module,
        agent_configs: Dict[str, 'AgentConfig']
    ) -> bool:
        """Generate terraform.tfvars for agents module with dynamic agent list"""
        tfvars_path = Path(module.terraform_dir) / "terraform.tfvars"

        # Start with base variables
        lines = []
        lines.append(f'aws_region = "{self.env_vars.get("AWS_REGION", "us-east-1")}"')
        lines.append(f'app_name = "{self.env_vars.get("APP_NAME", "alex")}"')

        # Add infrastructure ARNs
        lines.append(f'cluster_arn = "{self.env_vars.get("AURORA_CLUSTER_ARN", "")}"')
        lines.append(f'secret_arn = "{self.env_vars.get("AURORA_SECRET_ARN", "")}"')
        lines.append(f'database_name = "{self.env_vars.get("AURORA_DATABASE", "alex")}"')

        # Add Bedrock config
        lines.append(f'bedrock_model_id = "{self.env_vars.get("BEDROCK_MODEL_ID", "us.amazon.nova-pro-v1:0")}"')
        lines.append(f'bedrock_region = "{self.env_vars.get("BEDROCK_REGION", "us-east-1")}"')

        # Add dynamic agent list (HCL list format)
        agent_names = list(agent_configs.keys())
        lines.append(f'\n# Auto-generated agent list')
        lines.append(f'agent_names = {json.dumps(agent_names)}')

        # Add agent configurations (HCL map format)
        lines.append(f'\n# Auto-generated agent configurations')
        lines.append('agent_configs = {')
        for name, config in agent_configs.items():
            lines.append(f'  "{name}" = {{')
            lines.append(f'    memory_size = {config.memory_size}')
            lines.append(f'    timeout     = {config.timeout}')
            lines.append(f'  }}')
        lines.append('}')

        # Write file
        try:
            with open(tfvars_path, 'w') as f:
                f.write('\n'.join(lines) + '\n')
            print(success(f"  ✓ Generated {tfvars_path} with {len(agent_names)} agent(s)"))
            return True
        except Exception as e:
            print(error(f"  ✗ Failed to generate tfvars: {e}"))
            return False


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

    def get_terraform_outputs(self, terraform_dir: str) -> Dict[str, str]:
        """Get terraform outputs from a deployed module"""
        try:
            result = subprocess.run(
                ["terraform", "output", "-json"],
                cwd=terraform_dir,
                capture_output=True,
                text=True,
                check=True
            )
            outputs = json.loads(result.stdout)
            # Extract just the values
            return {key: val.get('value', '') for key, val in outputs.items()}
        except (subprocess.CalledProcessError, json.JSONDecodeError, FileNotFoundError):
            return {}

    def terraform_destroy(self, module: Module, auto_approve: bool = False) -> bool:
        """Run terraform destroy"""
        if self.dry_run:
            print(warning(f"  [DRY RUN] Would run: terraform destroy"))
            return True

        print(f"\n  Running: terraform destroy (this may take several minutes)...")
        start_time = time.time()

        try:
            cmd = ["terraform", "destroy"]
            if auto_approve:
                cmd.append("-auto-approve")

            result = subprocess.run(
                cmd,
                cwd=module.terraform_dir,
                capture_output=True,
                text=True,
                check=True,
                timeout=600  # 10 minute timeout
            )

            duration = time.time() - start_time
            minutes = int(duration // 60)
            seconds = int(duration % 60)
            print(success(f"  ✅ Destroy complete ({minutes}m {seconds}s)"))
            return True

        except subprocess.TimeoutExpired:
            print(error(f"  ❌ Destroy timeout (exceeded 10 minutes)"))
            return False
        except subprocess.CalledProcessError as e:
            print(error(f"  ❌ Destroy failed: {e.stderr}"))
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
# Agent Scaffolder - Create New Agent Boilerplate
# ============================================================================

class AgentScaffolder:
    """Creates boilerplate files for new agents"""

    def __init__(self):
        self.templates_dir = Path("backend")

    def scaffold_agent(
        self,
        agent_name: str,
        interactive: bool = True
    ) -> bool:
        """Create a new agent with all required files"""

        print(header(f"\nCreating new agent: {agent_name}"))
        print("=" * 70)

        # Validate agent name
        if not re.match(r'^[a-z][a-z0-9_]*$', agent_name):
            print(error("Invalid agent name. Use lowercase letters, numbers, underscores only."))
            print(info("Examples: orchestrator, analysis_agent, reporter"))
            return False

        # Check if agent already exists
        agent_dir = self.templates_dir / agent_name
        if agent_dir.exists():
            print(error(f"Agent '{agent_name}' already exists at {agent_dir}"))
            return False

        # Interactive prompts (or use defaults)
        if interactive:
            metadata = self._prompt_for_metadata(agent_name)
        else:
            metadata = self._get_default_metadata(agent_name)

        # Create directory
        try:
            agent_dir.mkdir(parents=True)
            print(success(f"✓ Created directory: {agent_dir}"))
        except Exception as e:
            print(error(f"Failed to create directory: {e}"))
            return False

        # Generate all files
        success_count = 0
        files = [
            ("pyproject.toml", self._create_pyproject_toml),
            ("lambda_handler.py", self._create_lambda_handler),
            ("agent.py", self._create_agent),
            ("templates.py", self._create_templates),
            ("test_simple.py", self._create_test_simple),
            ("test_full.py", self._create_test_full),
            ("package_docker.py", self._create_package_docker),
        ]

        for filename, generator_fn in files:
            try:
                generator_fn(agent_dir, metadata)
                print(success(f"  ✓ Created {filename}"))
                success_count += 1
            except Exception as e:
                print(error(f"  ✗ Failed to create {filename}: {e}"))

        # Update agents.yaml
        if self._update_agents_yaml(metadata):
            print(success(f"✓ Updated agents.yaml"))
        else:
            print(warning(f"⚠ Failed to update agents.yaml (update manually)"))

        # Print next steps
        print(header("\nNext Steps:"))
        print(info(f"1. cd backend/{agent_name}"))
        print(info(f"2. Customize agent.py with your agent logic"))
        print(info(f"3. Update templates.py with your prompts"))
        print(info(f"4. Run: uv run test_simple.py"))
        print(info(f"5. Build package: uv run package_docker.py"))
        print(info(f"6. Deploy: cd ../.. && uv run deploy_alex.py --modules agents --agents {agent_name}"))

        print(success(f"\n✓ Successfully scaffolded {success_count}/{len(files)} files"))
        return True

    def _prompt_for_metadata(self, agent_name: str) -> Dict[str, any]:
        """Interactive prompts for agent metadata"""

        display_name = input(f"\nDisplay name (e.g., 'Analysis Agent'): ").strip()
        if not display_name:
            display_name = agent_name.replace('_', ' ').title()

        description = input(f"Description: ").strip()
        if not description:
            description = f"{display_name} implementation"

        print(f"\nAgent capabilities:")
        print(f"  [1] Tools only (for calling APIs, other agents, etc.)")
        print(f"  [2] Structured outputs only (for returning JSON data)")
        print(f"  [3] Text only (simple text responses)")

        choice = input(f"Select (1-3) [1]: ").strip() or "1"

        use_tools = choice == "1"
        use_structured_outputs = choice == "2"

        memory_str = input(f"Lambda memory size (MB) [512]: ").strip() or "512"
        memory_size = int(memory_str)

        timeout_str = input(f"Lambda timeout (seconds) [300]: ").strip() or "300"
        timeout = int(timeout_str)

        return {
            'name': agent_name,
            'display_name': display_name,
            'description': description,
            'use_tools': use_tools,
            'use_structured_outputs': use_structured_outputs,
            'memory_size': memory_size,
            'timeout': timeout,
        }

    def _get_default_metadata(self, agent_name: str) -> Dict[str, any]:
        """Default metadata when not interactive"""
        return {
            'name': agent_name,
            'display_name': agent_name.replace('_', ' ').title(),
            'description': f"{agent_name} implementation",
            'use_tools': False,
            'use_structured_outputs': True,
            'memory_size': 512,
            'timeout': 300,
        }

    def _create_pyproject_toml(self, agent_dir: Path, metadata: Dict):
        """Generate pyproject.toml"""
        content = f'''[project]
name = "{metadata["name"]}"
version = "0.1.0"
description = "{metadata["description"]}"
requires-python = ">=3.11"
dependencies = [
    "boto3>=1.42.0",
    "openai-agents>=0.1.0",
    "litellm>=1.0.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
'''
        (agent_dir / "pyproject.toml").write_text(content)

    def _create_lambda_handler(self, agent_dir: Path, metadata: Dict):
        """Generate lambda_handler.py"""
        content = f'''"""
AWS Lambda handler for {metadata["display_name"]}

{metadata["description"]}
"""
import asyncio
import json
import os
from agents import Agent, Runner, trace
from agent import create_agent

# Environment variables
BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.amazon.nova-pro-v1:0")
BEDROCK_REGION = os.environ.get("BEDROCK_REGION", "us-east-1")

def handler(event, context):
    """Lambda entry point"""
    return asyncio.run(async_handler(event, context))

async def async_handler(event, context):
    """Async Lambda handler"""

    # Parse event
    # TODO: Customize based on your input format
    job_id = event.get('job_id', 'unknown')
    input_data = event.get('data', {{}})

    # Create agent
    model, tools, instructions = create_agent(job_id, input_data)

    # Run agent
    with trace("{metadata["display_name"]}"):
        agent = Agent(
            name="{metadata["display_name"]}",
            instructions=instructions,
            model=model,
            tools=tools if tools else None
        )

        result = await Runner.run(
            agent,
            input="TODO: Customize task description",
            max_turns=20
        )

        # Return result
        return {{
            'statusCode': 200,
            'body': json.dumps({{
                'job_id': job_id,
                'result': result.final_output
            }})
        }}
'''
        (agent_dir / "lambda_handler.py").write_text(content)

    def _create_agent(self, agent_dir: Path, metadata: Dict):
        """Generate agent.py"""

        if metadata['use_tools']:
            tools_section = '''
from agents import function_tool

@function_tool
async def example_tool(input_text: str) -> str:
    """Example tool - replace with your actual tools"""
    # TODO: Implement your tool logic
    return f"Processed: {input_text}"

tools = [example_tool]
'''
        else:
            tools_section = "tools = None  # No tools for this agent"

        if metadata['use_structured_outputs']:
            output_section = '''
from pydantic import BaseModel

class AgentOutput(BaseModel):
    """Structured output schema"""
    result: str
    confidence: float
    metadata: dict

# TODO: Configure model with response_format
'''
        else:
            output_section = "# Text-only output (no structured schema)"

        content = f'''"""
Agent creation for {metadata["display_name"]}
"""
import os
from litellm import LitellmModel
from templates import INSTRUCTIONS

# Environment variables
BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.amazon.nova-pro-v1:0")
BEDROCK_REGION = os.environ.get("BEDROCK_REGION", "us-east-1")

# CRITICAL: LiteLLM needs AWS_REGION_NAME for Bedrock
os.environ["AWS_REGION_NAME"] = BEDROCK_REGION

{tools_section}

{output_section}

def create_agent(job_id: str, input_data: dict):
    """
    Create agent model, tools, and instructions

    Returns:
        (model, tools, instructions)
    """

    # Create LiteLLM model for Bedrock
    model = LitellmModel(model=f"bedrock/{{BEDROCK_MODEL_ID}}")

    # TODO: Customize instructions based on input_data
    instructions = INSTRUCTIONS

    return model, tools, instructions
'''
        (agent_dir / "agent.py").write_text(content)

    def _create_templates(self, agent_dir: Path, metadata: Dict):
        """Generate templates.py"""
        content = f'''"""
Prompt templates for {metadata["display_name"]}
"""

INSTRUCTIONS = """
You are {metadata["display_name"]}.

{metadata["description"]}

# Your Role

TODO: Define the agent's role and responsibilities

# Guidelines

1. TODO: Add guidelines
2. TODO: Add constraints
3. TODO: Add best practices

# Output Format

TODO: Define expected output format
"""
'''
        (agent_dir / "templates.py").write_text(content)

    def _create_test_simple(self, agent_dir: Path, metadata: Dict):
        """Generate test_simple.py (local tests with mocks)"""
        content = f'''"""
Local tests for {metadata["display_name"]} (no AWS required)
"""
import asyncio
from agent import create_agent

async def test_agent():
    """Test agent creation and basic functionality"""

    # Mock input
    job_id = "test-123"
    input_data = {{"test": "data"}}

    # Create agent
    model, tools, instructions = create_agent(job_id, input_data)

    # Assertions
    assert model is not None, "Model should be created"
    assert instructions is not None, "Instructions should exist"

    print("✓ Agent creation successful")
    print(f"  Model: {{model}}")
    print(f"  Tools: {{len(tools) if tools else 0}}")
    print(f"  Instructions length: {{len(instructions)}} chars")

if __name__ == "__main__":
    asyncio.run(test_agent())
'''
        (agent_dir / "test_simple.py").write_text(content)

    def _create_test_full(self, agent_dir: Path, metadata: Dict):
        """Generate test_full.py (integration tests)"""
        content = f'''"""
Integration tests for {metadata["display_name"]} (requires deployed Lambda)
"""
import boto3
import json

def test_lambda_invoke():
    """Test Lambda function invocation"""

    lambda_client = boto3.client('lambda')

    # Test event
    event = {{
        'job_id': 'test-integration-123',
        'data': {{'test': 'data'}}
    }}

    # Invoke Lambda
    response = lambda_client.invoke(
        FunctionName='alex-{metadata["name"]}',  # TODO: Update app name
        InvocationType='RequestResponse',
        Payload=json.dumps(event)
    )

    # Parse response
    result = json.loads(response['Payload'].read())

    print("✓ Lambda invocation successful")
    print(f"  Status: {{response['StatusCode']}}")
    print(f"  Result: {{result}}")

    assert response['StatusCode'] == 200
    assert 'body' in result

if __name__ == "__main__":
    test_lambda_invoke()
'''
        (agent_dir / "test_full.py").write_text(content)

    def _create_package_docker(self, agent_dir: Path, metadata: Dict):
        """Generate package_docker.py"""
        content = '''"""
Package Lambda deployment with Docker (for linux/amd64)
"""
import subprocess
import sys
from pathlib import Path

def main():
    """Build Lambda deployment package using Docker"""

    print("Building Lambda deployment package...")
    print("=" * 70)

    # Check Docker is running
    try:
        subprocess.run(["docker", "info"], check=True, capture_output=True)
    except subprocess.CalledProcessError:
        print("ERROR: Docker is not running")
        print("Please start Docker Desktop and try again")
        sys.exit(1)

    # Build command
    cmd = [
        "docker", "run", "--rm",
        "--platform", "linux/amd64",
        "-v", f"{Path.cwd()}:/workspace",
        "-w", "/workspace",
        "python:3.11-slim",
        "bash", "-c",
        """
        pip install --upgrade pip &&
        pip install -r <(uv export --no-dev) -t package/ &&
        cp *.py package/ &&
        cd package &&
        zip -r ../deployment-package.zip . -x '*.pyc' '__pycache__/*'
        """
    ]

    print("Running Docker build...")
    result = subprocess.run(cmd, capture_output=False)

    if result.returncode == 0:
        print("\\n✓ Deployment package created: deployment-package.zip")
        print("\\nNext steps:")
        print("  1. Deploy: cd ../.. && uv run deploy_alex.py --modules agents")
        print("  2. Test: uv run test_full.py")
    else:
        print("\\n✗ Build failed")
        sys.exit(1)

if __name__ == "__main__":
    main()
'''
        (agent_dir / "package_docker.py").write_text(content)

    def _update_agents_yaml(self, metadata: Dict) -> bool:
        """Add new agent to agents.yaml"""

        config_path = Path("agents.yaml")

        # Create file if doesn't exist
        if not config_path.exists():
            config_data = {'version': '1.0', 'agents': {}}
        else:
            try:
                with open(config_path) as f:
                    config_data = yaml.safe_load(f) or {'version': '1.0', 'agents': {}}
            except Exception:
                return False

        # Add new agent
        config_data['agents'][metadata['name']] = {
            'display_name': metadata['display_name'],
            'description': metadata['description'],
            'dependencies': [],
            'use_tools': metadata['use_tools'],
            'use_structured_outputs': metadata['use_structured_outputs'],
            'memory_size': metadata['memory_size'],
            'timeout': metadata['timeout'],
        }

        # Write back
        try:
            with open(config_path, 'w') as f:
                yaml.dump(config_data, f, default_flow_style=False, sort_keys=False)
            return True
        except Exception:
            return False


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

        # Agent registry
        self.agent_registry = AgentRegistry()
        self.selected_agents = self._parse_agents_flag(args.agents) if hasattr(args, 'agents') and args.agents else None

        # Set up logging
        logger, log_file = setup_logging()
        self.log = DualLogger(logger)
        self.log_file_path = log_file

    def _parse_agents_flag(self, agents_arg: Optional[str]) -> Optional[List[str]]:
        """Parse --agents flag (comma-separated names)"""
        if not agents_arg:
            return None
        return [name.strip() for name in agents_arg.split(',')]

    def validate_prerequisites(self) -> bool:
        """Validate all prerequisites before deployment"""
        print("\n" + header("=" * 70))
        print(header("Validating Prerequisites"))
        print(header("=" * 70) + "\n")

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
            print(success(f"✓ AWS CLI configured (account: {account_id})"))
        except (subprocess.CalledProcessError, FileNotFoundError):
            print(error("❌ AWS CLI not configured. Run: aws configure"))
            return False

        # Check Docker (warning only)
        try:
            subprocess.run(
                ["docker", "ps"],
                capture_output=True,
                check=True
            )
            print(success("✓ Docker Desktop running"))
        except (subprocess.CalledProcessError, FileNotFoundError):
            print(warning("⚠️  Docker Desktop not running (needed for agents module)"))

        return True

    def select_modules(self) -> List[str]:
        """Interactive module selection"""
        print("\n" + header("=" * 70))
        print(header("Module Selection"))
        print(header("=" * 70) + "\n")

        print(info("Available modules:"))
        for i, (name, module) in enumerate(self.modules.items(), 1):
            cost_str = f"${module.estimated_monthly_cost:.0f}/mo"
            if module.estimated_monthly_cost == 0:
                cost_str = "Free"
            elif module.estimated_monthly_cost >= 50:
                cost_str = f"${module.estimated_monthly_cost:.0f}/mo ⚠️"

            print(info(f"  {i}. {module.display_name} ({cost_str})"))

        print(info("\nOptions:"))
        print(info("  - Type 'all' to deploy everything"))
        print(info("  - Type numbers: '5,6,7'"))
        print(info("  - Type names: 'database,agents'"))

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
        print("\n" + header("=" * 70))
        print(header("Dependency Resolution"))
        print(header("=" * 70) + "\n")

        print(info(f"You selected: {', '.join(selected_modules)}"))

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
            print(error("❌ Error: Circular dependencies detected"))
            sys.exit(1)

        # Show added dependencies
        added_deps = all_modules - set(selected_modules)
        if added_deps:
            print(info(f"Required dependencies: {', '.join(added_deps)}"))

        print(info(f"Final deployment order: {', '.join([m.name for m in sorted_modules])}"))

        return sorted_modules

    def show_deployment_plan(self, modules: List[Module]) -> bool:
        """Show deployment plan and get confirmation"""
        print("\n" + header("=" * 70))
        print(header("Deployment Plan"))
        print(header("=" * 70) + "\n")

        total_cost = sum(m.estimated_monthly_cost for m in modules)

        for i, module in enumerate(modules, 1):
            cost_str = f"${module.estimated_monthly_cost:.0f}/mo"
            if module.estimated_monthly_cost == 0:
                cost_str = "Free"
            elif module.estimated_monthly_cost >= 50:
                cost_str = f"${module.estimated_monthly_cost:.0f}/mo ⚠️"

            print(info(f"{i}. {module.display_name} ({cost_str})"))
            if module.dependencies:
                print(info(f"   Dependencies: {', '.join(module.dependencies)}"))

        print(info(f"\nTotal: ${total_cost:.0f}/month"))

        if total_cost >= 50:
            print(warning("\n⚠️  WARNING: This deployment will incur significant AWS costs!"))

        if self.args.auto_confirm:
            return True

        response = input("\nProceed with deployment? [y/N]: ").strip().lower()
        return response == 'y'

    def _deploy_agents_module(self, module: Module) -> bool:
        """Special handling for agents module with dynamic agent deployment"""
        print(header(f"\n[Agents Module] Loading agent configurations..."))

        # Load all agents from agents.yaml
        all_agents = self.agent_registry.load_agents()

        if not all_agents:
            print(warning("No agents found in agents.yaml"))
            print(info("Run: uv run deploy_alex.py --new-agent <name>"))
            return False

        # Filter by --agents flag if provided
        if self.selected_agents:
            agents_to_deploy = self.agent_registry.filter_agents(self.selected_agents)
            print(info(f"Deploying {len(agents_to_deploy)} selected agent(s): {', '.join(agents_to_deploy.keys())}"))
        else:
            agents_to_deploy = all_agents
            print(info(f"Deploying all {len(agents_to_deploy)} agent(s)"))

        if not agents_to_deploy:
            print(error("No agents to deploy"))
            return False

        # Validate deployment packages exist
        if not self.agent_registry.validate_deployment_packages(agents_to_deploy):
            return False

        # Generate terraform.tfvars with agent list
        if not self.config_manager.generate_tfvars_for_agents(module, agents_to_deploy):
            return False

        # Continue with standard deployment flow
        return True

    def deploy_module(self, module: Module, index: int, total: int) -> bool:
        """Deploy a single module"""
        print("\n" + header("=" * 70))
        print(header(f"[{index}/{total}] {module.display_name}"))
        print(header("=" * 70))

        start_time = time.time()

        # Check if terraform directory exists
        if not Path(module.terraform_dir).exists():
            print(warning(f"  ⚠️  Warning: {module.terraform_dir} not found, skipping"))
            module.status = ModuleStatus.SKIPPED
            return True

        # Special handling for agents module
        if module.name == "agents":
            if not self._deploy_agents_module(module):
                module.status = ModuleStatus.FAILED
                return False
        else:
            # Generate terraform.tfvars for non-agent modules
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
                print(success(f"  {health_msg}"))
            else:
                print(warning(f"  ⚠️  {health_msg}"))

        # Track cost and duration
        duration = time.time() - start_time
        self.cost_tracker.add_module(module, duration)
        self.cost_tracker.print_module_cost(module, duration)

        module.status = ModuleStatus.COMPLETED
        return True

    def destroy_modules(self, modules_filter: List[str] = None) -> int:
        """
        Destroy modules in reverse topological order

        Args:
            modules_filter: Specific modules to destroy (None = all)

        Returns:
            0 if successful, 1 if any failures
        """
        print("\n" + header("=" * 70))
        print(header("⚠️  DESTRUCTIVE OPERATION - Terraform Destroy"))
        print(header("=" * 70))
        print(info(f"Logging to: {self.log_file_path}\n"))

        # Get all modules or filtered list
        if modules_filter:
            modules_to_destroy = {name: mod for name, mod in self.modules.items() if name in modules_filter}
        else:
            modules_to_destroy = self.modules

        # Check which modules are actually deployed
        deployed_modules = []
        for name, module in modules_to_destroy.items():
            state_file = os.path.join(module.terraform_dir, "terraform.tfstate")
            if os.path.exists(state_file):
                deployed_modules.append(module)

        if not deployed_modules:
            print(warning("No deployed modules found to destroy"))
            return 0

        # Sort in reverse deployment order (reverse topological)
        # Get all module names in deployment order
        all_module_names = list(self.modules.keys())
        deployed_modules.sort(key=lambda m: all_module_names.index(m.name), reverse=True)

        # Show destruction plan
        print(warning("⚠️  You are about to DESTROY the following modules:\n"))

        total_savings = 0.0
        for i, module in enumerate(deployed_modules, 1):
            savings_str = f"~${module.estimated_monthly_cost:.0f}/month savings"
            if module.estimated_monthly_cost == 0:
                savings_str = "no cost"
            elif module.estimated_monthly_cost >= 50:
                savings_str = f"~${module.estimated_monthly_cost:.0f}/month savings ← LARGEST COST"

            print(warning(f"  [{i}/{len(deployed_modules)}] {module.display_name} ({savings_str})"))
            total_savings += module.estimated_monthly_cost

        print(f"\n{info(f'Total estimated savings: ~${total_savings:.0f}/month')}")

        print(warning("\nThis will:"))
        print(warning("  - Delete all AWS resources created by these modules"))
        print(warning("  - Remove terraform state files"))
        print(warning("  - Cannot be undone (resources will be permanently deleted)"))

        # Confirmation
        if not self.args.auto_confirm:
            print(f"\n{error('Type')} {bold('destroy')} {error('to confirm:')}", end=" ")
            confirmation = input().strip()

            if confirmation != 'destroy':
                print(info("\n❌ Destruction cancelled"))
                return 0

        # Destroy each module
        print(f"\n{header('Destroying Modules')}")
        print(header("=" * 70))

        failures = []
        for i, module in enumerate(deployed_modules, 1):
            print(f"\n{header(f'[{i}/{len(deployed_modules)}] Destroying {module.display_name}')}")

            # Run terraform destroy
            destroy_success = self.terraform_executor.terraform_destroy(module, auto_approve=self.args.auto_confirm)

            if destroy_success:
                print(success(f"✅ Successfully destroyed {module.display_name}"))

                # Remove state file
                state_file = os.path.join(module.terraform_dir, "terraform.tfstate")
                backup_file = os.path.join(module.terraform_dir, "terraform.tfstate.backup")
                try:
                    if os.path.exists(state_file):
                        os.remove(state_file)
                    if os.path.exists(backup_file):
                        os.remove(backup_file)
                    print(info(f"  Removed state files"))
                except OSError as e:
                    print(warning(f"  ⚠️  Could not remove state files: {e}"))
            else:
                print(error(f"❌ Failed to destroy {module.display_name}"))
                failures.append(module.display_name)

        # Summary
        print(f"\n{header('Destruction Summary')}")
        print(header("=" * 70))

        if failures:
            print(error(f"Failed to destroy {len(failures)} module(s):"))
            for name in failures:
                print(error(f"  - {name}"))
            print(info(f"\nCheck logs for details: {self.log_file_path}"))
            return 1
        else:
            print(success(f"✅ Successfully destroyed {len(deployed_modules)} module(s)"))
            print(info(f"Estimated savings: ~${total_savings:.0f}/month"))
            print(info(f"\nComplete log saved to: {self.log_file_path}"))
            return 0

    def show_status(self, modules_filter: List[str] = None) -> int:
        """
        Show deployment status for all or selected modules

        Returns:
            0 if successful, 1 if errors detected
        """
        print("\n" + header("=" * 70))
        print(header("Alex Infrastructure Status"))
        print(header("=" * 70))
        print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(info(f"Logging to: {self.log_file_path}\n"))

        # Get modules to check
        if modules_filter:
            modules_to_check = {name: mod for name, mod in self.modules.items() if name in modules_filter}
        else:
            modules_to_check = self.modules

        # Collect status for each module
        statuses = []
        for name, module in modules_to_check.items():
            state_file = os.path.join(module.terraform_dir, "terraform.tfstate")
            deployed = os.path.exists(state_file)

            status_info = {
                'name': name,
                'module': module,
                'deployed': deployed,
                'state_file': state_file,
                'mod_time': None,
                'health': 'unknown',
                'outputs': {}
            }

            if deployed:
                # Get state file modification time
                status_info['mod_time'] = datetime.fromtimestamp(os.path.getmtime(state_file))

                # Run health check if available
                if module.health_check_fn and not self.args.skip_health_checks:
                    health_result = self.health_checker.run_health_check(module)
                    status_info['health'] = 'healthy' if health_result else 'degraded'
                else:
                    status_info['health'] = 'healthy'  # Assume healthy if no check

                # Get terraform outputs
                status_info['outputs'] = self.terraform_executor.get_terraform_outputs(module.terraform_dir)

            statuses.append(status_info)

        # Module Overview
        print(header(f"Module Overview ({len(modules_to_check)} modules)"))
        print(header("-" * 70))

        deployed_count = sum(1 for s in statuses if s['deployed'])
        healthy_count = sum(1 for s in statuses if s['health'] == 'healthy')
        degraded_count = sum(1 for s in statuses if s['health'] == 'degraded')

        for status_info in statuses:
            module = status_info['module']
            if status_info['deployed']:
                health_icon = "✓" if status_info['health'] == 'healthy' else "⚠"
                health_text = status_info['health'].upper()
                print(success(f"{health_icon} {module.display_name:25} - Deployed ({health_text})"))
            else:
                print(warning(f"✗ {module.display_name:25} - Not deployed"))

        # Detailed Status
        print(f"\n{header('Detailed Status')}")
        print(header("-" * 70))

        total_cost = 0.0
        for i, status_info in enumerate(statuses, 1):
            module = status_info['module']

            print(f"\n{header(f'[{i}/{len(statuses)}] {module.display_name}')}")

            if status_info['deployed']:
                print(success(f"Status: ✓ Deployed"))

                if status_info['health'] == 'healthy':
                    print(success(f"Health: ✓ Healthy"))
                elif status_info['health'] == 'degraded':
                    print(warning(f"Health: ⚠ DEGRADED"))
                else:
                    print(info(f"Health: ? Unknown"))

                print(info(f"Cost: ${module.estimated_monthly_cost:.2f}/month {module.cost_notes}"))

                if status_info['mod_time']:
                    mod_time_str = status_info['mod_time'].strftime('%Y-%m-%d %H:%M:%S')
                    print(info(f"Last Modified: {mod_time_str}"))

                # Show outputs/ARNs
                if status_info['outputs']:
                    print(info("Outputs:"))
                    for key, value in status_info['outputs'].items():
                        # Truncate long ARNs
                        if len(str(value)) > 80:
                            value_str = str(value)[:77] + "..."
                        else:
                            value_str = str(value)
                        print(info(f"  - {key}: {value_str}"))
                else:
                    print(info("Outputs: None"))

                total_cost += module.estimated_monthly_cost
            else:
                print(warning(f"Status: ✗ Not deployed"))
                print(info(f"Estimated Cost: ${module.estimated_monthly_cost:.2f}/month (when deployed)"))

        # Summary
        print(f"\n{header('Summary')}")
        print(header("-" * 70))
        print(info(f"Total modules: {len(statuses)}"))
        print(success(f"Deployed: {deployed_count}"))
        print(warning(f"Not deployed: {len(statuses) - deployed_count}"))
        print(success(f"Healthy: {healthy_count}"))
        if degraded_count > 0:
            print(warning(f"Degraded: {degraded_count}"))
        print(info(f"Total estimated cost: ${total_cost:.2f}/month"))

        # Warnings
        warnings_list = []
        for status_info in statuses:
            if status_info['health'] == 'degraded':
                warnings_list.append(f"{status_info['module'].display_name} has degraded health")
            if not status_info['deployed'] and status_info['module'].estimated_monthly_cost == 0:
                continue  # Don't warn about free modules
            elif not status_info['deployed']:
                warnings_list.append(f"{status_info['module'].display_name} not deployed")

        if warnings_list:
            print(f"\n{warning('⚠ Warnings:')}")
            for warn in warnings_list:
                print(warning(f"  - {warn}"))

        return 0

    def run(self) -> int:
        """Main deployment workflow"""
        print("\n" + header("=" * 70))
        print(header("Alex Template Deployment Orchestrator"))
        print(header("=" * 70))
        print(info(f"Logging to: {self.log_file_path}"))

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
            print(error("\n❌ No modules selected"))
            return 1

        # Resolve dependencies
        modules_to_deploy = self.resolve_dependencies(selected_modules)

        # Show deployment plan
        if not self.show_deployment_plan(modules_to_deploy):
            print(warning("\n❌ Deployment cancelled"))
            return 0

        # Deploy modules
        for i, module in enumerate(modules_to_deploy, 1):
            success = self.deploy_module(module, i, len(modules_to_deploy))

            if not success:
                print(error(f"\n❌ Deployment failed at: {module.display_name}"))

                if not self.args.auto_confirm:
                    print(info("\nWhat would you like to do?"))
                    print(info("  1. Keep resources for debugging (recommended)"))
                    print(info("  2. Exit"))

                    choice = input("\nSelect [1-2]: ").strip()

                    if choice == '2':
                        return 1

                return 1

        # Print final summary
        self.cost_tracker.print_final_summary()

        print(info("\nNext steps:"))
        print(info("  1. Test agents: uv run backend/planner/test_simple.py"))
        print(info("  2. Monitor costs: aws ce get-cost-and-usage"))
        print(info("  3. View resources: uv run deploy_alex.py --status"))

        print(info(f"\nComplete log saved to: {self.log_file_path}"))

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
  # Standard deployment
  %(prog)s --interactive
  %(prog)s --modules database,agents
  %(prog)s --modules all
  %(prog)s --modules all --dry-run
  %(prog)s --status
  %(prog)s --destroy --modules database

  # Agent management
  %(prog)s --new-agent my_agent               # Create new agent
  %(prog)s --list-agents                       # List all agents
  %(prog)s --validate-agents                   # Validate agents
  %(prog)s --modules agents --agents planner   # Deploy specific agent
  %(prog)s --modules agents --agents planner,reporter  # Deploy multiple agents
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
    parser.add_argument(
        '--destroy',
        action='store_true',
        help='Destroy infrastructure (DESTRUCTIVE - use with caution)'
    )

    # Agent management commands
    parser.add_argument(
        '--new-agent',
        metavar='NAME',
        help='Create a new agent with boilerplate files'
    )
    parser.add_argument(
        '--list-agents',
        action='store_true',
        help='List all available agents from agents.yaml'
    )
    parser.add_argument(
        '--agents',
        metavar='NAMES',
        help='Comma-separated agent names to deploy (default: all agents)'
    )
    parser.add_argument(
        '--validate-agents',
        action='store_true',
        help='Validate agent configurations and deployment packages'
    )

    args = parser.parse_args()

    # ========================================================================
    # Agent Management Commands
    # ========================================================================

    # Handle --new-agent
    if args.new_agent:
        scaffolder = AgentScaffolder()
        success = scaffolder.scaffold_agent(args.new_agent, interactive=True)
        return 0 if success else 1

    # Handle --list-agents
    if args.list_agents:
        registry = AgentRegistry()
        agents = registry.load_agents()

        if not agents:
            print(warning("No agents found in agents.yaml"))
            print(info("Run: uv run deploy_alex.py --new-agent <name>"))
            return 0

        print(header("\nAvailable Agents:"))
        print(header("=" * 70))
        for name, config in agents.items():
            print(f"\n{bold(name)}")
            print(f"  Display: {config.display_name}")
            print(f"  Description: {config.description}")
            print(f"  Capabilities: ", end="")
            if config.use_tools:
                print("Tools")
            elif config.use_structured_outputs:
                print("Structured Outputs")
            else:
                print("Text Only")
            print(f"  Lambda: {config.memory_size}MB, {config.timeout}s timeout")

            # Check deployment package
            package_path = Path("backend") / name / "deployment-package.zip"
            if package_path.exists():
                print(success(f"  Package: ✓ Ready"))
            else:
                print(warning(f"  Package: ✗ Not built"))

        print("\n" + header("=" * 70))
        print(f"Total: {len(agents)} agent(s)")
        return 0

    # Handle --validate-agents
    if args.validate_agents:
        registry = AgentRegistry()
        agents = registry.load_agents()

        if not agents:
            print(error("No agents found"))
            return 1

        all_valid = registry.validate_deployment_packages(agents)

        if all_valid:
            print(success(f"\n✓ All {len(agents)} agent(s) are valid and ready to deploy"))
            return 0
        else:
            print(error(f"\n✗ Some agents have issues (see above)"))
            return 1

    # ========================================================================
    # Standard Deployment Commands
    # ========================================================================

    # Show status and exit
    if args.status:
        orchestrator = DeploymentOrchestrator(args)
        # Parse modules filter if provided
        modules_filter = None
        if args.modules and args.modules != 'all':
            modules_filter = [m.strip() for m in args.modules.split(',')]
        return orchestrator.show_status(modules_filter)

    # Destroy infrastructure and exit
    if args.destroy:
        orchestrator = DeploymentOrchestrator(args)
        # Parse modules filter if provided
        modules_filter = None
        if args.modules and args.modules != 'all':
            modules_filter = [m.strip() for m in args.modules.split(',')]
        return orchestrator.destroy_modules(modules_filter)

    # Default to interactive if no modules specified
    if not args.modules and not args.interactive:
        args.interactive = True

    # Create orchestrator and run
    orchestrator = DeploymentOrchestrator(args)
    return orchestrator.run()


if __name__ == "__main__":
    sys.exit(main())
