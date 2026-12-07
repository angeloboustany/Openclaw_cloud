"""GET /v1/pipeline/status - per-feed metrics, SQS queue depths, DLQ depth."""
import json
import os
import boto3

FEEDS_TABLE = os.environ.get('FEEDS_TABLE', 'agartha-feeds')
INGESTION_QUEUE_URL = os.environ.get('INGESTION_QUEUE_URL', '')
DLQ_URL = os.environ.get('INGESTION_DLQ_URL', '')

_dynamodb = None
_sqs = None

def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb

def _get_sqs():
    global _sqs
    if _sqs is None:
        _sqs = boto3.client('sqs')
    return _sqs


def handler(event, context):
    try:
        # Feed metrics from DynamoDB
        table = _get_dynamodb().Table(FEEDS_TABLE)
        response = table.scan(
            FilterExpression='sk = :sk',
            ExpressionAttributeValues={':sk': 'METADATA'},
            ProjectionExpression='feed_id, #n, metrics, enabled, source_type',
            ExpressionAttributeNames={'#n': 'name'}
        )
        feeds = response.get('Items', [])

        feed_stats = []
        for feed in feeds:
            metrics = feed.get('metrics', {})
            received = int(metrics.get('received', 0))
            stored = int(metrics.get('stored', 0))
            discarded = int(metrics.get('discarded', 0))
            dedup = int(metrics.get('dedup_count', 0))
            feed_stats.append({
                'feed_id': feed.get('feed_id'),
                'name': feed.get('name'),
                'enabled': feed.get('enabled', False),
                'source_type': feed.get('source_type'),
                'received': received,
                'stored': stored,
                'discarded': discarded,
                'dedup_count': dedup,
                'store_rate': round(stored / received, 3) if received > 0 else 0.0,
            })

        # SQS queue depths
        queue_depths = {}
        for name, url in [('ingestion', INGESTION_QUEUE_URL), ('dlq', DLQ_URL)]:
            if url:
                try:
                    attrs = _get_sqs().get_queue_attributes(
                        QueueUrl=url,
                        AttributeNames=['ApproximateNumberOfMessages',
                                        'ApproximateNumberOfMessagesNotVisible']
                    )['Attributes']
                    queue_depths[name] = {
                        'visible': int(attrs.get('ApproximateNumberOfMessages', 0)),
                        'in_flight': int(attrs.get('ApproximateNumberOfMessagesNotVisible', 0)),
                    }
                except Exception as e:
                    queue_depths[name] = {'error': str(e)}

        return {'statusCode': 200, 'body': json.dumps({
            'feeds': feed_stats,
            'queues': queue_depths,
            'total_feeds': len(feed_stats),
            'active_feeds': sum(1 for f in feed_stats if f.get('enabled')),
        })}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
