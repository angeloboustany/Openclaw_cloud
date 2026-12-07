"""GET /v1/playbooks - list all playbooks."""
import json
import os
import boto3

PLAYBOOKS_TABLE = os.environ.get('PLAYBOOKS_TABLE', 'agartha-playbooks')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        table = _get_dynamodb().Table(PLAYBOOKS_TABLE)
        response = table.scan(
            FilterExpression='begins_with(version_sk, :v)',
            ExpressionAttributeValues={':v': 'VERSION#'}
        )
        return {'statusCode': 200, 'body': json.dumps({'playbooks': response.get('Items', [])})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
