"""DELETE /v1/watches/{id} - delete a watch."""
import json
import os
from lambdas.shared.dynamo_client import get_item, delete_item

WATCHES_TABLE = os.environ.get('WATCHES_TABLE', 'agartha-watches')


def handler(event, context):
    try:
        user_id = _get_user_id(event)
        watch_id = (event.get('pathParameters') or {}).get('id')
        if not watch_id:
            return _error(400, 'watch id is required')
        pk = f'WATCH#{user_id}#{watch_id}'
        if not get_item(WATCHES_TABLE, {'watch_pk': pk, 'sk': 'METADATA'}):
            return _error(404, 'Watch not found')
        delete_item(WATCHES_TABLE, {'watch_pk': pk, 'sk': 'METADATA'})
        return {'statusCode': 204, 'body': ''}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
