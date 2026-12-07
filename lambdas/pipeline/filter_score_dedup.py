"""
Filter / Score / Dedup Lambda - SQS-triggered.
Evaluates each incoming intel item against active subscriptions,
scores relevance, deduplicates, and forwards passing items to the next stage.
"""
import json
import os
import boto3
from datetime import datetime, timezone, timedelta
from lambdas.shared.dynamo_client import get_item, put_item, update_item
from lambdas.shared.keyword_parser import evaluate as kw_evaluate

FEEDS_TABLE = os.environ.get('FEEDS_TABLE', 'agartha-feeds')
SUBSCRIPTIONS_TABLE = os.environ.get('SUBSCRIPTIONS_TABLE', 'agartha-subscriptions')
DEDUP_TABLE = os.environ.get('DEDUP_TABLE', 'agartha-intel-items')
S3_WRITER_QUEUE_URL = os.environ.get('S3_WRITER_QUEUE_URL', '')
DEDUP_WINDOW_HOURS = int(os.environ.get('DEDUP_WINDOW_HOURS', '24'))
DEFAULT_RELEVANCE_THRESHOLD = float(os.environ.get('RELEVANCE_THRESHOLD', '0.4'))

sqs = None
dynamodb = None

def _get_sqs():
    global sqs
    if sqs is None:
        sqs = boto3.client('sqs')
    return sqs

def _get_dynamodb():
    global dynamodb
    if dynamodb is None:
        dynamodb = boto3.resource('dynamodb')
    return dynamodb


def handler(event, context):
    results = {'processed': 0, 'passed': 0, 'discarded': 0, 'deduped': 0}

    for record in event.get('Records', []):
        try:
            item_data = json.loads(record['body'])
            outcome = _process_item(item_data)
            results['processed'] += 1
            results[outcome] += 1
        except Exception as e:
            print(f'Error processing record: {e}')

    print(f'Filter results: {results}')
    return results


def _process_item(item_data: dict) -> str:
    """Process a single item. Returns 'passed', 'discarded', or 'deduped'."""
    feed_id = item_data.get('feed_id', '')
    content_hash = item_data.get('content_hash', '')
    source_url = item_data.get('source_url', '')

    # Step 1: Deduplication check
    dedup_key = f'{content_hash}:{source_url}'
    if _is_duplicate(feed_id, dedup_key):
        _increment_feed_metric(feed_id, 'dedup_count')
        return 'deduped'

    # Step 2: Load active subscriptions
    subscriptions = _load_active_subscriptions()

    # Step 3: Score relevance
    text = f"{item_data.get('title', '')} {item_data.get('body', '')}"
    score, matched_subs = _score_item(text, subscriptions)

    # Step 4: Filter decision
    threshold = DEFAULT_RELEVANCE_THRESHOLD
    if score < threshold and not matched_subs:
        _increment_feed_metric(feed_id, 'discarded')
        return 'discarded'

    # Step 5: Record dedup fingerprint
    _record_dedup(feed_id, dedup_key)

    # Step 6: Enrich item and forward to S3 Writer queue
    item_data['relevance_score'] = score
    item_data['matched_subs'] = matched_subs
    item_data['filter_passed_at'] = datetime.now(timezone.utc).isoformat()

    _get_sqs().send_message(
        QueueUrl=S3_WRITER_QUEUE_URL,
        MessageBody=json.dumps(item_data),
        MessageGroupId=feed_id,
        MessageDeduplicationId=f'filtered-{content_hash}',
    )

    _increment_feed_metric(feed_id, 'stored')
    return 'passed'


def _is_duplicate(feed_id: str, dedup_key: str) -> bool:
    """Check if this item was seen within the dedup window."""
    import hashlib
    key_hash = hashlib.sha256(dedup_key.encode()).hexdigest()[:32]
    pk = f'DEDUP#{feed_id}#{key_hash}'
    existing = get_item(DEDUP_TABLE, {'item_pk': pk, 'sk': 'DEDUP'})
    if not existing:
        return False
    # Check if within dedup window
    seen_at_str = existing.get('seen_at', '')
    if not seen_at_str:
        return False
    seen_at = datetime.fromisoformat(seen_at_str)
    window = timedelta(hours=DEDUP_WINDOW_HOURS)
    return datetime.now(timezone.utc) - seen_at < window


def _record_dedup(feed_id: str, dedup_key: str):
    """Record this item's fingerprint for dedup tracking."""
    import hashlib
    key_hash = hashlib.sha256(dedup_key.encode()).hexdigest()[:32]
    pk = f'DEDUP#{feed_id}#{key_hash}'
    now = datetime.now(timezone.utc)
    ttl = int((now + timedelta(hours=DEDUP_WINDOW_HOURS)).timestamp())
    put_item(DEDUP_TABLE, {
        'item_pk': pk,
        'sk': 'DEDUP',
        'seen_at': now.isoformat(),
        'ttl': ttl,
    })


def _load_active_subscriptions() -> list:
    """Load all enabled subscriptions from DynamoDB."""
    table = _get_dynamodb().Table(SUBSCRIPTIONS_TABLE)
    response = table.scan(
        FilterExpression='enabled = :t AND sk = :sk',
        ExpressionAttributeValues={':t': True, ':sk': 'METADATA'}
    )
    return response.get('Items', [])


def _score_item(text: str, subscriptions: list) -> tuple:
    """
    Score an item's relevance against active subscriptions.
    Returns (score: float, matched_sub_ids: list).
    Score is based on keyword match density across all subscriptions.
    """
    if not subscriptions:
        return 0.0, []

    matched_subs = []
    total_score = 0.0

    for sub in subscriptions:
        expr = sub.get('keyword_expr', '')
        sub_id = sub.get('subscription_id', '')
        min_score = float(sub.get('min_score', DEFAULT_RELEVANCE_THRESHOLD))

        if not expr:
            continue

        try:
            matches = kw_evaluate(expr, text)
            if matches:
                matched_subs.append(sub_id)
                # Score contribution: keyword density
                keywords = _extract_keywords(expr)
                if keywords:
                    hits = sum(1 for kw in keywords if kw.lower() in text.lower())
                    density = hits / len(keywords)
                    total_score = max(total_score, density)
        except Exception as e:
            print(f'Error evaluating subscription {sub_id}: {e}')

    # Normalize score to [0.0, 1.0]
    final_score = min(1.0, max(0.0, total_score))
    return final_score, matched_subs


def _extract_keywords(expr: str) -> list:
    """Extract plain keywords from a boolean expression (strip operators)."""
    import re
    tokens = re.findall(r'\b(?!AND\b|OR\b|NOT\b)[a-zA-Z0-9_\-]+\b', expr, re.IGNORECASE)
    return [t for t in tokens if len(t) > 1]


def _increment_feed_metric(feed_id: str, metric: str):
    """Increment a feed metric counter."""
    try:
        table = _get_dynamodb().Table(FEEDS_TABLE)
        table.update_item(
            Key={'feed_pk': f'FEED#{feed_id}', 'sk': 'METADATA'},
            UpdateExpression='ADD metrics.#m :one',
            ExpressionAttributeNames={'#m': metric},
            ExpressionAttributeValues={':one': 1}
        )
    except Exception as e:
        print(f'Error incrementing metric {metric} for feed {feed_id}: {e}')
