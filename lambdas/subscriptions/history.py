"""GET /v1/subscriptions/{id}/history - last 200 matched items."""
import json
import os
import boto3
from boto3.dynamodb.conditions import Key

TABLE = os.environ.get('SUBSCRIPTIONS_TABLE', 'agartha-subscriptions')


def handler(event, context):
    try:
        user_id = _get_user_id(event)
        subscription_id = (event.get('pathParameters') or {}).get('id')
        if not subscription_id:
            return _error(400, 'subscription id is required')

        table = boto3.resource('dynamodb').Table(TABLE)
        response = table.query(
            KeyConditionExpression=(
                Key('subscription_pk').eq(f'SUB#{user_id}#{subscription_id}') &
                Key('sk').begins_with('MATCH#')
            ),
            ScanIndexForward=False,
            Limit=200
        )
        items = response.get('Items', [])
        return {'statusCode': 200, 'body': json.dumps({'history': items, 'count': len(items)})}
    except Exception as e:
        return _error(500, str(e))


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
