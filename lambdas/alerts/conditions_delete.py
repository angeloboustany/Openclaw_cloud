"""DELETE /v1/conditions/{id} - delete an alert condition."""
import json
import os
from lambdas.shared.dynamo_client import get_item, delete_item

CONDITIONS_TABLE = os.environ.get('CONDITIONS_TABLE', 'agartha-alert-conditions')


def handler(event, context):
    try:
        user_id = _get_user_id(event)
        condition_id = (event.get('pathParameters') or {}).get('id')
        if not condition_id:
            return _error(400, 'condition id is required')
        pk = f'COND#{user_id}#{condition_id}'
        if not get_item(CONDITIONS_TABLE, {'condition_pk': pk, 'sk': 'METADATA'}):
            return _error(404, 'Condition not found')
        delete_item(CONDITIONS_TABLE, {'condition_pk': pk, 'sk': 'METADATA'})
        return {'statusCode': 204, 'body': ''}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
