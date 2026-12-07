"""
DynamoDB-backed session memory for OpenClaw.
Stores: recent queries, active subscriptions summary, last alert summary, workflow statuses.
This module is called by OpenClaw skills to persist and retrieve context across sessions.
"""
import json
import os
import boto3
from datetime import datetime, timezone

SESSION_TABLE = os.environ.get('SESSION_TABLE', 'agartha-session-memory')
PLATFORM_API_URL = os.environ.get('PLATFORM_API_URL', '')
PLATFORM_JWT = os.environ.get('PLATFORM_JWT', '')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def get_memory(user_id: str = 'operator') -> dict:
    """Retrieve current session memory for the operator."""
    try:
        table = _get_dynamodb().Table(SESSION_TABLE)
        response = table.get_item(Key={'session_pk': f'SESSION#{user_id}', 'sk': 'MEMORY'})
        return response.get('Item', {})
    except Exception:
        return {}


def update_memory(user_id: str = 'operator', **kwargs):
    """Update session memory fields."""
    try:
        table = _get_dynamodb().Table(SESSION_TABLE)
        now = datetime.now(timezone.utc).isoformat()
        updates = ['updated_at = :now']
        values = {':now': now}

        for key, value in kwargs.items():
            updates.append(f'{key} = :{key}')
            values[f':{key}'] = json.dumps(value) if isinstance(value, (dict, list)) else value

        table.update_item(
            Key={'session_pk': f'SESSION#{user_id}', 'sk': 'MEMORY'},
            UpdateExpression='SET ' + ', '.join(updates),
            ExpressionAttributeValues=values,
        )
    except Exception as e:
        print(f'Error updating memory: {e}')


def get_api_headers() -> dict:
    """Get headers for calling the Agartha platform API."""
    return {
        'Authorization': f'Bearer {PLATFORM_JWT}',
        'Content-Type': 'application/json',
    }
