"""PATCH /v1/subscriptions/{id} - update or enable/disable a subscription."""
import json
import os
from lambdas.shared.dynamo_client import get_item, update_item
from lambdas.shared.keyword_parser import parse_expression

TABLE = os.environ.get('SUBSCRIPTIONS_TABLE', 'agartha-subscriptions')


def handler(event, context):
    try:
        user_id = _get_user_id(event)
        subscription_id = (event.get('pathParameters') or {}).get('id')
        if not subscription_id:
            return _error(400, 'subscription id is required')

        pk = f'SUB#{user_id}#{subscription_id}'
        existing = get_item(TABLE, {'subscription_pk': pk, 'sk': 'METADATA'})
        if not existing:
            return _error(404, 'Subscription not found')

        body = json.loads(event.get('body') or '{}')
        updates = []
        values = {}
        names = {}

        if 'enabled' in body:
            updates.append('#enabled = :enabled')
            names['#enabled'] = 'enabled'
            values[':enabled'] = bool(body['enabled'])

        if 'name' in body:
            updates.append('#name = :name')
            names['#name'] = 'name'
            values[':name'] = body['name']

        if 'keyword_expr' in body:
            try:
                parse_expression(body['keyword_expr'])
            except Exception as e:
                return _error(400, f'Invalid keyword_expr: {str(e)}')
            updates.append('keyword_expr = :kexpr')
            values[':kexpr'] = body['keyword_expr']

        if 'min_score' in body:
            score = float(body['min_score'])
            if not (0.0 <= score <= 1.0):
                return _error(400, 'min_score must be between 0.0 and 1.0')
            updates.append('min_score = :score')
            values[':score'] = str(score)

        if 'entity_filters' in body:
            updates.append('entity_filters = :ef')
            values[':ef'] = body['entity_filters']

        if not updates:
            return _error(400, 'No valid fields to update')

        result = update_item(
            TABLE,
            {'subscription_pk': pk, 'sk': 'METADATA'},
            'SET ' + ', '.join(updates),
            values,
            names if names else None
        )
        return {'statusCode': 200, 'body': json.dumps({'updated': True})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
