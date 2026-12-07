"""
Watch Evaluator Lambda - triggered by EventBridge graph.written event.
Checks if any touched node has an active Watch, evaluates conditions,
and fires alerts when conditions pass.
"""
import json
import os
import uuid
import boto3
from datetime import datetime, timezone
from lambdas.shared.dynamo_client import put_item, update_item

WATCHES_TABLE = os.environ.get('WATCHES_TABLE', 'agartha-watches')
ALERTS_TABLE = os.environ.get('ALERTS_TABLE', 'agartha-alerts')
EVENTBRIDGE_BUS = os.environ.get('EVENTBRIDGE_BUS', 'agartha-pipeline')

events = boto3.client('events')
dynamodb = boto3.resource('dynamodb')


def handler(event, context):
    """Process graph.written EventBridge events."""
    detail = event.get('detail', {})
    touched_node_ids = detail.get('touched_node_ids', [])
    item_data = {
        'item_id': detail.get('item_id', ''),
        'feed_id': detail.get('feed_id', ''),
        'source_url': detail.get('source_url', ''),
        'relevance_score': detail.get('relevance_score', 0.0),
        'matched_subs': detail.get('matched_subs', []),
    }

    if not touched_node_ids:
        return {'watches_fired': 0}

    # Load all active watches
    watches = _load_active_watches()
    fired = 0

    for watch in watches:
        target_ids = watch.get('target_node_ids', [])
        # Check if any watched node was touched
        if not any(nid in touched_node_ids for nid in target_ids):
            continue

        condition = watch.get('condition')
        if condition:
            if not _evaluate_condition(condition, detail):
                continue

        _fire_watch_alert(watch, item_data, touched_node_ids)
        fired += 1

    return {'watches_fired': fired}


def _load_active_watches() -> list:
    """Load all enabled watches from DynamoDB."""
    table = dynamodb.Table(WATCHES_TABLE)
    response = table.scan(
        FilterExpression='enabled = :t AND sk = :sk',
        ExpressionAttributeValues={':t': True, ':sk': 'METADATA'}
    )
    return response.get('Items', [])


def _evaluate_condition(condition: dict, detail: dict) -> bool:
    """
    Evaluate a Watch_Condition against the graph event detail.
    Returns True if the condition is satisfied.
    """
    ctype = condition.get('type', '')
    value = condition.get('value', '')

    if ctype == 'relationship_type':
        # Check if a new edge of this type was written
        # For now we check the event detail for edge types
        new_edges = detail.get('new_edge_types', [])
        return value.upper() in [e.upper() for e in new_edges]

    elif ctype == 'co_entity':
        # Check if a specific entity co-occurs in the same item
        touched_ids = detail.get('touched_node_ids', [])
        return value in touched_ids

    elif ctype == 'sentiment':
        # Check sentiment score threshold (format: ">0.7" or "<-0.3")
        sentiment = float(detail.get('sentiment_score', 0.0))
        try:
            if value.startswith('>'):
                return sentiment > float(value[1:])
            elif value.startswith('<'):
                return sentiment < float(value[1:])
        except ValueError:
            pass
        return False

    elif ctype == 'action_type':
        # Check if a specific action type was extracted
        action_types = detail.get('action_types', [])
        return value.upper() in [a.upper() for a in action_types]

    return True  # Unknown condition type - pass through


def _fire_watch_alert(watch: dict, item_data: dict, touched_node_ids: list):
    """Create an alert record and publish a watch.triggered event."""
    now = datetime.now(timezone.utc).isoformat()
    alert_id = str(uuid.uuid4())
    user_id = watch.get('user_id', 'default-user')
    watch_id = watch.get('watch_id', '')

    # Write alert to DynamoDB
    alert = {
        'alert_pk': f'ALERT#{user_id}#{alert_id}',
        'sk': 'METADATA',
        'alert_id': alert_id,
        'alert_type': 'watch',
        'watch_id': watch_id,
        'watch_name': watch.get('name', ''),
        'touched_node_ids': touched_node_ids,
        'item_id': item_data.get('item_id', ''),
        'source_url': item_data.get('source_url', ''),
        'relevance_score': str(item_data.get('relevance_score', 0.0)),
        'status': 'pending',
        'created_at': now,
    }
    put_item(ALERTS_TABLE, alert)

    # Record trigger in watch history
    ts = now.replace(':', '').replace('-', '').replace('.', '')[:15]
    put_item(WATCHES_TABLE, {
        'watch_pk': f'WATCH#{user_id}#{watch_id}',
        'sk': f'TRIGGER#{ts}#{alert_id[:8]}',
        'alert_id': alert_id,
        'triggered_at': now,
        'item_id': item_data.get('item_id', ''),
    })

    # Update watch last_triggered and trigger_count
    try:
        table = dynamodb.Table(WATCHES_TABLE)
        table.update_item(
            Key={'watch_pk': f'WATCH#{user_id}#{watch_id}', 'sk': 'METADATA'},
            UpdateExpression='SET last_triggered = :now ADD trigger_count :one',
            ExpressionAttributeValues={':now': now, ':one': 1}
        )
    except Exception as e:
        print(f'Error updating watch trigger count: {e}')

    # Publish watch.triggered event
    events.put_events(Entries=[{
        'Source': 'agartha.pipeline',
        'DetailType': 'watch.triggered',
        'Detail': json.dumps({
            'alert_id': alert_id,
            'watch_id': watch_id,
            'watch_name': watch.get('name', ''),
            'user_id': user_id,
            'touched_node_ids': touched_node_ids,
            'item_id': item_data.get('item_id', ''),
            'source_url': item_data.get('source_url', ''),
            'relevance_score': item_data.get('relevance_score', 0.0),
            'triggered_at': now,
        }),
        'EventBusName': EVENTBRIDGE_BUS,
    }])
