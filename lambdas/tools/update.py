"""PATCH /v1/tools/{id} - update tool, increment version monotonically."""
import json
import os
import uuid
import boto3
from datetime import datetime, timezone
from lambdas.shared.schema_validator import validate_schema

TOOLS_TABLE = os.environ.get('TOOLS_TABLE', 'agartha-tools')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        tool_id = (event.get('pathParameters') or {}).get('id')
        if not tool_id:
            return _error(400, 'tool id is required')

        table = _get_dynamodb().Table(TOOLS_TABLE)
        response = table.query(
            KeyConditionExpression='tool_pk = :pk',
            ExpressionAttributeValues={':pk': f'TOOL#{tool_id}'},
            ScanIndexForward=False,
            Limit=1
        )
        if not response.get('Items'):
            return _error(404, 'Tool not found')

        current = response['Items'][0]
        current_version = int(current.get('version', 1))
        new_version = current_version + 1

        body = json.loads(event.get('body') or '{}')

        if 'schema' in body:
            valid, err = validate_schema(body['schema'])
            if not valid:
                return _error(400, f'Invalid schema: {err}')

        now = datetime.now(timezone.utc).isoformat()
        new_item = {
            **current,
            'version_sk': f'VERSION#{new_version}',
            'version': new_version,
            'updated_at': now,
        }
        # Apply updates
        for field in ('name', 'base_url', 'auth_scheme', 'schema', 'tags'):
            if field in body:
                new_item[field] = body[field]

        table.put_item(Item=new_item)
        return {'statusCode': 200, 'body': json.dumps({'tool_id': tool_id, 'new_version': new_version})}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
