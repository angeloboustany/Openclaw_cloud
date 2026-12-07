"""POST /v1/subscriptions - create a new subscription."""
import json
import uuid
import os
from datetime import datetime, timezone
from lambdas.shared.dynamo_client import put_item
from lambdas.shared.keyword_parser import parse_expression

TABLE = os.environ.get('SUBSCRIPTIONS_TABLE', 'agartha-subscriptions')


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        name = body.get('name', '').strip()
        keyword_expr = body.get('keyword_expr', '').strip()
        entity_filters = body.get('entity_filters', [])
        min_score = float(body.get('min_score', 0.4))

        if not name:
            return _error(400, 'name is required')
        if not keyword_expr:
            return _error(400, 'keyword_expr is required')
        if not (0.0 <= min_score <= 1.0):
            return _error(400, 'min_score must be between 0.0 and 1.0')

        # Validate the boolean expression parses without error
        try:
            parse_expression(keyword_expr)
        except Exception as e:
            return _error(400, f'Invalid keyword_expr: {str(e)}')

        user_id = _get_user_id(event)
        subscription_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        item = {
            'subscription_pk': f'SUB#{user_id}#{subscription_id}',
            'sk': 'METADATA',
            'subscription_id': subscription_id,
            'user_id': user_id,
            'name': name,
            'keyword_expr': keyword_expr,
            'entity_filters': entity_filters,
            'min_score': str(min_score),
            'enabled': True,
            'created_at': now,
            'match_count': 0,
        }
        put_item(TABLE, item)

        return {'statusCode': 201, 'body': json.dumps({'subscription_id': subscription_id, 'name': name})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
