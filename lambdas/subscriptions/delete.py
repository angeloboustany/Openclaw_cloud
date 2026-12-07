"""DELETE /v1/subscriptions/{id} - delete a subscription."""
import json
import os
from lambdas.shared.dynamo_client import get_item, delete_item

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

        delete_item(TABLE, {'subscription_pk': pk, 'sk': 'METADATA'})
        return {'statusCode': 204, 'body': ''}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
