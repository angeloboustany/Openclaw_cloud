"""PATCH /v1/skills/{id}/deprecate - deprecate a skill version."""
import json
import os
import boto3
from datetime import datetime, timezone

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
            key = {'skill_pk': f'SKILL#{skill_id}', 'version_sk': f'VERSION#{version}'}
        else:
            response = table.query(
                KeyConditionExpression='skill_pk = :pk',
                ExpressionAttributeValues={':pk': f'SKILL#{skill_id}'},
                ScanIndexForward=False, Limit=1
            )
            items = response.get('Items', [])
            if not items:
                return _error(404, 'Skill not found')
            key = {'skill_pk': items[0]['skill_pk'], 'version_sk': items[0]['version_sk']}

        table.update_item(
            Key=key,
            UpdateExpression='SET #status = :deprecated, deprecated_at = :now',
            ExpressionAttributeNames={'#status': 'status'},
            ExpressionAttributeValues={
                ':deprecated': 'deprecated',
                ':now': datetime.now(timezone.utc).isoformat(),
            }
        )
        return {'statusCode': 200, 'body': json.dumps({
            'deprecated': True,
            'note': 'Skill will continue to execute until explicitly deactivated'
        })}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
