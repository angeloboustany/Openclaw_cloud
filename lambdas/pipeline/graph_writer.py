"""
Graph Writer Lambda - SQS-triggered.
Commits resolved nodes/edges to Neptune, writes Intel_Item to DynamoDB,
publishes graph.written event to EventBridge for Watch evaluation.
"""
import json
import os
import uuid
from datetime import datetime, timezone, timedelta
from lambdas.shared.dynamo_client import put_item, update_item

INTEL_ITEMS_TABLE = os.environ.get('INTEL_ITEMS_TABLE', 'agartha-intel-items')
EVENTBRIDGE_BUS = os.environ.get('EVENTBRIDGE_BUS', 'agartha-pipeline')
RETENTION_DAYS = int(os.environ.get('RETENTION_DAYS', '90'))

import boto3
events = None
dynamodb = None

def _get_events():
    global events
    if events is None:
        events = boto3.client('events')
    return events

def _get_dynamodb():
    global dynamodb
    if dynamodb is None:
        dynamodb = boto3.resource('dynamodb')
    return dynamodb


def handler(event, context):
    results = {'processed': 0, 'written': 0, 'errors': 0}

    for record in event.get('Records', []):
        try:
            payload = json.loads(record['body'])
            item_data = payload['item']
            resolved_node_ids = payload.get('resolved_node_ids', [])

            _write_intel_item(item_data, resolved_node_ids)
            _publish_graph_written_event(item_data, resolved_node_ids)

            results['processed'] += 1
            results['written'] += 1

        except Exception as e:
            print(f'Graph Writer error: {e}')
            results['errors'] += 1
            raise  # Re-raise so SQS retries; do not acknowledge as stored

    return results


def _write_intel_item(item_data: dict, resolved_node_ids: list):
    """Write the Intel_Item record to DynamoDB."""
    feed_id = item_data.get('feed_id', 'unknown')
    content_hash = item_data.get('content_hash', str(uuid.uuid4()))
    item_id = item_data.get('item_id', str(uuid.uuid4()))
    now = datetime.now(timezone.utc)
    retained_until = (now + timedelta(days=RETENTION_DAYS)).isoformat()

    record = {
        'item_pk': f'ITEM#{feed_id}#{content_hash}',
        'sk': 'METADATA',
        'item_id': item_id,
        'feed_id': feed_id,
        'source_url': item_data.get('source_url', ''),
        'content_hash': content_hash,
        'title': item_data.get('title', ''),
        'summary': item_data.get('body', '')[:500],  # Store first 500 chars as summary
        'ingested_at': now.isoformat(),
        'relevance_score': str(item_data.get('relevance_score', 0.0)),
        'matched_subs': item_data.get('matched_subs', []),
        'entity_ids': resolved_node_ids,
        's3_key': item_data.get('s3_key', ''),
        'retained_until': retained_until,
    }
    put_item(INTEL_ITEMS_TABLE, record)


def _publish_graph_written_event(item_data: dict, resolved_node_ids: list):
    """Publish graph.written event to EventBridge for Watch evaluation."""
    event_detail = {
        'item_id': item_data.get('item_id', ''),
        'feed_id': item_data.get('feed_id', ''),
        'source_url': item_data.get('source_url', ''),
        'touched_node_ids': resolved_node_ids,
        'matched_subs': item_data.get('matched_subs', []),
        'relevance_score': item_data.get('relevance_score', 0.0),
        'written_at': datetime.now(timezone.utc).isoformat(),
    }

    _get_events().put_events(Entries=[{
        'Source': 'agartha.pipeline',
        'DetailType': 'graph.written',
        'Detail': json.dumps(event_detail),
        'EventBusName': EVENTBRIDGE_BUS,
    }])
