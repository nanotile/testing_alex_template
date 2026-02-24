"""
AWS Lambda handler for Test Agent

A test agent for validation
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
    input_data = event.get('data', {})

    # Create agent
    model, tools, instructions = create_agent(job_id, input_data)

    # Run agent
    with trace("Test Agent"):
        agent = Agent(
            name="Test Agent",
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
        return {
            'statusCode': 200,
            'body': json.dumps({
                'job_id': job_id,
                'result': result.final_output
            })
        }
