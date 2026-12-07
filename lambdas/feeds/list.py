"""GET /v1/feeds - list all registered feeds."""
import json
import os
import boto3
from boto3.dynamodb.conditions import Key

TABLE = os.environ.get('FEEDS_TABLE', 'agartha-feeds')


def handler(event, context):
    try:
        table = boto3.resource('dynamodb').Table(TABLE)
        # Scan for all feeds (small table for a solo operator)
        response = table.scan(
            FilterExpression='sk = :sk',
            ExpressionAttributeValues={':sk': 'METADATA'}
        )
        items = response.get('Items', [])
        return {'statusCode': 200, 'body': json.dumps({'feeds': items, 'count': len(items)})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
