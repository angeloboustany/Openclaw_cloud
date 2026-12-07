"""POST /v1/playbooks/{id}/run - manually trigger a playbook."""
import json
import os
import boto3
from datetime import datetime, timezone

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
        body = json.loads(event.get('body') or '{}')
        context_data = body.get('context', {})
        version = body.get('version')

        # Load playbook
        table = _get_dynamodb().Table(PLAYBOOKS_TABLE)
        pk = f'PB#{user_id}#{playbook_id}'
        if version:
            response = table.get_item(Key={'playbook_pk': pk, 'version_sk': f'VERSION#{version}'})
            playbook = response.get('Item')
        else:
            response = table.query(
                KeyConditionExpression='playbook_pk = :pk',
                ExpressionAttributeValues={':pk': pk},
                ScanIndexForward=False, Limit=1
            )
            items = response.get('Items', [])
            playbook = items[0] if items else None

        if not playbook:
            return _error(404, 'Playbook not found')

        # Execute playbook
        from lambdas.playbooks.executor import execute_playbook
        execution_id, result = execute_playbook(playbook, context_data, trigger_source='manual')

        return {'statusCode': 200, 'body': json.dumps({
            'execution_id': execution_id,
            'playbook_id': playbook_id,
            'status': result.get('status', 'completed'),
        })}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
