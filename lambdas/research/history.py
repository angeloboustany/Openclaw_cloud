"""GET /v1/research/history - last 100 research queries."""
import json
import os
import boto3
from boto3.dynamodb.conditions import Key

RESEARCH_TABLE = os.environ.get('RESEARCH_TABLE', 'agartha-module-registry')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        table = _get_dynamodb().Table(RESEARCH_TABLE)
        response = table.query(
            KeyConditionExpression=Key('module_pk').eq('RESEARCH#history'),
            ScanIndexForward=False,
            Limit=100
        )
        return {'statusCode': 200, 'body': json.dumps({'history': response.get('Items', [])})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
