"""PATCH /v1/watches/{id} - enable/disable a watch."""
import json
import os
from lambdas.shared.dynamo_client import get_item, update_item

WATCHES_TABLE = os.environ.get('WATCHES_TABLE', 'agartha-watches')


def handler(event, context):
    try:
        user_id = _get_user_id(event)
        watch_id = (event.get('pathParameters') or {}).get('id')
        if not watch_id:
            return _error(400, 'watch id is required')

        pk = f'WATCH#{user_id}#{watch_id}'
        existing = get_item(WATCHES_TABLE, {'watch_pk': pk, 'sk': 'METADATA'})
        if not existing:
            return _error(404, 'Watch not found')

        body = json.loads(event.get('body') or '{}')
        updates, values, names = [], {}, {}

        if 'enabled' in body:
            updates.append('#enabled = :enabled')
            names['#enabled'] = 'enabled'
            values[':enabled'] = bool(body['enabled'])
        if 'name' in body:
            updates.append('#name = :name')
            names['#name'] = 'name'
            values[':name'] = body['name']
        if 'condition' in body:
            updates.append('condition = :cond')
            values[':cond'] = body['condition']

        if not updates:
            return _error(400, 'No valid fields to update')

        update_item(WATCHES_TABLE, {'watch_pk': pk, 'sk': 'METADATA'},
                    'SET ' + ', '.join(updates), values, names if names else None)
        return {'statusCode': 200, 'body': json.dumps({'updated': True})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
