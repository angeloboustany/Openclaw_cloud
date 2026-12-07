"""GET /v1/conditions - list all alert conditions."""
import json
import os
import boto3

CONDITIONS_TABLE = os.environ.get('CONDITIONS_TABLE', 'agartha-alert-conditions')


def handler(event, context):
    try:
        table = boto3.resource('dynamodb').Table(CONDITIONS_TABLE)
        response = table.scan(
            FilterExpression='sk = :sk',
            ExpressionAttributeValues={':sk': 'METADATA'}
        )
        return {'statusCode': 200, 'body': json.dumps({'conditions': response.get('Items', [])})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
