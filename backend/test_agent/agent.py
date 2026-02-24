"""
Agent creation for Test Agent
"""
import os
from litellm import LitellmModel
from templates import INSTRUCTIONS

# Environment variables
BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.amazon.nova-pro-v1:0")
BEDROCK_REGION = os.environ.get("BEDROCK_REGION", "us-east-1")

# CRITICAL: LiteLLM needs AWS_REGION_NAME for Bedrock
os.environ["AWS_REGION_NAME"] = BEDROCK_REGION


from agents import function_tool

@function_tool
async def example_tool(input_text: str) -> str:
    """Example tool - replace with your actual tools"""
    # TODO: Implement your tool logic
    return f"Processed: {input_text}"

tools = [example_tool]


# Text-only output (no structured schema)

def create_agent(job_id: str, input_data: dict):
    """
    Create agent model, tools, and instructions

    Returns:
        (model, tools, instructions)
    """

    # Create LiteLLM model for Bedrock
    model = LitellmModel(model=f"bedrock/{BEDROCK_MODEL_ID}")

    # TODO: Customize instructions based on input_data
    instructions = INSTRUCTIONS

    return model, tools, instructions
