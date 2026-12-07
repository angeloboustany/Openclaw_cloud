"""GET /v1/tools - list tools with optional name/tag filter."""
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
        params = event.get('queryStringParameters') or {}
        name_filter = params.get('name', '').lower()
        tag_filter = params.get('tag', '').lower()

        table = _get_dynamodb().Table(TOOLS_TABLE)
        response = table.scan(
            FilterExpression='active = :t AND begins_with(version_sk, :v)',
            ExpressionAttributeValues={':t': True, ':v': 'VERSION#'}
        )
        items = response.get('Items', [])

        # Apply filters
        if name_filter:
            items = [i for i in items if name_filter in i.get('name', '').lower()]
        if tag_filter:
            items = [i for i in items if tag_filter in [t.lower() for t in i.get('tags', [])]]

        # Never return credentials in plaintext
        safe_items = [_mask_credentials(i) for i in items]

        return {'statusCode': 200, 'body': json.dumps({'tools': safe_items, 'count': len(safe_items)})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}


def _mask_credentials(item: dict) -> dict:
    """Ensure auth credentials are never returned in plaintext."""
    safe = dict(item)
    if 'auth_config' in safe:
        auth = dict(safe['auth_config'])
        for key in ('value', 'token', 'secret', 'password', 'client_secret'):
            if key in auth:
                auth[key] = '[REDACTED]'
        safe['auth_config'] = auth
    return safe
