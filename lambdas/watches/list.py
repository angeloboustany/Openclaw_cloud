"""GET /v1/watches - list all watches."""
import json
import os
import boto3

WATCHES_TABLE = os.environ.get('WATCHES_TABLE', 'agartha-watches')


def handler(event, context):
    try:
        table = boto3.resource('dynamodb').Table(WATCHES_TABLE)
        response = table.scan(
            FilterExpression='sk = :sk',
            ExpressionAttributeValues={':sk': 'METADATA'}
        )
        return {'statusCode': 200, 'body': json.dumps({'watches': response.get('Items', [])})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
