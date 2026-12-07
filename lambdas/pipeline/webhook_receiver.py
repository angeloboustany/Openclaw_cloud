"""
Webhook Receiver Lambda - API Gateway integration for POST /v1/feeds/{id}/ingest.
Receives push payloads from external sources and enqueues to SQS FIFO.
"""
import json
import os
import uuid
import boto3
from lambdas.shared.item_schema import NormalizedItem
from lambdas.shared.dynamo_client import get_item

FEEDS_TABLE = os.environ.get('FEEDS_TABLE', 'agartha-feeds')
INGESTION_QUEUE_URL = os.environ.get('INGESTION_QUEUE_URL', '')
sqs = boto3.client('sqs')


def handler(event, context):
    try:
        feed_id = (event.get('pathParameters') or {}).get('id')
        if not feed_id:
            return _error(400, 'feed id is required')

        # Validate feed exists and is a webhook type
        feed = get_item(FEEDS_TABLE, {'feed_pk': f'FEED#{feed_id}', 'sk': 'METADATA'})
        if not feed:
            return _error(404, 'Feed not found')
        if not feed.get('enabled', False):
            return _error(403, 'Feed is disabled')
        if feed.get('source_type') != 'webhook':
            return _error(400, 'Feed is not a webhook type')

        body = json.loads(event.get('body') or '{}')
        field_mapping = feed.get('field_mapping', {})

        # Support both single item and array payload
        if isinstance(body, list):
            raw_items = body
        else:
            items_key = field_mapping.get('items_array', 'items')
            raw_items = body.get(items_key, [body])

        enqueued = 0
        for raw in raw_items:
            try:
                item = NormalizedItem.from_rest_response(raw, feed_id, field_mapping)
                sqs.send_message(
                    QueueUrl=INGESTION_QUEUE_URL,
                    MessageBody=item.to_sqs_message(),
                    MessageGroupId=feed_id,
                    MessageDeduplicationId=item.content_hash or str(uuid.uuid4()),
                )
                enqueued += 1
            except Exception as e:
                print(f'Error processing webhook item: {e}')

        return {'statusCode': 200, 'body': json.dumps({'enqueued': enqueued})}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
