"""DELETE /v1/tools/{id} - soft-delete (mark inactive, retain for audit)."""
import json
import os
import boto3
from datetime import datetime, timezone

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

        item = response['Items'][0]
        # Soft delete: mark inactive, retain definition and history
        table.update_item(
            Key={'tool_pk': f'TOOL#{tool_id}', 'version_sk': item['version_sk']},
            UpdateExpression='SET active = :f, deleted_at = :now',
            ExpressionAttributeValues={
                ':f': False,
                ':now': datetime.now(timezone.utc).isoformat(),
            }
        )
        return {'statusCode': 200, 'body': json.dumps({'deleted': True, 'tool_id': tool_id,
                                                        'note': 'Tool deactivated. Definition retained for audit.'})}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
