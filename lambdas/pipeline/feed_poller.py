"""
Feed Poller Lambda - triggered by EventBridge Scheduler.
Reads enabled RSS/Atom/REST feeds from DynamoDB and enqueues normalized items to SQS FIFO.
"""
import json
import os
import uuid
import boto3
import feedparser
import httpx
from datetime import datetime, timezone
from lambdas.shared.item_schema import NormalizedItem
from lambdas.shared.dynamo_client import get_item, update_item

FEEDS_TABLE = os.environ.get('FEEDS_TABLE', 'agartha-feeds')
INGESTION_QUEUE_URL = os.environ.get('INGESTION_QUEUE_URL', '')
sqs = boto3.client('sqs')
dynamodb = boto3.resource('dynamodb')


def handler(event, context):
    """Poll all enabled RSS/Atom/REST feeds and enqueue items."""
    feeds_table = dynamodb.Table(FEEDS_TABLE)

    # Scan for enabled non-webhook feeds
    response = feeds_table.scan(
        FilterExpression='enabled = :t AND source_type IN (:rss, :atom, :rest)',
        ExpressionAttributeValues={':t': True, ':rss': 'rss', ':atom': 'atom', ':rest': 'rest'}
    )
    feeds = response.get('Items', [])

    results = {'polled': 0, 'enqueued': 0, 'errors': 0}

    for feed in feeds:
        feed_id = feed.get('feed_id')
        source_type = feed.get('source_type')
        url = feed.get('url', '')
        field_mapping = feed.get('field_mapping', {})

        try:
            if source_type in ('rss', 'atom'):
                items = _poll_rss(feed_id, url)
            else:
                items = _poll_rest(feed_id, url, feed, field_mapping)

            for item in items:
                _enqueue(item, feed_id)
                results['enqueued'] += 1

            # Update received counter
            _increment_metric(feeds_table, f'FEED#{feed_id}', 'received', len(items))
            results['polled'] += 1

        except Exception as e:
            print(f'Error polling feed {feed_id}: {e}')
            results['errors'] += 1

    print(f'Poll complete: {results}')
    return results


def _poll_rss(feed_id: str, url: str) -> list:
    """Fetch and parse an RSS/Atom feed."""
    parsed = feedparser.parse(url)
    items = []
    for entry in parsed.entries:
        try:
            item = NormalizedItem.from_rss_entry(dict(entry), feed_id)
            items.append(item)
        except Exception as e:
            print(f'Error parsing RSS entry: {e}')
    return items


def _poll_rest(feed_id: str, url: str, feed: dict, field_mapping: dict) -> list:
    """Fetch a REST API feed."""
    auth_config = feed.get('auth_config', {})
    headers = {}

    auth_type = auth_config.get('type', 'none')
    if auth_type == 'api_key':
        key_header = auth_config.get('header', 'X-API-Key')
        headers[key_header] = auth_config.get('value', '')
    elif auth_type == 'bearer':
        headers['Authorization'] = f"Bearer {auth_config.get('token', '')}"

    response = httpx.get(url, headers=headers, timeout=15.0)
    response.raise_for_status()
    data = response.json()

    # Support both array response and object with items array
    if isinstance(data, list):
        raw_items = data
    else:
        items_key = field_mapping.get('items_array', 'items')
        raw_items = data.get(items_key, [data])

    items = []
    for raw in raw_items:
        try:
            item = NormalizedItem.from_rest_response(raw, feed_id, field_mapping)
            items.append(item)
        except Exception as e:
            print(f'Error normalizing REST item: {e}')
    return items


def _enqueue(item: NormalizedItem, feed_id: str):
    """Send a normalized item to the SQS FIFO ingestion queue."""
    sqs.send_message(
        QueueUrl=INGESTION_QUEUE_URL,
        MessageBody=item.to_sqs_message(),
        MessageGroupId=feed_id,
        MessageDeduplicationId=item.content_hash or str(uuid.uuid4()),
    )


def _increment_metric(table, pk: str, metric: str, count: int):
    """Increment a feed metric counter in DynamoDB."""
    try:
        table.update_item(
            Key={'feed_pk': pk, 'sk': 'METADATA'},
            UpdateExpression=f'ADD metrics.#m :count',
            ExpressionAttributeNames={'#m': metric},
            ExpressionAttributeValues={':count': count}
        )
    except Exception as e:
        print(f'Error updating metric {metric}: {e}')
