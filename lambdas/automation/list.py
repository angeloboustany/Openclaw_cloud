"""GET /v1/workflows - list all workflows."""
import json
import os
import boto3

WORKFLOWS_TABLE = os.environ.get('WORKFLOWS_TABLE', 'agartha-module-registry')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        table = _get_dynamodb().Table(WORKFLOWS_TABLE)
        response = table.scan(
            FilterExpression='begins_with(module_pk, :prefix) AND sk = :sk',
            ExpressionAttributeValues={':prefix': 'WORKFLOW#', ':sk': 'METADATA'}
        )
        return {'statusCode': 200, 'body': json.dumps({'workflows': response.get('Items', [])})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
