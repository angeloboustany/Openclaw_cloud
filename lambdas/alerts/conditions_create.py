"""POST /v1/conditions - create an Alert_Condition."""
import json
import uuid
import os
from datetime import datetime, timezone
from lambdas.shared.dynamo_client import put_item

CONDITIONS_TABLE = os.environ.get('CONDITIONS_TABLE', 'agartha-alert-conditions')
VALID_OPERATORS = {'equals', 'not_equals', 'lt', 'gt', 'contains', 'regex'}
MIN_EVAL_FREQUENCY = 60
MAX_ACTIONS = 10


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        name = body.get('name', '').strip()
        target_field = body.get('target_field', '').strip()
        operator = body.get('operator', '').lower().strip()
        threshold = body.get('threshold', '')
        eval_frequency = int(body.get('eval_frequency', 300))
        actions = body.get('actions', [])
        default_playbook = body.get('default_playbook')

        if not name:
            return _error(400, 'name is required')
        if not target_field:
            return _error(400, 'target_field is required')
        if operator not in VALID_OPERATORS:
            return _error(400, f'operator must be one of: {", ".join(VALID_OPERATORS)}')
        if threshold == '':
            return _error(400, 'threshold is required')
        if eval_frequency < MIN_EVAL_FREQUENCY:
            return _error(400, f'eval_frequency must be at least {MIN_EVAL_FREQUENCY} seconds')
        if len(actions) > MAX_ACTIONS:
            return _error(400, f'maximum {MAX_ACTIONS} actions per condition')

        # Validate regex if operator is regex
        if operator == 'regex':
            import re
            try:
                re.compile(str(threshold))
            except re.error as e:
                return _error(400, f'Invalid regex pattern: {e}')

        user_id = _get_user_id(event)
        condition_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        item = {
            'condition_pk': f'COND#{user_id}#{condition_id}',
            'sk': 'METADATA',
            'condition_id': condition_id,
            'user_id': user_id,
            'name': name,
            'target_field': target_field,
            'operator': operator,
            'threshold': str(threshold),
            'eval_frequency': eval_frequency,
            'enabled': True,
            'muted_until': None,
            'actions': actions,
            'default_playbook': default_playbook,
            'created_at': now,
        }
        put_item(CONDITIONS_TABLE, item)

        return {'statusCode': 201, 'body': json.dumps({'condition_id': condition_id, 'name': name})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
