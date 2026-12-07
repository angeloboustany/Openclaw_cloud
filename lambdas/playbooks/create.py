"""POST /v1/playbooks - create a new Playbook version (immutable)."""
import json
import uuid
import os
import boto3
from datetime import datetime, timezone

PLAYBOOKS_TABLE = os.environ.get('PLAYBOOKS_TABLE', 'agartha-playbooks')
VALID_ACTION_TYPES = {'tool', 'workflow', 'notification', 'human_review'}

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        name = body.get('name', '').strip()
        version = body.get('version', '1.0.0').strip()
        actions = body.get('actions', [])

        if not name:
            return _error(400, 'name is required')
        if not version:
            return _error(400, 'version is required')
        if not actions:
            return _error(400, 'actions list is required and must not be empty')

        # Validate actions
        for i, action in enumerate(actions):
            if action.get('type') not in VALID_ACTION_TYPES:
                return _error(400, f'Action {i}: type must be one of {", ".join(VALID_ACTION_TYPES)}')
            if not action.get('ref_id') and action.get('type') != 'notification':
                return _error(400, f'Action {i}: ref_id is required')

        user_id = _get_user_id(event)
        playbook_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        # Assign order to actions
        ordered_actions = [{'order': i + 1, **a} for i, a in enumerate(actions)]

        item = {
            'playbook_pk': f'PB#{user_id}#{playbook_id}',
            'version_sk': f'VERSION#{version}',
            'playbook_id': playbook_id,
            'user_id': user_id,
            'name': name,
            'version': version,
            'actions': ordered_actions,
            'deprecated': False,
            'created_at': now,
        }

        table = _get_dynamodb().Table(PLAYBOOKS_TABLE)
        table.put_item(
            Item=item,
            ConditionExpression='attribute_not_exists(playbook_pk)'
        )

        return {'statusCode': 201, 'body': json.dumps({'playbook_id': playbook_id, 'name': name, 'version': version})}
    except Exception as e:
        if 'ConditionalCheckFailedException' in str(e):
            return _error(409, 'Playbook version already exists; increment the version')
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
