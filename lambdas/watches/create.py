"""POST /v1/watches - create a Watch on one or more Knowledge Graph nodes."""
import json
import uuid
import os
from datetime import datetime, timezone
from lambdas.shared.dynamo_client import put_item

WATCHES_TABLE = os.environ.get('WATCHES_TABLE', 'agartha-watches')
VALID_CONDITION_TYPES = {'relationship_type', 'co_entity', 'sentiment', 'action_type'}


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        name = body.get('name', '').strip()
        target_node_ids = body.get('target_node_ids', [])
        condition = body.get('condition')  # Optional
        channel = body.get('channel', 'in_app')

        if not name:
            return _error(400, 'name is required')
        if not target_node_ids or not isinstance(target_node_ids, list):
            return _error(400, 'target_node_ids must be a non-empty list')

        if condition:
            ctype = condition.get('type', '')
            if ctype not in VALID_CONDITION_TYPES:
                return _error(400, f'condition.type must be one of: {", ".join(VALID_CONDITION_TYPES)}')
            if not condition.get('value'):
                return _error(400, 'condition.value is required when condition is specified')

        user_id = _get_user_id(event)
        watch_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        item = {
            'watch_pk': f'WATCH#{user_id}#{watch_id}',
            'sk': 'METADATA',
            'watch_id': watch_id,
            'user_id': user_id,
            'name': name,
            'target_node_ids': target_node_ids,
            'condition': condition,
            'channel': channel,
            'enabled': True,
            'created_at': now,
            'last_triggered': None,
            'trigger_count': 0,
        }
        put_item(WATCHES_TABLE, item)

        return {'statusCode': 201, 'body': json.dumps({'watch_id': watch_id, 'name': name})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
