"""GET /v1/playbooks/{id}/executions - execution history."""
import json
import os
import boto3
from boto3.dynamodb.conditions import Key

PLAYBOOKS_TABLE = os.environ.get('PLAYBOOKS_TABLE', 'agartha-playbooks')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        playbook_id = (event.get('pathParameters') or {}).get('id')
        if not playbook_id:
            return _error(400, 'playbook id is required')

        user_id = _get_user_id(event)
        table = _get_dynamodb().Table(PLAYBOOKS_TABLE)
        response = table.query(
            KeyConditionExpression=(
                Key('playbook_pk').eq(f'PB#{user_id}#{playbook_id}') &
                Key('version_sk').begins_with('EXEC#')
            ),
            ScanIndexForward=False,
            Limit=50
        )
        return {'statusCode': 200, 'body': json.dumps({'executions': response.get('Items', [])})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
