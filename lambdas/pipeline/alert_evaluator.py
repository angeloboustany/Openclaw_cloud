"""
Alert Evaluator Lambda - triggered by EventBridge subscription.matched and watch.triggered events.
Evaluates Alert_Conditions and creates Alert records when conditions match.
"""
import json
import os
import re
import uuid
import boto3
from datetime import datetime, timezone

CONDITIONS_TABLE = os.environ.get('CONDITIONS_TABLE', 'agartha-alert-conditions')
ALERTS_TABLE = os.environ.get('ALERTS_TABLE', 'agartha-alerts')
EVENTBRIDGE_BUS = os.environ.get('EVENTBRIDGE_BUS', 'agartha-pipeline')

events_client = None
_dynamodb = None

def _get_events():
    global events_client
    if events_client is None:
        events_client = boto3.client('events')
    return events_client

def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    detail_type = event.get('detail-type', '')
    detail = event.get('detail', {})

    if detail_type == 'subscription.matched':
        return _handle_subscription_match(detail)
    elif detail_type == 'watch.triggered':
        return _handle_watch_trigger(detail)
    return {'alerts_fired': 0}


def _handle_subscription_match(detail: dict) -> dict:
    """Evaluate conditions for a subscription match event."""
    subscription_id = detail.get('subscription_id', '')
    item_id = detail.get('item_id', '')
    relevance_score = float(detail.get('relevance_score', 0.0))
    source_url = detail.get('source_url', '')

    conditions = _load_conditions_for_subscription(subscription_id)
    fired = 0

    for condition in conditions:
        if not _is_condition_active(condition):
            continue
        if _evaluate_condition(condition, detail):
            _create_alert(condition, detail, 'subscription_match')
            fired += 1

    return {'alerts_fired': fired}


def _handle_watch_trigger(detail: dict) -> dict:
    """Watch alerts are already created by watch_evaluator; just fire the alert.fired event."""
    alert_id = detail.get('alert_id', '')
    if alert_id:
        _publish_alert_fired(alert_id, detail)
    return {'alerts_fired': 1 if alert_id else 0}


def _load_conditions_for_subscription(subscription_id: str) -> list:
    """Load all enabled conditions. Scan all for now; in production index by subscription."""
    table = _get_dynamodb().Table(CONDITIONS_TABLE)
    response = table.scan(
        FilterExpression='enabled = :t AND sk = :sk',
        ExpressionAttributeValues={':t': True, ':sk': 'METADATA'}
    )
    return response.get('Items', [])


def _is_condition_active(condition: dict) -> bool:
    """Check if condition is enabled and not muted."""
    if not condition.get('enabled', False):
        return False
    muted_until = condition.get('muted_until')
    if muted_until:
        try:
            muted_dt = datetime.fromisoformat(muted_until)
            if datetime.now(timezone.utc) < muted_dt:
                return False
        except (ValueError, TypeError):
            pass
    return True


def _evaluate_condition(condition: dict, detail: dict) -> bool:
    """Evaluate a condition's operator/threshold against the event detail."""
    target_field = condition.get('target_field', '')
    operator = condition.get('operator', 'equals')
    threshold = condition.get('threshold', '')

    # Get the field value from detail
    value = str(detail.get(target_field, ''))

    try:
        if operator == 'equals':
            return value == str(threshold)
        elif operator == 'not_equals':
            return value != str(threshold)
        elif operator == 'lt':
            return float(value) < float(threshold)
        elif operator == 'gt':
            return float(value) > float(threshold)
        elif operator == 'contains':
            return str(threshold).lower() in value.lower()
        elif operator == 'regex':
            return bool(re.search(str(threshold), value))
    except (ValueError, TypeError):
        pass

    # Default: treat as subscription match trigger (no field filter)
    return target_field == '' or target_field == 'subscription_match'


def _create_alert(condition: dict, detail: dict, trigger_type: str):
    """Create an Alert record in DynamoDB and publish alert.fired event."""
    now = datetime.now(timezone.utc).isoformat()
    alert_id = str(uuid.uuid4())
    user_id = condition.get('user_id', 'default-user')
    condition_id = condition.get('condition_id', '')

    alert = {
        'alert_pk': f'ALERT#{user_id}#{alert_id}',
        'sk': 'METADATA',
        'alert_id': alert_id,
        'alert_type': trigger_type,
        'condition_id': condition_id,
        'condition_name': condition.get('name', ''),
        'subscription_id': detail.get('subscription_id', ''),
        'item_id': detail.get('item_id', ''),
        'source_url': detail.get('source_url', ''),
        'relevance_score': str(detail.get('relevance_score', 0.0)),
        'matched_at': detail.get('matched_at', now),
        'status': 'pending',
        'created_at': now,
        'playbook_options': [condition.get('default_playbook')] if condition.get('default_playbook') else [],
    }
    table = _get_dynamodb().Table(ALERTS_TABLE)
    table.put_item(Item=alert)

    _publish_alert_fired(alert_id, {
        **detail,
        'alert_id': alert_id,
        'condition_id': condition_id,
        'condition_name': condition.get('name', ''),
        'user_id': user_id,
        'actions': condition.get('actions', []),
        'default_playbook': condition.get('default_playbook'),
    })


def _publish_alert_fired(alert_id: str, detail: dict):
    """Publish alert.fired event to EventBridge."""
    _get_events().put_events(Entries=[{
        'Source': 'agartha.alerts',
        'DetailType': 'alert.fired',
        'Detail': json.dumps({**detail, 'alert_id': alert_id,
                               'fired_at': datetime.now(timezone.utc).isoformat()}),
        'EventBusName': EVENTBRIDGE_BUS,
    }])
