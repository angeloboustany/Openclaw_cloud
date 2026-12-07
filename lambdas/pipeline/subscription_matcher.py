"""
Subscription Matcher Lambda - triggered by EventBridge graph.written event.
Evaluates all active subscriptions against the new intel item,
records matches, and publishes subscription.matched events.
"""
import json
import os
import boto3
from datetime import datetime, timezone
from lambdas.shared.dynamo_client import update_item
from lambdas.shared.keyword_parser import evaluate as kw_evaluate

SUBSCRIPTIONS_TABLE = os.environ.get('SUBSCRIPTIONS_TABLE', 'agartha-subscriptions')
INTEL_ITEMS_TABLE = os.environ.get('INTEL_ITEMS_TABLE', 'agartha-intel-items')
EVENTBRIDGE_BUS = os.environ.get('EVENTBRIDGE_BUS', 'agartha-pipeline')

events = boto3.client('events')
dynamodb = boto3.resource('dynamodb')


def handler(event, context):
    """Process graph.written EventBridge events."""
    detail = event.get('detail', {})
    item_id = detail.get('item_id', '')
    feed_id = detail.get('feed_id', '')
    source_url = detail.get('source_url', '')
    matched_subs = detail.get('matched_subs', [])  # Already matched by filter stage
    relevance_score = float(detail.get('relevance_score', 0.0))

    if not matched_subs:
        return {'matched': 0}

    # Publish subscription.matched event for each matched subscription
    entries = []
    now = datetime.now(timezone.utc).isoformat()

    for sub_id in matched_subs:
        entries.append({
            'Source': 'agartha.pipeline',
            'DetailType': 'subscription.matched',
            'Detail': json.dumps({
                'subscription_id': sub_id,
                'item_id': item_id,
                'feed_id': feed_id,
                'source_url': source_url,
                'relevance_score': relevance_score,
                'matched_at': now,
            }),
            'EventBusName': EVENTBRIDGE_BUS,
        })

        # Record match in subscription history
        _record_match(sub_id, item_id, relevance_score, now)
        # Increment match counter
        _increment_match_count(sub_id)

    if entries:
        # EventBridge allows max 10 entries per call
        for i in range(0, len(entries), 10):
            events.put_events(Entries=entries[i:i+10])

    return {'matched': len(matched_subs)}


def _record_match(sub_id: str, item_id: str, score: float, now: str):
    """Record a subscription match in the history."""
    try:
        table = dynamodb.Table(SUBSCRIPTIONS_TABLE)
        # Use a sort key with timestamp for history ordering
        ts = now.replace(':', '').replace('-', '').replace('.', '')[:15]
        table.put_item(Item={
            'subscription_pk': f'SUB#default-user#{sub_id}',
            'sk': f'MATCH#{ts}#{item_id[:8]}',
            'item_id': item_id,
            'subscription_id': sub_id,
            'relevance_score': str(score),
            'matched_at': now,
        })
    except Exception as e:
        print(f'Error recording match for sub {sub_id}: {e}')


def _increment_match_count(sub_id: str):
    """Increment the match_count on the subscription record."""
    try:
        table = dynamodb.Table(SUBSCRIPTIONS_TABLE)
        table.update_item(
            Key={'subscription_pk': f'SUB#default-user#{sub_id}', 'sk': 'METADATA'},
            UpdateExpression='ADD match_count :one',
            ExpressionAttributeValues={':one': 1}
        )
    except Exception as e:
        print(f'Error incrementing match count for sub {sub_id}: {e}')
