"""POST /v1/modules/register - register a module and propagate its tools/skills."""
import json
import os
import boto3
from datetime import datetime, timezone

MODULE_TABLE = os.environ.get('MODULE_TABLE', 'agartha-module-registry')
TOOLS_TABLE = os.environ.get('TOOLS_TABLE', 'agartha-tools')
SKILLS_TABLE = os.environ.get('SKILLS_TABLE', 'agartha-skills')
ALWAYS_ON_MODULES = {'intel-alert-engine'}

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
        version = body.get('version', '1.0.0')
        description = body.get('description', '')
        tools = body.get('tools', [])
        skills = body.get('skills', [])
        endpoints = body.get('endpoints', {})

        if not name:
            return _error(400, 'name is required')

        now = datetime.now(timezone.utc).isoformat()
        is_always_on = name.lower() in ALWAYS_ON_MODULES

        table = _get_dynamodb().Table(MODULE_TABLE)
        table.put_item(Item={
            'module_pk': f'MODULE#{name}',
            'sk': 'METADATA',
            'name': name,
            'version': version,
            'description': description,
            'enabled': True,  # Enabled on registration
            'always_on': is_always_on,
            'tools': tools,
            'skills': skills,
            'endpoints': endpoints,
            'registered_at': now,
        })

        # Propagate tool/skill registrations
        _propagate_tools(tools, name)
        _propagate_skills(skills, name)

        return {'statusCode': 200, 'body': json.dumps({'registered': True, 'name': name, 'version': version})}
    except Exception as e:
        return _error(500, str(e))


def _propagate_tools(tools: list, module_name: str):
    """Mark module tools as active in the tool registry."""
    if not tools:
        return
    table = _get_dynamodb().Table(TOOLS_TABLE)
    for tool_id in tools:
        try:
            table.update_item(
                Key={'tool_pk': f'TOOL#{tool_id}', 'version_sk': 'VERSION#1'},
                UpdateExpression='SET active = :t, module_name = :m',
                ExpressionAttributeValues={':t': True, ':m': module_name}
            )
        except Exception as e:
            print(f'Error activating tool {tool_id}: {e}')


def _propagate_skills(skills: list, module_name: str):
    """Mark module skills as active in the skill registry."""
    if not skills:
        return
    table = _get_dynamodb().Table(SKILLS_TABLE)
    for skill_id in skills:
        try:
            table.update_item(
                Key={'skill_pk': f'SKILL#{skill_id}', 'version_sk': 'VERSION#1.0.0'},
                UpdateExpression='SET #status = :active, module_name = :m',
                ExpressionAttributeNames={'#status': 'status'},
                ExpressionAttributeValues={':active': 'active', ':m': module_name}
            )
        except Exception as e:
            print(f'Error activating skill {skill_id}: {e}')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
