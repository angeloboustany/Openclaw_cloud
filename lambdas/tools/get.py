"""GET /v1/tools/{id} - get tool definition (credentials masked)."""
import json
import os
import boto3

TOOLS_TABLE = os.environ.get('TOOLS_TABLE', 'agartha-tools')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        tool_id = (event.get('pathParameters') or {}).get('id')
        if not tool_id:
            return _error(400, 'tool id is required')

        table = _get_dynamodb().Table(TOOLS_TABLE)
        response = table.query(
            KeyConditionExpression='tool_pk = :pk',
            ExpressionAttributeValues={':pk': f'TOOL#{tool_id}'},
            ScanIndexForward=False,
            Limit=1
        )
        items = response.get('Items', [])
        if not items:
            return _error(404, 'Tool not found')

        item = dict(items[0])
        # Mask credentials
        if 'auth_config' in item:
            auth = dict(item['auth_config'])
            for key in ('value', 'token', 'secret', 'password', 'client_secret'):
                if key in auth:
                    auth[key] = '[REDACTED]'
            item['auth_config'] = auth

        return {'statusCode': 200, 'body': json.dumps({'tool': item})}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
