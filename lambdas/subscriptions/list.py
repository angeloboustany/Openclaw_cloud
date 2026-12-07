"""GET /v1/subscriptions - list all subscriptions for the user."""
import json
import os
import boto3
from boto3.dynamodb.conditions import Key

TABLE = os.environ.get('SUBSCRIPTIONS_TABLE', 'agartha-subscriptions')


def handler(event, context):
    try:
        user_id = _get_user_id(event)
        table = boto3.resource('dynamodb').Table(TABLE)
        response = table.query(
            KeyConditionExpression=Key('subscription_pk').begins_with(f'SUB#{user_id}#'),
            FilterExpression='sk = :sk',
            ExpressionAttributeValues={':sk': 'METADATA'}
        )
        items = response.get('Items', [])
        return {'statusCode': 200, 'body': json.dumps({'subscriptions': items})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')
