"""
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
        print("\n✓ Deployment package created: deployment-package.zip")
        print("\nNext steps:")
        print("  1. Deploy: cd ../.. && uv run deploy_alex.py --modules agents")
        print("  2. Test: uv run test_full.py")
    else:
        print("\n✗ Build failed")
        sys.exit(1)

if __name__ == "__main__":
    main()
