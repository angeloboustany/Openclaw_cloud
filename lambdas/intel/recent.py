"""GET /v1/intel/recent - recent intel items by topic/subscription/since/limit."""
import json
import os
import boto3
from datetime import datetime, timezone, timedelta

INTEL_TABLE = os.environ.get('INTEL_ITEMS_TABLE', 'agartha-intel-items')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        params = event.get('queryStringParameters') or {}
        topic = params.get('topic', '').lower()
        since = params.get('since')
        limit = min(int(params.get('limit', 20)), 100)

        # Default since = last 24 hours
        if not since:
            since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()

        table = _get_dynamodb().Table(INTEL_TABLE)
        response = table.scan(
            FilterExpression='sk = :sk AND ingested_at >= :since',
            ExpressionAttributeValues={':sk': 'METADATA', ':since': since},
            Limit=limit * 3  # Over-fetch to allow filtering
        )
        items = response.get('Items', [])

        # Filter by topic if specified
        if topic:
            items = [i for i in items
                     if topic in i.get('title', '').lower()
                     or topic in i.get('summary', '').lower()]

        # Sort by ingested_at descending
        items.sort(key=lambda x: x.get('ingested_at', ''), reverse=True)
        items = items[:limit]

        return {'statusCode': 200, 'body': json.dumps({
            'items': items,
            'count': len(items),
            'since': since,
        })}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
