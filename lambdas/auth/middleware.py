import json
import os
import time
import base64
from functools import wraps


def require_auth(event: dict) -> dict:
    """
    Validates auth token from API Gateway event.
    Returns decoded claims if valid, raises ValueError if invalid.
    """
    headers = event.get('headers') or {}
    auth_header = headers.get('Authorization') or headers.get('authorization', '')
    if not auth_header.startswith('Bearer '):
        raise ValueError("Missing or invalid Authorization header")
    token = auth_header[7:]
    return validate_token(token, os.environ.get('USER_POOL_ID', ''),
                          os.environ.get('USER_POOL_CLIENT_ID', ''))


def validate_token(token: str, user_pool_id: str, client_id: str) -> dict:
    """
    Validates a Cognito JWT token structure and expiry.
    Returns decoded claims if valid, raises ValueError if invalid.
    """
    parts = token.split('.')
    if len(parts) != 3:
        raise ValueError("Invalid token format")
    padding = 4 - len(parts[1]) % 4
    try:
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + '=' * padding))
    except Exception:
        raise ValueError("Invalid token encoding")
    if payload.get('exp', 0) < time.time():
        raise ValueError("Token expired")
    return payload


def auth_decorator(handler):
    """Decorator that validates Cognito JWT from API Gateway authorizer context."""
    @wraps(handler)
    def wrapper(event, context):
        claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
        if not claims:
            return {'statusCode': 401, 'body': json.dumps({'error': 'Unauthorized'})}
        event['user_claims'] = claims
        return handler(event, context)
    return wrapper


def get_user_id(event: dict) -> str:
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'unknown')

