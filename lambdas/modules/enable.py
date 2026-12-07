"""PATCH /v1/modules/{name}/enable - enable a module and activate its tools/skills."""
import json
import os
import boto3
from datetime import datetime, timezone

MODULE_TABLE = os.environ.get('MODULE_TABLE', 'agartha-module-registry')
TOOLS_TABLE = os.environ.get('TOOLS_TABLE', 'agartha-tools')
SKILLS_TABLE = os.environ.get('SKILLS_TABLE', 'agartha-skills')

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

        table = _get_dynamodb().Table(MODULE_TABLE)
        response = table.get_item(Key={'module_pk': f'MODULE#{name}', 'sk': 'METADATA'})
        module = response.get('Item')
        if not module:
            return _error(404, f'Module {name} not found')

        now = datetime.now(timezone.utc).isoformat()
        table.update_item(
            Key={'module_pk': f'MODULE#{name}', 'sk': 'METADATA'},
            UpdateExpression='SET enabled = :t, enabled_at = :now',
            ExpressionAttributeValues={':t': True, ':now': now}
        )

        # Activate tools and skills
        _set_tools_active(module.get('tools', []), True)
        _set_skills_active(module.get('skills', []), True)

        return {'statusCode': 200, 'body': json.dumps({'enabled': True, 'name': name})}
    except Exception as e:
        return _error(500, str(e))


def _set_tools_active(tool_ids: list, active: bool):
    table = _get_dynamodb().Table(TOOLS_TABLE)
    for tool_id in tool_ids:
        try:
            table.update_item(
                Key={'tool_pk': f'TOOL#{tool_id}', 'version_sk': 'VERSION#1'},
                UpdateExpression='SET active = :a',
                ExpressionAttributeValues={':a': active}
            )
        except Exception as e:
            print(f'Error updating tool {tool_id}: {e}')


def _set_skills_active(skill_ids: list, active: bool):
    table = _get_dynamodb().Table(SKILLS_TABLE)
    status = 'active' if active else 'inactive'
    for skill_id in skill_ids:
        try:
            table.update_item(
                Key={'skill_pk': f'SKILL#{skill_id}', 'version_sk': 'VERSION#1.0.0'},
                UpdateExpression='SET #status = :s',
                ExpressionAttributeNames={'#status': 'status'},
                ExpressionAttributeValues={':s': status}
            )
        except Exception as e:
            print(f'Error updating skill {skill_id}: {e}')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
