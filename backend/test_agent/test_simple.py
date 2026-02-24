"""
Local tests for Test Agent (no AWS required)
"""
import asyncio
from agent import create_agent

async def test_agent():
    """Test agent creation and basic functionality"""

    # Mock input
    job_id = "test-123"
    input_data = {"test": "data"}

    # Create agent
    model, tools, instructions = create_agent(job_id, input_data)

    # Assertions
    assert model is not None, "Model should be created"
    assert instructions is not None, "Instructions should exist"

    print("✓ Agent creation successful")
    print(f"  Model: {model}")
    print(f"  Tools: {len(tools) if tools else 0}")
    print(f"  Instructions length: {len(instructions)} chars")

if __name__ == "__main__":
    asyncio.run(test_agent())
