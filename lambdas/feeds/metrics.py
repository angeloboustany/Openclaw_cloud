"""GET /v1/metrics/feeds - per-feed ingestion metrics."""
import json
import os
import boto3

TABLE = os.environ.get('FEEDS_TABLE', 'agartha-feeds')


def handler(event, context):
    try:
        table = boto3.resource('dynamodb').Table(TABLE)
        response = table.scan(
            FilterExpression='sk = :sk',
            ExpressionAttributeValues={':sk': 'METADATA'},
            ProjectionExpression='feed_id, #n, metrics, enabled',
            ExpressionAttributeNames={'#n': 'name'}
        )
        feeds = response.get('Items', [])
        result = []
        for feed in feeds:
            metrics = feed.get('metrics', {})
            received = int(metrics.get('received', 0))
            stored = int(metrics.get('stored', 0))
            discarded = int(metrics.get('discarded', 0))
            dedup = int(metrics.get('dedup_count', 0))
            result.append({
                'feed_id': feed.get('feed_id'),
                'name': feed.get('name'),
                'enabled': feed.get('enabled', False),
                'received': received,
                'stored': stored,
                'discarded': discarded,
                'dedup_count': dedup,
                'store_rate': round(stored / received, 3) if received > 0 else 0.0,
                'dedup_rate': round(dedup / received, 3) if received > 0 else 0.0,
            })
        return {'statusCode': 200, 'body': json.dumps({'feeds': result})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
