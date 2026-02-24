"""
Integration tests for Test Agent (requires deployed Lambda)
"""
import boto3
import json

def test_lambda_invoke():
    """Test Lambda function invocation"""

    lambda_client = boto3.client('lambda')

    # Test event
    event = {
        'job_id': 'test-integration-123',
        'data': {'test': 'data'}
    }

    # Invoke Lambda
    response = lambda_client.invoke(
        FunctionName='alex-test_agent',  # TODO: Update app name
        InvocationType='RequestResponse',
        Payload=json.dumps(event)
    )

    # Parse response
    result = json.loads(response['Payload'].read())

    print("✓ Lambda invocation successful")
    print(f"  Status: {response['StatusCode']}")
    print(f"  Result: {result}")

    assert response['StatusCode'] == 200
    assert 'body' in result

if __name__ == "__main__":
    test_lambda_invoke()
