"""
Access logger - logs every data access event to CloudWatch.
Records: user_id, service_name, resource_type, timestamp.
"""
import json
from datetime import datetime, timezone


def log_access(user_id: str, service_name: str, resource_type: str,
               resource_id: str = '', action: str = 'read'):
    """Log a data access event as structured JSON to stdout (CloudWatch)."""
    print(json.dumps({
        'event_type': 'data_access',
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'user_id': user_id,
        'service_name': service_name,
        'resource_type': resource_type,
        'resource_id': resource_id,
        'action': action,
    }))


def log_access_from_event(event: dict, service_name: str,
                           resource_type: str, resource_id: str = '', action: str = 'read'):
    """Extract user_id from API Gateway event and log access."""
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    user_id = claims.get('sub', 'unknown')
    log_access(user_id, service_name, resource_type, resource_id, action)
