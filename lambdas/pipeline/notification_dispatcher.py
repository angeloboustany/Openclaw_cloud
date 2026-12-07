"""
Notification Dispatcher Lambda - triggered by EventBridge alert.fired event.
Routes alerts to configured channels: email (SES), webhook, in-app (DynamoDB), OpenClaw push.
Enforces rate limiting (100 notifications/user/hour).
Retries failed deliveries up to 3 times with exponential backoff.
"""
import json
import os
import time
import uuid
import boto3
import httpx
from datetime import datetime, timezone, timedelta
from lambdas.shared.dynamo_client import get_item, put_item, update_item

ALERTS_TABLE = os.environ.get('ALERTS_TABLE', 'agartha-alerts')
CONDITIONS_TABLE = os.environ.get('CONDITIONS_TABLE', 'agartha-alert-conditions')
RATE_LIMIT_TABLE = os.environ.get('RATE_LIMIT_TABLE', 'agartha-notification-rate-limit')
SNS_TOPIC_ARN = os.environ.get('ALERT_SNS_TOPIC_ARN', '')
OPENCLAW_PUSH_URL = os.environ.get('OPENCLAW_PUSH_URL', '')
MAX_NOTIFICATIONS_PER_HOUR = 100
MAX_RETRIES = 3

sns = boto3.client('sns')
ses = boto3.client('ses')
dynamodb = boto3.resource('dynamodb')


def handler(event, context):
    detail = event.get('detail', {})
    alert_id = detail.get('alert_id', '')
    user_id = detail.get('user_id', 'default-user')

    if not alert_id:
        return {'delivered': 0}

    # Rate limit check
    if not _check_rate_limit(user_id):
        print(f'Rate limit exceeded for user {user_id}')
        return {'delivered': 0, 'rate_limited': True}

    # Build notification payload
    payload = _build_payload(detail)

    # Deliver to all configured channels
    delivered = 0
    channels = _get_channels(detail)

    for channel in channels:
        success = _deliver_with_retry(channel, payload, alert_id, user_id)
        if success:
            delivered += 1

    # Update alert status
    _update_alert_status(alert_id, user_id, 'delivered' if delivered > 0 else 'failed')

    return {'delivered': delivered}


def _build_payload(detail: dict) -> dict:
    """Build the notification payload from alert detail."""
    alert_type = detail.get('alert_type', 'subscription_match')

    if alert_type == 'watch':
        return {
            'type': 'watch_alert',
            'watch_name': detail.get('watch_name', ''),
            'touched_nodes': detail.get('touched_node_ids', []),
            'item_id': detail.get('item_id', ''),
            'source_url': detail.get('source_url', ''),
            'relevance_score': detail.get('relevance_score', 0.0),
            'triggered_at': detail.get('triggered_at', ''),
            'playbook_options': detail.get('playbook_options', []),
        }
    else:
        return {
            'type': 'subscription_alert',
            'condition_name': detail.get('condition_name', ''),
            'subscription_id': detail.get('subscription_id', ''),
            'item_id': detail.get('item_id', ''),
            'source_url': detail.get('source_url', ''),
            'relevance_score': detail.get('relevance_score', 0.0),
            'matched_at': detail.get('matched_at', ''),
            'playbook_options': detail.get('playbook_options', []),
            'default_playbook': detail.get('default_playbook'),
        }


def _get_channels(detail: dict) -> list:
    """Determine delivery channels. Default to in-app + OpenClaw push."""
    channels = ['in_app']
    if OPENCLAW_PUSH_URL:
        channels.append('openclaw')
    if SNS_TOPIC_ARN:
        channels.append('sns')
    return channels


def _deliver_with_retry(channel: str, payload: dict, alert_id: str, user_id: str) -> bool:
    """Attempt delivery with up to MAX_RETRIES retries and exponential backoff."""
    for attempt in range(MAX_RETRIES + 1):
        try:
            _deliver(channel, payload, alert_id, user_id)
            return True
        except Exception as e:
            _log_delivery_failure(alert_id, channel, attempt + 1, str(e))
            if attempt < MAX_RETRIES:
                time.sleep(2 ** attempt)  # Exponential backoff: 1s, 2s, 4s
    return False


def _deliver(channel: str, payload: dict, alert_id: str, user_id: str):
    """Deliver notification to a specific channel."""
    if channel == 'in_app':
        _deliver_in_app(payload, alert_id, user_id)
    elif channel == 'openclaw':
        _deliver_openclaw(payload)
    elif channel == 'sns':
        _deliver_sns(payload)
    elif channel == 'webhook':
        webhook_url = payload.get('webhook_url', '')
        if webhook_url:
            _deliver_webhook(payload, webhook_url)


def _deliver_in_app(payload: dict, alert_id: str, user_id: str):
    """Store notification in DynamoDB for in-app display."""
    now = datetime.now(timezone.utc).isoformat()
    notif_id = str(uuid.uuid4())
    table = dynamodb.Table(ALERTS_TABLE)
    table.put_item(Item={
        'alert_pk': f'NOTIF#{user_id}#{notif_id}',
        'sk': 'METADATA',
        'notification_id': notif_id,
        'alert_id': alert_id,
        'payload': payload,
        'read': False,
        'created_at': now,
        'delivered_at': now,
    })


def _deliver_openclaw(payload: dict):
    """Push notification to OpenClaw agent via internal API."""
    if not OPENCLAW_PUSH_URL:
        return
    response = httpx.post(
        OPENCLAW_PUSH_URL,
        json=payload,
        timeout=10.0,
        headers={'Content-Type': 'application/json'},
    )
    response.raise_for_status()


def _deliver_sns(payload: dict):
    """Publish to SNS topic for fan-out."""
    sns.publish(
        TopicArn=SNS_TOPIC_ARN,
        Message=json.dumps(payload),
        Subject=f"Agartha Alert: {payload.get('condition_name') or payload.get('watch_name', 'Alert')}",
    )


def _deliver_webhook(payload: dict, url: str):
    """HTTP POST to a webhook URL."""
    response = httpx.post(url, json=payload, timeout=15.0)
    response.raise_for_status()


def _check_rate_limit(user_id: str) -> bool:
    """Check and increment rate limit counter. Returns True if under limit."""
    now = datetime.now(timezone.utc)
    window_key = now.strftime('%Y%m%d%H')  # Hourly window
    pk = f'RATELIMIT#{user_id}'
    sk = f'WINDOW#{window_key}'

    table = dynamodb.Table(RATE_LIMIT_TABLE)
    try:
        response = table.update_item(
            Key={'ratelimit_pk': pk, 'window_sk': sk},
            UpdateExpression='ADD #count :one SET #ttl = :ttl',
            ExpressionAttributeNames={'#count': 'count', '#ttl': 'ttl'},
            ExpressionAttributeValues={
                ':one': 1,
                ':ttl': int((now + timedelta(hours=2)).timestamp()),
            },
            ReturnValues='UPDATED_NEW'
        )
        count = int(response['Attributes'].get('count', 1))
        return count <= MAX_NOTIFICATIONS_PER_HOUR
    except Exception as e:
        print(f'Rate limit check error: {e}')
        return True  # Allow on error


def _log_delivery_failure(alert_id: str, channel: str, attempt: int, error: str):
    """Log a failed delivery attempt."""
    print(f'Delivery failure: alert={alert_id} channel={channel} attempt={attempt} error={error}')


def _update_alert_status(alert_id: str, user_id: str, status: str):
    """Update the alert status in DynamoDB."""
    try:
        table = dynamodb.Table(ALERTS_TABLE)
        table.update_item(
            Key={'alert_pk': f'ALERT#{user_id}#{alert_id}', 'sk': 'METADATA'},
            UpdateExpression='SET #status = :status, delivered_at = :now',
            ExpressionAttributeNames={'#status': 'status'},
            ExpressionAttributeValues={
                ':status': status,
                ':now': datetime.now(timezone.utc).isoformat(),
            }
        )
    except Exception as e:
        print(f'Error updating alert status: {e}')
