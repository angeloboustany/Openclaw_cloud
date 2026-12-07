"""PATCH /v1/alerts/{id}/ack - acknowledge an alert."""
import json
import os
from datetime import datetime, timezone
from lambdas.shared.dynamo_client import get_item, update_item

ALERTS_TABLE = os.environ.get('ALERTS_TABLE', 'agartha-alerts')


def handler(event, context):
    try:
        user_id = _get_user_id(event)
        alert_id = (event.get('pathParameters') or {}).get('id')
        if not alert_id:
            return _error(400, 'alert id is required')

        pk = f'ALERT#{user_id}#{alert_id}'
        if not get_item(ALERTS_TABLE, {'alert_pk': pk, 'sk': 'METADATA'}):
            return _error(404, 'Alert not found')

        now = datetime.now(timezone.utc).isoformat()
        update_item(
            ALERTS_TABLE,
            {'alert_pk': pk, 'sk': 'METADATA'},
            'SET #status = :acked, acknowledged_at = :now',
            {':acked': 'acknowledged', ':now': now},
            {'#status': 'status'}
        )
        return {'statusCode': 200, 'body': json.dumps({'acknowledged': True, 'acknowledged_at': now})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
