"""GET /v1/intel/{item_id} - intel item detail including Event node reference."""
import json
import os
import boto3

INTEL_TABLE = os.environ.get('INTEL_ITEMS_TABLE', 'agartha-intel-items')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        item_id = (event.get('pathParameters') or {}).get('id')
        if not item_id:
            return _error(400, 'item id is required')

        table = _get_dynamodb().Table(INTEL_TABLE)
        response = table.scan(
            FilterExpression='item_id = :id AND sk = :sk',
            ExpressionAttributeValues={':id': item_id, ':sk': 'METADATA'},
            Limit=1
        )
        items = response.get('Items', [])
        if not items:
            return _error(404, 'Intel item not found')

        return {'statusCode': 200, 'body': json.dumps({'item': items[0]})}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
