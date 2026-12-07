"""GET /v1/workflows/{id}/executions - last 50 execution records."""
import json
import os
import boto3
from boto3.dynamodb.conditions import Key

WORKFLOWS_TABLE = os.environ.get('WORKFLOWS_TABLE', 'agartha-module-registry')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        workflow_id = (event.get('pathParameters') or {}).get('id')
        if not workflow_id:
            return _error(400, 'workflow id is required')

        table = _get_dynamodb().Table(WORKFLOWS_TABLE)
        response = table.query(
            KeyConditionExpression=(
                Key('module_pk').eq(f'WORKFLOW#{workflow_id}') &
                Key('sk').begins_with('EXEC#')
            ),
            ScanIndexForward=False,
            Limit=50
        )
        return {'statusCode': 200, 'body': json.dumps({'executions': response.get('Items', [])})}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
