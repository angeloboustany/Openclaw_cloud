"""GET /v1/skills - list skills with optional tag/name/keyword filter."""
import json
import os
import boto3

SKILLS_TABLE = os.environ.get('SKILLS_TABLE', 'agartha-skills')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        params = event.get('queryStringParameters') or {}
        tag_filter = params.get('tag', '').lower()
        name_filter = params.get('name', '').lower()
        keyword = params.get('keyword', '').lower()

        table = _get_dynamodb().Table(SKILLS_TABLE)
        response = table.scan(
            FilterExpression="begins_with(version_sk, :v) AND #status <> :deleted",
            ExpressionAttributeValues={':v': 'VERSION#', ':deleted': 'deleted'},
            ExpressionAttributeNames={'#status': 'status'}
        )
        items = response.get('Items', [])

        if tag_filter:
            items = [i for i in items if tag_filter in [t.lower() for t in i.get('tags', [])]]
        if name_filter:
            items = [i for i in items if name_filter in i.get('name', '').lower()]
        if keyword:
            items = [i for i in items if keyword in i.get('description', '').lower()
                     or keyword in i.get('name', '').lower()]

        return {'statusCode': 200, 'body': json.dumps({'skills': items, 'count': len(items)})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
