"""PATCH /v1/modules/{name}/disable - disable a module and deactivate its tools/skills."""
import json
import os
import boto3
from datetime import datetime, timezone

MODULE_TABLE = os.environ.get('MODULE_TABLE', 'agartha-module-registry')
ALWAYS_ON_MODULES = {'intel-alert-engine'}

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        name = (event.get('pathParameters') or {}).get('name')
        if not name:
            return _error(400, 'module name is required')

        if name.lower() in ALWAYS_ON_MODULES:
            return _error(403, f'Module {name} is always-on and cannot be disabled')

        table = _get_dynamodb().Table(MODULE_TABLE)
        response = table.get_item(Key={'module_pk': f'MODULE#{name}', 'sk': 'METADATA'})
        module = response.get('Item')
        if not module:
            return _error(404, f'Module {name} not found')

        now = datetime.now(timezone.utc).isoformat()
        table.update_item(
            Key={'module_pk': f'MODULE#{name}', 'sk': 'METADATA'},
            UpdateExpression='SET enabled = :f, disabled_at = :now',
            ExpressionAttributeValues={':f': False, ':now': now}
        )

        # Deactivate tools and skills
        from lambdas.modules.enable import _set_tools_active, _set_skills_active
        _set_tools_active(module.get('tools', []), False)
        _set_skills_active(module.get('skills', []), False)

        return {'statusCode': 200, 'body': json.dumps({'disabled': True, 'name': name})}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
