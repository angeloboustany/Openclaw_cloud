"""POST /v1/skills - publish a new Skill version (immutable)."""
import json
import uuid
import os
import boto3
from datetime import datetime, timezone
from lambdas.shared.schema_validator import validate_schema

SKILLS_TABLE = os.environ.get('SKILLS_TABLE', 'agartha-skills')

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
        description = body.get('description', '').strip()
        input_schema = body.get('input_schema', {})
        output_schema = body.get('output_schema', {})
        impl = body.get('impl', {})
        tags = body.get('tags', [])

        if not name:
            return _error(400, 'name is required')
        if not version:
            return _error(400, 'version is required (semver format: major.minor.patch)')

        # Validate schemas
        if input_schema:
            valid, err = validate_schema(input_schema)
            if not valid:
                return _error(400, f'Invalid input_schema: {err}')
        if output_schema:
            valid, err = validate_schema(output_schema)
            if not valid:
                return _error(400, f'Invalid output_schema: {err}')

        skill_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        item = {
            'skill_pk': f'SKILL#{skill_id}',
            'version_sk': f'VERSION#{version}',
            'skill_id': skill_id,
            'name': name,
            'version': version,
            'description': description,
            'input_schema': input_schema,
            'output_schema': output_schema,
            'impl': impl,
            'tags': tags,
            'status': 'active',
            'created_at': now,
        }
        # Immutable; use put_item with condition to prevent overwrite
        table = _get_dynamodb().Table(SKILLS_TABLE)
        table.put_item(
            Item=item,
            ConditionExpression='attribute_not_exists(skill_pk)'
        )

        return {'statusCode': 201, 'body': json.dumps({'skill_id': skill_id, 'name': name, 'version': version})}
    except Exception as e:
        if 'ConditionalCheckFailedException' in str(e):
            return _error(409, 'Skill version already exists; create a new version')
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
