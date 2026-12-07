"""GET /v1/watches/{id}/history - last 100 triggered alerts for a watch."""
import json
import os
import boto3
from boto3.dynamodb.conditions import Key

WATCHES_TABLE = os.environ.get('WATCHES_TABLE', 'agartha-watches')


def handler(event, context):
    try:
        user_id = _get_user_id(event)
        watch_id = (event.get('pathParameters') or {}).get('id')
        if not watch_id:
            return _error(400, 'watch id is required')
        table = boto3.resource('dynamodb').Table(WATCHES_TABLE)
        response = table.query(
            KeyConditionExpression=(
                Key('watch_pk').eq(f'WATCH#{user_id}#{watch_id}') &
                Key('sk').begins_with('TRIGGER#')
            ),
            ScanIndexForward=False,
            Limit=100
        )
        return {'statusCode': 200, 'body': json.dumps({'history': response.get('Items', [])})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
