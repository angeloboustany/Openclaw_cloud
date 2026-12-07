"""GET /v1/modules - list all modules and their status."""
import json
import os
import boto3

MODULE_TABLE = os.environ.get('MODULE_TABLE', 'agartha-module-registry')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        table = _get_dynamodb().Table(MODULE_TABLE)
        response = table.scan(
            FilterExpression='sk = :sk',
            ExpressionAttributeValues={':sk': 'METADATA'}
        )
        return {'statusCode': 200, 'body': json.dumps({'modules': response.get('Items', [])})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
