"""PATCH /v1/conditions/{id} - update, enable/disable, or mute a condition."""
import json
import os
from datetime import datetime, timezone, timedelta
from lambdas.shared.dynamo_client import get_item, update_item

CONDITIONS_TABLE = os.environ.get('CONDITIONS_TABLE', 'agartha-alert-conditions')
MIN_MUTE_MINUTES = 5
MAX_MUTE_DAYS = 7


def handler(event, context):
    try:
        user_id = _get_user_id(event)
        condition_id = (event.get('pathParameters') or {}).get('id')
        if not condition_id:
            return _error(400, 'condition id is required')

        pk = f'COND#{user_id}#{condition_id}'
        if not get_item(CONDITIONS_TABLE, {'condition_pk': pk, 'sk': 'METADATA'}):
            return _error(404, 'Condition not found')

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

        if 'mute_minutes' in body:
            mute_min = int(body['mute_minutes'])
            if mute_min < MIN_MUTE_MINUTES:
                return _error(400, f'mute_minutes must be at least {MIN_MUTE_MINUTES}')
            if mute_min > MAX_MUTE_DAYS * 24 * 60:
                return _error(400, f'mute_minutes cannot exceed {MAX_MUTE_DAYS} days')
            muted_until = (datetime.now(timezone.utc) + timedelta(minutes=mute_min)).isoformat()
            updates.append('muted_until = :muted')
            values[':muted'] = muted_until

        if 'unmute' in body and body['unmute']:
            updates.append('muted_until = :null')
            values[':null'] = None

        if not updates:
            return _error(400, 'No valid fields to update')

        update_item(CONDITIONS_TABLE, {'condition_pk': pk, 'sk': 'METADATA'},
                    'SET ' + ', '.join(updates), values, names if names else None)
        return {'statusCode': 200, 'body': json.dumps({'updated': True})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
