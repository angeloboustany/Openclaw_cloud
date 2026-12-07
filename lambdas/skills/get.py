"""GET /v1/skills/{id} - get skill definition."""
import json
import os
import boto3

SKILLS_TABLE = os.environ.get('SKILLS_TABLE', 'agartha-skills')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        skill_id = (event.get('pathParameters') or {}).get('id')
        if not skill_id:
            return _error(400, 'skill id is required')

        params = event.get('queryStringParameters') or {}
        version = params.get('version')

        table = _get_dynamodb().Table(SKILLS_TABLE)
        if version:
            response = table.get_item(Key={
                'skill_pk': f'SKILL#{skill_id}',
                'version_sk': f'VERSION#{version}'
            })
            item = response.get('Item')
        else:
            response = table.query(
                KeyConditionExpression='skill_pk = :pk',
                ExpressionAttributeValues={':pk': f'SKILL#{skill_id}'},
                ScanIndexForward=False,
                Limit=1
            )
            items = response.get('Items', [])
            item = items[0] if items else None

        if not item:
            return _error(404, 'Skill not found')

        # Add deprecation warning if applicable
        result = {'skill': item}
        if item.get('status') == 'deprecated':
            result['warning'] = f"Skill {skill_id} version {item.get('version')} is deprecated"
        elif item.get('status') == 'degraded':
            result['warning'] = f"Skill {skill_id} is degraded; a dependency may be deactivated"

        return {'statusCode': 200, 'body': json.dumps(result)}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
