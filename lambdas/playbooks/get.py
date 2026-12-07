"""GET /v1/playbooks/{id} - get playbook (latest or specific version)."""
import json
import os
import boto3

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
        params = event.get('queryStringParameters') or {}
        version = params.get('version')

        table = _get_dynamodb().Table(PLAYBOOKS_TABLE)
        pk = f'PB#{user_id}#{playbook_id}'

        if version:
            response = table.get_item(Key={'playbook_pk': pk, 'version_sk': f'VERSION#{version}'})
            item = response.get('Item')
        else:
            response = table.query(
                KeyConditionExpression='playbook_pk = :pk',
                ExpressionAttributeValues={':pk': pk},
                ScanIndexForward=False,
                Limit=1
            )
            items = response.get('Items', [])
            item = items[0] if items else None

        if not item:
            return _error(404, 'Playbook not found')

        result = {'playbook': item}
        if item.get('deprecated'):
            result['warning'] = 'This playbook version is deprecated'

        return {'statusCode': 200, 'body': json.dumps(result)}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
